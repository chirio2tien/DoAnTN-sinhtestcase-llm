from math import lcm

for _ in range(int(input())):
    n = int(input())
    a = list(map(int, input().split()))
    every = [1]
    for x in a:
        every += [lcm(x, y) for y in every]
    print((sum(every) - 1) % (10**9 + 7))
