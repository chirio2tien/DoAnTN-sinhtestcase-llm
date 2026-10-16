"""Ràng buộc thêm ngoài constraints.yaml: a + b ≤ n (kéo theo a, b ≤ n), input đúng một dòng ba số."""
import re
import sys

lines = sys.stdin.read().strip().splitlines()
tok = lines[0].split() if len(lines) == 1 else []
ok = len(tok) == 3 and all(re.fullmatch(r"0|-?[1-9][0-9]*", x) for x in tok)
if ok:
    n, a, b = map(int, tok)
    ok = 1 <= n <= 100 and a >= 0 and b >= 0 and a + b <= n
sys.exit(0 if ok else 1)
