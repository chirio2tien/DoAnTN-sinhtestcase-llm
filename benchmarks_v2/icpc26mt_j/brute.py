"""Thử mọi số điểm 0..9 mà một đội khác có thể giành thêm."""
import sys

d = sys.stdin.read().split()
points = [int(x) for x in d[1::2]]
lead = points.index(max(points))
caught = any(p + gain >= points[lead] for i, p in enumerate(points) if i != lead for gain in range(10))
print("NO" if caught else "YES")
