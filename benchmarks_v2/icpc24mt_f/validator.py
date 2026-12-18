"""T test: n, ba sức chứa, ba dòng 'm rồi m nhãn khác nhau'."""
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
    t, = row(1)
    ok = 1 <= t <= 10
    for _ in range(t if ok else 0):
        n, = row(1)
        room = row(3)
        ok = ok and 1 <= n <= 10000 and min(room) >= 1 and max(room) <= n
        for _ in range(3):
            m, *who = row()
            ok = ok and 1 <= m == len(who) == len(set(who)) and min(who) >= 1 and max(who) <= n
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
