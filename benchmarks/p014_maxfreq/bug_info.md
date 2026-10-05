# Bug info (harness)

- **Loại:** memory / stack-buffer-overflow (ghi/đọc ngoài mảng cục bộ)
- **Dòng:** `int cnt[100]` chỉ có chỉ số 0..99, nhưng `a[i]` có thể bằng 100 → `cnt[100]`
- **Test tối thiểu:** `1` / `100` → truy cập `cnt[100]` ngoài mảng
- **Sample còn pass không:** còn — các sample chỉ có giá trị ≤ 3
- **Nguyên nhân:** mảng đếm phải cỡ 101 (hoặc index hóa theo giá trị lớn nhất)
