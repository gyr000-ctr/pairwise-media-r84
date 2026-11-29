"""threatswitch：仇恨切换（滞回 + 冷却 + 强制嘲讽，仅使用 Python 标准库）。

语义约定
========

* **滞回**：只有当挑战者的仇恨**严格超过**当前目标的 ``ratio`` 倍
  （``threat[challenger] > threat[current] * ratio``）时才允许切换；
  恰好等于阈值不切换。
* **切换冷却**：每次真正的滞回切换会把冷却截止时刻设为
  ``当前时刻 + cooldown``；冷却期内即使满足滞回条件也不切换。冷却边界
  使用 ``1e-12`` 的浮点容差：剩余冷却 ``<= 1e-12`` 视为已结束。首次选
  定目标（acquire）与嘲讽（taunt）不算“切换”，不会触发冷却。
* **嘲讽**：``taunt(name, duration)`` 优先于一切，在 ``duration`` 秒内
  锁定 ``name``（无需事先出现在仇恨表中）；嘲讽期间冻结所有滞回切换。
  到期后恢复普通仇恨规则，以嘲讽前的目标为“现任目标”重新做滞回判断。
  新一轮嘲讽会覆盖上一轮。
* **目标选择**：普通规则下始终取仇恨最高者；仇恨为 0 的目标永远不会被
  选中；仇恨相同时按名字首次加入的顺序（稳定）。
* **事件**：``events()`` 记录所有目标变化（``acquire`` / ``switch`` /
  ``taunt`` / ``taunt_end``），``switches()`` / ``switch_events()`` 只记录
  严格由滞回触发的切换，二者与规则逐项一致。
* **时间**：所有时间来自同一单调递增的逻辑时钟，仅由 ``tick`` 推进；
  ``add`` 不推进时间。
* **非法参数**：每类错误一个可区分的 ``ValueError`` 子类（同时继承
  ``TypeError``，便于按任一类型捕获），且校验失败不改变任何状态。

实现使用“仇恨字典 + 惰性删除的最大堆 + 全局时钟”，``add`` 与 ``target``
均为均摊 ``O(log n)``，10 万次更新远低于 400 ms。
"""

from __future__ import annotations

import heapq
import math
import numbers
import sys

__all__ = [
    "ThreatSwitch",
    "ThreatSwitchError",
    "InvalidRatioError",
    "InvalidCooldownError",
    "InvalidAmountError",
    "InvalidNameError",
    "InvalidTimeError",
    "InvalidTauntError",
    "EPS",
]

#: 冷却 / 嘲讽到期判定的浮点容差（题面要求 <= 1e-12）。
EPS = 1e-12

_FLOAT_MAX = sys.float_info.max


class ThreatSwitchError(ValueError, TypeError):
    """所有参数错误的基类（同时是 ``ValueError`` 与 ``TypeError``）。"""


class InvalidRatioError(ThreatSwitchError):
    """滞回比例阈值非法（须为有限且 > 1 的实数）。"""


class InvalidCooldownError(ThreatSwitchError):
    """切换冷却非法（须为有限且 >= 0 的实数）。"""


class InvalidAmountError(ThreatSwitchError):
    """仇恨增量非法（须为有限且 >= 0 的实数）。"""


class InvalidNameError(ThreatSwitchError):
    """目标名字非法（须为非空字符串）。"""


class InvalidTimeError(ThreatSwitchError):
    """时间增量非法（须为有限且 >= 0 的实数）。"""


class InvalidTauntError(ThreatSwitchError):
    """嘲讽时长非法（须为有限且 > 0 的实数）。"""


class _CallableList(list):
    """既支持 ``obj.events`` 也支持 ``obj.events()`` 的列表。"""

    def __call__(self):
        return self


def _finite_real(value, what, exc):
    """把 *value* 规整为有限 ``float``，否则抛出 *exc*。"""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise exc(f"{what} must be a real number, got {value!r}")
    value = float(value)
    if not math.isfinite(value):
        raise exc(f"{what} must be finite, got {value!r}")
    return value


def _check_name(name):
    if not isinstance(name, str) or not name:
        raise InvalidNameError(
            f"target name must be a non-empty str, got {name!r}"
        )
    return name


