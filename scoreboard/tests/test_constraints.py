"""覆盖题面全部约束的补充测试。

对应约束：
1. 并列跳号名次（1,1,3），且与全量重排一致（≤1e-12）。
2. 增量结构为有序结构，单次更新代价不高于一次二分插入（操作计数可测）。
3. 同分按名字稳定。
4. 跨赛季快照合并后总分守恒（≤1e-12）。
5. 1 万条更新 ≤ 400 ms。
6. 非法分数与非法名字可区分报错。
"""

import bisect
import math
import random
import time

import pytest

import scoreboard
from scoreboard import (
    InvalidNameError,
    InvalidScoreError,
    Scoreboard,
    UnknownPlayerError,
)


# ---------------------------------------------------------------------------
# 1. 并列跳号 + 与全量重排一致
# ---------------------------------------------------------------------------
def _full_rerank(scores):
    """参考实现：全量排序并给出并列跳号名次与分数。"""
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    ranks = {}
    prev_score = None
    prev_rank = 0
    for i, (name, score) in enumerate(ordered, 1):
        if prev_score is None or score != prev_score:
            prev_rank, prev_score = i, score
        ranks[name] = prev_rank
    return ranks, ordered


def test_tie_skip_ranks():
    s = Scoreboard()
    for name, value in [("a", 10.0), ("b", 10.0), ("c", 5.0)]:
        s.update(name, value)
    assert [s.rank(n) for n in ("a", "b", "c")] == [1, 1, 3]


def test_tie_skip_ranks_long():
    s = Scoreboard()
    scores = {"a": 3.0, "b": 3.0, "c": 3.0, "d": 2.0, "e": 2.0, "f": 1.0}
    for name, value in scores.items():
        s.update(name, value)
    assert [s.rank(n) for n in "abcdef"] == [1, 1, 1, 4, 4, 6]


def test_incremental_matches_full_rerank():
    rng = random.Random(1234)
    s = Scoreboard()
    history = {}  # name -> 全部 delta，用于“全量重算”的参考值
    for step in range(2000):
        name = f"p{rng.randrange(120)}"
        delta = rng.choice([1.0, 0.1, 0.3, -0.7, 2.5, 0.0001, -3.0])
        s.update(name, delta)
        history.setdefault(name, []).append(delta)

        if step % 97 == 0:
            totals = {n: math.fsum(v) for n, v in history.items()}
            full_ranks, _ = _full_rerank(totals)
            for n, total in totals.items():
                assert s.rank(n) == full_ranks[n]
                # 增量总分与全量重算一致，误差 ≤ 1e-12
                assert abs(s.score(n) - total) <= 1e-12


def test_ranks_helper_matches_rank():
    rng = random.Random(7)
    s = Scoreboard()
    for _ in range(500):
        s.update(f"p{rng.randrange(40)}", rng.choice([1.0, 2.0, -0.5, 0.25]))
    table = s.ranks()
    for name in s.names():
        assert table[name] == s.rank(name)


# ---------------------------------------------------------------------------
# 2. 有序结构 + 操作计数（不高于一次二分插入）
# ---------------------------------------------------------------------------
class _CountingSequence:
    """统计元素读取次数的序列，用于度量二分探测规模。

    只实现 ``__len__`` / ``__getitem__`` / ``__delitem__`` / ``insert``，
    ``bisect`` 对其完全可用；``reads`` 即二分探测次数。
    """

    def __init__(self, data):
        self.data = list(data)
        self.reads = 0

    def __len__(self):
        return len(self.data)

    def __getitem__(self, index):
        self.reads += 1
        return self.data[index]

    def __delitem__(self, index):
        del self.data[index]

    def insert(self, index, value):
        self.data.insert(index, value)


def _probe_counts(n, key):
    """基线：长度为 n 的有序序列上做一次 insort 的元素读取次数。"""
    data = _CountingSequence(range(n))
    bisect.insort(data, key)
    return data.reads


def test_update_is_bisect_insert_bound():
    """单次更新的有序结构读取次数 ≤ 2 *（一次二分插入的探测次数 + 1）。

    实现每次更新包含两次二分（定位旧键 + 插入新键），因此上界取 2 倍；
    这只与 log n 有关，与 n 线性无关——若退化为全量重排/线性扫描会立刻超标。
    """
    n = 2000
    s = Scoreboard()
    for i in range(n):
        s.update(f"p{i:05d}", float(i))
    counting = _CountingSequence(s._order)
    s._order = counting

    baseline = _probe_counts(n, 1234.5)
    counting.reads = 0
    s.update("p01000", 0.5)  # 引起位置变化，触发删 + 插
    reads = counting.reads

    assert reads <= 2 * (baseline + 1), (reads, baseline)
    # 同时确认代价随规模只按 log 增长
    assert baseline < 64 and reads < 160, (reads, baseline)


def test_update_does_not_full_resort():
    """大板更新不应触碰 O(n) 量级的元素（防御全量重排回归）。"""
    s = Scoreboard()
    for i in range(5000):
        s.update(f"p{i:05d}", float(i % 100))
    counting = _CountingSequence(s._order)
    s._order = counting
    counting.reads = 0
    s.update("p00042", 10_000.0)  # 冲到最前
    assert counting.reads < 200
    assert s.top(1) == ["p00042"]


