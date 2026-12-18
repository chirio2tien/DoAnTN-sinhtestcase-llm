"""Test max: mẫu dài gần như luôn khớp dở."""
print(1, 100000)
print('a' * 33000 + 'b', 7)
print('a' * 66990 + 'b')
for i in range(100000):
    print(1 + i % 999, 66991 - i % 3)
