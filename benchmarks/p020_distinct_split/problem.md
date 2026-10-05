# 1791D — Distinct Split

For a string x let f(x) be the number of different letters that occur in x. For
example f(abc) = 3, f(bbbbb) = 1 and f(babacaba) = 3.

You are given a string s. Cut it into two non-empty pieces a and b so that s = a + b
(a is a prefix of s, b is the remaining suffix) and the value f(a) + f(b) is as large
as possible. Print this largest value.

Time limit: 2 seconds.

## Input
The first line contains t (1 ≤ t ≤ 10^4) — the number of test cases.
Each test case consists of two lines. The first line contains n (2 ≤ n ≤ 2·10^5) —
the length of the string. The second line contains the string s of n lowercase Latin
letters. The sum of n over all test cases does not exceed 2·10^5.

## Output
For each test case print one integer — the maximum possible value of f(a) + f(b).

## Samples
### Sample 1
Input:
```
5
2
aa
7
abcabcd
5
aaaaa
10
paiumoment
4
aazz
```
Output:
```
2
7
2
10
3
```
