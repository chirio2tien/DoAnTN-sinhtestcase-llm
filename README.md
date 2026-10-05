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
| A | LLM bù nhánh (`src/generator/llm_branch.py`) | Chỉ sinh input cho nhánh thuật toán chưa phủ: prompt rút gọn, ≤K_max vòng/nhánh |
| — | LLM | Explainer + sinh brute oracle |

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