"""Hai dòng: n chẵn (2..100000) và n số a_i (0..1000)."""
import sys

lines = sys.stdin.read().split("\n")
while lines and not lines[-1].strip():
    lines.pop()
it = iter(lines)


def row(size=None):
    r = list(map(int, next(it).split()))
    if size is not None and len(r) != size:
        raise ValueError
    return r


ok = True
try:
    n, = row(1)
    a = row(n)
    ok = 2 <= n <= 100000 and n % 2 == 0 and min(a) >= 0 and max(a) <= 1000
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
