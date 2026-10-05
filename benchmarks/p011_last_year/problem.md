# 1462B — Last Year's Substring

Polycarp has a string s of n decimal digits and likes the number 2020. He may
perform the following operation at most once: choose two indices i ≤ j and delete
the characters s_i, s_{i+1}, …, s_j (a contiguous block). Can he turn s into the
string 2020 using zero or one such operation?

For example, from 20192020 he can delete the block 2019 at the front, and from
22019020 he can delete the block 2019 that starts at the second position.

## Input
The first line contains t (1 ≤ t ≤ 1000) — the number of test cases.
Each test case consists of two lines. The first line contains n (4 ≤ n ≤ 200).
The second line contains a string s of n decimal digits (the string may start with 0).

## Output
For each test case print YES if s can be turned into 2020, otherwise print NO.

## Samples
### Sample 1
Input:
```
6
8
20192020
8
22019020
4
2020
5
20002
6
729040
6
200200
```
Output:
```
YES
YES
YES
NO
NO
NO
```
