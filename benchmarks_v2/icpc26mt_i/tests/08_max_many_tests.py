"""Test max: 10000 test, mỗi test 20 nhân vật."""
print(10000)
for t in range(10000):
    print(20)
    print(*[10**8 - (i * t) % 3 for i in range(20)])
    for i in range(2, 21):
        print(i, i // 2)
