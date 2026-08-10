# Đề cương báo cáo tốt nghiệp (bản chỉnh sửa)

## 1. Thông tin sinh viên

- Họ và tên: Phan Trọng Tiến — MSSV: 2224801030035
- Lớp: D22KTPM03 — Khóa: 2022–2027
- GVHD: ThS. Trần Hữu Duật

## 2. Tên đề tài

Nghiên cứu và xây dựng hệ thống kiểm thử phần mềm tự động: sinh testcase biên
và phát hiện lỗi logic bằng Mô hình Ngôn ngữ Lớn kết hợp phân tích tĩnh.

## 3. Mục tiêu nghiên cứu

**Mục tiêu tổng quát:** Xây dựng hệ thống kiểm thử tự động cho mã nguồn C/C++:
sinh testcase giá trị biên bằng thuật toán (phân tích tĩnh + tìm kiếm hướng độ phủ),
phát hiện lỗi vượt biên/bộ nhớ và lỗi logic bằng bằng chứng thực thi, và dùng LLM
làm lớp cuối giải thích nguyên nhân lỗi cho người dùng.

**Mục tiêu cụ thể:**

- **MT1 — Phân tích tĩnh:** Module trích AST/CFG từ mã nguồn C/C++ bằng Clang/LLVM;
  trích hằng số và ngưỡng so sánh làm nguồn sinh giá trị biên; map độ phủ llvm-cov
  vào CFG để xác định nhánh chưa được bao phủ.
- **MT2 — Sinh testcase bằng thuật toán:** Generator ngẫu nhiên có ràng buộc kết hợp
  boundary value analysis; thuật toán tìm kiếm điều chỉnh tham số generator hướng tới
  nhánh chưa phủ, giới hạn K_max vòng lặp mỗi nhánh. Chạy cục bộ, không dùng LLM.
- **MT3 — Phát hiện lỗi và giải thích:** Lỗi bộ nhớ/vượt biên bắt bằng AddressSanitizer
  trong sandbox Docker; lỗi logic xác nhận bằng differential testing với bản tham chiếu.
  LLM nhận bug đã xác nhận (testcase, diff, trace) và giải thích: dòng lỗi, nguyên nhân
  gốc, gợi ý sửa, kèm hỏi đáp.
- **MT4 — Thực nghiệm:** Trên 20–30 chương trình C/C++ benchmark: độ phủ nhánh cao hơn
  random testing tối thiểu 10% cùng ngân sách; phát hiện đúng các lỗi cấy sẵn; LLM chỉ
  đúng dòng lỗi >=70% và đúng loại nguyên nhân >=60% (chấm tự động bằng đáp án cấy sẵn).

## 4. Nội dung, phạm vi nghiên cứu

### 4.1. Nội dung nghiên cứu (2 trọng tâm)

**Trọng tâm 1 — Sinh testcase giá trị biên hướng độ phủ nhánh (thuật toán thuần):**
Phân tích tĩnh chuyển mã nguồn thành AST/CFG, trích hằng số/ngưỡng so sánh và ràng buộc
input; hệ thống sinh giá trị biên quanh các ngưỡng đó và dùng generator ngẫu nhiên có
ràng buộc với tham số điều chỉnh được; thuật toán tìm kiếm đối chiếu độ phủ llvm-cov với
CFG để điều chỉnh tham số hướng tới các nhánh chưa được bao phủ.

**Trọng tâm 2 — Phát hiện lỗi và giải thích nguyên nhân:** Testcase thực thi trong
sandbox Docker có giới hạn tài nguyên; lỗi vượt biên/bộ nhớ ghi nhận qua AddressSanitizer;
lỗi logic xác nhận bằng kiểm thử đối chứng với bản cài đặt tham chiếu. Bug đã xác nhận
được chuyển cho LLM cùng toàn bộ bằng chứng để sinh giải thích nguyên nhân gốc và trả lời
câu hỏi của người dùng; LLM không tham gia sinh test hay phán quyết lỗi nên ảo giác của
mô hình không ảnh hưởng tính đúng của hệ thống.

### 4.2. Phạm vi nghiên cứu

- Ngôn ngữ: C/C++; kiểm thử mức đơn vị (hàm/module thuật toán, cấu trúc dữ liệu).
- Dữ liệu: 20–30 chương trình công khai (dạng Codeforces/LeetCode) có cấy lỗi kèm đáp án.
- Không gồm: GUI, mạng, đa tiến trình, lỗi hiệu năng/TLE, chứng minh toán học hội tụ.

## 5. Phương pháp nghiên cứu / Công nghệ dự kiến

### 5.1. Phương pháp

- Khảo sát công trình về kiểm thử hướng độ phủ, boundary value analysis, và LLM cho
  fault localization.
- Thực nghiệm đối chứng: đo độ phủ nhánh, số lỗi phát hiện, time-to-first-bug so với
  random testing; mỗi cấu hình lặp 5 lần. Chất lượng giải thích của LLM chấm tự động
  bằng đáp án lỗi cấy sẵn.

### 5.2. Công nghệ

- LLVM/Clang + llvm-cov (AST/CFG, độ phủ nhánh); AddressSanitizer.
- LLM qua API (DeepSeek hoặc tương đương) — chỉ cho lớp giải thích lỗi, chi phí ≈ 0
  vì chỉ gọi khi có bug.
- Docker sandbox (giới hạn CPU/RAM/thời gian); Python điều phối.

## 6. Sản phẩm dự kiến

- Quyển báo cáo đồ án tốt nghiệp.
- Công cụ kiểm thử tự động: nhận code C/C++ → sinh testcase biên → phát hiện lỗi →
  giải thích nguyên nhân bằng LLM, kèm testcase tái hiện.
- Báo cáo thực nghiệm + bộ benchmark có đáp án lỗi, tái lập được.