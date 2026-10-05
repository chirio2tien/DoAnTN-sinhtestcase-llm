# Bug info (harness)

- **Loại:** logic — multi-test không reset trạng thái (biến toàn cục `current`)
- **Dòng:** 6 (`char current = 0;` chỉ khởi tạo một lần) và 8–12 (`startLog()` chỉ xóa `seen[]`, thiếu `current = 0;`)
- **Test tối thiểu:** `2` / `1` / `A` / `3` / `ABA` → buggy `YES YES`, đúng `YES NO`
- **Sample còn pass không:** có — trong sample không test nào bắt đầu bằng đúng chữ mà test trước kết thúc
- **Nguyên nhân:** ở test sau, chữ đầu trùng `current` cũ nên `switchTo` trả `true` mà không đánh dấu `seen`; lần quay lại chữ đó về sau không bị bắt.
- **Bộ sinh truyền thống:** không bắt — test random nhiều test con hiếm khi thỏa đồng thời: test trước kết thúc bằng X, test sau bắt đầu bằng X, quay lại X và không vi phạm chữ nào khác.
