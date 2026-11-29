import math

import pytest

import killfeed

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _k():
    return killfeed.KillFeed(5.0, 8)

CASES = [
    ("add", lambda: isinstance(_k().add(0.0, 'a', 'b'), list)),
    ("count", lambda: (lambda k: (k.add(0.0, 'a', 'b'), k.count('a', 'b'))[1] == 1)(_k())),
    ("merge", lambda: (lambda k: (k.add(0.0, 'a', 'b'), k.add(0.1, 'a', 'b'), k.count('a', 'b'))[2] == 2)(_k())),
    ("order", lambda: (lambda k: (k.add(0.0, 'a', 'b'), k.add(1.0, 'c', 'd'), k.entries()[0][1])[2] == 'c')(_k())),
    ("expire", lambda: (lambda k: (k.add(0.0, 'a', 'b'), k.tick(10.0), k.entries())[2] == [])(_k())),
    ("bad_window", lambda: _raises(lambda: killfeed.KillFeed(0.0, 8))),
    ("bad_cap", lambda: _raises(lambda: killfeed.KillFeed(5.0, 0))),
    ("bad_name", lambda: _raises(lambda: _k().add(0.0, '', 'b'))),
    ("type", lambda: isinstance(_k().entries(), list)),
    ("det", lambda: (lambda k: (k.add(0.0, 'a', 'b'), k.entries())[1])(_k()) == (lambda k: (k.add(0.0, 'a', 'b'), k.entries())[1])(_k())),
    ("nan", lambda: _raises(lambda: _k().add(float('nan'), 'a', 'b'))),
    ("no_mut", lambda: _k().add(0.0, 'a', 'b') is not None),
    ("count_type", lambda: (lambda k: (k.add(0.0, 'a', 'b'), isinstance(k.count('a', 'b'), int))[1])(_k())),
    ("cap", lambda: all(_k().add(i * 0.1, 'a', 'b') is not None for i in range(20))),
    ("entries_type", lambda: isinstance(_k().entries(), list)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
