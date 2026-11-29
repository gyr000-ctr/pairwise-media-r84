"""题面约束的扩展验证。

`test_spec`（tests/test_core.py）只覆盖 15 条粗粒度用例；这里逐条验证题面约束：

* 滞回：必须**严格超过**现任目标的 110%；
* 切换冷却：冷却期间的“剩余时间 <= 1e-12”视为已结束；
* 嘲讽优先于一切，并在时长内锁定；
* 切换事件序列与规则逐项一致（并与独立朴素参考模型随机对拍）；
* 仇恨为 0 的目标不得被选中；
* 非法阈值可区分报错；
* 性能：10 万次更新不超过 400 ms（严格口径见 ``bench.py``，这里放宽松护栏）。

仅使用 Python 标准库。
"""

import heapq
import random
import time

import pytest

import threatswitch
from threatswitch import (
    EPS,
    InvalidAmountError,
    InvalidCooldownError,
    InvalidNameError,
    InvalidRatioError,
    InvalidTauntError,
    InvalidTimeError,
    ThreatSwitch,
    ThreatSwitchError,
)


def _t(ratio=1.1, cooldown=1.0):
    return ThreatSwitch(ratio, cooldown)


# ---------------------------------------------------------------- 构造与滞回
@pytest.mark.parametrize("ratio", [1.0, 0.9, 0.0, -1.0, float("nan"),
                                   float("inf"), "1.1", None, True])
def test_invalid_ratio_is_distinguishable(ratio):
    with pytest.raises(InvalidRatioError):
        ThreatSwitch(ratio, 1.0)
    with pytest.raises(ValueError):
        ThreatSwitch(ratio, 1.0)
    with pytest.raises(TypeError):
        ThreatSwitch(ratio, 1.0)


@pytest.mark.parametrize("cooldown", [-1.0, -1e-9, float("nan"), float("inf"),
                                      "1", None, False])
def test_invalid_cooldown_is_distinguishable(cooldown):
    with pytest.raises(InvalidCooldownError):
        ThreatSwitch(1.1, cooldown)
    with pytest.raises(ValueError):
        ThreatSwitch(1.1, cooldown)


def test_exception_types_are_distinct():
    classes = [
        InvalidRatioError,
        InvalidCooldownError,
        InvalidAmountError,
        InvalidNameError,
        InvalidTimeError,
        InvalidTauntError,
    ]
    assert len(set(classes)) == len(classes)
    for cls in classes:
        assert issubclass(cls, ThreatSwitchError)
        assert issubclass(cls, ValueError)
        assert cls is not ThreatSwitchError


def test_hysteresis_boundary_is_strict():
    def after(extra, ratio=1.1):
        t = _t(ratio)
        t.add("a", 10.0)
        t.add("b", extra)
        return t.target()

    assert after(10.0) == "a"
    assert after(10.5) == "a"
    assert after(10.999999) == "a"
    assert after(11.0) == "a"          # 恰好 110%：不切换（“超过”才切）
    assert after(11.000001) == "b"
    assert after(12.0) == "b"
    assert after(15.0, ratio=1.5) == "a"     # 恰好 150%
    assert after(15.000001, ratio=1.5) == "b"


def test_threshold_rebases_on_new_current():
    t = _t(1.1, 0.0)                  # 无冷却，专注滞回阈值
    t.add("a", 10.0)
    t.add("b", 12.0)
    assert t.target() == "b"
    t.add("c", 13.2)                  # 恰好 12 * 1.1
    assert t.target() == "b"
    t.add("c", 0.1)                   # 13.3 > 13.2
    assert t.target() == "c"


def test_highest_threat_wins_after_switch():
    t = _t(1.1, 0.0)
    t.add("a", 1.0)
    t.add("b", 5.0)
    assert t.target() == "b"
    t.add("c", 2.0)                   # 不满足 5.5
    assert t.target() == "b"
    t.add("c", 4.0)                   # 6.0 > 5.5
    assert t.target() == "c"


