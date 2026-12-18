"""Bốn dòng: m n q, dãy a (m số), dãy b (n số), dãy d (q số), mọi số trong 1..10^6."""
import sys

lines = sys.stdin.read().split("\n")
try:
    sizes = list(map(int, lines[0].split()))
    ok = len(sizes) == 3 and all(1 <= x <= 10**6 for x in sizes)
    for size, line in zip(sizes, lines[1:4]):
        row = list(map(int, line.split()))
        ok = ok and len(row) == size and min(row) >= 1 and max(row) <= 10**6
    ok = ok and len(lines) >= 4 and all(not s.strip() for s in lines[4:])
except (ValueError, IndexError):
    ok = False
sys.exit(0 if ok else 1)
