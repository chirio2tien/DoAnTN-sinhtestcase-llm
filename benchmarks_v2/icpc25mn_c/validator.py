"""N Q, N dòng xâu và trọng số, xâu T, Q dòng L R."""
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
    n, q = row(2)
    ok = 1 <= n <= 10**5 and 1 <= q <= 10**5
    words = set()
    letters = 0
    for _ in range(n if ok else 0):
        s, c = next(it).split()
        words.add(s)
        letters += len(s)
        ok = ok and s.isascii() and s.isalpha() and s.islower() and 1 <= int(c) <= 10**9
    t = next(it).strip()
    ok = ok and len(words) == n and t.isascii() and t.isalpha() and t.islower() and letters + len(t) <= 10**5
    if ok:
        hits = sum(t[i:i + size] in words for size in {len(s) for s in words} for i in range(len(t) - size + 1))
        ok = hits <= 10**5
    for _ in range(q if ok else 0):
        l, r = row(2)
        ok = ok and 1 <= l <= r <= len(t)
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
