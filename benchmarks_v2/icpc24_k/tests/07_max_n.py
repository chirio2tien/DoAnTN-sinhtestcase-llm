"""Test max: t = 100, n = 100, a chạy từ 1 tới 100."""
print(100)
for a in range(1, 101):
    print(100, a, min(100, a + a % 3))
    print("01" * 50 if a % 2 else "0" * 100)
