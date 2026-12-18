"""Số 1..20 hoặc từ chỉ số, sai nhiều nhất một chữ và chỉ có một cách hiểu."""
import sys

lines = sys.stdin.read().split("\n")
while lines and not lines[-1].strip():
    lines.pop()
it = iter(lines)


def row(size=None):
    r = list(map(int, next(it).split()))
    if size is not None and len(r) != size:
        raise ValueError
    return r


ok = True
try:
    s, = next(it).split()
    words = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
    if s.isdigit():
        ok = str(int(s)) == s and 1 <= int(s) <= 20
    else:
        near = [w for w in words if len(w) == len(s) and sum(a != b for a, b in zip(s, w)) == 1]
        ok = s.isascii() and s.isalpha() and s.islower() and (s in words or len(near) == 1)
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
