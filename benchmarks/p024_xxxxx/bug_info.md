# Bug info (harness)

- **Loại:** logic — off-by-one trong phương án bỏ hậu tố
- **Dòng:** 32 — `int dropBack = r + 1;` trong `longestGood`; giữ a[0..r-1] thì độ dài là `r`, không phải `r + 1`
- **Test tối thiểu:** `1` / `3 3` / `3 1 2` → buggy `3`, đúng `2` (buggy còn in n dù tổng chia hết cho m)
- **Sample còn pass không:** có — sample 1 có l = 0, r = 1 nên max(n - 1 - l, r + 1) = max(2, 2) vẫn đúng; hai sample còn lại không vào nhánh này
- **Nguyên nhân:** nhánh lồng: tổng chia hết cho m → có phần tử không chia hết (l ≠ -1) → phương án bỏ hậu tố thắng (r ≥ n - 1 - l). Chỉ khi đi đủ ba tầng điều kiện mới lộ.
- **Bộ sinh truyền thống:** có bắt — 2/33 ca (ca random nhỏ toàn `5` với m = 3, n = 30; một ca random lớn)