# ------------------------------------------------------------------- 冷却
def test_cooldown_blocks_switch_then_expires():
    t = _t(1.1, 1.0)
    t.add("a", 10.0)
    t.add("b", 12.0)                  # 切换 a -> b，冷却到 t=1.0
    assert t.target() == "b"
    t.add("c", 1000.0)
    assert t.target() == "b"          # 冷却中
    t.tick(0.999)
    t.add("c", 1.0)
    assert t.target() == "b"          # 仍差约 1ms
    t.tick(0.001)
    assert t.target() == "c"          # 冷却结束，切换到最高仇恨


def test_cooldown_boundary_tolerance_one_e12():
    # 剩余冷却 1e-9 s：禁止切换；剩余 1e-13 s（<=1e-12）：视为已结束。
    blocked = _t(1.1, 1.0)
    blocked.add("a", 10.0)
    blocked.add("b", 12.0)
    blocked.tick(1.0 - 1e-9)
    blocked.add("c", 100.0)
    assert blocked.target() == "b"

    allowed = _t(1.1, 1.0)
    allowed.add("a", 10.0)
    allowed.add("b", 12.0)
    allowed.tick(1.0 - 1e-13)
    allowed.add("c", 100.0)
    assert allowed.target() == "c"


def test_acquire_and_taunt_do_not_start_cooldown():
    t = _t(1.1, 1000.0)
    t.add("a", 10.0)                  # acquire：不进入冷却
    t.add("b", 12.0)
    assert t.target() == "b"
    # 切换后进入冷却；此处 taunt 不重置冷却，但嘲讽优先锁定
    t.taunt("z", 0.5)
    assert t.target() == "z"
    t.tick(0.5)
    assert t.target() == "b"


def test_zero_cooldown_allows_immediate_switching():
    t = _t(1.1, 0.0)
    t.add("a", 10.0)
    t.add("b", 12.0)
    t.add("c", 15.0)
    assert t.target() == "c"
    assert t.switches() == [("a", "b"), ("b", "c")]


# ------------------------------------------------------------------- 嘲讽
def test_taunt_overrides_everything_and_locks():
    t = _t(1.1, 0.0)
    t.add("a", 10.0)
    t.taunt("z", 2.0)
    assert t.target() == "z"
    t.add("a", 10_000.0)
    t.add("b", 20_000.0)
    assert t.target() == "z"          # 仇恨再高也锁定
    t.tick(1.999)
    assert t.target() == "z"
    t.tick(0.001)                     # 恰好到期
    assert t.target() == "b"          # 恢复普通规则，取当前最高
    assert t.target() != "z"


def test_taunt_target_need_not_be_in_table():
    t = _t()
    t.add("a", 5.0)
    t.taunt("ghost", 1.0)
    assert t.target() == "ghost"
    assert t.threat("ghost") == 0.0
    t.tick(1.0)
    assert t.target() == "a"


def test_taunt_beats_cooldown():
    t = _t(1.1, 10.0)
    t.add("a", 10.0)
    t.add("b", 12.0)                  # 切换，进入 10s 冷却
    t.add("c", 50.0)
    assert t.target() == "b"
    t.taunt("z", 1.0)
    assert t.target() == "z"          # 冷却不阻止嘲讽


def test_second_taunt_refreshes_lock():
    t = _t()
    t.add("a", 1.0)
    t.taunt("z", 1.0)
    t.tick(0.5)
    t.taunt("y", 1.0)
    assert t.target() == "y"
    t.tick(0.6)
    assert t.target() == "y"
    t.tick(0.5)
    assert t.target() == "a"


def test_taunt_duration_boundary_is_locked():
    t = _t()
    t.taunt("z", 1.0)
    t.tick(1.0 - EPS / 2.0)
    assert t.target() == "z"
    t.tick(EPS)
    assert t.target() is None         # 超时解锁，且无仇恨目标


@pytest.mark.parametrize("duration", [0.0, -1.0, float("nan"), float("inf"), "1"])
def test_invalid_taunt_duration(duration):
    with pytest.raises(InvalidTauntError):
        _t().taunt("z", duration)


