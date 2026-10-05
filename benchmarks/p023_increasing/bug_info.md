# Bug info (harness)

- **Loại:** logic — multi-test đọc thiếu input (thoát sớm khi đang đọc), các test sau đọc lệch
- **Dòng:** 11 — `return false;` trong vòng đọc của `allDistinct`; các số còn lại của test hiện tại không được đọc
- **Test tối thiểu:** `2` / `3` / `1 1 3` / `2` / `1 2` → buggy `NO NO`, đúng `NO YES` (test 2 đọc n = 3 từ số thừa `3`)
- **Sample còn pass không:** có — sample có test `1 1 1 1` thoát sớm nhưng phần đọc lệch tình cờ vẫn ra `YES YES` giống đáp án
- **Nguyên nhân:** khi gặp phần tử trùng phải vẫn đọc hết n số (hoặc đọc cả mảng trước rồi mới kiểm tra). Chỉ lộ khi một test không phải test cuối có số trùng trước phần tử cuối và phần đọc lệch làm đổi đáp án các test sau.
- **Bộ sinh truyền thống:** có bắt — 3/43 ca (2 ca random nhỏ nhiều test có số trùng, 1 ca random lớn dạng `1 10^9 1 10^9 …` với 2 test)
