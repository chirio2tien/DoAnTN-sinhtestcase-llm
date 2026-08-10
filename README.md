# DoAnTN — Sinh testcase biên và phát hiện lỗi logic bằng LLM kết hợp phân tích tĩnh

Đồ án tốt nghiệp — Trường Đại học Thủ Dầu Một, Viện Công nghệ số.

- **Sinh viên:** Phan Trọng Tiến — 2224801030035 — D22KTPM03
- **GVHD:** ThS. Trần Hữu Duật

## Đề tài làm gì

Hệ thống kiểm thử tự động cho mã nguồn C/C++ (định hướng mở rộng Python), gồm 2 trọng tâm:

1. **Sinh testcase giá trị biên hướng độ phủ nhánh — bằng thuật toán, không dùng LLM.**
   Phân tích tĩnh (Clang) trích hằng số/ngưỡng so sánh từ AST để sinh giá trị biên;
   generator ngẫu nhiên có ràng buộc với tham số điều chỉnh được; thuật toán tìm kiếm
   điều chỉnh tham số hướng tới các nhánh CFG chưa được bao phủ (đo bằng llvm-cov).
   Chạy cục bộ 100%, miễn phí, tái lập được.
2. **Phát hiện lỗi và giải thích nguyên nhân.** Lỗi bộ nhớ/vượt biên bắt bằng
   AddressSanitizer trong sandbox Docker; lỗi logic xác nhận bằng differential testing
   với bản cài đặt tham chiếu. **LLM là lớp kiểm tra cuối cùng**: nhận bug đã được
   xác nhận (testcase tái hiện + diff kết quả + stack trace) và giải thích cho người dùng
   lỗi ở dòng nào, nguyên nhân gốc là gì, tại sao input này kích hoạt lỗi, gợi ý sửa —
   kèm khả năng hỏi đáp tiếp.

**Nguyên tắc phân vai:** LLM không sinh testcase, không phán quyết có lỗi hay không —
mọi bug đều có bằng chứng thực thi. LLM chỉ diễn giải bằng chứng đó thành lời giải thích
cho con người, nên ảo giác của LLM không ảnh hưởng tính đúng của hệ thống.

## Kiến trúc pipeline

```
Code cần test ──> [static_analysis] Clang: AST/CFG, hằng số/ngưỡng, map độ phủ llvm-cov
                        │
                        v
                  [generator] Boundary values + generator ràng buộc
                        │   ^ tìm kiếm hướng độ phủ (thuật toán, chạy cục bộ)
                        v   │
                  [sandbox] Docker: biên dịch + ASan + chạy + đo độ phủ
                        │
                        v
                  [oracle] Differential testing với reference.cpp
                        │  bug + testcase + diff + trace
                        v
                  [explainer] LLM: nguyên nhân gốc, dòng lỗi, gợi ý sửa, hỏi đáp
                        │
                        v
                  [report] Báo cáo lỗi + CSV số liệu thực nghiệm
```

## Cấu trúc thư mục

| Thư mục | Vai trò | Tuần thực hiện |
|---|---|---|
| `src/sandbox/` | Biên dịch, chạy trong Docker, đo độ phủ | Tuần 1–2 |
| `src/generator/` | Boundary values + generator ràng buộc + tìm kiếm hướng độ phủ | Tuần 3–4, 8–10 |
| `src/oracle/` | Differential testing, phân loại lỗi | Tuần 3–4 |
| `src/static_analysis/` | AST/CFG, trích hằng số/ngưỡng, map độ phủ vào CFG | Tuần 5–7 |
| `src/explainer/` | LLM giải thích lỗi + hỏi đáp | Tuần 11–12 |
| `src/report/` | Xuất báo cáo lỗi + CSV số liệu | Tuần 11–12 |
| `src/orchestrator.py` | Điều phối pipeline | Tuần 3–4 |
| `benchmarks/` | 20–30 bài: buggy.cpp + reference.cpp + constraints + bug_info | Tuần 1–2 |
| `experiments/` | Cấu hình + kết quả thực nghiệm đối chứng | Tuần 13–14 |
| `scripts/` | Điểm vào chạy pipeline | — |
| `ui/` | Giao diện web (prototype tĩnh, mock data — sẽ nối FastAPI) | Tuần 3–4 |
| `docs/` | Đề cương, ghi chú nghiên cứu | — |

## Cách chạy (sẽ hoàn thiện dần theo lộ trình)

```bash
# 1. Cài đặt
pip install -r requirements.txt
cp .env.example .env        # điền DEEPSEEK_API_KEY (chỉ dùng cho lớp giải thích)

# 2. Build môi trường sandbox
docker build -t doantn-sandbox docker/

# 3. Chạy pipeline trên 1 bài benchmark
python scripts/run_one.py benchmarks/p001_example

# 4. Chạy toàn bộ thực nghiệm đối chứng
python scripts/run_experiments.py
```

## Lộ trình 16 tuần (các cổng kiểm tra)

- **Gate 1 (T2):** chạy 1 bài in ra độ phủ nhánh; chốt danh sách benchmark
- **Gate 2 (T4):** walking skeleton end-to-end tìm được 1 bug cấy sẵn tự động
- **Gate 3 (T7):** boundary values từ AST kích hoạt nhánh mà random thuần không tới (>=5 bài)
- **Gate 4 (T10):** độ phủ tăng theo vòng lặp trên >=10 bài, toàn bộ chạy cục bộ
- **Gate 5 (T12):** LLM chỉ đúng dòng lỗi >=70%, đúng loại nguyên nhân >=60% trên lỗi cấy sẵn
- **Gate 6 (T14):** hệ thống hơn random testing >=10% độ phủ; đủ 3 nhóm số liệu
- **Gate 7 (T16):** quyển báo cáo được GVHD duyệt