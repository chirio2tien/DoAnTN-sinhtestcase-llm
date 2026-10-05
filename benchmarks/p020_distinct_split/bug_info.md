# Bug info (harness)

- **Loại:** tle — đúng nhưng O(n²): đếm lại số chữ khác nhau của hậu tố ở mỗi vị trí cắt
- **Dòng:** 27 — `int right = distinctIn(s, cut, n);` trong vòng lặp của `bestSplit`
- **Test tối thiểu:** `1` / `200000` / `abab…ab` (n = 2·10^5) → ≈ 2·10^10 bước (đo được ≈ 16 s), reference ≈ 0.005 s
- **Sample còn pass không:** còn — sample dài tối đa 10 ký tự
- **Nguyên nhân:** tiền tố đã cập nhật tăng dần nhưng hậu tố thì không; cần mảng `suffix[i]` (số chữ khác nhau của s[i..n-1]) tính trước từ phải sang trái
- **Bộ sinh truyền thống:** có bắt — ca biên/adversarial n = 199999, 200000 (`aaaa…`, palindrome) và ca random dài đều vượt 2 giây
