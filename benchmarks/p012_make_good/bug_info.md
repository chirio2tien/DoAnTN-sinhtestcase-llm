# Bug info (harness)

- **Loại:** logic — so sánh ngặt/không ngặt sai trong hàm phụ (main → prefixToErase → climbTail)
- **Dòng:** 6 — `while (pos > 0 && a[pos - 1] > a[pos])` trong `climbTail`; đúng phải là `>=`
- **Test tối thiểu:** `1` / `4` / `3 2 2 1` → buggy `1`, đúng `0`
- **Sample còn pass không:** có — sample `1 1 1` có phần bằng nhau nhưng không có phần tử lớn hơn phía trước nên kết quả trùng
- **Nguyên nhân:** chỉ sai khi trong đoạn đuôi (không tăng) có hai phần tử kề bằng nhau và bên trái chỗ đó còn phần tử lớn hơn hẳn.
- **Bộ sinh truyền thống:** không bắt — mảng random hiếm có cặp kề bằng nhau đúng vị trí; mảng toàn bằng nhau hoặc tăng/giảm ngặt cho kết quả trùng.
