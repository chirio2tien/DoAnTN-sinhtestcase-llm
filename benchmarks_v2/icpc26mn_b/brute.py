n, m, p, q, l = map(int, input().split())
acts = [list(map(int, input().split())) for _ in range(q)]
for _ in range(l):
    x, y, z = map(int, input().split())
    print(sum(s + a * (x - x1) + b * (y - y1) + c * (z - z1) for x1, y1, z1, x2, y2, z2, s, a, b, c in acts
              if x1 <= x <= x2 and y1 <= y <= y2 and z1 <= z <= z2))
