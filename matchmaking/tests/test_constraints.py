"""覆盖题面全部约束的补充测试（仅标准库）。

对应约束：
1. 匹配对得分差不超过随等待时间放宽的阈值（违反量 <= 1e-12）。
2. 配对全局最优（最小总差）与暴力对照一致（<= 8 人时，<= 1e-9）。
3. 同一玩家不被匹配两次。
4. 无法配对时保持队列。
5. 1 万次不超过 700 ms。
6. 非法阈值可区分报错。
"""

import math
import random
import time

import pytest

from matchmaking import (
    DuplicatePlayerError,
    InvalidBaseError,
    InvalidMMRError,
    InvalidNameError,
    InvalidThresholdError,
    InvalidTimeError,
    InvalidWaitedError,
    InvalidWaitError,
    InvalidWidenError,
    Matchmaking,
)


# ---------------------------------------------------------------------------
# 参考实现：暴力枚举所有配对方案
# ---------------------------------------------------------------------------
def _brute_force(entries, thresholds):
    """返回 (最大配对数, 该配对数下的最小总差)。

    entries 已按 MMR 升序；只允许 MMR 升序下标 i < j 配对。
    """
    n = len(entries)
    best_count = 0
    best_cost = 0.0

    def rec(start, used, count, cost):
        nonlocal best_count, best_cost
        while start < n and used[start]:
            start += 1
        if start >= n:
            if count > best_count or (
                count == best_count and cost < best_cost
            ):
                best_count, best_cost = count, cost
            return
        rec(start + 1, used, count, cost)  # 该玩家不配对
        for j in range(start + 1, n):
            if used[j]:
                continue
            diff = entries[j][0] - entries[start][0]
            if diff <= thresholds[start] or diff <= thresholds[j]:
                used[start] = used[j] = True
                rec(start + 1, used, count + 1, cost + diff)
                used[start] = used[j] = False

    rec(0, [False] * n, 0, 0.0)
    return best_count, best_cost


def _random_case(rng, m, count):
    """入队 count 名随机玩家（含随机已等待时长），返回 name -> mmr。"""
    snapshot = {}
    for k in range(count):
        name = "p%d" % k
        mmr = rng.uniform(0.0, 400.0)
        m.enqueue(name, mmr, waited=rng.uniform(0.0, 5.0))
        snapshot[name] = mmr
    return snapshot


def _ordered(m, snapshot):
    """按实现内部排序键（MMR, 入队序号）给出名字与阈值。"""
    names = sorted(snapshot, key=lambda name: (snapshot[name], m._queue[name][2]))
    entries = [(snapshot[name], name) for name in names]
    thresholds = [m.threshold(m.now - m._queue[name][1]) for name in names]
    return entries, thresholds


# ---------------------------------------------------------------------------
# 1. 阈值：随等待放宽，且配对差不超过 max(阈值)
# ---------------------------------------------------------------------------
def test_threshold_base_and_widening():
    m = Matchmaking(100.0, 10.0, 1.0)
    assert isinstance(m.threshold(0.0), float)
    assert abs(m.threshold(0.0) - 100.0) <= 1e-12
    assert m.threshold(5.0) > m.threshold(0.0)
    assert abs(m.threshold(5.0) - 150.0) <= 1e-12
    assert abs(m.threshold(2.5) - 125.0) <= 1e-12


def test_threshold_monotone_in_waited():
    m = Matchmaking(50.0, 7.0, 2.0)
    previous = -math.inf
    for waited in [0.0, 0.5, 1.0, 3.0, 10.0, 100.0]:
        value = m.threshold(waited)
        assert value >= previous
        previous = value


def test_pairs_respect_widened_thresholds():
    rng = random.Random(11)
    for _ in range(80):
        m = Matchmaking(20.0, 400.0, 1.0)
        snapshot = _random_case(rng, m, rng.randrange(2, 13))
        m.tick(3.0)  # 部分玩家等待更久 -> 阈值更宽
        for a, b in m.match():
            allowed = max(
                m.threshold(0.0),  # 未等待玩家（tick 前入队）用当前等待 3s 计算
                m.threshold(3.0),
            )
            violation = abs(snapshot[a] - snapshot[b]) - allowed
            assert violation <= 1e-12, (snapshot[a], snapshot[b], allowed)


def test_waited_parameter_widens_acceptance():
    m = Matchmaking(10.0, 10.0, 1.0)
    m.enqueue("a", 0.0, waited=0.0)
    m.enqueue("b", 15.0, waited=1.0)  # b 的阈值 = 20
    assert m.match() == [("a", "b")]


