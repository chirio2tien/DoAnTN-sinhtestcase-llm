for _ in range(int(input())):
    n = int(input())
    a = list(map(int, input().split()))
    print(min(sum(x // m + 2 * (x % m > 0) for x in a) for m in range(1, max(a) + 2)))
