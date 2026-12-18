"""Dòng đầu là n, sau đó đúng n xâu chữ thường khác rỗng, tổng độ dài không quá 10^6."""
import re
import sys

lines = sys.stdin.read().split("\n")
while lines and not lines[-1]:
    lines.pop()
try:
    n = int(lines[0])
    bags = lines[1:]
    ok = 1 <= n <= 100000 and len(bags) == n and sum(map(len, bags)) <= 10**6
    ok = ok and all(re.fullmatch(r"[a-z]+", s) for s in bags)
except (ValueError, IndexError):
    ok = False
sys.exit(0 if ok else 1)
