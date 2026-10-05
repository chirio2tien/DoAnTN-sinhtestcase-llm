# Bug info (harness)

- **Loại:** logic — biên vòng lặp (thiếu cách tách head = 4, tức xóa trọn phần đuôi)
- **Dòng:** 26 — `for (int head = 0; head < 4; head++)` trong `canMakeYear`; đúng phải là `head <= 4`
- **Test tối thiểu:** `1` / `5` / `20201` → buggy `NO`, đúng `YES`
- **Sample còn pass không:** có — sample `2020` (n = 4) đã được nhánh `s == YEAR` xử lý, các sample YES khác dùng head = 0 hoặc 2
- **Nguyên nhân:** chỉ sai khi xâu bắt đầu bằng `2020`, dài hơn 4 và không tách được theo head = 0..3.
- **Bộ sinh truyền thống:** không bắt — chuỗi chữ số random gần như không bao giờ bắt đầu bằng `2020`.
