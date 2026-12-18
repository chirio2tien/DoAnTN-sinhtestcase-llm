from collections import deque

n = int(input())
s = input().strip()
match, stack = {}, []
for i, c in enumerate(s):
    if c == "(":
        stack.append(i)
    else:
        j = stack.pop()
        match[i], match[j] = j, i
for _ in range(int(input())):
    a, b = map(int, input().split())
    d, queue = {a - 1: 0}, deque([a - 1])
    while queue:
        u = queue.popleft()
        for v in (u - 1, u + 1, match[u]):
            if 0 <= v < n and v not in d:
                d[v] = d[u] + 1
                queue.append(v)
    print(d[b - 1])
