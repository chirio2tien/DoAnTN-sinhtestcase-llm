# 1520A — Do Not Be Distracted!

Polycarp has to solve 26 tasks, labelled by the uppercase Latin letters A..Z. He works
for n days and spends each whole day on exactly one task. The teacher asked him to
follow one rule: once he switches away from a task, he must never return to it.
Polycarp wrote down the task of each day as a string of n letters. Check whether the
log could have been produced while following the rule.

For example, the logs DDBBCCCBBEZ and ABA break the rule (a task is resumed after
switching away), while FFGZZZY, Z and AB are fine.

## Input
The first line contains t (1 ≤ t ≤ 1000) — the number of test cases.
Each test case consists of two lines. The first line contains n (1 ≤ n ≤ 50).
The second line contains a string of n uppercase Latin letters — the log.

## Output
For each test case print YES if the rule was followed, otherwise print NO.

## Samples
### Sample 1
Input:
```
5
3
ABA
11
DDBBCCCBBEZ
7
FFGZZZY
1
Z
2
AB
```
Output:
```
NO
NO
YES
YES
YES
```
