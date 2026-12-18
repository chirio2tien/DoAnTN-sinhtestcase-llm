"""n m rồi n dòng m ô dạng + p, ? p hoặc -."""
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
    ok = 1 <= n <= 2000 and 1 <= m <= 13
    for _ in range(n if ok else 0):
        part = next(it).split()
        cells = i = 0
        while i < len(part):
            if part[i] in ("+", "?"):
                ok = ok and i + 1 < len(part) and part[i + 1].isdigit() and 1 <= int(part[i + 1]) <= 20000
                i += 1
            else:
                ok = ok and part[i] == "-"
            i += 1
            cells += 1
        ok = ok and cells == m
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
