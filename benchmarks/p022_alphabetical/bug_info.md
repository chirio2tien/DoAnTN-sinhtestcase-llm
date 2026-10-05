# Bug info (harness)

- **Loại:** logic — kiểm tra "dùng đúng n chữ cái đầu" thiếu điều kiện mỗi chữ xuất hiện một lần
- **Dòng:** 23 — `return top - 'a' + 1 == (int)s.size();` trong `usesFirstLetters`; chỉ so chữ lớn nhất với độ dài
- **Test tối thiểu:** `1` / `cac` → buggy `YES`, đúng `NO`
- **Sample còn pass không:** có — các sample NO đều bị loại bởi chữ đầu khác 'a', chữ lớn nhất sai hoặc không có dạng thung lũng
- **Nguyên nhân:** `isValley` (giảm ngặt tới 'a' rồi tăng ngặt) chặn trùng lặp trong cùng một phía nhưng không chặn cùng một chữ nằm ở hai phía của 'a'; khi đó một chữ khác bị thiếu mà chữ lớn nhất vẫn bằng 'a' + n - 1. Nhánh sai chỉ đi tới khi đồng thời: có 'a', chữ lớn nhất đúng bằng 'a' + n - 1, có dạng thung lũng và có chữ trùng.
- **Bộ sinh truyền thống:** không bắt — xâu random/biên (`aaa…`, `azaz…`, palindrome tăng-rồi-giảm) gần như không bao giờ có dạng thung lũng quanh 'a' với chữ lặp hai phía
