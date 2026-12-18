"""Test max: gần như đèn nào cũng phải chờ 10^9 giây."""
n = 10**5
print(n, 10**9, 1, 10**9, n)
print(*range(1, n + 1))
print(*range(0, 10**9, 10**4))
