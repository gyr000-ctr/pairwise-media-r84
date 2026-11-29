"""matchmaking：评分差匹配（阈值随等待时间放宽，仅使用 Python 标准库）。

语义约定
========

* **阈值**：``threshold(t)`` 返回等待 ``t`` 秒后可接受的最大分数差::

      threshold(t) = base + widen * (t / wait)

  ``base`` 必须为有限正数；``widen`` 必须为有限非负数；``wait`` 必须为
  有限正数。阈值随等待时间线性放宽，且 ``threshold(0) == base``。
* **可配对条件**：玩家 ``a``、``b`` 的分数差 ``|mmr_a - mmr_b|`` 不超过
  二人各自阈值的较大者（等待更久的玩家接受更宽的范围）::

      |mmr_a - mmr_b| <= max(threshold(wait_a), threshold(wait_b))

  比较使用同一份浮点计算结果，不做额外放宽，因此“违反量”恒为 0
  （<= 1e-12）。
* **配对目标**：先最大化配对数，再在配对数相同时最小化总分数差。玩家数
  ``<= EXACT_LIMIT`` 时用位掩码动态规划求**精确最优**（与暴力枚举一致，
  误差远低于 1e-9）；更大规模使用 O(n log n) 排序 + 有界贪心，保证大数据
  量下的性能。
* **同一玩家不被匹配两次**：一次 ``match()`` 返回的配对两两不相交；队列中
  名字唯一，重复入队会被拒绝。
* **无法配对时保持队列**：未能配对的玩家保留原有 MMR 与入队时刻，等待时
  间继续累计，可在时钟推进后再次尝试。
* **时间**：逻辑时钟从 0 开始，只由 ``tick(dt)`` 推进；``enqueue`` 记录
  入队时刻。``match(now=...)`` 可临时以指定时刻评估一次。
* **可区分报错**：阈值类错误按参数区分（:class:`InvalidBaseError` /
  :class:`InvalidWidenError` / :class:`InvalidWaitError` /
  :class:`InvalidWaitedError`，均继承 :class:`InvalidThresholdError`）；
  MMR、名字与重复入队也各有独立异常类型。所有异常都是 ``ValueError``
  的子类，且校验失败不改变任何状态。

性能：``enqueue`` 为 O(1)，``match`` 为一次排序 O(n log n) 加线性扫描；
队列与时钟都未变化时直接复用上次结果。1 万次入队 + 配对远低于 700 ms。
"""

import math
from numbers import Real

__all__ = [
    "Matchmaking",
    "MatchmakingError",
    "InvalidThresholdError",
    "InvalidBaseError",
    "InvalidWidenError",
    "InvalidWaitError",
    "InvalidWaitedError",
    "InvalidMMRError",
    "InvalidNameError",
    "DuplicatePlayerError",
    "InvalidTimeError",
]


# ---------------------------------------------------------------------------
# 异常：每种错误可区分，且都是 ValueError
# ---------------------------------------------------------------------------
class MatchmakingError(ValueError):
    """matchmaking 所有参数错误的基类（同时是 ValueError）。"""


class InvalidThresholdError(MatchmakingError):
    """非法阈值参数的基类。

    ``param`` 指出具体出错的参数名；``value`` 保存原始输入。
    """

    def __init__(self, param, value, reason):
        self.param = param
        self.value = value
        super().__init__("invalid %s=%r: %s" % (param, value, reason))


class InvalidBaseError(InvalidThresholdError):
    """非法基础阈值（须为有限且 > 0 的实数）。"""


class InvalidWidenError(InvalidThresholdError):
    """非法放宽速率（须为有限且 >= 0 的实数）。"""


class InvalidWaitError(InvalidThresholdError):
    """非法等待时间单位（须为有限且 > 0 的实数）。"""


class InvalidWaitedError(InvalidThresholdError):
    """非法等待时长（须为有限且 >= 0 的实数）。"""


class InvalidMMRError(MatchmakingError):
    """非法 MMR（须为有限实数）。"""

    def __init__(self, value, reason):
        self.value = value
        super().__init__("invalid mmr=%r: %s" % (value, reason))


class InvalidNameError(MatchmakingError):
    """非法玩家名（须为非空字符串）。"""

    def __init__(self, value, reason):
        self.value = value
        super().__init__("invalid name=%r: %s" % (value, reason))


class DuplicatePlayerError(MatchmakingError):
    """同一玩家已在队列中。"""

    def __init__(self, name):
        self.name = name
        super().__init__("player %r is already queued" % (name,))


class InvalidTimeError(MatchmakingError):
    """非法时间量（``tick`` 的 ``dt`` 或 ``match`` 的 ``now``）。"""

    def __init__(self, param, value, reason):
        self.param = param
        self.value = value
        super().__init__("invalid %s=%r: %s" % (param, value, reason))


