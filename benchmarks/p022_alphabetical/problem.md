# 1547B — Alphabetical Strings

A string s of length n (1 ≤ n ≤ 26) is called alphabetical if it can be produced by the
following process. Start with an empty string. Then for i = 1, 2, …, n take the i-th
letter of the Latin alphabet and attach it either to the left end or to the right end
of the current string.

For example, a, ba, ab, bac and ihfcbadeg are alphabetical, while z, aa, ca, acb, xyz
and ddcba are not.

Given several strings, decide for each of them whether it is alphabetical.

## Input
The first line contains t (1 ≤ t ≤ 10^4) — the number of test cases.
Each of the next t lines contains one string s consisting of lowercase Latin letters,
1 ≤ |s| ≤ 26.

## Output
For each test case print YES if the string is alphabetical, otherwise print NO.

## Samples
### Sample 1
Input:
```
11
a
ba
ab
bac
ihfcbadeg
z
aa
ca
acb
xyz
ddcba
```
Output:
```
YES
YES
YES
YES
YES
NO
NO
NO
NO
NO
NO
```
