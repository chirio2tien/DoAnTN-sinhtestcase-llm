# Bug info (harness)

- **Loại:** logic — copy-paste sai biến trong nhánh lồng thứ ba của `canPickOddSum`
- **Dòng:** 27 — `return p.odd % 2 == 1;` trong nhánh `p.even == 0`; đúng phải là `return m % 2 == 1;`
- **Test tối thiểu:** `1` / `2 1` / `1 1` → buggy `No`, đúng `Yes`
- **Sample còn pass không:** có — sample không có test nào toàn số lẻ với m < n
- **Nguyên nhân:** khi mảng toàn số lẻ thì tổng m phần tử lẻ ⇔ m lẻ; code dùng số lượng phần tử lẻ của cả mảng (chỉ đúng khi m == n).
- **Bộ sinh truyền thống:** có bắt — test lớn dạng mảng toàn một giá trị lẻ (`1\n2 1\n979 979`).
