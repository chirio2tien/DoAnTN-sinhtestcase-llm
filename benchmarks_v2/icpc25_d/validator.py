"""Dòng đầu là τ; mỗi test gồm n và n số đôi một khác nhau; tổng n không quá 2*10^5."""
import sys

lines = sys.stdin.read().split("\n")
while lines and not lines[-1]:
    lines.pop()
try:
    t = int(lines[0])
    ok = 1 <= t <= 200000 and len(lines) == 2 * t + 1
    total = 0
    for i in range(t if ok else 0):
        n = int(lines[2 * i + 1])
        a = list(map(int, lines[2 * i + 2].split()))
        total += n
        ok = ok and n >= 1 and len(a) == len(set(a)) == n and min(a) >= 1 and max(a) <= 10**9
    ok = ok and total <= 200000
except (ValueError, IndexError):
    ok = False
sys.exit(0 if ok else 1)
