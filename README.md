# Xây dựng Hệ thống Sinh Testcase Biên và Phát hiện Lỗi Logic bằng Mô hình Ngôn ngữ Lớn

*Kiểm thử code + đề Codeforces, không cần đáp án.*

Đồ án tốt nghiệp — ĐH Thủ Dầu Một, Viện Công nghệ số.

- **Sinh viên:** Phan Trọng Tiến — 2224801030035 — D22KTPM03
- **GVHD:** ThS. Trần Hữu Duật

## Tóm tắt

Người dùng chỉ đưa **mã nguồn bài nộp** (C++) và **đề bài Codeforces**. Hệ thống phân tích tĩnh mã nguồn (libclang:
AST, CFG, lát cắt chương trình), sinh testcase bằng **thuật toán** (phân tích giá trị biên, ca đặc biệt, ca đối kháng,
ngẫu nhiên có ràng buộc — qua validator), rồi chỉ hỏi **LLM** cho những **khoảng trống đo được** mà thuật toán để lại:
phía nhánh chưa phủ → điểm biên chưa chạm → input xấu nhất (TLE) → ca hiểm theo đề. Mỗi mục tiêu tối đa K_max lượt;
với mục tiêu nhánh/biên, ngữ cảnh gửi LLM là lát cắt ngược của điều kiện mục tiêu. Bài nộp được chấm như ICPC trong
sandbox Docker; báo cáo chỉ ra **dòng lệnh nghi lỗi** kèm **testcase tái hiện**.

Điểm chính:

- **Phát hiện lỗi hai lớp** — lớp 1: lỗi bộ nhớ/vượt biên/UB bằng AddressSanitizer + UndefinedBehaviorSanitizer; lớp 2:
  lỗi logic bằng kiểm thử đối chứng với oracle.
- **Hai bản build** — `g++ -O2` (như Codeforces) quyết định verdict và TLE; bản `clang++` ASan + UBSan + coverage chỉ góp
  báo cáo sanitizer (có file:dòng) và độ phủ — không có TLE giả do instrument.
- **Oracle** — `reference` (bản cài đặt tham chiếu) hoặc `auto` (brute do LLM viết, phải qua sample); chế độ `auto`
  không bao giờ đọc lời giải tham chiếu.
- **Định vị lỗi** — vị trí sanitizer → SBFL (Ochiai, phá hòa ưu tiên dòng điều kiện) → dòng nóng nhất khi TLE.
- **Độ đo** — độ phủ nhánh (llvm-cov) và độ phủ biên (cài đo mọi phép so sánh/phép chia), đo cho mọi cấu hình.
- **Tái lập** — một client LLM duy nhất (DeepSeek API / OpenAI-compatible / model mã nguồn mở qua Ollama) với cache đĩa
  và chế độ `live` / `replay` / `off`.
- **Giao diện web** + **chatbot hỏi đáp** trả lời dựa trên bằng chứng thực thi, không lộ đáp án khi người học đang sửa.

## Pipeline

```mermaid
flowchart LR
    A["Đề CF + code"] --> B["Phân tích tĩnh<br/>AST, CFG, lát cắt"]
    B --> C["Sinh test thuật toán<br/>BVA, special, random"]
    C --> D["Oracle<br/>reference / auto"]
    D --> E["Sandbox Docker<br/>g++ -O2 + clang ASan/UBSan/cov"]
    E --> F["LLM bù khoảng trống<br/>branch → boundary → perf → spec"]
    F --> E
    E --> G["Định vị lỗi<br/>sanitizer, SBFL, profile"]
    G --> H["Báo cáo JSON + Markdown<br/>giải thích, hỏi đáp"]
```

Chi tiết từng giai đoạn, sơ đồ tuần tự và lý do thiết kế: [`docs/kien_truc.md`](docs/kien_truc.md).

## Cấu trúc thư mục

