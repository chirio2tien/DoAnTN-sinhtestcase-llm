for _ in range(int(input())):
    n = int(input())
    c = input().split()
    a = list(map(int, input().split()))
    print(max(sum({c[i]: a[i] for i in range(l, r + 1)}.values()) for l in range(n) for r in range(l, n)))
