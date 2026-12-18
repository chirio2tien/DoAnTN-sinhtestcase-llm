"""Giải hệ phương trình kì vọng trên 2^n trạng thái ổ khóa."""
M = 998244353
for _ in range(int(input())):
    n, s = map(int, input().split())
    a = list(map(int, input().split()))
    p = list(map(int, input().split()))
    flip = [sum(1 << j - 1 for j in range(i, n + 1, i)) for i in range(1, n + 1)]
    size = 2**n
    rows = []
    for x in range(size):
        r = [0] * (size + 1)
        r[x] = 1
        if x:
            r[size] = 1
            for f, w in zip(flip, p):
                r[x ^ f] = (r[x ^ f] - w * pow(s, -1, M)) % M
        rows.append(r)
    for i in range(size):
        k = next(j for j in range(i, size) if rows[j][i])
        rows[i], rows[k] = rows[k], rows[i]
        inv = pow(rows[i][i], -1, M)
        rows[i] = [v * inv % M for v in rows[i]]
        for j in range(size):
            if j != i and rows[j][i]:
                c = rows[j][i]
                rows[j] = [(u - c * v) % M for u, v in zip(rows[j], rows[i])]
    print(rows[sum(b << i for i, b in enumerate(a))][size])
