"""R C N rồi lưới gồm . # S, đúng N ô S, ô (1, 1) là dấu chấm."""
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
    r, c, n = row(3)
    ok = 1 <= r <= 100 and 1 <= c <= 100 and 1 <= n <= 15
    g = [next(it).strip() for _ in range(r)] if ok else []
    text = "".join(g)
    ok = ok and all(len(s) == c for s in g) and set(text) <= set(".#S") and text.count("S") == n and text[0] == "." 
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
