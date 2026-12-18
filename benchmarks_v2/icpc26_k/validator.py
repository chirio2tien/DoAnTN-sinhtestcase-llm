"""Dòng đầu là τ, sau đó đúng τ xâu chữ cái in hoa khác rỗng, tổng độ dài không quá 10^6."""
import re
import sys

lines = sys.stdin.read().split("\n")
while lines and not lines[-1]:
    lines.pop()
try:
    t = int(lines[0])
    ok = 1 <= t <= 10000 and len(lines) == t + 1 and sum(map(len, lines[1:])) <= 10**6
    ok = ok and all(re.fullmatch(r"[A-Z]+", s) for s in lines[1:])
except (ValueError, IndexError):
    ok = False
sys.exit(0 if ok else 1)
