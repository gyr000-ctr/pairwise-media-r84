import math

import pytest

import scoreboard

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _s():
    return scoreboard.Scoreboard()

CASES = [
    ("update", lambda: (lambda s: (s.update('a', 10.0), s.rank('a'))[1] == 1)(_s())),
    ("two", lambda: (lambda s: (s.update('a', 10.0), s.update('b', 20.0), s.rank('b'))[2] == 1)(_s())),
    ("tie", lambda: (lambda s: (s.update('a', 10.0), s.update('b', 10.0), s.rank('b'))[2] == 1)(_s())),
    ("stable", lambda: (lambda s: (s.update('b', 10.0), s.update('a', 10.0), s.top(2)[0])[2] == 'a')(_s())),
    ("top", lambda: isinstance(_s().top(3), list)),
    ("bad_delta", lambda: _raises(lambda: _s().update('a', float('nan')))),
    ("bad_name", lambda: _raises(lambda: _s().update('', 1.0))),
    ("missing", lambda: _raises(lambda: _s().rank('zz'))),
    ("type", lambda: isinstance(_s().top(2), list)),
    ("det", lambda: (lambda s: (s.update('a', 1.0), s.top(1))[1])(_s()) == (lambda s: (s.update('a', 1.0), s.top(1))[1])(_s())),
    ("no_mut", lambda: _s().update('a', 1.0) is not None),
    ("rank_type", lambda: (lambda s: (s.update('a', 1.0), isinstance(s.rank('a'), int))[1])(_s())),
    ("negative", lambda: isinstance(_s().update('a', -5.0), float)),
    ("empty_top", lambda: _s().top(3) == []),
    ("tie_count", lambda: (lambda s: (s.update('a', 1.0), s.update('b', 1.0), len(s.top(2)))[2])(_s()) == 2),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