# ------------------------------------------------------------- 0 仇恨排除
def test_zero_threat_never_selected():
    t = _t(1.1, 0.0)
    t.add("zero", 0.0)
    assert t.target() is None
    t.add("a", 1.0)
    assert t.target() == "a"
    t.add("zero", 0.0)
    assert t.target() == "a"
    assert "zero" not in t.switches()


def test_zero_threat_cannot_trigger_switch():
    t = _t(1.1, 0.0)
    t.add("a", 1.0)
    t.add("z", 0.0)
    t.add("z", 0.0)
    assert t.target() == "a"


# ------------------------------------------------------------------- 事件
def test_event_sequence_matches_rules():
    t = _t(1.1, 1.0)
    t.add("a", 10.0)                  # acquire
    t.add("b", 10.5)                  # no
    t.add("b", 1.0)                   # 11.5 > 11 -> switch a->b
    t.add("c", 100.0)                 # cooldown -> no
    t.tick(1.0)                       # cooldown over -> switch b->c
    t.taunt("z", 2.0)                 # taunt c->z
    t.tick(2.0)                       # taunt_end z->c（c 仍最高）

    events = t.events()
    assert [e["kind"] for e in events] == [
        "acquire", "switch", "switch", "taunt", "taunt_end",
    ]
    assert [(e["from"], e["to"]) for e in events] == [
        (None, "a"), ("a", "b"), ("b", "c"), ("c", "z"), ("z", "c"),
    ]
    # 事件链连续：后一事件的 from 等于前一事件的 to
    for prev, nxt in zip(events, events[1:]):
        assert nxt["from"] == prev["to"]

    switches = t.switches()
    assert switches == [("a", "b"), ("b", "c")]
    for event in t.switch_events():
        assert event["kind"] == "switch"
        assert event["threat"] > event["threshold"]


def test_events_are_copies():
    t = _t()
    t.add("a", 1.0)
    snapshot = t.events()
    snapshot[0]["to"] = "hacked"
    snapshot.append({"kind": "bogus"})
    assert t.events()[0]["to"] == "a"
    assert len(t.events()) == 1
    assert "bogus" not in [e["kind"] for e in t.events()]


def test_switch_events_are_ordered_by_time():
    t = _t(1.1, 0.0)
    t.add("a", 1.0)
    for i in range(1, 6):
        t.tick(0.25)
        t.add("e%d" % i, t.threat(t.target()) * 1.2 + 1.0)
    times = [e["time"] for e in t.switch_events()]
    assert times == sorted(times)
    assert len(t.switches()) == len(t.switch_events())


# ------------------------------------------------------- 与朴素参考模型对拍
class _Reference:
    """按题面规则直译的朴素模型（全表扫描），用于对拍。"""

    def __init__(self, ratio, cooldown):
        self.ratio = ratio
        self.cooldown = cooldown
        self.threat = {}
        self.order = {}
        self.seq = 0
        self.now = 0.0
        self.target = None
        self.cool_until = 0.0
        self.taunt_name = None
        self.taunt_until = 0.0
        self.switches = []

    def _taunt_active(self):
        # 与实现一致：嘲讽严格锁定到时长结束，1e-12 容差只用于冷却。
        return (self.taunt_name is not None
                and self.now < self.taunt_until)

    def add(self, name, amount):
        if name not in self.threat:
            self.threat[name] = 0.0
            self.order[name] = self.seq
            self.seq += 1
        self.threat[name] += amount
        self._refresh()

    def tick(self, dt):
        self.now += dt
        self._refresh()

    def taunt(self, name, duration):
        self._refresh()
        self.taunt_name = name
        self.taunt_until = self.now + duration

    def _refresh(self):
        if self.taunt_name is not None and not self._taunt_active():
            self.taunt_name = None
        if self._taunt_active():
            return
        if self.target is not None and self.threat.get(self.target, 0.0) <= 0.0:
            self.target = None
        candidates = [n for n, v in self.threat.items() if v > 0.0]
        if not candidates:
            return
        best = max(candidates, key=lambda n: (self.threat[n], -self.order[n]))
        if self.target is None:
            self.target = best
            return
        if best == self.target:
            return
        if self.threat[best] > self.threat[self.target] * self.ratio:
            if not (self.now + EPS < self.cool_until):
                self.switches.append((self.target, best))
                self.target = best
                self.cool_until = self.now + self.cooldown

    def current(self):
        self._refresh()
        return self.taunt_name if self._taunt_active() else self.target


