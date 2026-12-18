"""Dòng đầu là t; mỗi test gồm dòng n a b (1 ≤ a ≤ b ≤ n ≤ 100) và xâu nhị phân dài n."""
import sys

lines = sys.stdin.read().split("\n")
while lines and not lines[-1]:
    lines.pop()
try:
    t = int(lines[0])
    ok = 1 <= t <= 100 and len(lines) == 2 * t + 1
    for i in range(t if ok else 0):
        n, a, b = map(int, lines[2 * i + 1].split())
        s = lines[2 * i + 2]
        ok = ok and 1 <= a <= b <= n <= 100 and len(s) == n and set(s) <= {"0", "1"}
except (ValueError, IndexError):
    ok = False
sys.exit(0 if ok else 1)
