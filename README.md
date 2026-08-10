# DoAnTN — Sinh testcase biên và phát hiện lỗi logic (code + đề CF, không cần đáp án)

Đồ án tốt nghiệp — Trường Đại học Thủ Dầu Một, Viện Công nghệ số.

- **Sinh viên:** Phan Trọng Tiến — 2224801030035 — D22KTPM03
- **GVHD:** ThS. Trần Hữu Duật

## Đề tài làm gì

Hệ thống kiểm thử tự động cho mã nguồn C/C++ (và Python), đầu vào chỉ gồm:

1. **Code của người dùng** — bản đang bị WA/TLE/RE.
2. **Đề bài Codeforces** — URL tự tải hoặc dán tay.

**Không yêu cầu đáp án chuẩn.** Nếu người dùng đã có đáp án thì gần như không cần hệ thống này.

### Hai trọng tâm

1. **Sinh testcase giá trị biên hướng độ phủ nhánh — bằng thuật toán, không dùng LLM.**
   Phân tích tĩnh (Clang) trích hằng số/ngưỡng từ AST; generator ràng buộc;
   tìm kiếm hướng tới nhánh CFG chưa phủ (llvm-cov). Chạy cục bộ 100%.
2. **Phát hiện lỗi và giải thích.** Hệ thống tự sinh **brute-force (“code trâu”)** từ đề
   làm oracle (phải pass sample test mới được tin); ASan bắt lỗi bộ nhớ;
   **LLM là lớp cuối**: giải thích nguyên nhân + hỏi đáp.

## Kiến trúc pipeline (v3)

```
Đề CF (URL/dán) ──> [problem_ingest] statement + samples + constraints.yaml
                          │
                          v
                    [solver] LLM sinh brute-force → verify sample → cross-check
                          │  (fail hết → chế độ suy giảm: chỉ sample + crash)
Code người dùng ──> [static_analysis] AST/CFG, hằng số/ngưỡng
                          │
                          v
                    [generator] Boundary + ràng buộc + hướng độ phủ
                          │   test nhỏ (diff) / test lớn (crash)
                          v
                    [sandbox] Docker: biên dịch + ASan + llvm-cov
                          │
                          v
                    [oracle] Diff user vs brute-force (đã verify)
                          │
                          v
                    [explainer] LLM: nguyên nhân, dòng lỗi, hỏi đáp
```

## Cấu trúc thư mục

| Thư mục | Vai trò | Tuần |
|---|---|---|
| `src/problem_ingest/` | Tải/parse đề CF + trích ràng buộc | 1–2 |
| `src/solver/` | Sinh + verify brute-force làm oracle | 3–6 |
| `src/sandbox/` | Docker, ASan, llvm-cov | 1–2 |
| `src/generator/` | Boundary + hướng độ phủ | 3–4, 9–10 |
| `src/oracle/` | Diff với brute-force, phân loại lỗi | 3–4 |
| `src/static_analysis/` | AST/CFG | 6–8 |
| `src/explainer/` | LLM giải thích + hỏi đáp | 11–12 |
| `benchmarks/` | Đề + submission sai (+ reference chỉ để chấm oracle) | 1–2 |
| `ui/` | Prototype hacker + CFG 3D (mock) | — |

## Cách xem UI demo

```bash
cd ui
python -m http.server 8765
# mở http://localhost:8765/index.html
```

## Cách chạy pipeline (sẽ hoàn thiện dần)

```bash
pip install -r requirements.txt
cp .env.example .env        # DEEPSEEK_API_KEY (solver + explainer)
docker build -t doantn-sandbox docker/
python scripts/run_one.py benchmarks/p001_example
```

## Lộ trình / cổng kiểm tra (v3)

- **Gate 1 (T2):** parse đúng đề+sample >=90% bài thử; in độ phủ nhánh
- **Gate 2 (T4):** walking skeleton tìm được 1 bug, không cần đáp án người dùng
- **Gate 3 (T6):** tạo được oracle vượt sample >=80% trên benchmark
- **Gate 4 (T8):** boundary từ AST kích hoạt nhánh random không tới (>=5 bài)
- **Gate 5 (T10):** độ phủ tăng theo vòng lặp (>=10 bài)
- **Gate 6 (T12):** LLM chỉ đúng dòng >=70%, đúng nguyên nhân >=60%
- **Gate 7 (T14):** oracle accuracy >=85%; hơn random >=10% độ phủ
- **Gate 8 (T16):** quyển + slide được GVHD duyệt