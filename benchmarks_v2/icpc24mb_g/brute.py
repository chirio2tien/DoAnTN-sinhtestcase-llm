n = int(input())
s = input().strip()
best = 0
for keep in range(1, 2**n):
    t = "".join(c for i, c in enumerate(s) if keep >> i & 1)
    if "1" in t and len(set(map(len, t.split("1")))) == 1:
        best = max(best, len(t))
print(best)