# ---------------------------------------------------------------------------
# 2. 全局最优：与暴力对照（<= 8 人）
# ---------------------------------------------------------------------------
def test_global_optimum_matches_brute_force():
    rng = random.Random(2024)
    for trial in range(150):
        base = rng.choice([5.0, 20.0, 100.0])
        widen = rng.choice([0.0, 3.0, 25.0])
        m = Matchmaking(base, widen, 1.0)
        snapshot = _random_case(rng, m, rng.randrange(2, 9))
        m.tick(rng.choice([0.0, 0.5, 4.0]))

        entries, thresholds = _ordered(m, snapshot)
        expected_count, expected_cost = _brute_force(entries, thresholds)

        pairs = m.match()
        total = sum(abs(snapshot[a] - snapshot[b]) for a, b in pairs)
        assert len(pairs) == expected_count, (trial, pairs)
        assert abs(total - expected_cost) <= 1e-9, (
            trial,
            len(pairs),
            total,
            expected_cost,
        )


def test_global_optimum_single_pair_not_greedy():
    """贪心“最近邻”会错、全局最优才对的构造用例。"""
    m = Matchmaking(10.0, 0.0, 1.0)
    mmr = {"a": 0.0, "b": 6.0, "c": 12.0, "d": 14.0}
    for name, value in mmr.items():
        m.enqueue(name, value)
    pairs = m.match()
    total = sum(abs(mmr[a] - mmr[b]) for a, b in pairs)
    # 最优：a-b(6) + c-d(2) = 8；最近邻贪心若先配 c-d 也一样，
    # 但若先配 b-c(6) 则 a 落单，只剩 1 对。
    assert len(pairs) == 2
    assert abs(total - 8.0) <= 1e-12


# ---------------------------------------------------------------------------
# 3. 同一玩家不被匹配两次
# ---------------------------------------------------------------------------
def test_no_player_matched_twice():
    rng = random.Random(99)
    for _ in range(100):
        m = Matchmaking(40.0, 10.0, 1.0)
        _random_case(rng, m, rng.randrange(2, 13))
        m.tick(1.0)
        pairs = m.match()
        seen = [name for pair in pairs for name in pair]
        assert len(seen) == len(set(seen))
        for name in seen:
            assert name not in m


# ---------------------------------------------------------------------------
# 4. 无法配对时保持队列
# ---------------------------------------------------------------------------
def test_unmatched_remain_queued_with_original_time():
    m = Matchmaking(10.0, 5.0, 1.0)
    m.enqueue("a", 0.0)
    m.enqueue("b", 1000.0)
    assert m.match() == []
    assert m.size() == 2
    assert set(m.pending()) == {"a", "b"}
    assert m.waiting("b") == 0.0

    m.tick(10.0)
    assert m.match() == []
    assert m.waiting("b") == 10.0

    m.tick(500.0)  # 阈值 -> 10 + 5*510 >= 1000
    assert m.match() == [("a", "b")]
    assert m.size() == 0


def test_remaining_pairs_only_after_previous_match():
    m = Matchmaking(100.0, 0.0, 1.0)
    for name, mmr in [("a", 0.0), ("b", 10.0), ("c", 1000.0)]:
        m.enqueue(name, mmr)
    assert m.match() == [("a", "b")]
    assert m.size() == 1
    assert m.pending() == ["c"]
    # 第二次调用不能重复返回已配对玩家。
    assert m.match() == []
    assert m.size() == 1
    assert m.pending() == ["c"]


# ---------------------------------------------------------------------------
# 5. 性能：1 万次不超过 700 ms
# ---------------------------------------------------------------------------
def test_10k_enqueue_and_match_under_700ms():
    rng = random.Random(2025)
    start = time.perf_counter()
    m = Matchmaking(50.0, 5.0, 1.0)
    for i in range(10_000):
        m.enqueue("p%05d" % i, rng.uniform(0.0, 3000.0))
    m.tick(1.0)
    pairs = m.match()
    elapsed = time.perf_counter() - start
    names = [name for pair in pairs for name in pair]
    assert len(names) == len(set(names))
    assert elapsed < 0.7, f"10k enqueue+match took {elapsed * 1000:.1f} ms"


def test_10k_repeated_matches_under_700ms():
    m = Matchmaking(100.0, 10.0, 1.0)
    for i in range(10_000):
        m.enqueue("p%05d" % i, float(i))
    start = time.perf_counter()
    for _ in range(20):
        m.tick(0.5)
        m.match()
    elapsed = time.perf_counter() - start
    assert elapsed < 0.7, f"repeated match took {elapsed * 1000:.1f} ms"


