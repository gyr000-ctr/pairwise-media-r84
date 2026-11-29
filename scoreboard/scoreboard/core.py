"""scoreboard 核心 API（仅使用 Python 标准库）。

语义
====

* **并列跳号**：名次 = “分数严格高于自己的人数 + 1”。同分并列，例如分数
  ``10, 10, 5`` 对应名次 ``1, 1, 3``。
* **同分按名字稳定**：同分玩家按名字的字典序排列（``top`` / ``names``）。
* **增量有序结构**：内部维护按 ``(-score, name)`` 排序的列表；每次更新只做
  “二分定位旧位置 + 二分插入新位置”，代价与一次 ``bisect.insort`` 同阶
  （O(log n) 次比较 + O(n) 次列表搬移），绝不做全量重排。
* **浮点一致**：每个玩家的总分用 Shewchuk 精确展开（与 ``math.fsum`` 同一
  算法）逐次累加；任意时刻的总分等于全部历史增量无误差求和后的正确舍入，
  因此增量结果与全量重排（``full_rerank``）逐位一致（≤1e-12）。
* **跨赛季合并**：``merge`` / ``merge_snapshots`` 用 ``math.fsum`` 汇总，
  合并后总分守恒误差 ≤ 1e-12。
* **可区分报错**：非法分数抛 :class:`InvalidScoreError`，非法名字抛
  :class:`InvalidNameError`；两者都是 :class:`ScoreboardError`（继承
  :class:`ValueError`）的子类。查询不存在的玩家抛
  :class:`UnknownPlayerError`（同时是 ``KeyError`` 与 ``ValueError``）。
"""

import bisect
import math

__all__ = [
    "Scoreboard",
    "ScoreboardError",
    "InvalidScoreError",
    "InvalidNameError",
    "UnknownPlayerError",
    "ScoreError",
    "NameError_",
    "InvalidScore",
    "InvalidName",
    "merge_snapshots",
]


# ---------------------------------------------------------------------------
# 错误类型：非法分数与非法名字可区分，同时兼容 ValueError
# ---------------------------------------------------------------------------
class ScoreboardError(ValueError):
    """计分板错误基类。"""


class InvalidScoreError(ScoreboardError):
    """非法分数：NaN、Inf、非数值类型、超出 float 范围等。"""


class InvalidNameError(ScoreboardError):
    """非法名字：非字符串、空串或纯空白串。"""


class UnknownPlayerError(ScoreboardError, KeyError):
    """查询了不存在的玩家（既是 KeyError 也是 ValueError）。"""


# 易读别名
ScoreError = InvalidScoreError
NameError_ = InvalidNameError
InvalidScore = InvalidScoreError
InvalidName = InvalidNameError


# ---------------------------------------------------------------------------
# 校验
# ---------------------------------------------------------------------------
def _validate_name(name):
    if not isinstance(name, str):
        raise InvalidNameError(
            f"player name must be str, got {type(name).__name__}"
        )
    if not name or not name.strip():
        raise InvalidNameError("player name must be a non-empty, non-blank str")
    return name


def _validate_score(value, label="score"):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidScoreError(
            f"{label} must be int or float, got {type(value).__name__}"
        )
    try:
        value = float(value)
    except OverflowError as exc:  # 超大整数无法表示为 float
        raise InvalidScoreError(f"{label} is out of float range") from exc
    if math.isnan(value) or math.isinf(value):
        raise InvalidScoreError(f"{label} must be finite, got {value!r}")
    return value


# ---------------------------------------------------------------------------
# 精确增量求和（Shewchuk 展开，与 math.fsum 同一算法，但支持逐次累加）
#
# 保存一组“无重叠”的部分和，任意时刻的总值等于所有历史输入的无误差和，
# 读取时再正确舍入。因此“增量累加”与“对全量历史做 math.fsum”逐位一致，
# 满足题面“与全量重排一致（≤1e-12）”；同时避免 O(历史长度) 的重复求和。
# ---------------------------------------------------------------------------
class _ExactSum:
    __slots__ = ("_partials",)

    def __init__(self, value=0.0):
        self._partials = [] if value == 0.0 else [float(value)]

    def add(self, value):
        partials = self._partials
        i = 0
        x = float(value)
        for y in partials:
            if abs(x) < abs(y):
                x, y = y, x
            hi = x + y
            lo = y - (hi - x)
            if lo:
                partials[i] = lo
                i += 1
            x = hi
        partials[i:] = [x] if x else []
        return self

    def value(self):
        try:
            return math.fsum(self._partials)
        except (ValueError, OverflowError):
            # 部分和之间发生了溢出（如 +1e308 + 1e308）：总分已不可表示，
            # 统一返回 inf，由调用方按“非法分数（溢出）”处理。
            return math.inf


