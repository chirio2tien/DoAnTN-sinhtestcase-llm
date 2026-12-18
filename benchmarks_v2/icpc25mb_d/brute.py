n, k, m, p = map(int, input().split())
ways = [0] + [1] * n
for _ in range(k - 1):
    ways = [sum(ways[max(0, v - m):v]) for v in range(n + 1)]
print(sum(ways) % p)
