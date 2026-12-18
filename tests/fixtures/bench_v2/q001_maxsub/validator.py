"""Hai dòng: n rồi đúng n số trong [-1e9, 1e9]."""
import sys

lines = sys.stdin.read().split("\n")
try:
    n = int(lines[0])
    a = [int(x) for x in lines[1].split()]
    ok = 1 <= n <= 200000 and len(a) == n and all(-10**9 <= x <= 10**9 for x in a)
    ok = ok and all(not s.strip() for s in lines[2:])
except (ValueError, IndexError):
    ok = False
sys.exit(0 if ok else 1)
