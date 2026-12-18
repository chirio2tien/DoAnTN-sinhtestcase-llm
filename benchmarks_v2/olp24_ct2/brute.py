n = int(input())
a = list(map(int, input().split()))
while len(a) > 1:
    a = [x ^ y for x, y in zip(a, a[1:])]
print(a[0])
