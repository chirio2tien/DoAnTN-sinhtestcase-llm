n = int(input())
a = list(map(int, input().split()))
total = 0
for l in range(n):
    for r in range(l + 1, n):
        s = [a[i] for i in range(l, r + 1) if i == l or a[i] != a[i - 1]]
        total += all((s[i - 1] < s[i]) == (s[i + 1] < s[i]) for i in range(1, len(s) - 1))
print(total)
