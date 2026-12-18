"""Test max: 100000 ô nặng, x lệch về bên phải."""
print(1)
print(100000)
print(*[10**6 - i % 7 for i in range(100000)])
print(90000)
