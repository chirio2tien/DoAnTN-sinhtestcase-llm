"""Test max: k = 1, p = 7^8, các khoảng rời nhau rồi một khoảng nuốt hết."""
q = 6**7
print(q, 1, 7**8)
for i in range(q - 1):
    print(1 + i * 400, 1 + i * 400 + i % 300)
print(1, 8**9)