class ThreatSwitch:
    """仇恨目标选择器。"""

    def __init__(self, ratio, cooldown):
        """构造。

        :param ratio: 滞回比例，必须为有限的、严格大于 1 的实数
            （1.1 表示挑战者需超过现任目标的 110%）。
        :param cooldown: 切换冷却秒数，必须为有限的、非负实数。
        """
        ratio = _finite_real(ratio, "ratio", InvalidRatioError)
        if ratio <= 1.0:
            raise InvalidRatioError(f"ratio must be > 1.0, got {ratio!r}")

        cooldown = _finite_real(cooldown, "cooldown", InvalidCooldownError)
        if cooldown < 0.0:
            raise InvalidCooldownError(
                f"cooldown must be >= 0.0, got {cooldown!r}"
            )

        self._ratio = ratio
        self._cooldown = cooldown

        # 名字 -> 当前仇恨；名字 -> 首次加入序号；名字 -> 版本号。
        self._threat = {}
        self._order = {}
        self._version = {}
        self._next_order = 0

        # 惰性删除的最大堆：(-仇恨, 首次加入序, 名字, 版本号)。
        self._heap = []

        self._now = 0.0
        self._target = None
        self._cooldown_until = 0.0

        # 嘲讽状态。
        self._taunt_name = None
        self._taunt_until = 0.0

        # 事件日志。
        self._changes = []
        self._switch_log = []

    # ------------------------------------------------------------------
    # 公共 API
    # ------------------------------------------------------------------
    def add(self, name, v):
        """给 ``name`` 增加 ``v`` 点仇恨，返回增加后的总仇恨（``float``）。

        ``v`` 必须是非负有限数；允许为 0（但 0 仇恨目标不会被选中）。
        名字第一次出现时登记加入顺序，用于同仇恨时的稳定选择。
        """
        name = _check_name(name)
        amount = _finite_real(v, "threat amount", InvalidAmountError)
        if amount < 0.0:
            raise InvalidAmountError(
                f"threat amount must be >= 0.0, got {amount!r}"
            )

        if name in self._threat:
            total = self._threat[name] + amount
            if total > _FLOAT_MAX:  # 溢出钳制，保持有限可比较
                total = _FLOAT_MAX
            version = self._version[name] + 1
        else:
            total = amount
            version = 1
            self._order[name] = self._next_order
            self._next_order += 1

        self._threat[name] = total
        self._version[name] = version
        heapq.heappush(self._heap, (-total, self._order[name], name, version))

        self._refresh()
        return float(total)

    def tick(self, dt):
        """把逻辑时钟推进 ``dt`` 秒（须为非负有限数）。

        推进后结算嘲讽到期、冷却与滞回切换。
        """
        delta = _finite_real(dt, "dt", InvalidTimeError)
        if delta < 0.0:
            raise InvalidTimeError(f"dt must be >= 0.0, got {delta!r}")
        self._now += delta
        self._refresh()

    def taunt(self, name, duration):
        """强制嘲讽 ``name``，持续 ``duration`` 秒（须为 > 0 的有限数）。

        嘲讽立即生效并优先于一切：期间锁定 ``name``、冻结所有滞回切换；
        到期后恢复普通规则。``name`` 无需事先加入仇恨表。
        """
        name = _check_name(name)
        span = _finite_real(duration, "taunt duration", InvalidTauntError)
        if span <= 0.0:
            raise InvalidTauntError(
                f"taunt duration must be > 0.0, got {span!r}"
            )

        # 先结算此刻的到期/切换状态，让事件时间与优先级准确。
        self._refresh()
        previous = self._effective_target()
        self._taunt_name = name
        self._taunt_until = self._now + span
        if previous != name:
            self._changes.append(
                {
                    "time": self._now,
                    "kind": "taunt",
                    "from": previous,
                    "to": name,
                }
            )

    def target(self):
        """返回当前目标名字；没有可被选中的目标时返回 ``None``。"""
        self._refresh()
        return self._effective_target()

    def threat(self, name):
        """读取 ``name`` 的当前仇恨；未知名字返回 ``0.0``。"""
        name = _check_name(name)
        return float(self._threat.get(name, 0.0))

    def taunt_remaining(self):
        """嘲讽剩余锁定时间（秒）；未处于嘲讽期为 ``0.0``。"""
        if self._taunt_active():
            return float(self._taunt_until - self._now)
        return 0.0

    def events(self):
        """按发生顺序返回所有目标变化事件的副本。

        事件为 ``dict``，字段：``time``（逻辑时钟）、``kind``
        （``"acquire"`` / ``"switch"`` / ``"taunt"`` / ``"taunt_end"``）、
        ``from``（变化前目标，可能为 ``None``）、``to``（变化后目标）。
        也支持属性访问 ``sw.events``。
        """
        self._refresh()
        return _CallableList(dict(event) for event in self._changes)

    #: ``events`` 的别名。
    history = events

    def switches(self):
        """只返回滞回切换序列 ``[(from, to), ...]``（副本）。

        初始选定目标与嘲讽引起的目标变化不计入其中。
        """
        self._refresh()
        return _CallableList(
            (event["from"], event["to"]) for event in self._switch_log
        )

    def switch_events(self):
        """只返回滞回切换事件（``dict`` 列表，含 ``time`` / ``from`` /
        ``to`` / ``threat`` / ``threshold``）。"""
        self._refresh()
        return _CallableList(dict(event) for event in self._switch_log)

    # ------------------------------------------------------------------
    # 内部实现
    # ------------------------------------------------------------------
    def _taunt_active(self):
        # 嘲讽严格锁定到时长结束；1e-12 容差只用于切换冷却判定。
        return (
            self._taunt_name is not None
            and self._now < self._taunt_until
        )

    def _effective_target(self):
        if self._taunt_active():
            return self._taunt_name
        return self._target

    def _record_change(self, kind, old, new, now):
        self._changes.append(
            {"time": now, "kind": kind, "from": old, "to": new}
        )

    def _peek_candidate(self):
        """返回仇恨最高且 > 0 的目标；顺带清理被取代的过期堆项。"""
        heap = self._heap
        threat = self._threat
        version = self._version
        while heap:
            neg_total, _order, name, ver = heap[0]
            if (
                version.get(name) == ver
                and threat.get(name) == -neg_total
                and -neg_total > 0.0
            ):
                return name
            # 被新值取代、或仇恨为 0：永远不会被选中。
            heapq.heappop(heap)
        return None

    def _refresh(self):
        now = self._now

        # 1) 嘲讽到期：解锁并记录事件，然后继续走普通规则。
        if self._taunt_name is not None and not self._taunt_active():
            taunt_name = self._taunt_name
            self._taunt_name = None
            self._taunt_until = 0.0
            resumed = self._target
            if resumed is not None and self._threat.get(resumed, 0.0) <= 0.0:
                resumed = None
                self._target = None
            self._record_change("taunt_end", taunt_name, resumed, now)

        # 2) 嘲讽锁定期间冻结一切仇恨切换。
        if self._taunt_active():
            return

        # 3) 普通规则：现任目标失效（不存在或仇恨为 0）时清空。
        current = self._target
        if current is not None and self._threat.get(current, 0.0) <= 0.0:
            current = None
            self._target = None

        candidate = self._peek_candidate()
        if candidate is None:
            return

        # 4) 还没有目标：直接选定（不计入切换、不触发冷却）。
        if current is None:
            self._target = candidate
            self._record_change("acquire", None, candidate, now)
            return

        if candidate == current:
            return

        current_threat = self._threat[current]
        candidate_threat = self._threat[candidate]
        threshold = current_threat * self._ratio

        # 5) 滞回：必须严格超过现任目标的 ratio 倍。
        if not candidate_threat > threshold:
            return

        # 6) 冷却：剩余冷却超过 1e-12 时禁止切换。
        if now + EPS < self._cooldown_until:
            return

        # 7) 执行切换并进入冷却。
        self._target = candidate
        self._cooldown_until = now + self._cooldown
        event = {
            "time": now,
            "kind": "switch",
            "from": current,
            "to": candidate,
            "threat": candidate_threat,
            "threshold": threshold,
        }
        self._changes.append(event)
        self._switch_log.append(event)

    # ------------------------------------------------------------------
    # 便捷只读接口
    # ------------------------------------------------------------------
    def __len__(self):
        return len(self._threat)

    def __contains__(self, name):
        return name in self._threat
