"""Dòng đầu là t; mỗi test gồm n ≥ 2 và n số trong [-1e9, 1e9]; tổng n không quá 2*10^5."""
import sys

lines = sys.stdin.read().split("\n")
while lines and not lines[-1]:
    lines.pop()
try:
    t = int(lines[0])
    ok = 1 <= t <= 10000 and len(lines) == 2 * t + 1
    total = 0
    for i in range(t if ok else 0):
        n = int(lines[2 * i + 1])
        a = list(map(int, lines[2 * i + 2].split()))
        total += n
        ok = ok and n >= 2 and len(a) == n and min(a) >= -10**9 and max(a) <= 10**9
    ok = ok and total <= 200000
except (ValueError, IndexError):
    ok = False
sys.exit(0 if ok else 1)
