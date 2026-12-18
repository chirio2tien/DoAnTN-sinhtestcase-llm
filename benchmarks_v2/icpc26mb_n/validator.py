"""Một dòng ba số nguyên trong [-10^100, 10^100], viết chuẩn (không có số 0 đứng đầu)."""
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
    raw = next(it).split()
    ok = len(raw) == 3 and all(str(int(x)) == x and abs(int(x)) <= 10**100 for x in raw)
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
