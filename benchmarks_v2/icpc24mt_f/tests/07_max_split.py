"""Test max: mỗi tòa một nhóm, có phần chồng nhau."""
print(10)
for t in range(10):
    n = 10000
    print(n)
    print(2500, 4000, 1000 + t)
    for b in range(3):
        print(5000, *range(1 + 2500 * b, 5001 + 2500 * b) if b < 2 else range(4001, 9001))
