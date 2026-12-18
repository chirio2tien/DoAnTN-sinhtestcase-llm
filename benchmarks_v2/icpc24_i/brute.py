"""Duyệt mọi xâu tới được từ a bằng cách lật các đoạn đối xứng độ dài chẵn."""
import sys

flip = str.maketrans("01", "10")


def reach(a):
    seen, stack = {a}, [a]
    while stack:
        s = stack.pop()
        for i in range(len(s)):
            for j in range(i + 2, len(s) + 1, 2):
                if s[i:j] == s[i:j][::-1]:
                    u = s[:i] + s[i:j].translate(flip) + s[j:]
                    if u not in seen:
                        seen.add(u)
                        stack.append(u)
    return seen


d = sys.stdin.read().split()
for k in range(int(d[0])):
    print("YES" if d[3 * k + 3] in reach(d[3 * k + 2]) else "NO")
