# 1760C — Advantage

There are n participants in a contest; participant i has strength s_i. Every
participant wants to know how much stronger they are than the best of the others.
For each i compute s_i − max_{j ≠ i} s_j, i.e. the difference between the strength
of participant i and the largest strength among all other participants
(the value may be negative or zero).

## Input
The first line contains t (1 ≤ t ≤ 1000) — the number of test cases.
Each test case consists of two lines. The first line contains n (2 ≤ n ≤ 2·10^5).
The second line contains n integers s_1, …, s_n (1 ≤ s_i ≤ 10^9).
The sum of n over all test cases does not exceed 2·10^5.

## Output
For each test case print n space-separated integers — the requested differences
for participants 1, 2, …, n.

## Samples
### Sample 1
Input:
```
5
4
4 7 3 5
2
1 2
5
1 2 3 4 5
3
4 9 4
4
4 4 4 4
```
Output:
```
-3 2 -4 -2
-1 1
-4 -3 -2 -1 1
-5 5 -5
0 0 0 0
```
