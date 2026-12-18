"""n rồi xâu nhị phân dài n có ít nhất một chữ số 1."""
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
    s = next(it).strip()
    ok = 1 <= n <= 500000 and len(s) == n and set(s) <= {"0", "1"} and "1" in s
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
