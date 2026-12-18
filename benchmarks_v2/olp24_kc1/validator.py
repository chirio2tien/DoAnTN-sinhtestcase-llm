"""Hai dòng: n (2..2000001) rồi xâu đúng n chữ cái in hoa."""
import re
import sys

m = re.fullmatch(r"(\d{1,7})\n([A-Z]+)\n?", sys.stdin.read())
sys.exit(0 if m and 2 <= int(m[1]) <= 2000001 and len(m[2]) == int(m[1]) else 1)
