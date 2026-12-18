from itertools import combinations


def cross(a, b, c, d):
    return (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0])


def length(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


n = int(input())
p = [tuple(map(int, input().split())) for _ in range(n)]
s = r = h = t = q = 0
for a, b, c, d in combinations(p, 4):
    if any(cross(u, v, u, w) == 0 for u, v, w in combinations((a, b, c, d), 3)):
        continue
    ways = [((a, b), (c, d)), ((a, c), (b, d)), ((a, d), (b, c))]
    other = [w for w in ways if cross(*w[0], *w[1]) != 0]
    t += len(other) < 3
    if len(other) == 1:
        (a1, b1), (c1, d1) = other[0]
        same = length(a1, b1) == length(c1, d1)
        right = (b1[0] - a1[0]) * (d1[0] - c1[0]) + (b1[1] - a1[1]) * (d1[1] - c1[1]) == 0
        q += 1
        r += same
        h += right
        s += same and right
print(s, r, h, t, q)
