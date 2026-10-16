"""Ràng buộc thêm ngoài constraints.yaml: a ≤ b (đề ghi 1 ≤ a ≤ b ≤ 10), input đúng hai số nguyên."""
import re
import sys

tok = sys.stdin.read().split()
ok = len(tok) == 2 and all(re.fullmatch(r"0|-?[1-9][0-9]*", x) for x in tok)
if ok:
    a, b = map(int, tok)
    ok = 1 <= a <= b <= 10
sys.exit(0 if ok else 1)
