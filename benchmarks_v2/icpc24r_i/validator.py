"""T test: n và n số nguyên tố khác nhau nhỏ hơn 998244353; tổng n ≤ 200000."""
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
    def prime(x):
        """Miller-Rabin với cơ số 2, 3, 5, 7: đúng với mọi x < 3 * 10^9."""
        if x < 11:
            return x in (2, 3, 5, 7)
        if 0 in (x % 2, x % 3, x % 5, x % 7):
            return False
        d, s = x - 1, 0
        while d % 2 == 0:
            d //= 2
            s += 1
        for a in (2, 3, 5, 7):
            y = pow(a, d, x)
            if y not in (1, x - 1) and all((y := y * y % x) != x - 1 for _ in range(s - 1)):
                return False
        return True


    t, = row(1)
    ok = 1 <= t <= 10**4
    total = 0
    for _ in range(t if ok else 0):
        n, = row(1)
        total += n
        if n < 2 or total > 200000:
            ok = False
            break
        p = row(n)
        ok = ok and len(set(p)) == n and min(p) >= 2 and max(p) < 998244353 and all(map(prime, p))
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
