# Original (CF-style) — Stack Reduction

Cho một dãy a gồm n số nguyên. Duyệt dãy từ trái sang phải và dùng một ngăn xếp:
với mỗi phần tử, nếu nó bằng phần tử đang ở đỉnh ngăn xếp thì bỏ phần tử đỉnh ra
(hai phần tử triệt tiêu nhau); ngược lại thì đẩy phần tử hiện tại vào ngăn xếp.

Hãy in ra số phần tử còn lại trong ngăn xếp sau khi duyệt hết dãy.

## Input
Dòng đầu chứa số nguyên n (1 ≤ n ≤ 40).
Dòng thứ hai chứa n số nguyên a_1, …, a_n (1 ≤ a_i ≤ 100).

## Output
In ra một số nguyên: số phần tử còn lại trong ngăn xếp.

## Samples
### Sample 1
Input:
```
3
1 2 2
```
Output:
```
1
```

### Sample 2
Input:
```
4
5 5 3 3
```
Output:
```
0
```