| Thư mục | Vai trò |
|---|---|
| `src/orchestrator.py` | Điều phối pipeline đầu-cuối |
| `src/static_analysis/` | libclang AST/CFG, McCabe, lát cắt ngược (`clang_ast.py`), độ phủ biên (`boundary.py`), độ phức tạp thực nghiệm (`complexity.py`) |
| `src/generator/` | Sinh test thuật toán, validator, chia small/large; LLM bù khoảng trống (`llm_branch.py`) |
| `src/solver/`, `src/oracle/` | Oracle brute (auto), so sánh output, phân loại lỗi, thu nhỏ phản ví dụ |
| `src/sandbox/` | Session Docker, biên dịch, chạy theo lô, coverage |
| `src/localize/` | Parse báo cáo sanitizer, SBFL |
| `src/llm/` | Client LLM chung: provider, cache, live/replay/off |
| `src/explainer/` | Giải thích lỗi, hỏi đáp (`qa.py`) |
| `src/judge/`, `src/scorer/`, `src/answer_gate/` | Verdict ICPC, scorecard, khóa/mở đáp án |
| `src/problem_ingest/`, `src/report/` | Tải/parse/dịch đề; báo cáo JSON + Markdown |
| `ui/`, `scripts/serve_web.py`, `src/api_run.py` | Giao diện web + HTTP API |
| `docker/` | Image sandbox (g++, clang-14/llvm-14, python3) |
| `benchmarks/p001..p024` | 24 bài có lỗi cài sẵn (18 đề Codeforces + 6 đề tự soạn kiểu CF p013–p018; danh mục: [`benchmarks/CATALOG.md`](benchmarks/CATALOG.md)), `reference.cpp`, `bug.yaml` |
| `scripts/` | Chạy một bài, thực nghiệm, mutation, tổng hợp, replay LLM, xem CFG |
| `experiments/` | Tài liệu harness thực nghiệm; kết quả trong `experiments/results/` (không commit) |
| `tests/` | Kiểm thử tự động (`unittest`) |

## Chạy nhanh

```bash
python3 -m venv .venv && source .venv/bin/activate     # Windows: py -3.11 -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env                                   # khóa LLM (không bắt buộc), xem docs/huong_dan_su_dung.md
docker build -t doantn-sandbox docker/                 # Windows: .\scripts\build_sandbox.ps1
python scripts/docker_status.py

python scripts/run_one.py benchmarks/p001_example      # → experiments/results/p001_example_last.json/.md
python scripts/serve_web.py                            # → http://127.0.0.1:8765/
python scripts/run_experiments.py --benchmarks p001_example --configs R T --seeds 0 --out experiments/results/thu
```

Không có Docker: `DOANTN_USE_DOCKER=0` dùng g++/clang++/llvm-cov trên máy (không cô lập — chỉ cho mã tin cậy).
Không có LLM: pipeline vẫn chạy (oracle dựng sẵn cho đề demo hoặc chỉ dùng sample, giải thích và hỏi đáp offline).

## Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [`docs/kien_truc.md`](docs/kien_truc.md) | Kiến trúc, luồng xử lý, hai bản build, oracle, sandbox, client LLM, JSON kết quả, Web API, xử lý lỗi, giới hạn |
| [`docs/huong_dan_su_dung.md`](docs/huong_dan_su_dung.md) | Cài đặt Linux/Windows, Docker, biến môi trường, chạy benchmark, web, hỏi đáp, thực nghiệm, xử lý sự cố |
| [`docs/thuat_toan.md`](docs/thuat_toan.md) | Thuật toán: sinh test, AST/CFG O(\|V\|+\|E\|), lát cắt, vòng LLM đa mục tiêu, độ phủ biên, SBFL, độ phức tạp, đột biến |
| [`docs/doi_chieu_de_cuong.md`](docs/doi_chieu_de_cuong.md) | Đối chiếu từng mục đề cương → mã nguồn → cách kiểm chứng → trạng thái |
| [`docs/dan_y_bao_cao.md`](docs/dan_y_bao_cao.md) | Dàn ý quyển báo cáo và nguồn tư liệu cho từng mục |
| [`docs/bao_ve_demo.md`](docs/bao_ve_demo.md) | Kịch bản demo khi bảo vệ và các câu hỏi thường gặp |
| [`benchmarks/CATALOG.md`](benchmarks/CATALOG.md) | Danh mục 24 benchmark, loại lỗi, dòng lỗi |
| [`docs/test_generation.md`](docs/test_generation.md) | Validator, schema `constraints.yaml`, ngân sách small/large, thu nhỏ phản ví dụ |
| [`experiments/README.md`](experiments/README.md) | Cấu hình R/T/TL/RL, định nghĩa chỉ số, quy trình replay LLM |
| [`docker/README.md`](docker/README.md) | Image sandbox, cờ cô lập, lệnh entrypoint |
| [`docs/thuc_nghiem.md`](docs/thuc_nghiem.md) | Kết quả thực nghiệm: 432 lượt, RQ1–RQ7, 8 phân tích tình huống, nguồn câu trả lời LLM, tái lập |
