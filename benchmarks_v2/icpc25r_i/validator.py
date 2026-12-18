"""T test: n k và n số 1..n, mỗi giá trị nhiều nhất 10 lần; k không quá số hoán vị lớn hơn; tổng n ≤ 200000, tổng k ≤ 2 * 10^7."""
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
    def enough(c, k):
        """Có ít nhất k hoán vị của c lớn hơn c không: duyệt hậu tố từ phải sang."""
        found, total, count, top = 0, 1, {}, 0
        for i in range(len(c) - 1, -1, -1):
            if found >= k:
                return True
            size = len(c) - i
            count[c[i]] = count.get(c[i], 0) + 1
            total = total if total > 10**40 else total * size // count[c[i]]
            if c[i] < top:
                found += total * sum(x > c[i] for x in c[i + 1:]) // size
            top = max(top, c[i])
        return found >= k


    t, = row(1)
    ok = 1 <= t <= 200000
    lengths = steps = 0
    for _ in range(t if ok else 0):
        n, k = row(2)
        lengths += n
        steps += k
        if n < 1 or k < 0 or lengths > 200000 or steps > 2 * 10**7:
            ok = False
            break
        c = row(n)
        seen = {}
        for x in c:
            seen[x] = seen.get(x, 0) + 1
        ok = ok and min(c) >= 1 and max(c) <= n and max(seen.values()) <= 10 and enough(c, k)
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
