M = 998244353
q, k, p = map(int, input().split())
menu = set()
for _ in range(q):
    l, r = map(int, input().split())
    menu |= set(range(l, r + 1))
    print(sum(c * pow(min(c // k, p), -1, M) for c in menu) * pow(len(menu), -1, M) % M)
