"""Thử mọi vị trí và mọi chữ cái thay thế, đếm lại từ đầu."""
import sys
from string import ascii_uppercase


def count(s, k):
    return sum(s[i:i + k] == s[i] * k for i in range(len(s) - k + 1))


for s in sys.stdin.read().split()[1:]:
    options = {s[:i] + c + s[i + 1:] for i in range(len(s)) for c in ascii_uppercase}
    print(*[min(count(x, k) for x in options) for k in range(1, len(s) + 1)])
