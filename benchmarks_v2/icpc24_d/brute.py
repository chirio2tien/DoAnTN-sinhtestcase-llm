"""Trải lịch trình từng phút rồi tra phút thứ T."""
import sys

d = list(map(int, sys.stdin.read().split()))
for i in range(d[0]):
    g, w, r, t = d[1 + 4 * i:5 + 4 * i]
    cycle = ["Guiding Beat"] * g + ["Warning Beat"] * w + ["Resting Phase"] * r
    plan = []
    while len(plan) <= t:
        plan += cycle
    print(plan[t])
