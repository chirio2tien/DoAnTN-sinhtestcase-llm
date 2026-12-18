"""Ba dòng: n C, dãy a, dãy b; C không vượt quá tổng b."""
import sys

lines = sys.stdin.read().split("\n")
try:
    n, c = map(int, lines[0].split())
    a = list(map(int, lines[1].split()))
    b = list(map(int, lines[2].split()))
    ok = 1 <= n <= 200000 and 1 <= c <= 10**9 and len(a) == len(b) == n
    ok = ok and all(1 <= x <= 10**9 for x in a + b) and c <= sum(b)
    ok = ok and all(not s.strip() for s in lines[3:])
except (ValueError, IndexError):
    ok = False
sys.exit(0 if ok else 1)
