# Thực nghiệm (Tuần 13–14)

3 nhóm số liệu, mỗi cấu hình lặp 5 lần trên toàn benchmark:

1. **Độ phủ nhánh:** hệ thống đầy đủ vs random thuần (cùng ngân sách số test/thời gian).
   Mục tiêu Gate 6: hơn random >= 10%.
2. **Phát hiện bug:** % lỗi cấy sẵn tìm được, time-to-first-bug.
3. **Chất lượng giải thích của LLM:** % chỉ đúng dòng lỗi (>=70%), % đúng loại
   nguyên nhân (>=60%) — chấm tự động bằng bug_info.md của từng bài.

Kết quả ghi vào `results/` (đã gitignore); bảng tổng hợp cuối cùng commit dạng CSV/markdown.