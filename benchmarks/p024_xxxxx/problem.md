# 1364A — XXXXX

Ehab dislikes the number m. You are given an array a of n integers. Find the length of
the longest subarray (a contiguous, non-empty block of the array, possibly the whole
array) whose sum is not divisible by m. If no such subarray exists, print -1.

(In the original statement the disliked number is called x; here it is m.)

## Input
The first line contains t (1 ≤ t ≤ 5) — the number of test cases.
Each test case consists of two lines. The first line contains n and m
(1 ≤ n, m ≤ 10^5). The second line contains n integers a_1, …, a_n (0 ≤ a_i ≤ 10^4).

## Output
For each test case print the length of the longest subarray whose sum is not divisible
by m, or -1 if there is none.

## Samples
### Sample 1
Input:
```
3
3 3
1 2 3
3 4
1 2 3
2 2
0 6
```
Output:
```
2
3
-1
```
