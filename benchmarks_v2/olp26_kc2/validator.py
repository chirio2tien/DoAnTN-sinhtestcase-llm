"""Hai dòng: n rồi đúng n số trong 1..n."""
import sys

lines = sys.stdin.read().split("\n")
try:
    n = int(lines[0])
    a = list(map(int, lines[1].split()))
    ok = 1 <= n <= 200000 and len(a) == n and all(1 <= x <= n for x in a)
    ok = ok and all(not s.strip() for s in lines[2:])
except (ValueError, IndexError):
    ok = False
sys.exit(0 if ok else 1)
