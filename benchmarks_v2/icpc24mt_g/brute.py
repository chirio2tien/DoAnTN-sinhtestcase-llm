m, n = map(int, input().split())
p, q = map(int, input().split())
print(sum(abs(i - p) <= 1 and abs(j - q) <= 1 and (i, j) != (p, q) for i in range(1, m + 1) for j in range(1, n + 1)))
