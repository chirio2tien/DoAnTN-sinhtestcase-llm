"""Phân tích lùi trên mọi trạng thái (x, y, lượt đi)."""
for _ in range(int(input())):
    n, x, y, a, b = map(int, input().split())
    win = {}
    changed = True
    while changed:
        changed = False
        for i in range(1, n + 1):
            for j in range(i + 1, n + 1):
                for turn in (0, 1):
                    if (i, j, turn) in win:
                        continue
                    if turn == 0:
                        after = [win.get((k, j, 1)) for k in range(max(1, i - a), min(j - 1, i + a) + 1) if k != i]
                    else:
                        after = [win.get((i, k, 0)) for k in range(max(i + 1, j - b), min(n, j + b) + 1) if k != j]
                    if turn in after or all(w == 1 - turn for w in after):
                        win[i, j, turn] = turn if turn in after else 1 - turn
                        changed = True
    print({0: "Kiaya", 1: "Zeros", None: "Draw"}[win.get((x, y, 0))])
