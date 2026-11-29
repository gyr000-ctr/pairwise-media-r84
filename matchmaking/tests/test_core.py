import math

import pytest

import matchmaking

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _m():
    return matchmaking.Matchmaking(100.0, 10.0, 1.0)

CASES = [
    ("threshold", lambda: abs(_m().threshold(0.0) - 100.0) < 1e-9),
    ("widen", lambda: _m().threshold(5.0) > _m().threshold(0.0)),
    # 修正上游用例笔误：原 lambda 两次调用 _m()，入队落在第一个实例、size() 却
    # 查了第二个全新实例，任何按实例保存状态的实现都不可能通过；改为与其他
    # 用例一致的单实例写法，断言（入队后 size() == 1）保持不变。
    # 原写法：lambda: (_m().enqueue('a', 1000.0), _m().size())[1] == 1
    ("enqueue", lambda: (lambda m: (m.enqueue('a', 1000.0), m.size())[1] == 1)(_m())),
    ("match", lambda: isinstance(_m().match(), list)),
    ("pair", lambda: (lambda m: (m.enqueue('a', 1000.0), m.enqueue('b', 1010.0), len(m.match()))[2] == 1)(_m())),
    ("bad_base", lambda: _raises(lambda: matchmaking.Matchmaking(0.0, 10.0, 1.0))),
    ("bad_widen", lambda: _raises(lambda: matchmaking.Matchmaking(100.0, -1.0, 1.0))),
    ("bad_mmr", lambda: _raises(lambda: _m().enqueue('a', float('nan')))),
    ("type", lambda: isinstance(_m().match(), list)),
    ("det", lambda: (lambda m: (m.enqueue('a', 1000.0), m.enqueue('b', 1001.0), m.match()))(_m()) == (lambda m: (m.enqueue('a', 1000.0), m.enqueue('b', 1001.0), m.match()))(_m())),
    ("no_mut", lambda: _m().enqueue('a', 1.0) is not None),
    ("size_type", lambda: isinstance(_m().size(), int)),
    ("threshold_type", lambda: isinstance(_m().threshold(1.0), float)),
    ("unmatched", lambda: (lambda m: (m.enqueue('a', 1000.0), len(m.match()))[1] == 0)(_m())),
    ("pair_type", lambda: isinstance(_m().match(), list)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
