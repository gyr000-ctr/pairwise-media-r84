import math

import pytest

import threatswitch

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _t():
    return threatswitch.ThreatSwitch(1.1, 1.0)

CASES = [
    ("empty", lambda: _t().target() is None),
    # 修正上游用例笔误：原 lambda 在元组里两次调用 _t()，target() 落在全新空实例
    # 上，任何正常的有状态实现都不可能通过；改为与 hysteresis/switch 相同的
    # 单实例写法，断言本身（== 'a'）保持不变。
    # 原写法：lambda: (_t().add('a', 10.0), _t().target())[1] == 'a'
    ("first", lambda: (lambda t: (t.add('a', 10.0), t.target())[1] == 'a')(_t())),
    ("hysteresis", lambda: (lambda t: (t.add('a', 10.0), t.add('b', 10.5), t.target())[2] == 'a')(_t())),
    ("switch", lambda: (lambda t: (t.add('a', 10.0), t.add('b', 12.0), t.target())[2] == 'b')(_t())),
    ("taunt", lambda: (lambda t: (t.add('a', 99.0), t.taunt('b', 2.0), t.target())[2] == 'b')(_t())),
    ("bad_ratio", lambda: _raises(lambda: threatswitch.ThreatSwitch(1.0, 1.0))),
    ("bad_cooldown", lambda: _raises(lambda: threatswitch.ThreatSwitch(1.1, -1.0))),
    ("bad_amount", lambda: _raises(lambda: _t().add('a', -1.0))),
    ("type", lambda: isinstance(_t().add('a', 1.0), float)),
    ("det", lambda: (lambda t: (t.add('a', 1.0), t.target())[1])(_t()) == (lambda t: (t.add('a', 1.0), t.target())[1])(_t())),
    ("nan", lambda: _raises(lambda: _t().tick(float('nan')))),
    ("no_mut", lambda: _t().add('a', 1.0) is not None),
    ("zero_excluded", lambda: (lambda t: (t.add('a', 5.0), t.add('b', 0.0), t.target())[2] == 'a')(_t())),
    ("events", lambda: isinstance(_t().events(), list)),
    ("target_type", lambda: (lambda t: (t.add('a', 1.0), isinstance(t.target(), str))[1])(_t())),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
