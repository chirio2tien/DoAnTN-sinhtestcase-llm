# Bug info (harness)

- **Loại:** ub / division-by-zero
- **Dòng:** `return n / w;` khi `w = n - a - b == 0` (tức a + b == n)
- **Test tối thiểu:** `5 2 3` → w = 0 → chia cho 0
- **Sample còn pass không:** còn — các sample có a + b < n
- **Nguyên nhân:** thiếu nhánh xử lý khi không có ai thích nước; chỉ lộ ở tổ hợp a+b==n
