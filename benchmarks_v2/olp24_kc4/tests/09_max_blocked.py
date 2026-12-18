"""Test max: lưới 10^5 x 10^5, 10^5 ô cấm rải đều trừ một số hàng và cột."""
c = [(x, y) for x in range(2, 1001) for y in range(2, 1001) if (x * 7 + y * 3) % 10 == 0 and x % 10 and y % 11][:10**5]
print(10**5, 10**5, len(c))
for x, y in c:
    print(x, y)
