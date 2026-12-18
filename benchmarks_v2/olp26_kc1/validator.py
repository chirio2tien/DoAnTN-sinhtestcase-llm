"""Ba dòng: n k (k ≤ n), dãy a, xâu nhị phân s dài n có ít nhất một ký tự 1."""
import sys

lines = sys.stdin.read().split("\n")
try:
    n, k = map(int, lines[0].split())
    a = list(map(int, lines[1].split()))
    s = lines[2].strip()
    ok = 1 <= k <= n <= 200000 and len(a) == n and all(1 <= x <= 10**9 for x in a)
    ok = ok and len(s) == n and set(s) <= {"0", "1"} and "1" in s
    ok = ok and all(not x.strip() for x in lines[3:])
except (ValueError, IndexError):
    ok = False
sys.exit(0 if ok else 1)