# ---------------------------------------------------------------------------
# 6. 非法阈值可区分报错
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "bad", [0.0, -1.0, float("nan"), float("inf"), "1", None, True]
)
def test_bad_base_is_distinguishable(bad):
    with pytest.raises(InvalidBaseError) as info:
        Matchmaking(bad, 1.0, 1.0)
    assert isinstance(info.value, InvalidThresholdError)
    assert isinstance(info.value, ValueError)
    assert info.value.param == "base"


@pytest.mark.parametrize(
    "bad", [-1.0, float("nan"), float("inf"), "1", None]
)
def test_bad_widen_is_distinguishable(bad):
    with pytest.raises(InvalidWidenError) as info:
        Matchmaking(10.0, bad, 1.0)
    assert info.value.param == "widen"


@pytest.mark.parametrize(
    "bad", [0.0, -1.0, float("nan"), float("inf"), None]
)
def test_bad_wait_is_distinguishable(bad):
    with pytest.raises(InvalidWaitError) as info:
        Matchmaking(10.0, 1.0, bad)
    assert info.value.param == "wait"


def test_error_kinds_are_mutually_distinguishable():
    assert issubclass(InvalidBaseError, InvalidThresholdError)
    assert issubclass(InvalidWidenError, InvalidThresholdError)
    assert issubclass(InvalidWaitError, InvalidThresholdError)
    assert issubclass(InvalidWaitedError, InvalidThresholdError)
    assert not issubclass(InvalidWidenError, InvalidBaseError)
    assert not issubclass(InvalidBaseError, InvalidWidenError)
    assert not issubclass(InvalidMMRError, InvalidThresholdError)
    assert not issubclass(InvalidNameError, InvalidThresholdError)
    for exc in (
        InvalidBaseError,
        InvalidWidenError,
        InvalidWaitError,
        InvalidWaitedError,
        InvalidMMRError,
        InvalidNameError,
        DuplicatePlayerError,
        InvalidTimeError,
    ):
        assert issubclass(exc, ValueError)


@pytest.mark.parametrize(
    "bad", [float("nan"), float("inf"), float("-inf"), "10", None, True]
)
def test_bad_mmr(bad):
    m = Matchmaking(10.0, 1.0, 1.0)
    with pytest.raises(InvalidMMRError):
        m.enqueue("a", bad)
    assert m.size() == 0


@pytest.mark.parametrize("bad", ["", None, 3, b"a"])
def test_bad_name(bad):
    m = Matchmaking(10.0, 1.0, 1.0)
    with pytest.raises(InvalidNameError):
        m.enqueue(bad, 1.0)
    assert m.size() == 0


def test_duplicate_player_rejected():
    m = Matchmaking(10.0, 1.0, 1.0)
    m.enqueue("a", 1.0)
    with pytest.raises(DuplicatePlayerError):
        m.enqueue("a", 2.0)
    assert m.size() == 1


@pytest.mark.parametrize(
    "bad", [-1.0, float("nan"), float("inf"), None]
)
def test_bad_waited(bad):
    m = Matchmaking(10.0, 1.0, 1.0)
    with pytest.raises(InvalidWaitedError):
        m.threshold(bad)
    with pytest.raises(InvalidWaitedError):
        m.enqueue("a", 1.0, waited=bad)


def test_invalid_calls_leave_state_unchanged():
    m = Matchmaking(10.0, 1.0, 1.0)
    m.enqueue("a", 1.0)
    before = (m.size(), m.pending(), m.now)
    with pytest.raises(InvalidMMRError):
        m.enqueue("b", float("nan"))
    with pytest.raises(InvalidNameError):
        m.enqueue("", 1.0)
    with pytest.raises(DuplicatePlayerError):
        m.enqueue("a", 1.0)
    with pytest.raises(InvalidTimeError):
        m.tick(-1.0)
    with pytest.raises(InvalidTimeError):
        m.match(now=float("nan"))
    assert (m.size(), m.pending(), m.now) == before


# ---------------------------------------------------------------------------
# 其他一致性
# ---------------------------------------------------------------------------
def test_deterministic_for_same_operations():
    def run():
        m = Matchmaking(60.0, 15.0, 1.0)
        for i in range(10):
            m.enqueue("p%d" % i, float((i * 137) % 400))
        m.tick(1.5)
        return m.match()

    assert run() == run()


def test_match_returns_list_of_pairs():
    m = Matchmaking(100.0, 10.0, 1.0)
    assert m.match() == []
    m.enqueue("a", 1.0)
    m.enqueue("b", 2.0)
    result = m.match()
    assert isinstance(result, list)
    assert result and isinstance(result[0], tuple) and len(result[0]) == 2
