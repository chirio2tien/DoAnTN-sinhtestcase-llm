"""Test max: 49999 cặp ngoặc cạnh nhau trong một cặp lớn."""
print(100000)
print('(' + '()' * 49999 + ')')
print(100000)
for i in range(100000):
    print(2 + i % 49000, 99999 - i % 51000)
