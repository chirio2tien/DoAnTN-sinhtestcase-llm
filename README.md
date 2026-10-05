# DoAnTN — Kiểm thử code + đề Codeforces (không cần đáp án)

Đồ án tốt nghiệp — ĐH Thủ Dầu Một, Viện Công nghệ số.

- **Sinh viên:** Phan Trọng Tiến — 2224801030035 — D22KTPM03
- **GVHD:** ThS. Trần Hữu Duật

## Ý tưởng (v4) — hệ thống kiểu ICPC Judge

Người dùng chỉ đưa **code** + **đề CF**. Hệ thống chấm như cuộc thi:

1. **Compile** (`clang++ -O2 -std=c++17`) → CE nếu lỗi cú pháp.
2. Sinh test (BVA/random/special) + **oracle nội bộ** (brute verify sample) → chấm từng test: AC/WA/RE/TLE/MLE.
3. **Protocol** từng test + scorecard chuyên gia ICPC; LLM giải thích khi có bug.
4. Chỉ khi **~100%** hoặc **“Cần gợi ý”** mới mở đáp án.

## Stack sinh test (ICPC / stress-test)

| Tier | Thuật toán | Vai trò |
|------|------------|---------|
| S | Constraint random, BVA, special cases | Sinh input hợp lệ + biên + adversarial |
| S | Diff vs brute (test nhỏ), ASan (test lớn), minimize | Phát hiện & thu nhỏ bug |
| A | Coverage-guided + Clang AST/CFG | Tăng độ phủ / biên thông minh |
| A | LLM bù khoảng trống (`src/generator/llm_branch.py`) | Chỉ sinh input cho khoảng trống ĐO ĐƯỢC mà thuật toán để lại (nhánh, biên, TLE, hộp đen): prompt rút gọn, ≤K_max vòng/mục tiêu |
| — | LLM | Explainer + sinh brute oracle |

## LLM bù khoảng trống & độ phủ biên

Thuật toán (BVA/random/special) sinh phần lớn test; LLM chỉ được hỏi cho khoảng trống còn lại, theo thứ tự
(`DOANTN_LLM_OBJECTIVES`, mặc định cả bốn; `DOANTN_KMAX` lượt / mục tiêu):

1. **branch** — phía nhánh chưa phủ (llvm-cov).
2. **boundary** — "testcase biên": so sánh `L op R` giữa hai số đã chạy tới mà chưa từng có `L == R`, phép
   chia/lấy dư chưa từng có số chia `0`. Đo bằng `src/static_analysis/boundary.py` (viết lại mã bằng
   libclang, bản đo biên dịch riêng, không dùng chấm). **Độ phủ biên** được đo cho mọi cấu hình, kể cả khi
   tắt LLM (`result["boundary"]`).
3. **perf** — chưa có TLE: LLM viết chương trình Python sinh input xấu nhất cho dòng nóng nhất; đạt khi quá TL.
4. **spec** — hộp đen từ đề: ≤ 5 input hiểm (rò trạng thái giữa test, min/max, bằng nhau, chữ lặp…).

Kết quả theo loại: `result["llm_branch"]["objectives"]`; lỗi do input LLM có `first_bug.stage` = `llm_<loại>`.
Chi tiết và cấu hình thực nghiệm (TL-branch, TL-boundary, TL-all…): [`experiments/README.md`](experiments/README.md).

## Pipeline

```
Đề CF → ingest → solver(brute ẩn) → static → generator → Docker sandbox
    → oracle diff → explainer → report → [100% | xin gợi ý] → mở đáp án
```

## Cấu trúc

| Thư mục | Vai trò |
|---------|---------|
| `docker/` | Image sandbox clang + ASan + llvm-cov |
| `src/sandbox/` | Session Docker + batch-run (nhanh, giới hạn tài nguyên) |
| `src/problem_ingest/` | URL / dán tay → statement + samples + constraints |
| `src/solver/` | Sinh + verify brute-force (oracle ẩn) |
| `src/generator/` | BVA + random + special + coverage-guided |
| `src/oracle/` | Diff + minimize + phân loại lỗi |
| `src/static_analysis/` | AST/CFG, trích ngưỡng |
| `src/explainer/` | LLM giải thích + hỏi đáp |
| `src/answer_gate/` | Khóa/mở đáp án & gợi ý |
| `benchmarks/` | 5 bài CF ≤1600 + buggy (+ reference chỉ chấm oracle) |
| `experiments/` | Đối chứng random vs full |
| `ui/` | Demo hacker + CFG 3D |
| `docs/` | Đề cương, kịch bản bảo vệ |

## Chạy nhanh

```bash
pip install -r requirements.txt
cp .env.example .env   # DEEPSEEK_API_KEY (solver + explainer; không bắt buộc cho demo offline)

# Build sandbox Docker (khuyến nghị — Windows: Docker Desktop đang chạy)
.\scripts\build_sandbox.ps1
# hoặc: docker build -t doantn-sandbox docker/

$env:DOANTN_USE_DOCKER="1"
$env:DOANTN_COV="1"          # llvm-cov branch % (mặc định bật trong pipeline)
$env:DOANTN_ASAN="1"         # lớp 1 ASan/UBSan (mặc định bật); 0 = TẮT lớp phát hiện lỗi bộ nhớ/UB
python scripts/docker_status.py
python scripts/run_one.py benchmarks/p001_example

# Thực nghiệm đối chứng (5 bài × 4 mode)
python scripts/run_experiments.py
python scripts/oracle_accuracy.py benchmarks/p001_example

# UI + API (tải đề · dịch VI · chạy pipeline thật)
python scripts/serve_web.py
# mở http://127.0.0.1:8765/
# 1) TẢI ĐỀ  2) sửa code  3) KHỞI CHẠY PIPELINE
# (Docker Desktop + image doantn-sandbox để chạy C++ đầy đủ)
```

Chi tiết sandbox: [`docker/README.md`](docker/README.md).  
`DOANTN_USE_DOCKER=0` = fallback local/Python khi không có Docker.

## Gates
1 Docker+coverage · 2 bắt 1 bug không spoil · 3 oracle ≥80% · 4 BVA>random · 5 coverage tăng · 6 explainer đúng dòng · 7 oracle accuracy ≥85% · 8 quyển duyệt