for _ in range(int(input())):
    n = int(input())
    y = [0] + list(map(int, input().split()))
    c = [range(n + 1) if v < 0 else [v] for v in y]
    total = 0
    for x2 in c[2]:
        for x3 in c[3]:
            for x4 in c[4]:
                if n - x2 - x3 - x4 not in c[5]:
                    continue
                for x1 in c[1]:
                    for x6 in c[6]:
                        for x7 in c[7]:
                            if n - x1 - x3 - x6 not in c[9] or n - x1 - x4 - x7 not in c[10]:
                                continue
                            x5, x9, x10 = n - x2 - x3 - x4, n - x1 - x3 - x6, n - x1 - x4 - x7
                            total += sum(x2 + x6 + x8 + x10 == n == x5 + x7 + x8 + x9 for x8 in c[8])
    print(total)
