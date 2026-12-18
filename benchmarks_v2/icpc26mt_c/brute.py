n, m = map(int, input().split())
wet = [x for x in map(int, input().split()) if x >= m]
print(len(wet), sum(wet))
