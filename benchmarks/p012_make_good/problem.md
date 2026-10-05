# 1385C — Make It Good

Call an array b of k integers good if the following procedure can produce a
non-decreasing array c: while b is not empty, take either its first or its last
element, remove it from b and append it to the end of c. In other words, c must
satisfy c_1 ≤ c_2 ≤ … ≤ c_k.

You are given an array a of n integers. Find the length of the shortest prefix of a
that has to be erased so that the remaining array is good. Erasing an empty prefix
(length 0) is allowed.

## Input
The first line contains t (1 ≤ t ≤ 2·10^4) — the number of test cases.
Each test case consists of two lines. The first line contains n (1 ≤ n ≤ 2·10^5).
The second line contains n integers a_1, …, a_n (1 ≤ a_i ≤ 2·10^5).
The sum of n over all test cases does not exceed 2·10^5.

## Output
For each test case print one integer — the minimum length of the prefix to erase.

## Samples
### Sample 1
Input:
```
5
4
1 2 3 4
7
4 3 3 8 4 5 2
3
1 1 1
7
1 3 1 4 5 3 2
5
5 4 3 2 3
```
Output:
```
0
4
0
2
3
```
