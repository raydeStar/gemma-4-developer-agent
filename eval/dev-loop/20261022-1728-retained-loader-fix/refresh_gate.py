"""Repeat CPU admission after resource deferral, preserving the original receipt."""
from common import OUT, load, save
import preflight
import time


def receipt(path, value):
    assert path.name == 'startup-preflight.json'
    if path.exists():
        assert load(path) == value, 'Frozen CPU evidence changed'
        save(OUT/f'startup-preflight-refresh-{time.time_ns()}.json', value)
    else:
        save(path, value)


if __name__ == '__main__':
    preflight.save = receipt
    preflight.main()
