from itertools import product

n, k = map(int, input().split())
a = list(map(int, input().split()))
segments = [(l, r) for l in range(n) for r in range(l, n)]
total = 0
for days in product(segments, repeat=k):
    b = [x + sum(l <= i <= r for l, r in days) for i, x in enumerate(a)]
    total += all(x < y for x, y in zip(b, b[1:]))
print(total % (10**9 + 7))