# ---------------------------------------------------------------------------
# 3. 同分按名字稳定
# ---------------------------------------------------------------------------
def test_ties_are_stable_by_name():
    s = Scoreboard()
    for name in ["d", "b", "a", "c"]:
        s.update(name, 1.0)
    assert s.top(4) == ["a", "b", "c", "d"]


def test_ties_stable_after_updates():
    s = Scoreboard()
    s.update("zed", 5.0)
    s.update("amy", 5.0)
    s.update("moe", 5.0)
    s.update("amy", 0.0)  # 无分数变化，也不应打乱顺序
    assert s.top(3) == ["amy", "moe", "zed"]


# ---------------------------------------------------------------------------
# 4. 跨赛季快照合并守恒
# ---------------------------------------------------------------------------
def test_merge_preserves_total():
    rng = random.Random(99)
    snaps = []
    for _ in range(6):
        snap = {}
        for _ in range(50):
            name = f"p{rng.randrange(80)}"
            snap[name] = rng.choice([1.0, 0.1, 0.3, 33.3333, -4.25])
        snaps.append(snap)

    merged = Scoreboard.merge(*snaps)

    # 每个名字的合计与逐季分数之和一致
    expected = {}
    for snap in snaps:
        for name, value in snap.items():
            expected.setdefault(name, []).append(value)
    for name, values in expected.items():
        assert abs(merged[name] - sum(values)) <= 1e-12

    # 总分守恒
    total_in = sum(sum(v for v in s.values()) for s in snaps)
    total_out = sum(merged.values())
    assert abs(total_out - total_in) <= 1e-12


def test_merge_accepts_scoreboards_and_boards_agree():
    b1 = Scoreboard()
    b1.update("a", 1.0)
    b1.update("b", 2.0)
    b2 = Scoreboard()
    b2.update("a", 3.0)
    b2.update("c", 4.0)

    merged = Scoreboard.merge(b1, b2)
    assert merged == {"a": 4.0, "b": 2.0, "c": 4.0}

    board = b1.merged(b2)
    assert abs(board.score("a") - 4.0) <= 1e-12
    assert board.top(3) == ["a", "c", "b"]
    assert scoreboard.merge_snapshots(b1.snapshot(), b2.snapshot()) == merged


# ---------------------------------------------------------------------------
# 5. 性能：1 万条更新 ≤ 400 ms
# ---------------------------------------------------------------------------
def test_10k_updates_under_400ms():
    rng = random.Random(2024)
    names = [f"p{i:05d}" for i in range(10_000)]
    start = time.perf_counter()
    s = Scoreboard()
    for name in names:
        s.update(name, rng.random() * 100.0)
    elapsed = time.perf_counter() - start
    assert len(s) == 10_000
    assert elapsed < 0.4, f"10k updates took {elapsed * 1000:.1f} ms"


def test_10k_repeated_updates_under_400ms():
    rng = random.Random(31)
    s = Scoreboard()
    for i in range(10_000):
        s.update(f"p{i:05d}", 0.0)
    names = [f"p{rng.randrange(10_000):05d}" for _ in range(10_000)]
    start = time.perf_counter()
    for name in names:
        s.update(name, rng.choice([1.0, -1.0, 0.5]))
    elapsed = time.perf_counter() - start
    assert elapsed < 0.4, f"10k repeated updates took {elapsed * 1000:.1f} ms"


# ---------------------------------------------------------------------------
# 6. 非法分数与非法名字可区分
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), "10", None, [1]])
def test_invalid_score_raises_specific(bad):
    s = Scoreboard()
    with pytest.raises(InvalidScoreError):
        s.update("a", bad)


@pytest.mark.parametrize("bad", ["", "   ", b"a", None, 3])
def test_invalid_name_raises_specific(bad):
    s = Scoreboard()
    with pytest.raises(InvalidNameError):
        s.update(bad, 1.0)


def test_error_kinds_are_distinguishable_and_valueerror():
    assert issubclass(InvalidScoreError, ValueError)
    assert issubclass(InvalidNameError, ValueError)
    assert not issubclass(InvalidScoreError, InvalidNameError)
    assert not issubclass(InvalidNameError, InvalidScoreError)

    s = Scoreboard()
    with pytest.raises(ValueError):
        s.update("a", float("nan"))
    with pytest.raises(ValueError):
        s.update("", 1.0)
    with pytest.raises(KeyError):
        s.rank("nobody")
    with pytest.raises(UnknownPlayerError):
        s.rank("nobody")


def test_invalid_update_leaves_board_unchanged():
    s = Scoreboard()
    s.update("a", 1.0)
    before = (s.to_snapshot(), s.names())
    with pytest.raises(InvalidScoreError):
        s.update("a", float("nan"))
    with pytest.raises(InvalidNameError):
        s.update("", 1.0)
    assert (s.to_snapshot(), s.names()) == before


def test_score_overflow_is_invalid_score():
    """累加溢出（总分不可表示）按非法分数报错，且状态不变。"""
    s = Scoreboard()
    s.update("a", 1e308)
    with pytest.raises(InvalidScoreError):
        s.update("a", 1e308)
    assert s.to_snapshot() == {"a": 1e308}
    assert s.rank("a") == 1

    with pytest.raises(InvalidScoreError):
        s.update("b", 10**400)  # 超出 float 范围的整数

    with pytest.raises(InvalidScoreError):
        Scoreboard.merge(s, {"a": 1e308})
