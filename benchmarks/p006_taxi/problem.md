# 158B — Taxi

After a school trip, n groups of friends want to get home by taxi. The i-th group
consists of s_i children (1 ≤ s_i ≤ 4). One taxi carries at most four passengers and
may take several groups at once, but the members of a group refuse to be split
between different cars. Find the minimum number of taxis needed so that every child
gets a ride.

## Input
The first line contains one integer n (1 ≤ n ≤ 10^5) — the number of groups.
The second line contains n integers s_1, s_2, …, s_n (1 ≤ s_i ≤ 4) — the group sizes.

## Output
Print one integer — the minimum number of taxis.

## Samples
### Sample 1
Input:
```
5
1 2 4 3 3
```
Output:
```
4
```

### Sample 2
Input:
```
8
2 3 4 4 2 1 3 1
```
Output:
```
5
```
