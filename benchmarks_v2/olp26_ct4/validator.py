"""n m, xâu S, xâu T (chữ thường), q và q truy vấn ba loại."""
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
    n, m = row(2)
    s, t = next(it).strip(), next(it).strip()
    q, = row(1)
    ok = 1 <= n <= 50000 and 1 <= m <= 6 and 1 <= q <= 50000
    ok = ok and len(s) == n and len(t) == m and all("a" <= c <= "z" for c in s + t)
    for _ in range(q if ok else 0):
        kind, a, b = next(it).split()
        if kind == "1":
            ok = ok and 1 <= int(a) <= n and len(b) == 1 and "a" <= b <= "z"
        else:
            ok = ok and kind in ("2", "3") and 1 <= int(a) <= int(b) <= n
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