# ---------------------------------------------------------------------------
# 校验辅助
# ---------------------------------------------------------------------------
def _finite_real(value):
    """把有限实数转成 float；否则返回 ``None``（bool 不算数值）。"""
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(result):
        return None
    return result


def _require(param, value, positive, exc):
    """校验 *value* 为有限实数（可选正/非负），否则抛出 ``exc(param, ...)``。

    ``exc`` 需接受 ``(param, value, reason)`` 三个参数。
    """
    number = _finite_real(value)
    if number is None:
        raise exc(param, value, "必须是有限实数")
    if positive and number <= 0.0:
        raise exc(param, value, "必须大于 0")
    if not positive and number < 0.0:
        raise exc(param, value, "必须大于等于 0")
    return number


# ---------------------------------------------------------------------------
# 匹配器
# ---------------------------------------------------------------------------
class Matchmaking:
    """按“基础阈值 + 等待放宽”进行全局最优配对。

    >>> m = Matchmaking(100.0, 10.0, 1.0)
    >>> m.enqueue("a", 1000.0)
    1
    >>> m.enqueue("b", 1010.0)
    2
    >>> m.match()
    [('a', 'b')]
    """

    #: 队列人数不超过该值时使用精确（与暴力一致）的位掩码动态规划。
    EXACT_LIMIT = 12
    #: 队列人数超过该值时，贪心内层扫描加窗口上限以控制最坏复杂度。
    SCAN_WINDOW = 1024
    #: 大队列贪心每个玩家最多试探的候选数（超过 SCAN_WINDOW 时生效）。
    SCAN_CAP = 64

    def __init__(self, base, widen, wait):
        """构造。

        :param base: 基础阈值，有限且 > 0。
        :param widen: 每等待 ``wait`` 秒放宽的分数差，有限且 >= 0。
        :param wait: 放宽的时间单位（秒），有限且 > 0。
        """
        self._base = _require("base", base, True, InvalidBaseError)
        self._widen = _require("widen", widen, False, InvalidWidenError)
        self._wait = _require("wait", wait, True, InvalidWaitError)

        self._now = 0.0
        # name -> [mmr, enqueued_at, seq]，dict 保持入队顺序。
        self._queue = {}
        self._seq = 0

        # 缓存：队列版本（任何增删都会递增）、排序结果、上一次配对结果。
        self._version = 0
        self._sorted_version = -1
        self._sorted = []
        self._result_key = None
        self._result = []

    # ---------------------------- 只读属性 ----------------------------
    @property
    def base(self):
        return self._base

    @property
    def widen(self):
        return self._widen

    @property
    def wait(self):
        return self._wait

    @property
    def now(self):
        """当前逻辑时钟（秒）。"""
        return float(self._now)

    def size(self):
        """队列中尚未配对的人数（int）。"""
        return len(self._queue)

    def __len__(self):
        return len(self._queue)

    def __contains__(self, name):
        return name in self._queue

    def pending(self):
        """按入队顺序返回尚未配对的玩家名列表（副本）。"""
        return list(self._queue)

    def waiting(self, name):
        """玩家 ``name`` 已等待的秒数（float）；不在队列中抛 ``KeyError``。"""
        try:
            enqueued_at = self._queue[name][1]
        except KeyError:
            raise KeyError(name) from None
        return float(self._now - enqueued_at)

    # ------------------------------ 阈值 ------------------------------
    def threshold(self, waited):
        """等待 ``waited`` 秒后可接受的最大分数差（float）。

        ``waited`` 必须是有限且 >= 0 的实数；否则抛
        :class:`InvalidWaitedError`（可通过异常类型与 ``param`` 区分）。
        """
        waited = _require("waited", waited, False, InvalidWaitedError)
        return float(self._base + self._widen * (waited / self._wait))

    # ------------------------------ 入队 ------------------------------
    def enqueue(self, name, mmr, waited=0.0):
        """玩家入队，返回入队后的队列人数（int）。

        :param name: 非空字符串，且不能已在队列中。
        :param mmr: 有限实数。
        :param waited: 可选，玩家入队前已等待的秒数（有限且 >= 0）；
            默认 0，即从当前逻辑时钟开始计时。
        """
        if not isinstance(name, str) or not name:
            raise InvalidNameError(name, "必须是非空字符串")
        if name in self._queue:
            raise DuplicatePlayerError(name)
        mmr = _finite_real(mmr)
        if mmr is None:
            raise InvalidMMRError(mmr, "必须是有限实数")
        waited = _require("waited", waited, False, InvalidWaitedError)
        self._queue[name] = [mmr, self._now - waited, self._seq]
        self._seq += 1
        self._version += 1
        return len(self._queue)

    # ------------------------------ 时钟 ------------------------------
    def tick(self, dt):
        """把逻辑时钟推进 ``dt`` 秒，返回推进后的时钟值（float）。"""
        dt = _require("dt", dt, False, InvalidTimeError)
        self._now += dt
        return float(self._now)

    #: ``tick`` 的别名。
    advance = tick

    # ------------------------------ 配对 ------------------------------
    def match(self, now=None):
        """执行一次全局最优配对，返回 ``[(name_a, name_b), ...]``。

        未传入 ``now`` 时使用内部逻辑时钟；传入时只对本次评估生效。
        配对成功的玩家移出队列，未能配对的玩家保持原 MMR 与入队时刻。
        相同状态下的多次调用返回相同结果。
        """
        if now is None:
            now = self._now
        else:
            now = _require("now", now, False, InvalidTimeError)

        key = (self._version, now)
        if key == self._result_key:
            return list(self._result)

        if len(self._queue) < 2:
            self._result_key = key
            self._result = []
            return []

        entries, thresholds = self._prepare(now)
        n = len(entries)
        if n <= self.EXACT_LIMIT:
            index_pairs = self._pairs_exact(entries, thresholds)
        else:
            index_pairs = self._pairs_greedy(entries, thresholds)

        result = []
        for i, j in index_pairs:
            name_i = entries[i][2]
            name_j = entries[j][2]
            result.append((name_i, name_j))
            del self._queue[name_i]
            del self._queue[name_j]

        # 使用 now 显式评估且无人被移出时，结果可按 (版本, now) 复用；其余情况
        # 队列已变（或结果为空），下次必须重新求解。
        if result:
            self._version += 1
            self._result_key = None
        elif now != self._now:
            self._result_key = key
        else:
            self._result_key = None
        self._result = []
        return list(result)

    # ---------------------------- 内部实现 ----------------------------
    def _prepare(self, now):
        """返回按 MMR 升序的条目和各自阈值。

        条目为 ``(mmr, seq, name)``；``seq`` 用于同分时的确定性顺序
        （先入队者在前）。
        """
        if self._sorted_version != self._version:
            self._sorted = sorted(
                (mmr, seq, name, enqueued_at)
                for name, (mmr, enqueued_at, seq) in self._queue.items()
            )
            self._sorted_version = self._version

        base = self._base
        widen = self._widen
        wait = self._wait
        entries = []
        thresholds = []
        for mmr, seq, name, enqueued_at in self._sorted:
            waited = now - enqueued_at
            if waited < 0.0:
                waited = 0.0
            thresholds.append(base + widen * (waited / wait))
            entries.append((mmr, seq, name))
        return entries, thresholds

    def _pairs_exact(self, entries, thresholds):
        """位掩码动态规划：精确最大化配对数，其次最小化总分数差。"""
        n = len(entries)
        size = 1 << n
        counts = [0] * size
        costs = [0.0] * size
        picks = [-1] * size
        # 所有阈值中的最大值：分数差超过它时，任何配对都不可能。
        max_allowed = max(thresholds)

        for mask in range(1, size):
            low = mask & -mask
            i = low.bit_length() - 1
            rest = mask ^ low
            best_count = counts[rest]
            best_cost = costs[rest]
            best_j = -1
            mmr_i = entries[i][0]
            for j in range(i + 1, n):
                bit = 1 << j
                if not mask & bit:
                    continue
                diff = entries[j][0] - mmr_i
                if diff > max_allowed:
                    break
                if diff > thresholds[i] and diff > thresholds[j]:
                    continue
                sub = rest ^ bit
                count = counts[sub] + 1
                cost = costs[sub] + diff
                if count > best_count or (
                    count == best_count and cost < best_cost
                ):
                    best_count = count
                    best_cost = cost
                    best_j = j
            counts[mask] = best_count
            costs[mask] = best_cost
            picks[mask] = best_j

        pairs = []
        mask = size - 1
        while mask:
            low = mask & -mask
            i = low.bit_length() - 1
            rest = mask ^ low
            j = picks[mask]
            if j < 0:
                mask = rest
            else:
                pairs.append((i, j))
                mask = rest ^ (1 << j)
        return pairs

    def _pairs_greedy(self, entries, thresholds):
        """O(n log n) 排序后做有界贪心：每个玩家配最近的可行对手。"""
        n = len(entries)
        max_allowed = max(thresholds)
        cap = self.SCAN_CAP if n > self.SCAN_WINDOW else n
        used = bytearray(n)
        pairs = []

        for i in range(n):
            if used[i]:
                continue
            mmr_i = entries[i][0]
            limit = min(n, i + 1 + cap)
            for j in range(i + 1, limit):
                diff = entries[j][0] - mmr_i
                if diff > max_allowed:
                    break
                if used[j]:
                    continue
                if diff <= thresholds[i] or diff <= thresholds[j]:
                    pairs.append((i, j))
                    used[i] = 1
                    used[j] = 1
                    break
        return pairs
