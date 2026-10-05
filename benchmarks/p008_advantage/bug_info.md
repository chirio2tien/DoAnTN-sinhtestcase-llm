# Bug info (harness)

- **Loại:** logic — xử lý hòa (tie) sai khi giá trị lớn nhất lặp lại
- **Dòng:** 19 — `} else if (x > second && x < best) {` trong `topTwo`; đúng phải là `} else if (x > second) {`
- **Test tối thiểu:** `1` / `3` / `5 5 3` → buggy `2 2 -2`, đúng `0 0 -2`
- **Sample còn pass không:** có — sample toàn bằng nhau (`4 4 4 4`) đã bị nhánh `allEqual` chặn trước, các sample khác có max duy nhất
- **Nguyên nhân:** nhánh đặc biệt `allEqual` che triệu chứng của sample; khi max lặp lại nhưng mảng không toàn bằng nhau, `second` bỏ qua bản sao của max.
- **Bộ sinh truyền thống:** có bắt — special/BVA dạng xen kẽ min/max (`1 30 1 30 …`).