@pytest.mark.parametrize("seed", range(12))
def test_random_against_reference(seed):
    rng = random.Random(seed)
    ratio = rng.choice([1.1, 1.25, 1.5, 2.0])
    cooldown = rng.choice([0.0, 0.1, 1.0])
    sw = ThreatSwitch(ratio, cooldown)
    ref = _Reference(ratio, cooldown)
    names = ["a", "b", "c", "d"]

    for _ in range(400):
        op = rng.random()
        if op < 0.62:
            name = rng.choice(names)
            amount = rng.choice([0.0, 0.5, 1.0, 3.0, 10.0, 100.0])
            sw.add(name, amount)
            ref.add(name, amount)
        elif op < 0.88:
            dt = rng.choice([0.0, 0.05, 0.1, 0.5, 1.0, 2.0])
            sw.tick(dt)
            ref.tick(dt)
        else:
            name = rng.choice(names + ["ghost"])
            duration = rng.choice([0.2, 0.5, 1.0])
            sw.taunt(name, duration)
            ref.taunt(name, duration)

        assert sw.target() == ref.current()
        assert sw.switches() == ref.switches

    # 事件链与切换序列一致
    switch_pairs = [(e["from"], e["to"]) for e in sw.switch_events()]
    assert switch_pairs == sw.switches() == ref.switches


# ------------------------------------------------------------- 非法增量 / 时间
@pytest.mark.parametrize("amount", [-1.0, -1e-9, float("nan"), float("inf"),
                                    "1", None, True])
def test_invalid_amount(amount):
    with pytest.raises(InvalidAmountError):
        _t().add("a", amount)


@pytest.mark.parametrize("dt", [-1.0, float("nan"), float("inf"), "1", None])
def test_invalid_dt(dt):
    with pytest.raises(InvalidTimeError):
        _t().tick(dt)


@pytest.mark.parametrize("name", ["", None, 3, 1.5])
def test_invalid_name(name):
    with pytest.raises(InvalidNameError):
        _t().add(name, 1.0)
    with pytest.raises(InvalidNameError):
        _t().taunt(name, 1.0)


def test_validation_failure_does_not_mutate():
    t = _t()
    t.add("a", 1.0)
    before = (t.target(), t.events(), t.switches())
    for bad in (-1.0, float("nan")):
        with pytest.raises(ValueError):
            t.add("b", bad)
        with pytest.raises(ValueError):
            t.tick(bad)
        with pytest.raises(ValueError):
            t.taunt("b", bad)
    assert (t.target(), t.events(), t.switches()) == before


# ------------------------------------------------------------- 类型与确定性
def test_types_and_determinism():
    t = _t()
    assert t.target() is None
    assert isinstance(t.add("a", 1.0), float)
    assert isinstance(t.threat("a"), float)
    assert isinstance(t.target(), str)
    assert isinstance(t.events(), list)
    assert isinstance(t.switches(), list)

    def run():
        u = _t()
        u.add("a", 10.0)
        u.add("b", 12.0)
        u.tick(1.0)
        u.taunt("z", 0.5)
        return u.target(), u.events(), u.switches()

    assert run() == run()


# ------------------------------------------------------------- 性能护栏
def test_100k_updates_under_loose_guard():
    """题面口径 400ms（严格测量见 bench.py）；这里放宽到 2s 防高负载误报。"""
    t = _t(1.1, 0.05)
    for i in range(20):
        t.add("e%d" % i, 5.0)

    start = time.perf_counter()
    for i in range(100_000):
        t.add("e%d" % (i % 20), 0.7)
        t.tick(0.01)
        t.target()
    elapsed = time.perf_counter() - start
    assert elapsed < 2.0, elapsed
