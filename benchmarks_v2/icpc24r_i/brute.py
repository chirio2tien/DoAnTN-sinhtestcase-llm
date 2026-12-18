from math import prod

for _ in range(int(input())):
    n = int(input())
    p = list(map(int, input().split()))
    total = prod(p)
    coins = [total // x for x in p]
    can = [True]
    run = missing = 0
    while run < min(coins):
        x = len(can)
        can.append(any(x >= c and can[x - c] for c in coins))
        run = run + 1 if can[x] else 0
        missing += not can[x]
    print(missing % 998244353)
