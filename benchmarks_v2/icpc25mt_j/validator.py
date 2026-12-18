"""R C (2..100) rồi R dòng dài C gồm + - và đúng một S, một D."""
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
    r, c = row(2)
    ok = 2 <= r <= 100 and 2 <= c <= 100
    g = [next(it).strip() for _ in range(r)] if ok else []
    text = "".join(g)
    ok = ok and all(len(s) == c for s in g) and set(text) <= set("+-SD") and text.count("S") == text.count("D") == 1
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
