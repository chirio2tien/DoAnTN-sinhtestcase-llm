import sys

n, z = sys.stdin.read().split()
found = set()
for i in range(int(n)):
    t = z[:i] + z[i + 1:]
    h = len(t) // 2
    if len(t) % 2 == 0 and t[:h] == t[h:]:
        found.add(t[:h])
print("No Solution" if not found else found.pop() if len(found) == 1 else "Multiple Solutions")
