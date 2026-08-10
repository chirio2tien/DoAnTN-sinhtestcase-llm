# Đề cương đồ án (bản v4)

## Đầu vào sản phẩm
1. Code người dùng (C++ / Python)
2. Đề bài Codeforces (URL hoặc dán tay)

**Không** yêu cầu người dùng cung cấp đáp án. Nếu đã có đáp án chuẩn thì gần như không cần hệ thống này.

## Oracle nội bộ vs đáp án hiển thị
- **Oracle nội bộ:** LLM sinh brute-force từ đề (phạm vi ≤ ~1600), bắt buộc pass sample (+ cross-check). Dùng để differential testing; **không spoil** khi đang debug.
- **Đáp án / gợi ý:** chỉ mở khi (1) code đạt ~100% theo hệ thống, hoặc (2) người dùng bấm “Cần gợi ý”.

## Docker sandbox
Mọi lần biên dịch/chạy test trong container: clang + ASan + llvm-cov, `--network=none`, giới hạn RAM/CPU/time.

## Trọng tâm nghiên cứu
1. Sinh testcase (thuật toán thuần) — Tier S+A bên dưới
2. LLM giải thích lỗi (lớp cuối, có bằng chứng thực thi)

## Stack sinh test (không dùng LLM)

### Tier S (bắt buộc)
- Constraint-based random (kiểu testlib)
- Boundary Value Analysis (BVA)
- Special / adversarial cases
- Differential testing vs brute (test nhỏ)
- ASan + TLE limit (test lớn)
- Delta debugging / minimize

### Tier A (nghiên cứu)
- Coverage-guided search (feedback llvm-cov)
- Static analysis nhẹ (Clang AST/CFG, trích ngưỡng)

### Tier B (related work, không implement full)
KLEE, AFL++/libFuzzer production, LLM sinh test, metamorphic thuần

## Phạm vi
Bài Codeforces rating **800–1600**. Khó hơn → chế độ suy giảm (sample + crash/TLE).

## Lộ trình tóm tắt
T1–2 Docker+ingest · T3–4 skeleton Tier S · T5–6 solver+unlock đáp án · T6–10 AST/BVA/coverage · T11–12 explainer · T13–14 thực nghiệm · T15–16 quyển+demo