# DoAnTN — Kiểm thử code + đề Codeforces (không cần đáp án)

Đồ án tốt nghiệp: sinh test case tự động cho bài Codeforces bằng LLM + oracle nội bộ,
chấm kiểu ICPC Judge. Xem [README.md](README.md) để biết pipeline và cấu trúc thư mục đầy đủ.

**Mục tiêu định hướng:** giải pháp LLM *hỗ trợ sinh viên học thuật toán* trong thời kỳ AI đang làm thay đổi
lập trình thi đấu — hệ thống không giải hộ mà chỉ ra input chứng minh code sai, dòng lỗi và giải thích/hỏi đáp
để người học tự sửa. Mọi quyết định thiết kế, thực nghiệm và cách viết báo cáo bám theo mục tiêu này.

**Trước mỗi yêu cầu mới của người dùng**: dùng skill `.claude/skills/nhac-lai-y`, nhắc lại ý họ theo cách mình hiểu
(muốn gì, phạm vi, xong khi nào, giả định), rồi dừng chờ người dùng xác nhận; chưa xác nhận thì không sửa, tạo hay
commit gì.

**Viết tài liệu Markdown** (`docs/`, README, chương báo cáo): dùng skill `.claude/skills/viet-tai-lieu` — câu cụ thể,
số liệu truy được nguồn, tránh dấu hiệu văn bản máy sinh, rà bằng lệnh grep trong skill trước khi commit.

## Ngữ cảnh repo: dùng Graft trước khi đọc mã

Repo được lập chỉ mục bằng [Graft](https://github.com/trailhq/Graft) (skill `.claude/skills/graft`, hook trong
`.claude/settings.json`, MCP trong `.mcp.json`). Trước khi grep hay mở file nguồn, lấy ngữ cảnh từ đồ thị:
`graft ask "<câu hỏi>" --source`, `graft skeleton <file>`, `graft callers <symbol>`, `graft grep "<chuỗi>"`.
Chỉ mở file tại đúng `file:dòng` Graft chỉ ra — không đọc lại cả file. Máy mới: `npm i -g @nanonets/graft`
rồi `graft build` (thư mục `graft/` là cache cục bộ, không commit; telemetry: `graft telemetry disable`).

## Karpathy behavioral guidelines

Nguyên tắc hành vi để giảm lỗi thường gặp khi code bằng LLM. Áp dụng khi viết, review,
hoặc refactor code trong dự án này.

**Tradeoff:** Các nguyên tắc này thiên về thận trọng hơn tốc độ. Với việc nhỏ, dùng phán đoán.

### 1. Suy nghĩ trước khi code

Đừng giả định. Đừng giấu sự mơ hồ. Nêu rõ đánh đổi.

- Nêu rõ giả định trước khi implement. Nếu không chắc, hỏi.
- Nếu có nhiều cách hiểu, trình bày ra — đừng tự chọn âm thầm.
- Nếu có cách đơn giản hơn, nói ra. Phản biện khi cần.
- Nếu điều gì không rõ, dừng lại, nêu rõ điểm khó hiểu, rồi hỏi.

### 2. Đơn giản là trên hết

Code tối thiểu để giải quyết vấn đề. Không thêm gì mang tính suy đoán.

- Không thêm tính năng ngoài yêu cầu.
- Không tạo abstraction cho code dùng một lần.
- Không thêm "linh hoạt"/"cấu hình" chưa ai yêu cầu.
- Không xử lý lỗi cho tình huống không thể xảy ra.
- Nếu viết 200 dòng mà có thể rút còn 50, hãy viết lại.

Tự hỏi: "Một senior engineer có thấy cái này rườm rà không?" Nếu có, đơn giản hóa.

### 3. Thay đổi phẫu thuật (surgical)

Chỉ động vào phần bắt buộc phải sửa. Chỉ dọn dẹp phần mình gây ra.

- Không "cải thiện" code/comment/format xung quanh không liên quan.
- Không refactor thứ chưa hỏng.
- Giữ đúng style hiện có, kể cả khi bạn thích cách khác.
- Nếu thấy dead code không liên quan, nêu ra — đừng tự xóa.

Khi thay đổi tạo ra phần thừa:
- Xóa import/biến/hàm mà chính thay đổi của bạn làm chúng không còn dùng.
- Không xóa dead code có từ trước trừ khi được yêu cầu.

Kiểm tra: mỗi dòng thay đổi phải truy được về đúng yêu cầu của người dùng.

### 4. Thực thi theo mục tiêu rõ ràng

Định nghĩa tiêu chí thành công. Lặp lại tới khi verify được.

Chuyển task thành mục tiêu kiểm chứng được:
- "Thêm validation" → "Viết test cho input không hợp lệ, rồi làm nó pass"
- "Sửa bug" → "Viết test tái hiện bug, rồi làm nó pass"
- "Refactor X" → "Đảm bảo test pass trước và sau"

Với task nhiều bước, nêu kế hoạch ngắn gọn:
```
1. [Bước] → verify: [cách kiểm tra]
2. [Bước] → verify: [cách kiểm tra]
3. [Bước] → verify: [cách kiểm tra]
```

Tiêu chí thành công rõ ràng giúp làm việc độc lập, ít cần hỏi lại. Tiêu chí mơ hồ
("làm cho nó chạy") sẽ đòi hỏi hỏi lại liên tục.

---

**Các nguyên tắc này hiệu quả khi:** diff có ít thay đổi không cần thiết hơn, ít phải
viết lại do rườm rà, và câu hỏi làm rõ xuất hiện trước khi implement thay vì sau khi
đã sai.
