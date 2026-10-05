# 230B — T-primes

A positive integer is called a T-prime if it has exactly three distinct positive
divisors. For instance 4 is a T-prime (its divisors are 1, 2 and 4), while 5 has only
two divisors and 6 has four, so neither of them is a T-prime.

You are given n positive integers. For every one of them decide whether it is a T-prime.

Time limit: 2 seconds.

## Input
The first line contains an integer n (1 ≤ n ≤ 10^5). The second line contains n
integers x_1, …, x_n (1 ≤ x_i ≤ 10^12).

## Output
Print n lines. The i-th line must be YES if x_i is a T-prime and NO otherwise.

## Samples
### Sample 1
Input:
```
3
4 5 6
```
Output:
```
YES
NO
NO
```
