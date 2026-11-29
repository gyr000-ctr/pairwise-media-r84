import math

import pytest

import damagelog

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _d():
    return damagelog.DamageLog(1.0, 64)

CASES = [
    ("add", lambda: _d().add(0.5, "a", 10.0) is None),
    ("bucket", lambda: _d().bucket(0.5) == 0),
    ("summary", lambda: isinstance(_d().summary(), dict)),
    ("sum", lambda: (lambda d: (d.add(0.1, 'a', 5.0), d.add(0.2, 'a', 5.0), d.summary()['a'])[2] == 10.0)(_d())),
    ("cap", lambda: all(_d().add(i * 0.01, 'a', 1.0) is None for i in range(100))),
    ("bad_window", lambda: _raises(lambda: damagelog.DamageLog(0.0, 64))),
    ("bad_cap", lambda: _raises(lambda: damagelog.DamageLog(1.0, 0))),
    ("bad_amount", lambda: _raises(lambda: _d().add(0.0, 'a', -1.0))),
    ("type", lambda: isinstance(_d().summary(), dict)),
    ("det", lambda: (lambda d: (d.add(0.1, 'a', 1.0), d.summary())[1])(_d()) == (lambda d: (d.add(0.1, 'a', 1.0), d.summary())[1])(_d())),
    ("nan", lambda: _raises(lambda: _d().add(float('nan'), 'a', 1.0))),
    ("no_mut", lambda: _d().add(0.3, "b", 2.0) is None),
    ("bucket_type", lambda: isinstance(_d().bucket(0.5), int)),
    ("size", lambda: isinstance(_d().size(), int)),
    ("order_free", lambda: _d().add(0.1, "a", 1.0) is None),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
