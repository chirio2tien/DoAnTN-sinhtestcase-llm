"""Thử mọi tập đường đặt trạm, từ ít tới nhiều, kiểm bằng liên thông."""
from itertools import combinations

for _ in range(int(input())):
    n, m = map(int, input().split())
    a = list(map(int, input().split()))
    e = [tuple(map(int, input().split())) for _ in range(m)]


    def separated(keep):
        part = list(range(n))
        for u, v in keep:
            old, new = part[u - 1], part[v - 1]
            part = [new if x == old else x for x in part]
        return all(part[i] != part[j] or (a[i] - a[j]) % 2 == 0 for i in range(n) for j in range(i))


    print(next(k for k in range(m + 1) if any(separated(keep) for keep in combinations(e, m - k))))
