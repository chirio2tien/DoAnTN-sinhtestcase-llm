n = int(input())
rows = [input().split() for _ in range(n)]
names = {name for name, _ in rows}
print(len(names), sum(min(int(p) for x, p in rows if x == name) for name in names))
