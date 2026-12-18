"""Một dòng n k (1 ≤ n ≤ 10^18, 8 ≤ k ≤ 2700), phải có ít nhất một số m thỏa mãn."""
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
    n, k = row(2)
    ok = 1 <= n <= 10**18 and 8 <= k <= 2700
    found = False
    for a in range(2, k + 1):
        for b in range(2, k // a + 1):
            if k % (a * b) == 0 and k > a * b:
                found = found or 2**(a - 1) * 3**(b - 1) * 5**(k // a // b - 1) <= n
    ok = ok and found
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
