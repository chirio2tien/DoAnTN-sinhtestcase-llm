"""Dòng đầu n a b (n chẵn, 2..200000; a, b ≤ 10^6), dòng hai n chiều cao khác nhau 1..10^9."""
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
    n, a, b = row(3)
    h = row(n)
    ok = 2 <= n <= 200000 and n % 2 == 0 and 1 <= a <= 10**6 and 1 <= b <= 10**6
    ok = ok and len(set(h)) == n and min(h) >= 1 and max(h) <= 10**9
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
