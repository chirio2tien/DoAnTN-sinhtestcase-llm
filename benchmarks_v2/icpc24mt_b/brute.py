from itertools import islice, product

n, k = map(int, input().split())
a = list(map(int, input().split()))
good = (q for q in product(range(n), repeat=4) if a[q[0]] & a[q[1]] & a[q[2]] & a[q[3]] == 0)
q = next(islice(good, k - 1, None), None)
print(*(i + 1 for i in q) if q else [-1])
