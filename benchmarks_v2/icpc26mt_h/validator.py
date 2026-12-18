"""n (1..500000), n dòng gồm tên (1..20 chữ thường) và giá 1..10^18."""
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
    ok = 1 <= n <= 500000
    for _ in range(n if ok else 0):
        name, price = next(it).split()
        ok = ok and 1 <= len(name) <= 20 and all("a" <= c <= "z" for c in name) and 1 <= int(price) <= 10**18
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