# ---------------------------------------------------------------------------
# 计分板
# ---------------------------------------------------------------------------
class Scoreboard:
    """并列跳号计分板，增量维护有序结构。

    例::

        s = Scoreboard()
        s.update("alice", 10.0)
        s.update("bob", 10.0)
        s.update("carol", 5.0)
        [s.rank(n) for n in ("alice", "bob", "carol")]  # [1, 1, 3]
        s.top(2)                                        # ["alice", "bob"]
    """

    def __init__(self):
        # name -> _ExactSum
        self._scores = {}
        # 有序名次键：(-score, name)
        self._order = []

    # ------------------------------ 内部 ------------------------------
    @staticmethod
    def _key(name, score):
        return (-score, name)

    def _current_key(self, name):
        return (-self._scores[name].value(), name)

    def _locate(self, key):
        """二分定位 ``key``；返回 (下标, 是否命中)。"""
        order = self._order
        idx = bisect.bisect_left(order, key)
        found = idx < len(order) and order[idx] == key
        return idx, found

    def _move(self, name, new_total, old_key):
        """更新 ``_order`` 中 ``name`` 的位置。

        旧键用一次二分定位后删除，新键用一次二分插入；两次查找均为
        O(log n)，删除/插入为 O(n) 的列表搬移，与一次二分插入同阶。
        """
        order = self._order
        new_key = self._key(name, new_total)
        if old_key is not None:
            idx, found = self._locate(old_key)
            if found:
                del order[idx]
            else:  # pragma: no cover - 防御分支，正常不会触发
                order.remove(old_key)
        bisect.insort(order, new_key)

    # ------------------------------ 更新 ------------------------------
    def update(self, name, delta):
        """把 ``name`` 的分数增加 ``delta``，返回新的总分（float）。

        - 名字非法：:class:`InvalidNameError`
        - 分数非法（NaN/Inf/非数值）：:class:`InvalidScoreError`
        - 单次调用代价与一次二分插入同阶。
        """
        _validate_name(name)
        delta = _validate_score(delta, "delta")

        acc = self._scores.get(name)
        old_key = None if acc is None else self._current_key(name)
        if acc is None:
            acc = _ExactSum()
            backup = None
        else:
            backup = list(acc._partials)

        acc.add(delta)
        new_total = acc.value()
        if not math.isfinite(new_total):
            # 累加溢出：还原累加器，按非法分数处理，且不改变计分板状态
            if backup is None:
                del self._scores[name]
            else:
                acc._partials[:] = backup
            raise InvalidScoreError(
                f"score overflow: total would be {new_total!r}"
            )

        self._scores[name] = acc
        self._move(name, new_total, old_key)
        return new_total

    def set(self, name, score):
        """把 ``name`` 的分数直接设为 ``score``，返回新总分（float）。"""
        _validate_name(name)
        score = _validate_score(score)
        old_key = None if name not in self._scores else self._current_key(name)
        acc = _ExactSum(score)
        new_total = acc.value()
        if not math.isfinite(new_total):
            raise InvalidScoreError(f"score overflow: {new_total!r}")
        self._scores[name] = acc
        self._move(name, new_total, old_key)
        return new_total

    def remove(self, name):
        """移除玩家；不存在时抛 :class:`UnknownPlayerError`。"""
        if name not in self._scores:
            raise UnknownPlayerError(f"unknown player: {name!r}")
        key = self._current_key(name)
        idx, found = self._locate(key)
        if not found:  # pragma: no cover - 内部一致性受损时的防御
            raise UnknownPlayerError(f"unknown player: {name!r}")
        del self._order[idx]
        del self._scores[name]

    # ------------------------------ 查询 ------------------------------
    def score(self, name):
        """返回 ``name`` 当前总分。"""
        try:
            return self._scores[name].value()
        except KeyError:
            raise UnknownPlayerError(f"unknown player: {name!r}") from None

    def rank(self, name):
        """返回 ``name`` 的名次（并列跳号，同分取最小名次）。"""
        if name not in self._scores:
            raise UnknownPlayerError(f"unknown player: {name!r}")
        score = self._scores[name].value()
        # “分数严格更高的人数” = 键 (-score, name) 小于 (-score, "") 的条目数
        # （任何非空名字都大于空串，因此这个哨兵正好卡在“分数相同”组之前）。
        return bisect.bisect_left(self._order, (-score, "")) + 1
    def top(self, n):
        """返回前 ``n`` 名的名字列表（同分按名字稳定）。

        ``n <= 0`` 返回空列表；超过人数时返回全部。
        """
        if isinstance(n, bool) or not isinstance(n, int):
            raise TypeError("n must be an int")
        if n <= 0:
            return []
        return [name for _, name in self._order[:n]]

    def top_with_scores(self, n):
        """返回前 ``n`` 名的 ``(name, score)`` 列表。"""
        if isinstance(n, bool) or not isinstance(n, int):
            raise TypeError("n must be an int")
        if n <= 0:
            return []
        return [(name, -neg) for neg, name in self._order[:n]]

    def names(self):
        """按名次顺序返回所有名字。"""
        return [name for _, name in self._order]

    def ranks(self):
        """返回 ``{name: rank}``，一次性给出全部名次（并列跳号）。"""
        out = {}
        prev_score = None
        prev_rank = 0
        for i, (neg_score, name) in enumerate(self._order, 1):
            score = -neg_score
            if prev_score is None or score != prev_score:
                prev_rank = i
                prev_score = score
            out[name] = prev_rank
        return out

    def __len__(self):
        return len(self._scores)

    def __contains__(self, name):
        return name in self._scores

    def __iter__(self):
        return iter(self.names())

    # ------------------------------ 快照 ------------------------------
    def to_snapshot(self):
        """导出赛季快照 ``{name: score}``（副本）。"""
        return {name: acc.value() for name, acc in self._scores.items()}

    # 常用别名
    snapshot = to_snapshot

    @classmethod
    def from_snapshot(cls, snapshot):
        """由 ``{name: score}``（或 :class:`Scoreboard`）构造新计分板。"""
        if isinstance(snapshot, Scoreboard):
            snapshot = snapshot.to_snapshot()
        board = cls()
        for name, value in snapshot.items():
            board.set(name, value)
        return board

    # ------------------------------ 合并 ------------------------------
    @staticmethod
    def merge(*snapshots):
        """合并多个赛季快照，返回 ``{name: 总分}``。

        参数可为 ``{name: score}`` 字典或 :class:`Scoreboard`；也允许传入
        单个“快照列表/元组”。同名玩家跨赛季分数相加，用 ``math.fsum``
        保证总分守恒（误差 ≤ 1e-12）。
        """
        if len(snapshots) == 1 and isinstance(snapshots[0], (list, tuple)):
            snapshots = tuple(snapshots[0])

        buckets = {}
        for snap in snapshots:
            if snap is None:
                continue
            if isinstance(snap, Scoreboard):
                snap = snap.to_snapshot()
            if not isinstance(snap, dict):
                raise TypeError(
                    "snapshot must be a mapping or Scoreboard, got "
                    f"{type(snap).__name__}"
                )
            for name, value in snap.items():
                _validate_name(name)
                _validate_score(value)
                numeric = float(value)
                if not math.isfinite(numeric):
                    raise InvalidScoreError(f"score overflow: {numeric!r}")
                buckets.setdefault(name, []).append(numeric)
        merged = {}
        for name, values in buckets.items():
            try:
                total = math.fsum(values)
            except (ValueError, OverflowError):
                total = math.inf
            if not math.isfinite(total):
                raise InvalidScoreError(
                    f"merged total overflow for {name!r}: {total!r}"
                )
            merged[name] = total
        return merged

    merge_snapshots = merge

    def merged(self, *snapshots):
        """把本板快照与额外快照合并，返回新的 :class:`Scoreboard`。"""
        combined = self.merge(self.to_snapshot(), *snapshots)
        return Scoreboard.from_snapshot(combined)


def merge_snapshots(*snapshots):
    """模块级便捷函数，等价于 :meth:`Scoreboard.merge`。"""
    return Scoreboard.merge(*snapshots)
