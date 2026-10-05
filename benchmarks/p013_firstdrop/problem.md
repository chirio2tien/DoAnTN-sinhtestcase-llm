# Original (CF-style) — First Drop

Bạn có một dãy a gồm n số nguyên. Một "điểm tụt" là vị trí i (1 ≤ i < n) sao cho
a_i lớn hơn phần tử ngay sau nó, tức a_i > a_{i+1}.

Hãy in ra vị trí (đánh số từ 1) của điểm tụt đầu tiên. Nếu dãy không có điểm tụt nào
(dãy không giảm từ trái sang phải) thì in ra 0.

## Input
Dòng đầu chứa số nguyên n (1 ≤ n ≤ 1000).
Dòng thứ hai chứa n số nguyên a_1, a_2, …, a_n (1 ≤ a_i ≤ 1000).

## Output
In ra một số nguyên: vị trí điểm tụt đầu tiên, hoặc 0 nếu không có.

## Samples
### Sample 1
Input:
```
4
1 3 2 5
```
Output:
```
2
```

### Sample 2
Input:
```
3
5 4 3
```
Output:
```
1
```
