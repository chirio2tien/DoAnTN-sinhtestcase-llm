# Kiến trúc hệ thống

Tài liệu mô tả kiến trúc của hệ thống **"Xây dựng Hệ thống Sinh Testcase Biên và Phát hiện Lỗi Logic bằng Mô hình
Ngôn ngữ Lớn"**: các thành phần, luồng xử lý đầu-cuối, cấu trúc dữ liệu kết quả, các quyết định thiết kế và lý do
của chúng. Mọi tên hàm, biến môi trường, giá trị mặc định và giới hạn trong tài liệu được lấy trực tiếp từ mã nguồn
(đường dẫn ghi kèm để đối chiếu). Hướng dẫn cài đặt và vận hành: [`huong_dan_su_dung.md`](huong_dan_su_dung.md).
Số liệu thực nghiệm **không** nằm ở đây — xem [`thuc_nghiem.md`](thuc_nghiem.md).

Mục lục

1. [Bài toán và ánh xạ đề cương → mã nguồn](#1-bài-toán-và-ánh-xạ-đề-cương--mã-nguồn)
2. [Sơ đồ ngữ cảnh](#2-sơ-đồ-ngữ-cảnh)
3. [Bản đồ module](#3-bản-đồ-module)
4. [Luồng xử lý đầu-cuối](#4-luồng-xử-lý-đầu-cuối)
5. [Sinh test: thuật toán trước, LLM bù khoảng trống](#5-sinh-test-thuật-toán-trước-llm-bù-khoảng-trống)
6. [Thiết kế hai bản build](#6-thiết-kế-hai-bản-build)
7. [Oracle: hai chế độ](#7-oracle-hai-chế-độ)
8. [Sandbox Docker: cô lập và giới hạn tài nguyên](#8-sandbox-docker-cô-lập-và-giới-hạn-tài-nguyên)
9. [Định vị lỗi](#9-định-vị-lỗi)
10. [Client LLM](#10-client-llm)
11. [Cấu trúc JSON kết quả](#11-cấu-trúc-json-kết-quả)
12. [Web API](#12-web-api)
13. [Xử lý lỗi và đường lui](#13-xử-lý-lỗi-và-đường-lui)
14. [Giới hạn đã biết](#14-giới-hạn-đã-biết)

---

## 1. Bài toán và ánh xạ đề cương → mã nguồn

**Đầu vào:** mã nguồn bài nộp (C++; Python và PyPy 3 được phân tích như C++; vòng LLM chỉ chạy các loại không cần đo
độ phủ, mục 4.4) và đề bài Codeforces
(URL, dán tay, thư mục benchmark, hoặc gói đề DMOJ của Bộ đề CLB trên web). **Không** yêu cầu đáp án. **Đầu ra:** verdict kiểu ICPC
(AC/WA/RE/TLE/CE…), danh sách lỗi kèm **dòng lệnh nghi lỗi** và **testcase tái hiện** (phản ví dụ sai kết quả được thu nhỏ), độ phủ
nhánh, độ phủ biên, giải thích bằng tiếng Việt, báo cáo JSON + Markdown.

| Yêu cầu đề cương | Hiện thực | Vị trí |
|---|---|---|
| Phân tích tĩnh → AST + CFG, O(\|V\|+\|E\|) | libclang (Python bindings `clang.cindex`) dựng AST; CFG tự dựng bằng **một** lượt duyệt có cấu trúc trên AST, mỗi câu lệnh thăm một lần, mỗi cạnh tạo một lần; McCabe = E − V + 2; thời gian dựng CFG từng hàm ghi ở `cfg_ms` để đối chiếu | `src/static_analysis/clang_ast.py` (`_Cfg`, `analyze_source`) |
| Mô hình hóa ngữ nghĩa: đồ thị gọi hàm, lát cắt chương trình | `call_graph` trong kết quả phân tích; `backward_slice` (lát cắt ngược trong hàm) + nối liên thủ tục qua các dòng gọi hàm | `clang_ast.py`, `src/generator/llm_branch.py` (`_slice_context`) |
| Vòng lặp sinh testcase giá trị biên bằng LLM, phản hồi khép kín theo độ phủ nhánh, rút gọn ngữ cảnh, giới hạn K_max vòng/nhánh | `llm_branch.fill_gaps`: bốn loại mục tiêu branch → boundary → perf → spec; mỗi mục tiêu ≤ K_max lượt (`DOANTN_KMAX`, mặc định 3); đo lại độ phủ sau mỗi lượt; ngữ cảnh = lát cắt ngược | `src/generator/llm_branch.py` |
| "Loại mã đã kiểm thử khỏi ngữ cảnh" | Chỉ gửi lát cắt ngược của điều kiện mục tiêu (+ dòng đọc input, chữ ký hàm); chỉ mục tiêu **chưa** phủ mới được hỏi; đo bằng `context_reduction` | `llm_branch.reduced_context`, `_reduction` |
| Phát hiện lỗi lớp 1: vượt biên/bộ nhớ bằng ASan (+UBSan) trong Docker | Bản build clang `-fsanitize=address,undefined` chạy cạnh bản contest | `src/sandbox/runner.py`, `docker/entrypoint.sh`, `src/localize/sanitizer.py` |
| Phát hiện lỗi lớp 2: lỗi logic bằng kiểm thử đối chứng với bản tham chiếu | Oracle `reference` (bản cài đặt tham chiếu) hoặc `auto` (brute do LLM viết, phải qua sample) | `src/orchestrator.py` (`_reference_oracle`), `src/solver/brute.py` |
| Báo cáo định danh dòng lỗi + testcase tái hiện | `bugs[].line`, `bugs[].line_source` (sanitizer / SBFL / profile), `bugs[].input` (phản ví dụ; lỗi sai kết quả được thu nhỏ) | `orchestrator.py`, `src/localize/sbfl.py`, `src/report/reporter.py` |
| Phạm vi lỗi: bộ nhớ, vượt mảng, TLE, vi phạm logic | `memory_error`, `undefined_behavior`, `runtime_error`, `tle`, `logic_mismatch` | `src/oracle/differential.py` (`classify_failure`) |
| Độ phức tạp vòng lặp kiểm thử O(T_exec · N_iter) | N_iter bị chặn bởi K_max × số mục tiêu tối đa của mỗi loại (mục 5.3) | `llm_branch._loop` |
| Thực nghiệm đối chứng truyền thống vs LLM | Cấu hình R / T / TL / RL trên 24 benchmark có `bug.yaml` | `scripts/run_experiments.py`, `experiments/README.md` |
| Công nghệ: LLVM/Clang, ASan+UBSan, LLM mã nguồn mở, Docker | libclang ≥ 16, clang-18/llvm-18 trong image; client OpenAI-compatible hỗ trợ Ollama (model mã nguồn mở chạy local) | `requirements.txt`, `docker/Dockerfile`, `src/llm/client.py` |

---

## 2. Sơ đồ ngữ cảnh

```mermaid
flowchart LR
    U["Người dùng<br/>(thí sinh, người học)"]
    R["Người làm thực nghiệm"]
    subgraph SYS["Hệ thống (repo này)"]
        UI["Web UI ui/<br/>+ scripts/serve_web.py"]
        CLI["CLI<br/>scripts/run_one.py<br/>scripts/run_experiments.py"]
        CORE["Pipeline<br/>src/orchestrator.py"]
    end
    CF["Codeforces<br/>(tải đề theo URL,<br/>API user.status)"]
    DJ["dmoj-cli<br/>(máy chấm DMOJ, Linux)"]
    MM["MyMemory<br/>(dịch đề dự phòng)"]
    LLM["Nhà cung cấp LLM<br/>DeepSeek API, OpenAI-compatible,<br/>Ollama chạy local"]
    DK["Docker Engine<br/>image doantn-sandbox"]
    FS[("benchmarks/<br/>.cache/llm/<br/>experiments/results/")]
    U --> UI
    R --> CLI
    UI --> CORE
    CLI --> CORE
    UI -. "ingest URL, verdict theo handle" .-> CF
    UI -. "chấm gói Bộ đề CLB" .-> DJ
    UI -. "dịch khi không có LLM" .-> MM
    CORE -- "prompt, câu trả lời (qua cache)" --> LLM
    CORE -- "biên dịch, chạy test, llvm-cov" --> DK
    CORE <--> FS
```

Ranh giới tin cậy: **mã bài nộp** và **mã do LLM viết** (brute, checker, chương trình sinh input của mục tiêu `perf`)
là mã không tin cậy, được biên dịch/chạy trong container Docker (mục 8) khi Docker sẵn sàng, kể cả bài nộp Python/PyPy
và oracle Python; không có Docker thì mọi thứ chạy trên máy chủ (mục 8.7). Mọi lời gọi LLM đi qua một client duy nhất
có cache đĩa (mục 10), nên một lượt chạy có thể tái lập mà không cần mạng.

---

## 3. Bản đồ module

| Module | Trách nhiệm | Đầu vào → đầu ra chính |
|---|---|---|
| `src/orchestrator.py` | Điều phối toàn bộ pipeline, gộp kết quả hai bản build, phân loại lỗi, ghi báo cáo | thư mục benchmark (+ override từ UI) → `result` (dict) + `<benchmark>_last.json/.md` |
| `src/problem_ingest/` | Tải đề CF theo URL (`fetch_from_url`), parse đề dán tay (`parse_pasted`), suy cấu trúc stdin → `constraints.yaml` (`structure.py`), dịch đề sang tiếng Việt (`translate.py`: LLM, dự phòng MyMemory) | URL / văn bản → `Problem(title, statement, samples, constraints_yaml)` |
| `src/static_analysis/clang_ast.py` | AST bằng libclang, CFG tự dựng, McCabe, độ sâu vòng lặp, nhánh (cùng vị trí với branch region của llvm-cov), hằng số biên, gợi ý BVA, đồ thị gọi hàm, dòng đọc input, lát cắt ngược | mã C++ → dict phân tích |
| `src/static_analysis/analyzer.py` | Cổng vào phân tích tĩnh: libclang nếu có, lỗi/thiếu → regex | file → `{constants, cfg, clang, static_backend}` |
| `src/static_analysis/boundary.py` | Cài đo độ phủ biên: viết lại mọi so sánh số học và phép chia nguyên thành lời gọi ghi sự kiện `eval/eq/near/zero`; `Tracker` tích lũy | mã C++ → bản đo `user_bv.bin` + danh sách điểm biên |
| `src/static_analysis/py_cfg.py` | CFG cho bài Python từ module `ast`, cùng lược đồ với CFG libclang (`nodes`, `edges`, `V`, `E`, `cyclomatic`, `cfg_ms`); code ngoài mọi hàm là hàm `<module>` | mã Python → dict phân tích (`static.backend = "python-ast"`); `SyntaxError` → `None` |
| `src/static_analysis/py_boundary.py` | Cài đo độ phủ biên cho Python: viết lại cây `ast`, mọi so sánh số và phép `/`, `//`, `%` thành lời gọi ghi cùng sự kiện `eval/eq/near/zero`; dùng chung `boundary.Tracker` | mã Python → mã đo + danh sách điểm biên |
| `src/static_analysis/complexity.py` | Độ phức tạp thực nghiệm: đo thời gian theo kích thước, hồi quy log-log, gán nhãn O(·), ngoại suy tới kích thước tối đa | hàm chạy + bộ sinh input theo kích thước → `{slope, label, r2, predicted_seconds, verdict}` |
| `src/generator/generator.py` | Sinh test thuật toán: `boundary_cases` (BVA), `special_cases`, `adversarial_cases`, `random_case`; `next_params` (điều chỉnh tham số theo phản hồi độ phủ) | `constraints` + hằng số → danh sách stdin |
| `src/generator/validation.py` | Parse/validate input theo schema (không thực thi biểu thức, không LLM), `shrink_candidates` cho thu nhỏ | stdin + schema → hợp lệ / ứng viên nhỏ hơn |
| `src/generator/suites.py` | Chia suite thành **small** (đủ nhỏ để chạy brute) và **large** (chỉ kiểm crash/TLE, trừ khi có oracle tham chiếu) | `generate_partitioned_suite` → `{small, large, rejected}` |
| `src/generator/llm_branch.py` | LLM bù khoảng trống: `fill_gaps` theo thứ tự branch → boundary → perf → spec, vòng khép kín `_loop`, ngữ cảnh rút gọn | khoảng trống đo được → input mới + thống kê từng loại |
| `src/solver/brute.py` | Oracle chế độ `auto`: LLM viết brute (C++, dự phòng Python), verify trên sample, cặp brute để đối chiếu chéo, checker cho đề nhiều đáp án; registry đáp án dựng sẵn cho 5 đề demo khi không có LLM | `Problem` → `BruteForceResult` |
| `src/oracle/differential.py` | So sánh output (chuẩn hóa CRLF, bỏ khoảng trắng cuối dòng và đầu/cuối output), `classify_failure`, `minimize_input`, `checker_verdict` | kết quả chạy → loại lỗi |
| `src/oracle/icpc_verdict.py`, `src/judge/`, `src/scorer/` | Ánh xạ loại lỗi → verdict ICPC, bảng protocol từng test, chống chấm sai nguồn (`integrity.py`: sha256 + so khớp file), scorecard 0–100 | tests + bugs → `icpc`, `scorecard` |
| `src/judge/dmoj.py` | Máy chấm DMOJ cho Bộ đề CLB: `build_package` ghi gói đề (`init.yml` + `N.in`/`N.out`), `judge` gọi `dmoj-cli submit` (seccomp + ptrace, chỉ Linux), `parse_output` đọc verdict từng test; `available()` = có `dmoj-cli` (hoặc `DOANTN_DMOJ_CLI`) | input + đáp án → gói đề; gói + bài nộp → `{verdict, tests[], passed, total, first_fail, compile_error}` |
| `src/sandbox/runner.py` | Session container Docker, biên dịch, chạy test (đơn lẻ / lô), coverage gộp & từng test, chạy bản đo biên, chạy chương trình sinh input | lệnh → `{stdout, exit_code, timed_out, asan_report, sanitizer, elapsed_s}` |
| `src/sandbox/py_fallback.py` | Chạy chương trình Python (bài nộp Python/PyPy, oracle và checker Python dự phòng) qua `runner.run_with_input`: Docker → lệnh `run-python`, không Docker → `python`/`pypy3` của máy chủ; `interpreter_scope` chọn trình thông dịch cho cả lượt | script + stdin → kết quả như `runner` |
| `src/sandbox/pytrace.py` | Độ phủ dòng và cung (arc) từng test cho bài Python: harness chạy bài với `sys.settrace` trong sandbox Python (Docker `run-py`, local `python -I`); suy nhánh `if/elif/while/for` từ cung | mã + input → `{lines, arcs}`, % nhánh (`coverage_source = "pytrace"`) |
| `src/localize/sanitizer.py` | Parse báo cáo ASan/UBSan → `{tool, kind, file, line, col, message, frames}` (chỉ khung thuộc file người dùng); `parse_python_traceback` đọc traceback Python cuối cùng vào cùng dạng (`tool: "python"`, `kind` là tên ngoại lệ) | stderr → vị trí lỗi |
| `src/localize/sbfl.py` | SBFL: Ochiai / Tarantula / DStar, phá hòa ưu tiên dòng vị từ, EXAM/top-k | coverage từng test + pass/fail → xếp hạng dòng |
| `src/explainer/explainer.py` | Giải thích lỗi đầu tiên bằng tiếng Việt (LLM, dự phòng offline) | bằng chứng → văn bản |
| `src/explainer/qa.py` | Chatbot hỏi đáp bám bằng chứng (`answer`): phân loại ý định, trích vùng code, gom bằng chứng, tra kho ghi chú, LLM hoặc trả lời tất định | câu hỏi + `result` + source → câu trả lời |
| `src/explainer/knowledge.py` | Kho ghi chú cho hỏi đáp (RAG): 20 ghi chú mặc định, bản Quản trị sửa và ghi chú riêng từng lớp trong bảng `settings`, truy xuất BM25 + nhóm lỗi, gợi ý ghi chú theo lỗi của lớp | câu hỏi + `result` + kho → ≤ 2 ghi chú |
| `src/answer_gate/` | Khóa/mở đáp án (`evaluate_gate`); `hints.py`: gợi ý 4 bậc dựng từ dữ kiện đã đo, không gọi LLM, không chứa code oracle, code sửa hay output đúng của phản ví dụ (bậc: Hiểu kết luận, Vùng nghi ngờ, Cơ chế, Câu hỏi gợi mở; lượt AC có bộ tiêu đề riêng) | trạng thái pass + yêu cầu gợi ý → gate; `result` + source → `[{level, title, text}]` |
| `src/llm/client.py` | Client LLM duy nhất: chọn provider, cache đĩa, chế độ live/replay/off, công tắc mục đích, thống kê | prompt → `{text, tokens, cached, model, missing}` |
| `src/report/reporter.py` | Ghi JSON và Markdown | `result` → file |
| `src/api_run.py`, `scripts/serve_web.py` | Web backend: dựng benchmark tạm từ payload UI hoặc từ gói đề, chấm DMOJ khi chạy gói, giữ 20 lượt gần nhất trong RAM cho hỏi đáp/gợi ý/thử input, `web_view` (bỏ mã oracle và lời giải, cắt chuỗi dài), `/api/try`, verdict Codeforces theo handle; HTTP server có khóa một lượt chấm tại một thời điểm | HTTP ↔ pipeline (mục 12) |
| `src/reports.py` | Báo "kết quả chấm sai": bảng `reports`, kết luận của giảng viên, loại test khỏi kho test (`testbank.Bank.reject`) | lượt chấm + lý do → báo cáo; kết luận → kho test |
| `src/progress.py` | Bảng tiến độ của lớp: nhóm lỗi trong 14 ngày, sinh viên × bài, danh sách cần hỗ trợ, xuất CSV | bảng `submissions` trong phạm vi được xem → `{students, problems, cells, groups, need_help}` |
| `src/watch.py` | Xem giá trị biến trên một input: C++ chèn lệnh ghi ra stderr trước câu lệnh ở dòng được chọn (libclang tìm câu lệnh, bọc { } khi cần, giữ số dòng bằng `#line 1`); Python dùng harness `sys.settrace` theo từng lệnh bytecode | code + dòng + biểu thức → code đã chèn; stderr → `{hits, total, timed_out}` |
| `src/comments.py` | Giảng viên nhận xét bài nộp: bảng `comments`, quyền viết theo `classroom.can_view_submission`, đánh dấu đã đọc khi chủ bài mở | bài nộp + chữ → nhận xét; email → số nhận xét chưa đọc |
| `src/learning.py` | Đo hiệu quả học tập cho buổi chạy thử: ghi câu trả lời trợ giảng và đánh giá có ích / không (bảng `qa_answers`), chỉ số theo cặp sinh viên × bài, CSV; `scripts/tong_hop_chay_thu.py` in ra Markdown | `submissions` + `qa_answers` + `reports` trong phạm vi được xem → `{outcome, groups, help, qa, unhelpful, reports}` |
| `src/runstore.py` | Lượt chấm lưu bền: bảng `runs` (entry + state), hạn 7 ngày | `run_id` ↔ lượt chấm đầy đủ |
| `src/stdio.py` | `use_utf8()`: stdout / stderr UTF-8 và `PYTHONIOENCODING=utf-8` cho tiến trình con, gọi ở khối `__main__` của script (Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi `charmap`) | — |
| `src/classroom.py` | Lớp học: bảng `classes`, `class_members`, `class_problems` (bộ đề lớp); mã vào lớp; phạm vi xem bài nộp theo lớp và bộ đề lớp (`_scope`, `can_view_submission`) | người dùng + lớp → bài nộp, thống kê trong phạm vi được xem |
| `src/roadmap.py` | Lộ trình học: chủ đề do giảng viên soạn (bảng `settings`), tiến độ theo bài Bộ đề CLB, gợi ý theo nhóm lỗi hay mắc | lộ trình + bảng `submissions` → `{topics, current, suggestions}` |
| `ui/` | Giao diện tĩnh theo nhận diện CLB Sáng tạo số TDMU: `index.html`, `app.js` (lõi: nạp đề, editor, bốn bảng [01]–[04], đồ thị kiểm thử 3D, hỏi đáp, cổng che kết quả đúng, `window.Tram` cho các tính năng), `css/` (`tokens.css` sáng/tối, `app.css`), `features/*.js` (8 tính năng học), `vendor/` (font, three.js), `assets/` (logo) | JSON của `/api/*` → DOM |
| `scripts/backup.py`, `scripts/preflight.py`, `deploy/` | Vận hành: sao lưu / khôi phục (mọi bảng qua `src/db.py` + gói đề + kho test), kiểm cấu hình trước khi mở máy chủ, file mẫu systemd và Caddy | `.env` + dữ liệu → `backups/*.tar.gz`; cấu hình → danh sách LỖI / CẢNH BÁO |
| `scripts/` | CLI: `run_one.py`, `run_experiments.py` + `exp_worker.py`, `summarize_experiments.py`, `mutation_experiment.py` + `mutate.py`, `oracle_accuracy.py`, `llm_pending.py`, `dump_cfg.py`, `docker_status.py`, `build_sandbox.ps1`, `make_package.py` (đóng gói đề DMOJ, `--llm` thêm test khó), `judge_dmoj.py` (chấm một bài nộp trên gói) | — |
| `benchmarks/p001..p024` | 24 bài (18 đề CF + 6 đề tự soạn kiểu CF p013–p018, xem `benchmarks/CATALOG.md`; rating từng bài không lưu trong repo), mỗi bài: `problem.md`, `constraints.yaml`, `buggy.cpp`, `reference.cpp`, `bug.yaml` (loại lỗi, dòng lỗi, `deep_branch`…), `bug_info.md` | — |

```mermaid
flowchart LR
    API["api_run / serve_web"] --> ORC["orchestrator"]
    API --> DMJ["judge.dmoj<br/>(dmoj-cli)"]
    ORC --> ING["problem_ingest"]
    ORC --> STA["static_analysis"]
    ORC --> GEN["generator"]
    ORC --> SOL["solver.brute"]
    ORC --> ORA["oracle.differential"]
    ORC --> SBX["sandbox.runner"]
    ORC --> LOC["localize"]
    ORC --> EXP["explainer"]
    ORC --> JUD["judge / scorer / answer_gate"]
    ORC --> REP["report"]
    GEN --> LLMC["llm.client"]
    SOL --> LLMC
    EXP --> LLMC
    JUD --> LLMC
    ING --> LLMC
    STA --> SBX
    SOL --> SBX
    SBX --> DOCK["Docker / trình biên dịch local"]
    LOC --> STA
    GEN --> STA
    STA --> GEN
```

---

## 4. Luồng xử lý đầu-cuối

### 4.1. Các giai đoạn

Hàm vào: `run_pipeline(benchmark_dir, user_requested_hint, language, samples_override, constraints_yaml_override,
reference_source)` trong `src/orchestrator.py`. Mỗi giai đoạn ghi nhật ký vào `result["stages"]` và cộng
thời gian vào `result["timing"][<giai đoạn>]`.

```mermaid
flowchart TD
    A["ingest<br/>problem.md + constraints.yaml, hoặc payload UI<br/>đọc cấu hình từ biến môi trường"] --> B["static<br/>libclang: AST, CFG, nhánh, hằng số<br/>(lỗi → regex)"]
    B --> C["generation<br/>BVA + special + adversarial + random<br/>→ validator → small / large"]
    C --> D["oracle<br/>reference (nếu có và qua sample)<br/>hoặc auto: brute do LLM viết"]
    D --> E{"compile<br/>lint + g++ -O2 (bản contest)"}
    E -- "lỗi" --> CE["Kết thúc sớm: CE<br/>ce_last.json/.md"]
    E -- "OK" --> F["build bản sanitizer<br/>clang ASan + UBSan + coverage"]
    F --> G["small<br/>sample + suite nhỏ + ≤ 3 test guided<br/>so với oracle, xác nhận lại, thu nhỏ"]
    G --> H["large<br/>bản contest phán TLE<br/>bản sanitizer bắt lỗi bộ nhớ/UB"]
    H --> I["boundary<br/>bản đo biên: độ phủ biên sau suite"]
    I --> J{"coverage<br/>có bản build coverage<br/>và lệnh đo không lỗi?"}
    J -- "không" --> N
    J -- "có" --> K{"có LLM cho llm_branch<br/>và DOANTN_LLM_BRANCH bật?"}
    K -- "có" --> L["llm_branch<br/>branch → boundary → perf → spec"]
    K -- "không" --> M["guided<br/>≤ 5 vòng random theo phản hồi llvm-cov"]
    L --> N["độ phủ biên cuối + coverage gộp"]
    M --> N
    N --> O["localization<br/>sanitizer → SBFL Ochiai → profile TLE"]
    O --> P["complexity<br/>độ phức tạp thực nghiệm (bản contest)"]
    P --> Q["judge<br/>first_bug, giải thích, answer gate,<br/>scorecard, protocol ICPC"]
    Q --> RP["report<br/>JSON + Markdown"]
```

Diễn giải từng bước (khóa `timing` tương ứng trong ngoặc):

1. **ingest** — `load_from_benchmark_dir` đọc `problem.md` (đề + sample) và `constraints.yaml`; từ UI thì sample và
   constraints do người dùng sửa được ưu tiên. Cấu hình lượt chạy (`result["config"]`) đọc từ biến môi trường.
2. **static** — `analyze_file`: libclang nếu có, ngược lại regex. Kết quả: hằng số (cho BVA), CFG, số điểm rẽ nhánh.
   Ghi `submission.sha256` của mã nộp: mọi bước sau phải chạy **đúng** nội dung này (`assert_file_matches_source`).
3. **generation** — `generate_partitioned_suite` (chế độ `traditional`) hoặc `_random_partition` (chế độ `random`,
   mốc thực nghiệm). Mọi input qua validator; input > 1 MB bị loại; chia small/large theo `small_budget`.
4. **oracle** — xem mục 7.
5. **compile** — `lint_cpp_syntax` (bắt các lỗi dán nhầm hiển nhiên) rồi biên dịch **bản contest** g++ -O2. Lỗi →
   `_finish_compilation_error`: verdict CE, không chạy test nào (đúng như cuộc thi). Sau đó biên dịch **bản sanitizer**
   (mục 6).
6. **small** — sample đề + suite nhỏ + tối đa 3 test "guided" sinh trước vòng đo. Có Docker và oracle C++ đã verify
   thì chạy theo lô (`batch_run`, một `docker exec` cho cả lô). Test crash/TLE/có báo cáo sanitizer được ghi nhận
   ngay. Test cho kết quả **sai** (khác Expected) được **chạy lại** để loại lỗi chập chờn, rồi **thu nhỏ**
   (`minimize_input`, ≤ 60 lần kiểm tra) với điều kiện giữ nguyên loại lỗi; thu nhỏ làm đổi loại lỗi thì giữ phản ví
   dụ gốc. Ở đường chạy theo lô, khi danh sách lỗi đã có từ 3 mục trở lên thì lỗi sai kết quả tiếp theo được ghi nhận
   luôn, không chạy lại/thu nhỏ (giới hạn thời gian).
7. **large** — test lớn chạy bản contest (phán TLE); không TLE thì chạy thêm bản sanitizer (TL nới) để bắt lỗi bộ
   nhớ/UB. Không có Expected (oracle brute không chạy test lớn; oracle `reference` thì có Expected cho test lớn) →
   `runtime_ok_unchecked`: chạy ổn nhưng **không** tính là AC và không vào `pass_rate`. Test lớn của suite có `n, m ≤ 300`
   (`large_budget.max_dimension`) để bộ sinh không dựng mảng khổng lồ; trên web (`run_pipeline(subtasks=True)`) có
   thêm nhóm **max**: `suites.max_cases` ép n, m, độ dài chuỗi bằng đúng cận trên của đề (bài nhiều test lấy `t = 1`
   để không vượt giới hạn tổng n mà schema không ghi), sinh các mẫu xấu nhất của `adversarial_cases` cộng 2 test ngẫu
   nhiên, tối đa 5 test, mỗi test ≤ 16 MB. Với p006 (n ≤ 10^5) đó là 5 input 200.007 byte; p008 có test 2,2 MB. Nhóm
   này chạy sau test lớn, cùng cách phân loại.
   Web còn rút gọn từng nhóm (`suites.reduce_tier`, góp ý ngày 19/11/2026 "mỗi subtask vừa đủ, bỏ test na ná"): mỗi
   dạng input (`shape_key`: số dòng, bậc 2 của số token, thứ tự dòng dài nhất tăng / giảm / bằng nhau / xen kẽ / lộn
   xộn, có chạm cận nhỏ nhất / lớn nhất, ít giá trị khác nhau, dạng các xâu) giữ test sinh trước, tối đa 12 test nhỏ, 8
   test vừa, 5 test cỡ tối đa (`TIER_CAP`); input ≤ 3 token giữ nguyên giá trị nên không bị gộp. Chỉ rút test do bộ sinh
   tạo: ví dụ, test chính thức của gói, test từng bắt lỗi trong kho và test LLM luôn giữ. `generation.kept` ghi số test
   giữ lại. Đo trên 24 bài benchmark, code sai, tham chiếu `reference.cpp`, LLM tắt: bắt lỗi 18/24 → 18/24 (cùng loại
   lỗi), 924 → 576 test chạy, tổng thời gian 146 → 103–126 giây (hai lần đo). Thực nghiệm (`subtasks=False`) giữ bộ đủ.
8. **boundary** — dựng bản đo biên, chạy mọi test đã có → `boundary.percent_before`.
9. **coverage** — `measure_coverage` (llvm-cov, profile gộp) → `coverage_after_suite`: độ phủ nhánh của riêng suite
   thuật toán, so sánh được giữa mọi cấu hình.
10. **llm_branch** hoặc **guided** — xem mục 5. Không có vòng LLM (không có LLM hoặc `DOANTN_LLM_BRANCH=0`): tối đa
    5 vòng `random_case` với `next_params` theo phản hồi llvm-cov, dừng khi độ phủ ≥ 90% hoặc không tăng.
11. Độ phủ biên cuối (`percent_after`, `near_percent`) và coverage gộp cuối (tô CFG, cho hỏi đáp).
12. **localization** — mục 9.
13. **complexity** — `_estimate_complexity`: kích thước tăng ×4 từ min tới max của biến kích thước, dừng khi một lần
    chạy > 1 s hoặc tổng đo > 3 s, ngoại suy tới max với TL 2 s.
14. **judge** — `first_bug` / `first_bug_by_kind` (độ trễ phát hiện), giải thích lỗi `bugs[0]`, answer gate,
    scorecard, protocol ICPC.
15. **report** (thời gian tính chung vào khóa `judge`) — `write_report` + `write_markdown` vào `DOANTN_REPORT_DIR`
    (mặc định `<repo>/experiments/results/`) với tên `<benchmark>_last.json/.md`. Thư mục làm việc tạm `doantn_run_*`
    bị xóa trong `finally`.

### 4.2. Sơ đồ tuần tự (lượt chạy từ Web UI)

```mermaid
sequenceDiagram
    autonumber
    actor U as Người dùng
    participant UI as ui/app.js
    participant S as serve_web.py
    participant A as api_run.py
    participant O as orchestrator
    participant SA as static_analysis
    participant G as generator
    participant BR as solver (oracle)
    participant SB as sandbox.runner
    participant D as Container Docker
    participant L as llm.client
    participant LO as localize
    participant RP as reporter
    participant DJ as dmoj-cli
    U->>UI: Chọn hoặc tải đề, dán code, bấm Kiểm tra
    UI->>S: POST /api/run (problem, code, language, reference?, package?, llm_tests)
    S->>A: compute_live(...) qua hàng đợi JobPool (worker tiến trình; đầy → 503)
    opt package (Bộ đề CLB)
        A->>DJ: judge_package: dmoj-cli submit trên gói đề
        DJ-->>A: verdict từng test → result.dmoj
    end
    A->>A: Tạo benchmark tạm (problem.md, constraints.yaml, buggy.cpp)
    A->>O: run_pipeline(dir, samples_override, reference_source)
    O->>SA: analyze_file(buggy.cpp)
    SA-->>O: AST, CFG, nhánh, hằng số
    O->>G: generate_partitioned_suite(constraints, constants)
    G-->>O: small, large (đã qua validator)
    O->>BR: _reference_oracle hoặc generate_brute_pair
    BR->>L: chat(purpose brute) khi chế độ auto
    BR->>SB: Biên dịch brute, verify trên sample
    O->>SB: compile_program (contest) và compile_program(mode asan)
    SB->>D: docker exec entrypoint.sh compile
    loop Mỗi lô test
        O->>SB: batch_run bản contest, rồi bản sanitizer
        SB->>D: batch-run (TL từng test)
        D-->>SB: exit code, stdout, cờ sanitizer, cờ quá TL
    end
    O->>SB: measure_coverage / branch_coverage
    opt llm_tests = true, có LLM và đo được coverage
        loop Mỗi mục tiêu, tối đa K_max lượt
            O->>L: chat(ngữ cảnh rút gọn, purpose llm_branch)
            L-->>O: Input ứng viên (từ cache hoặc API)
            O->>SB: Chạy, chấm input mới, đo lại độ phủ
        end
    end
    O->>LO: sbfl.localize(coverage từng test, sanitizer)
    O->>L: chat(purpose explain) cho lỗi đầu tiên
    O->>RP: write_report, write_markdown
    O-->>A: result
    A-->>S: result + run_id (bản đầy đủ giữ trong RAM)
    S-->>UI: ok, run_id, web_view(result): không mã oracle, không lời giải
    U->>UI: Hỏi "tại sao sai?"
    UI->>S: POST /api/ask (run_id, question, history)
    S->>A: ask(run_id, question, history)
    A-->>S: intent, answer, evidence, llm, focus_lines
    S-->>UI: Câu trả lời kèm bằng chứng
```

### 4.3. Phân loại kết quả một test

`classify_failure` (`src/oracle/differential.py`) xét theo thứ tự:

| Điều kiện | `kind` | Verdict ở protocol |
|---|---|---|
| Bản contest quá TL | `tle` | TLE |
| Có báo cáo sanitizer: ASan, hoặc UBSan "index … out of bounds for type" (tràn chỉ số mảng tĩnh) | `memory_error` | RE |
| Có báo cáo UBSan khác (tràn số có dấu, chia cho 0, dịch bit sai…) | `undefined_behavior` | RE |
| Mã thoát ≠ 0 | `runtime_error` | RE |
| Không có Expected | `no_expected` | JE |
| Output khác Expected (sau chuẩn hóa CRLF, khoảng trắng cuối dòng và đầu/cuối output) | `logic_mismatch` — nếu có checker đã verify thì hỏi checker trước khi kết luận | WA |
| Còn lại | `ok` | AC |

Expected của một test lấy theo ưu tiên: **output sample chính thức** (khi stdin trùng sample) → output oracle. Không
có Expected thì **không bao giờ** coi là AC (tránh "mọi đề đều đúng").

### 4.4. Bài nộp Python và PyPy

`/api/run` nhận `language` là `cpp`, `python` hoặc `pypy`, không phân biệt hoa thường (`scripts/serve_web.py`); giá trị
khác nhận HTTP 400 "Ngôn ngữ không hỗ trợ…". PyPy dùng chung đường phân tích với Python: `api_run.run_pipeline_live`
gọi `run_pipeline(language="python")` bên trong `py_fallback.interpreter_scope("pypy")`, nên chỉ trình thông dịch chấm
bài đổi sang `pypy3`. Kết quả ghi `submission.language = "python"`, `submission.runtime = "pypy"`,
`icpc.language = "PyPy 3"`.

Bài nộp chạy qua `runner.run_with_input(language="python" | "pypy")`. Khi Docker sẵn sàng, lệnh `run-python python3` hoặc
`run-python pypy3` chạy trong container dùng chung, TL áp trong container theo thời gian CPU (mã 124 = TLE). Đo CPU vì giờ thực phụ thuộc tải máy: chạy toàn bộ test, `import numpy` có lúc mất 3,4 s giờ thực, vượt TL 2 s. Không có Docker thì dùng
`python` hoặc `pypy3` của máy chủ (`runner.python_command`); thiếu `pypy3` thì `/api/run` từ chối trước khi chạy
pipeline. Ngoại lệ không bắt được đi qua `sanitizer.parse_python_traceback` thành `{tool: "python", kind, line,
frames}`, ví dụ `kind = "IndexError"`; test vẫn xếp `runtime_error` (RE) nhưng có dòng crash và stack như báo cáo ASan.

Các lớp phân tích của C++ được thay bằng bản dựa trên module `ast` và `sys.settrace`, giữ nguyên lược đồ dữ liệu để
orchestrator, SBFL và giao diện dùng chung:

| Lớp | C++ | Python |
|---|---|---|
| CFG, McCabe | libclang (`clang_ast.py`) | `py_cfg.analyze`; `static.backend = "python-ast"` |
| Độ phủ dòng, nhánh từng test | bản build coverage + llvm-cov | `pytrace.Tracer`, `coverage_source = "pytrace"` |
| Độ phủ biên | `boundary.py` viết lại mã nguồn | `py_boundary.instrument` viết lại cây `ast`, cùng `boundary.Tracker` |
| Dòng crash | báo cáo ASan/UBSan | traceback |
| Dòng nóng khi TLE | bản contest thu nhỏ input, bản coverage đo | CPython không trace thu nhỏ input, `pytrace` đo |

SBFL Ochiai, `test_paths` cho đồ thị kiểm thử và độ phức tạp thực nghiệm chạy như với C++. Vòng LLM bù khoảng trống
vẫn chỉ dành cho C++ (`llm_on = llm_on and user_runtime == "cpp"`, `src/orchestrator.py`) vì prompt và ngữ cảnh rút
gọn dựng từ libclang; bài Python đo được coverage thì chạy vòng guided không gọi LLM. JSON kết quả C++ của p001, p006,
p013, p019 không đổi sau khi thêm phần này. Kiểm thử: `tests/test_python_runtime.py` (15 test),
`tests/test_python_analysis.py` (16 test). Giới hạn riêng của Python: mục 14.

---

## 5. Sinh test: thuật toán trước, LLM bù khoảng trống

### 5.1. Vì sao "thuật toán trước"

Phần lớn test do thuật toán sinh (BVA từ ràng buộc + hằng số trích bởi phân tích tĩnh, special, adversarial,
random có ràng buộc) vì chúng **rẻ, tất định và có thể kiểm chứng**. LLM chỉ được hỏi cho **khoảng trống đo được** mà
suite thuật toán (cả test nhỏ lẫn test lớn) để lại. Hệ quả:

- Số lời gọi LLM tỉ lệ với số khoảng trống, không tỉ lệ với số test → chi phí có chặn trên.
- Mọi mục tiêu của LLM là một **sự kiện đo được** (phía nhánh, sự kiện biên, TLE, lỗi lộ ra), nên "LLM có giúp
  không" trả lời được bằng số liệu, không bằng cảm nhận.
- Input LLM đề xuất qua cùng validator và cùng đường chấm (`_run_user`) như test thuật toán: LLM không thể làm
  "AC giả" hay đưa input sai đề vào.

### 5.2. Bốn loại mục tiêu

`fill_gaps` chạy các loại theo thứ tự `OBJECTIVES = ("branch", "boundary", "perf", "spec")`, chỉ loại có trong
`DOANTN_LLM_OBJECTIVES` (mặc định `all`). Loại sau chỉ nhắm phần còn trống sau loại trước.

| Loại | Khoảng trống | Ngữ cảnh gửi LLM | Đạt khi | Số mục tiêu tối đa · số lượt |
|---|---|---|---|---|
| `branch` | Phía (true/false) của nhánh chưa từng chạy theo llvm-cov; bỏ nhánh mà điều kiện là lệnh đọc input (`is_input_guard`) vì input hợp lệ không bao giờ phủ được | Lát cắt ngược của điều kiện + mã nguồn điều kiện | Phía nhánh được phủ sau khi đo lại | 8 · K_max |
| `boundary` | Điểm biên đã được tính tới mà chưa từng "chạm biên": so sánh `L op R` chưa từng có `L == R`; phép chia/lấy dư chưa từng có số chia 0 | Lát cắt ngược + biểu thức `L`, `R` | Bản đo biên ghi sự kiện `eq` / `zero` | 8 · K_max |
| `perf` | Bài có biến kích thước mà suite chưa có TLE: dòng nóng nhất (đếm số lần chạy từng dòng trên test dài nhất; không đo được → vòng lặp của hàm có độ sâu lặp lớn nhất) | Hàm chứa dòng nóng + `main` (không cắt lát: điều kiện thoát sớm trong thân vòng lặp quyết định số vòng); số giây đo được của các lần trước | Bản contest quá TL | 1 · K_max |
| `spec` | Hộp đen, một mục tiêu / bài | Đề + ràng buộc + sample, **không** có mã | Lộ lỗi bất kỳ | 1 · `DOANTN_SPEC_K` (mặc định 1) |

Với `perf`, input xấu nhất thường quá lớn để viết tay, nên LLM trả **chương trình Python** trong khối
```` ```gen ````; chương trình chạy trong sandbox (`run_generator`: timeout 5 s, output ≤ 4 MB) rồi qua validator.

Các tham số cố định trong mã: tối đa 3 input mới mỗi lượt cho `branch`/`boundary`, 5 cho `spec`, tối đa 2 chương
trình sinh mỗi lượt cho `perf`; nhiệt độ lấy mẫu 0.4 cho mọi mục tiêu `llm_branch`.

### 5.3. Vòng lặp khép kín `_loop`

```mermaid
flowchart TD
    S["Danh sách mục tiêu của loại hiện tại<br/>(đã chặn max_targets)"] --> T{"Còn mục tiêu?"}
    T -- "không" --> X["Sang loại kế tiếp"]
    T -- "có" --> AL{"Đã đạt nhờ input trước?"}
    AL -- "có (ghi round 0)" --> T
    AL -- "không" --> P["Dựng prompt lượt k:<br/>ngữ cảnh rút gọn + ràng buộc + sample<br/>+ input đã thử mà chưa đạt"]
    P --> Q["llm.chat(purpose llm_branch)"]
    Q -- "lỗi API" --> STOP["Dừng mọi loại sau,<br/>giữ input đã chấm"]
    Q -- "trả lời" --> V["Tách input → validator → bỏ trùng với suite"]
    V --> RU["Chạy và chấm như test thường"]
    RU --> M{"Đạt mục tiêu?"}
    M -- "có" --> T
    M -- "chưa, còn lượt (k nhỏ hơn K_max)" --> P
    M -- "chưa, k = K_max hoặc replay thiếu câu trả lời" --> T
```

**Tính dừng và chặn trên chi phí.** Mỗi mục tiêu tốn tối đa K_max lời gọi; số mục tiêu mỗi loại bị chặn
(`max_targets = 8` cho branch/boundary, 1 cho perf và spec). Vì vậy số lời gọi LLM của một lượt chạy

```
N_LLM ≤ 8·K_max (branch) + 8·K_max (boundary) + K_max (perf) + DOANTN_SPEC_K (spec)
```

và số input mới trong vòng LLM ≤ N_LLM × (số input tối đa mỗi lượt). Mỗi input chạy tối đa hai bản build (thêm bản
đo biên với mục tiêu boundary) và mỗi lượt của branch/boundary có một lần đo lại (llvm-cov / bản đo biên) — đây là
thành phần N_iter trong ước lượng O(T_exec · N_iter) của đề cương. Hàm mục tiêu (độ phủ nhánh, độ phủ biên) được tính trên **tập profile tích lũy**
(mọi `*.profraw` trong thư mục làm việc; `Tracker` chỉ thêm sự kiện, không xóa) nên không giảm khi thêm input và bị
chặn trên bởi 100%; kết hợp với số lượt hữu hạn, vòng lặp luôn dừng. Phần trình bày hình thức (hội tụ của hàm mục tiêu) thuộc quyển báo cáo.

**Rút gọn ngữ cảnh.** `reduced_context`: có libclang → lát cắt ngược (`backward_slice`) của dòng mục tiêu ∪ dòng đọc
input ∪ chữ ký các hàm còn dòng được giữ; nhánh nằm trong hàm khác `main` thì nối thêm lát cắt của mọi dòng gọi hàm
đó, lặp ngược theo chuỗi gọi tới `main` (liên thủ tục, không phân biệt ngữ cảnh gọi). Không có libclang → hàm chứa
mục tiêu + `main`; không xác định được hàm → cửa sổ ±15 dòng. Chỉ số `context_reduction = 1 − Σ ký tự gửi / Σ ký tự
toàn bộ mã` (cùng định dạng đánh số dòng) ghi trong kết quả. Lý do: mã đã được kiểm thử và không liên quan tới điều
kiện mục tiêu chỉ làm loãng prompt và tăng token; lát cắt giữ đúng phần dữ liệu và điều khiển quyết định điều kiện.

**Độ phủ biên** (`boundary.py`) được đo cho **mọi** cấu hình, kể cả khi tắt LLM: mã nộp được viết lại để mỗi so sánh
giữa hai toán hạng số học thành `__doantn_bv_rel<id, op>(L, R)` (mỗi toán hạng tính đúng một lần, trả về đúng `L op R`)
và mỗi phép chia nguyên thành `L / __doantn_bv_div<id>(R)` (ghi "số chia = 0" **trước** khi chia). Mỗi sự kiện ghi
và `fflush` ngay lần đầu nên chương trình crash/bị kill sau đó không làm mất sự kiện. Chỉ thị `#line` giữ nguyên số
dòng của mã gốc. Bản đo biên dịch như bản contest và **không** dùng để chấm. Giới hạn: "chạm biên ít nhất một lần"
là điều kiện cần, chưa đủ để lộ lỗi off-by-one (ví dụ đã ghi trong `experiments/README.md`, bài p012).

---

## 6. Thiết kế hai bản build

| Bản build | Trình biên dịch và cờ | File | Dùng để |
|---|---|---|---|
| **Contest** | `g++ -O2 -std=gnu++17 -pipe` | `user.bin` | Quyết định CE, stdout, mã thoát, TLE (TL 2 s); test lớn; đo độ phức tạp; dò dòng nóng khi TLE |
| **Sanitizer** (`mode="asan"`, mặc định) | `clang++ -O1 -g -std=c++17 -fsanitize=address,undefined -fno-sanitize-recover=undefined -fno-omit-frame-pointer -fprofile-instr-generate -fcoverage-mapping` | `user.asan` | Báo cáo ASan/UBSan có file:dòng; profile llvm-cov (độ phủ nhánh, coverage từng test cho SBFL) |
| Coverage (`mode="cov"`, khi `DOANTN_ASAN=0`) | `clang++ -O1 -g -std=c++17` + cờ coverage | `user.cov` | Chỉ coverage, tắt lớp sanitizer |
| Đo biên (phụ) | Như bản contest, trên mã đã cài đo | `user_bv.bin` | Sự kiện biên; không dùng chấm |

Gộp kết quả một test (`_merge_builds`):

1. Chạy bản contest trước. Quá TL → kết luận TLE, **không** chạy bản sanitizer.
2. Bản sanitizer chạy với TL nới `SAN_TIMEOUT_S = 6.0` s (3 × TL 2 s); nó quá giờ thì bỏ qua (chậm do instrument
   không phải TLE).
3. Có báo cáo sanitizer → gắn vào kết quả (test thành lỗi `memory_error` / `undefined_behavior`, có dòng nguồn).
   Ngoại lệ: `stack-overflow` chỉ ở bản ASan trong khi bản contest thoát 0 → bỏ qua (khung stack của bản ASan lớn hơn
   nhiều do redzone, đệ quy sâu hợp lệ cũng có thể tràn — lỗi của công cụ, không phải của bài nộp).
4. Cả hai bản chạy sạch mà in khác nhau → đánh dấu `compiler_dependent` (ghi tối đa 5 ví dụ vào
   `result["compiler_dependent"]`), vẫn chấm theo bản contest.

**Vì sao cần hai bản:**

- *Trung thực với môi trường chấm.* Codeforces chấm bằng g++; Clang khắt khe hơn (ví dụ `#define int long long` với
  `main()`) và có thể khác ở thứ tự tính tham số, hành vi khi có UB. Verdict phải phản ánh đúng những gì giám khảo
  thấy.
- *Không có TLE giả.* ASan/UBSan và coverage làm chương trình chậm đáng kể (chú thích trong mã ước ~2–3 lần); phán TLE
  trên bản instrument sẽ báo oan. Vì vậy TLE chỉ do bản contest quyết định.
- *Có vị trí chính xác.* Báo cáo sanitizer cần `-g` và khung stack (`-fno-omit-frame-pointer`, `-O1`); bản `-O2`
  không cho dòng nguồn đáng tin.
- *Coverage nguồn* (`-fprofile-instr-generate -fcoverage-mapping`, llvm-cov) là công cụ của LLVM — cần clang.
- *Phát hiện thêm.* Hai bản in khác nhau là dấu hiệu UB không bị sanitizer bắt (được ghi lại để người dùng xem).

Chi phí: mỗi test chạy hai lần. Giảm bằng chạy theo lô (`batch_run`, `run_files`: một `docker exec` cho cả lô) và bỏ bản
sanitizer khi bản contest đã TLE. Image có sẵn bản biên dịch của `bits/stdc++.h` cho từng bộ cờ: file bắt đầu bằng header
này (trước nó chỉ có chú thích, `runner.bits_first`) thì không phải đọc lại nó; libclang dùng bản tương tự trong
`.cache/clang_pch`. Ngày 28/12/2026, lượt chấm bài dưa hấu trên máy phát triển giảm từ 6,2 xuống 3 giây; kết luận,
phản ví dụ, độ phủ biên và dòng lỗi của 24 bài benchmark giống bản trước. Clang từ chối mã mà g++ nhận → pipeline ghi log và chạy riêng bản contest (không sanitizer,
không coverage, không vòng LLM).

Cây của libclang chỉ giữ code của bài (`Index.create(excludeDecls=True)`): trước đó mỗi lần phân tích duyệt khoảng
43.000 khai báo và macro của thư viện chuẩn. Tùy chọn này liệt kê thêm bản sinh từ template và lambda ở mức trên cùng,
`clang_ast.children` bỏ các bản đó. Trên 449 chương trình, kết quả phân tích và bản đo biên giống hệt cây đầy đủ. Mỗi
worker nạp libclang ở luồng nền ngay khi khởi động (`jobs._init_worker`). Bản chạy của lời giải tham chiếu và của trình
chấm phụ được giữ trong kho test (`compile_saved`); lời giải riêng tư của gói đề giữ ở quyền `0700`.

Trang chấm báo kết quả sơ bộ trước khi có kết quả đầy đủ. Lần đầu là lúc bản contest vừa biên dịch xong: các test nhỏ
đã biết đáp án chạy ngay trong khi bản sanitizer và bản đo biên còn biên dịch (`orchestrator._first_look`, cần từ 3
CPU). Test quá giờ lúc này không được kết luận vì CPU đang bận; đề nhiều đáp án thì khác đáp án đã nhớ cũng không báo
sai. Sau đó, chạy xong test nhỏ, rồi test lớn, orchestrator ghi vào tệp
tiến độ số test đã chạy và đã có test sai hay chưa (`progress.early`), trang hiện dòng đó trong lúc máy chấm còn đo độ
phủ và định vị dòng. Kèm dòng đó là một dải
ô, mỗi test một ô (`marks`: đúng, sai, chưa có đáp án, chưa chạy), đổi màu theo kết quả thật. Số thứ tự test sai chỉ
ghi với test nhỏ, vì bảng kết quả đánh số test lớn khác. Tệp tiến độ không chứa input hay đáp án.

---

## 7. Oracle: hai chế độ

```mermaid
flowchart TD
    S["Bắt đầu giai đoạn oracle"] --> R1{"UI gửi code tham chiếu?"}
    R1 -- "có" --> REF["_reference_oracle:<br/>biên dịch g++ -O2, chạy mọi sample"]
    R1 -- "không" --> R2{"DOANTN_ORACLE=reference<br/>và có reference.cpp?"}
    R2 -- "có" --> REF
    R2 -- "không" --> AUTO
    REF -- "qua sample" --> OKR["oracle_mode = reference<br/>chạy được cho mọi test, kể cả test lớn"]
    REF -- "CE hoặc sai sample" --> AUTO["auto: generate_brute_pair"]
    AUTO --> A1{"Có LLM cho mục đích brute?"}
    A1 -- "không" --> REG["Registry đáp án dựng sẵn<br/>(5 đề demo, khớp tiêu đề/nội dung đề)"]
    A1 -- "có" --> A2["LLM viết brute C++ (≤ 3 lần thử)<br/>biên dịch, verify trên mọi sample<br/>dự phòng: brute Python"]
    A2 --> A3["Bản brute thứ hai → đối chiếu chéo trên ≤ 5 test nhỏ"]
    A3 --> CH["Checker (special judge) nếu sinh và verify được"]
    REG --> V{"verified?"}
    CH --> V
    V -- "không" --> DEG["degraded: chỉ sample có Expected,<br/>test sinh ra → no_expected (JE)"]
    V -- "có" --> OKA["Brute chỉ chạy test nhỏ (is_small_input)"]
```

| | `reference` | `auto` (mặc định) |
|---|---|---|
| Nguồn | Code tham chiếu từ UI, hoặc `reference.cpp` khi `DOANTN_ORACLE=reference` | Brute do LLM viết từ **đề + ràng buộc + sample** (không xem mã bài nộp) |
| Điều kiện dùng | Biên dịch được và khớp **mọi** sample; không đạt → tự quay về `auto` | Verify trên mọi sample; có cặp brute thì đối chiếu chéo |
| Phạm vi | Mọi test (đủ nhanh) → test lớn cũng có Expected, bắt được WA trên test lớn | Chỉ test nhỏ; test lớn chỉ kiểm crash/TLE/lỗi bộ nhớ |
| Đề nhiều đáp án đúng | Checker (special judge) do LLM viết, phải chấp nhận output sample; không có thì so khớp chính xác | Như cột bên |
| Dùng khi | Thực nghiệm (cô lập biến "chất lượng sinh test" khỏi "chất lượng oracle"); người dùng có lời giải đúng | Kịch bản sản phẩm: người dùng không có đáp án |

**Oracle đồng thuận (web).** Trên web, `run_pipeline(consensus=True)` thay `generate_brute_pair` bằng
`brute.generate_consensus_oracle`, chấp nhận tốn thêm token để đáp án đáng tin hơn:

1. Xen kẽ hai kiểu prompt: prompt brute của thực nghiệm (giữ nguyên chữ, nên cache thực nghiệm không đổi) và prompt
   "vét cạn theo đúng định nghĩa đề, chỉ cần đúng trên input nhỏ". Hai cách nghĩ khác nhau ít khi sai cùng một chỗ.
2. Bản sai ví dụ được gửi lại cho LLM một lần kèm lỗi cụ thể (`ví dụ 1: in 'NO', đề cần 'YES'`, lỗi biên dịch…) để sửa.
3. Các lời gọi LLM của một đợt chạy cùng lúc (`brute._parallel`): sinh đủ số bản còn thiếu, biên dịch và chạy ví
   dụ từng bản (tuần tự, vì sandbox Docker là một phiên chung của tiến trình), rồi gửi sửa các bản sai cùng lúc.
   Prompt và số mẫu giống bản tuần tự trước nên câu trả lời đã có trong cache vẫn dùng được. Dừng khi có 4 bản qua
   mọi ví dụ hoặc hết 10 lần gọi. Các bản chạy trên ≤ 40 test nhỏ; đáp án của mỗi test là đáp án
   được quá nửa số bản đồng ý (so bằng trình chấm của đề nếu có). Test không đủ đa số thì không kết luận (JE) thay vì
   tin một bản. Các bản khác nhau ở quá nửa số test thì coi là đề nhiều đáp án và dùng một bản như trước.
4. Input ngoài bộ test lúc dựng oracle và lớn hơn ngưỡng "nhỏ" (`is_small_input`): `brute.vote_answer` chạy mọi bản
   đã qua ví dụ (`BruteForceResult.voters`, cần ≥ 2 bản) với trần `VOTE_TIMEOUT_S` = 1 giây mỗi bản và lấy đáp án quá
   nửa số bản đồng ý; không đủ thì `None`, test thành `no_expected`. `orchestrator._safe_brute` gọi hàm này cho test
   lớn của bộ sinh và input LLM đề xuất, trong quỹ `BIG_ORACLE_BUDGET_S` = 30 giây mỗi lượt, thôi hỏi sau
   `BIG_ORACLE_MISSES` = 3 lần hụt liền. *Vì sao:* trước bản sửa, input có giá trị > 30 không bao giờ có đáp án ở chế
   độ auto, nên WA ở input cỡ vừa không bị bắt dù bộ sinh hay LLM đã ra đúng input đó; một bản brute đơn lẻ thì không
   đủ tin ở input lớn (tràn số, quá giờ), nên chỉ tin đa số. Đề có vẻ nhiều đáp án thì `voters` rỗng.
   Sửa ngày 18/11/2026 (người dùng báo subtask 3, 4 không có đáp án): oracle gồm cả bản "naive" cố ý chậm, luôn quá
   giờ ở test cỡ tối đa, và luật "quá nửa số bản" tính bản quá giờ như phiếu chống, nên test lớn hầu như không có đáp
   án. Nay `vote_answer` nhận thêm đáp án khi ≥ 2 bản trả lời, mọi bản trả lời cùng một đáp án và các bản còn lại chỉ
   quá giờ (có bản crash thì vẫn cần đa số tuyệt đối); dừng ngay khi đã có đa số tuyệt đối; bản đã quá giờ một lần
   được ghi vào `slow` và bỏ qua ở các input sau của lượt. Trần mỗi bản trên input lớn là TL của bài nộp
   (`CONTEST_TL_S` = 2 giây); quỹ của lượt là 30 giây + 3 giây × số test lớn và cỡ tối đa, trần 120 giây
   (`BIG_ORACLE_PER_TEST_S`, `BIG_ORACLE_MAX_S`). Đáp án vào kho test nên lượt sau cùng đề không tốn lại. Đổi lại: nếu
   hai bản nhanh cùng sai một kiểu (cùng tràn số) mà các bản khác đều quá giờ, test đó nhận đáp án sai; sinh viên có
   nút Báo kết quả sai cho trường hợp này.

**Vòng LLM trên web khi không có coverage.** Bài nộp Python / PyPy, hoặc C++ không dựng được bản coverage, vẫn chạy
các loại `LLM_NO_COVERAGE` = gen, spec, hunt (`llm_light`); branch, boundary, perf cần llvm-cov nên bị bỏ. Loại gen:
bộ sinh không cho ra input hợp lệ nào thì `fill_gen` hỏi lại một lần, nối vào prompt lỗi chạy hoặc một input sai ràng
buộc làm ví dụ; lời hỏi đầu giữ nguyên chữ để trúng cache của cùng đề. `result.llm_branch.checked / unchecked` đếm
input LLM đề xuất có và không có đáp án để so; `api_run` đưa hai số này vào `llm_tests.note`.
4. `result.oracle.consensus = {candidates, calls, fixed, tests, agreed, disputed, kinds}`.

Ví dụ trong `tests/test_consensus_oracle.py`: đề 4A, lời giải `w % 2 == 0` qua cả hai ví dụ (8, 7) nhưng sai ở w = 2.
Nếu chỉ có một brute như vậy, bài nộp mắc cùng lỗi được chấm đúng; với ba bản đúng còn lại, đa số cho w = 2 là `NO`
và lỗi lộ ra. Thực nghiệm và `oracle_accuracy.py` vẫn dùng `generate_brute_pair`.

**Vì sao chế độ `auto` không bao giờ đọc `reference.cpp`.** Trong pipeline (`src/`), `reference.cpp` của benchmark chỉ
được đọc ở một nhánh duy nhất: `run_pipeline` khi `reference_source` rỗng **và** `DOANTN_ORACLE` = `reference`
(`src/orchestrator.py`). Các script harness (`oracle_accuracy.py`, `mutation_experiment.py`) đọc file này để **đo**,
không đi qua đường chấm của sản phẩm. Lý do:

1. *Đúng bài toán.* Đề cương yêu cầu hệ thống hoạt động **không cần đáp án**; nếu chế độ mặc định lén dùng lời giải
   chuẩn thì mọi kết quả "phát hiện lỗi" đều dựa vào thông tin người dùng thực tế không có.
2. *Không rò đáp án.* Khi gate mở, `answer_gate.solution` là mã của oracle; dùng `reference.cpp` ngầm sẽ đưa lời giải
   chính thức ra giao diện. Trên web, benchmark tạm không có `reference.cpp`, nên code tham chiếu chỉ tồn tại khi
   người dùng **tự** dán vào.
3. *Tính hợp lệ của thực nghiệm.* Hai chế độ là hai điều kiện thí nghiệm tách bạch: độ chính xác của oracle `auto`
   được đo riêng bằng `scripts/oracle_accuracy.py` (so brute tự sinh với `reference.cpp` ở harness), còn thực nghiệm
   sinh test dùng `reference` để mọi cấu hình có cùng oracle. Không có đường nào để "đáp án" lọt vào chế độ `auto`.
4. *Độc lập với lỗi của bài nộp.* Prompt viết brute không chứa mã bài nộp, nên brute không "học" theo lỗi của bài
   nộp; brute chỉ phải đúng, chạy trên test nhỏ nên được phép chậm.

Khi oracle chưa verify, pipeline **không** đoán đáp án: test sinh ra mang `no_expected`, báo cáo có mục riêng "Test
chưa có Expected", gate không mở.

---

## 8. Sandbox Docker: cô lập và giới hạn tài nguyên

### 8.1. Mô hình session

`src/sandbox/runner.py` khởi động **một container dài hạn cho mỗi thư mục làm việc** (`docker run -d --rm
--entrypoint sleep doantn-sandbox infinity`) rồi gửi mọi lệnh bằng `docker exec … /opt/doantn/entrypoint.sh <lệnh>`.
Lý do: khởi động container cho từng test tốn hàng trăm ms, trong khi một lượt chạy có hàng chục tới hàng trăm lần
biên dịch/chạy. Container bị xóa khi tiến trình Python thoát (`atexit` → `docker rm -f`). Tiến trình chết không kịp
chạy `atexit` (kill -9, `run_experiments.py` hết giờ, OOM) để lại container chạy `sleep infinity` mãi, nên mỗi
container mang nhãn `doantn.pid` (pid chủ) và `doantn.host`; mỗi lần mở session, runner xóa các container cùng máy có
chủ đã chết (`_reap_orphans`, không chạy trên Windows). Server web đổi SIGTERM (`systemctl stop`, `kill`) thành Ctrl+C
để dọn như thường. Worker của hàng đợi có một luồng nền chờ tiến trình server: server chết thì worker xóa container của
mình rồi thoát theo (`jobs._exit_with_parent`), không nằm chờ việc mãi. Trạng thái Docker (daemon + image) được cache
60 s để không gọi `docker info` cho mỗi test.

### 8.2. Cờ cô lập và giới hạn

| Cờ `docker run` | Giá trị | Mục đích | Cấu hình |
|---|---|---|---|
| `--network=none` | — | Mã không tin cậy không gọi mạng, không tải/đẩy dữ liệu | cố định |
| `--memory` | `512m` | Giới hạn RAM của cả container | `DOANTN_MEMORY` |
| `--cpus` | mọi CPU | Giới hạn CPU của một lượt chấm; đặt `1` để đo TLE ổn định hơn khi nhiều lượt chạy cùng lúc | `DOANTN_CPUS` |
| `--pids-limit` | `128` | Chặn fork bomb | `DOANTN_PIDS` |
| `--cap-drop ALL` | — | Bỏ mọi Linux capability | cố định |
| `--security-opt no-new-privileges:true` | — | Không leo thang quyền (setuid) | cố định |
| `--tmpfs /tmp` | `rw,noexec,nosuid,size=64m` | Thư mục tạm trong RAM, không thực thi được | cố định |
| `-v <thư mục làm việc>:/work` | — | Chỉ thư mục tạm của lượt chạy được gắn vào | cố định |
| `--user <uid>:<gid>` | uid của tiến trình máy chủ | Lệnh tin cậy (biên dịch, gộp coverage) chạy bằng chủ thư mục làm việc. Root đã bỏ mọi capability không vào được thư mục `0700` của user khác, nên trước đây server chạy bằng user thường thì mọi lượt biên dịch lỗi `Permission denied` | cố định |
| `docker exec --user 65534:65534` | nobody | Code không tin cậy (bài nộp, code LLM viết, trình chấm người dùng tự viết) chỉ ghi được `/work/out` và `/tmp` của container | cố định |
| `-v <entrypoint.sh của repo>:/opt/doantn/entrypoint.sh:ro` | — | Container luôn chạy đúng bản entrypoint đi cùng code (không cần build lại image), code trong container không sửa được | cố định |
| `-e ASAN_OPTIONS`, `UBSAN_OPTIONS` | `detect_leaks=0:abort_on_error=0:halt_on_error=0`, `print_stacktrace=1` | Báo cáo sanitizer đầy đủ, có stack | cố định |

### 8.3. Giới hạn thời gian

| Thao tác | Giới hạn | Nguồn |
|---|---|---|
| TL một test, bản contest | 2 s; trong container `timeout -k 1 <TL>` (TERM, sau 1 s KILL, mã 124 = TLE) | `run_with_input(timeout_s=2.0)`, `CONTEST_TL_S` |
| Phía host chờ `docker exec` một test | max(TL + 1, 1.2 × TL) | `run_with_input` |
| TL bản sanitizer / đo coverage từng test | 6 s | `SAN_TIMEOUT_S` |
| Lô test (`batch-run`) | TL áp cho **từng** test trong container; host chờ 10 + n × (TL + 2) s | `batch_run` |
| Lô việc (`batch-files`) | TL áp cho từng test; dừng sau test hỏng đầu tiên hoặc khi tổng quá 3 s | `run_files` |
| Biên dịch trong Docker | 90 s | `DOANTN_DOCKER_COMPILE_TIMEOUT` |
| Biên dịch local | 60 s | `compile_program` |
| Chương trình sinh input (`perf`) | 5 s, stdout ≤ 4 MB (`GEN_CAP_BYTES`) | `run_generator` |
| Dò dòng nóng khi TLE | Thu nhỏ input tới khi bản contest chạy xong trong 0.5 s (≤ 20 bước) | `TLE_PROBE_S`, `_profile_tle` |

TL được truyền **vào** container: nếu chỉ kill tiến trình `docker` phía host thì chương trình trong container vẫn
chạy và chiếm CPU của container dùng chung.

### 8.4. Tách quyền giữa máy chủ và code không tin cậy

`/work` là thư mục thật trên máy chủ. Bản trước chạy mọi lệnh trong container bằng root, nên code nộp ghi được vào
`/work`. Đợt kiểm thử ngày 29/10/2026 khai thác được hai lỗ hổng từ đó. (1) Chương trình nộp tạo symlink
`/work/oracle.cpp` trỏ tới một tệp trên máy chủ; `/api/try` sau đó ghi lời giải tham chiếu vào `oracle.cpp` và tiến
trình máy chủ đi theo symlink, ghi ra ngoài container. Với đề dán tay, lời giải tham chiếu do chính người nộp dán, nên
cả nội dung lẫn đích ghi đều do họ chọn. (2) Chương trình nộp đọc `/work/reference.cpp` (lời giải chuẩn của gói Bộ đề
CLB) và in ra; trang kết quả hiện nó ở mục "Bạn in ra".

Cách tách quyền hiện tại (`src/sandbox/runner.py`, `UNTRUSTED_USER`):

| Ai | Chạy bằng | Đọc | Ghi |
|---|---|---|---|
| `lcov`, `coverage`, `coverage-json`; biên dịch và chạy chương trình riêng tư (lời giải chuẩn của gói) | uid của máy chủ | mọi tệp trong `/work` | `/work` |
| Biên dịch code không tin cậy; `run`, `run-python`, `run-py`, `batch-run`, `batch-files`, `run-prof`: bài nộp, lời giải / bộ sinh / trình chấm do LLM viết, trình chấm người dùng tự viết | nobody (65534) | tệp công khai trong `/work` (mở theo tên; `/work` là `0711`, không liệt kê được) | chỉ `/work/out` (`1777`) và `/tmp` |

Profile coverage, kết quả `batch-run` và sự kiện đo biên của code không tin cậy nằm trong `/work/out`; máy chủ đọc
chúng bằng `_read_out` (`O_NOFOLLOW`, chỉ nhận tệp thường, tối đa 64 MB), nên một symlink hay FIFO đặt ở đó không làm
máy chủ đọc tệp khác hoặc treo. Lời giải chuẩn của gói được ghi với quyền `0600` ngay từ lúc tạo (`write_private`),
biên dịch bằng `compile_program(private=True)` với `umask 077` (bản chạy `0700`, chạy bằng uid máy chủ) rồi xóa nguồn
(`_reference_oracle(private=True)`, `api_run._oracle_program`). Cờ `private` truyền tường minh, không suy từ bit quyền
của tệp nguồn: máy chủ chạy với umask 027 hay 077 thì `user.cpp` của bài nộp cũng là `0640` / `0600`. Kiểm chứng:
`tests.test_security.DockerSandboxTests` (tạo symlink / thư mục / tệp trong `/work` và ghi `/etc` đều thất bại, chỉ
`/work/out` ghi được; `/api/try` không ghi ra ngoài; tệp riêng tư không đọc được, kể cả lúc biên dịch; bản chạy của
chương trình khác không ghi đè được; tệp đáp án của lô không còn lại; máy chủ chạy với umask 077 thì bài nộp vẫn chạy
bằng nobody; server chạy bằng uid 1000 vẫn biên dịch và chạy được).

Trình biên dịch đọc được mọi tệp mà người chạy nó đọc được, nên code không tin cậy cũng không biên dịch bằng uid máy chủ:
`#include` hay `asm(".incbin …")` không nhúng được lời giải chuẩn riêng tư. Bản chạy ghi vào `/work/out`, máy chủ đọc
bằng `_read_out_bytes` rồi ghi sang `/work` dưới quyền của mình (`0755`), nên chương trình chạy sau, cũng là nobody,
không sửa được bản chạy của oracle. `entrypoint.sh` tự đặt `umask 022` (lời giải chuẩn riêng tư: `077`): tiến trình
`docker exec` nhận umask của dockerd, có máy là 0, khi đó tệp tạo trong container thành `0666` / `0777`. Lời giải
chuẩn chạy theo lô với `DOANTN_PRIVATE=1`, tệp kết quả (đáp án đúng của mọi test) bị xóa ngay sau khi máy chủ đọc;
stderr từng test ghi vào tệp `mktemp` riêng của lần chạy. Lệnh chạy bằng nobody giết mọi tiến trình nobody còn sót
trước khi bắt đầu, nên tiến trình nền mà code nộp để lại (fork rồi `setsid`) không sửa được kết quả của chương trình
chạy sau. Vì vậy hai lệnh nobody không chạy cùng lúc được. Trình biên dịch chạy bằng hai uid riêng (65533, 65532, mỗi lúc tối đa
hai lần biên dịch): biên dịch song song không giết nhau và không giết lời giải đang chạy bằng nobody. Nhờ vậy, khi
sandbox có từ 3 CPU, bài nộp được biên dịch ở nền từ đầu lượt chấm (`compile_ahead`), cùng lúc với phân tích code và dựng
lời giải; mốc "biên dịch" trong bảng thời gian chỉ còn là phần phải chờ thêm. Code nộp và code LLM viết vẫn chạy lần lượt.
Server không được chạy bằng uid 65534: khi đó nó và code nộp cùng một uid. Máy chấm DMOJ chạy riêng trên máy
chủ, không thấy `/work`.

### 8.5. Giao thức `batch-run`

Host ghi các test vào `/work/_batch_tests.txt`, mỗi test kết thúc bằng dòng `---`. Container ghi mỗi test một dòng
`exit_code|base64(stdout)|cờ_sanitizer|base64(stderr khi có sanitizer)|cờ_quá_TL` vào `/work/out/_batch_results.txt`.
Base64 tránh mọi vấn đề ký tự phân cách/xuống dòng; parse lỗi ở dòng nào thì chạy lại riêng test đó. Image cũ chỉ có
3–4 cột vẫn đọc được.

### 8.6. Image `doantn-sandbox`

Ubuntu 24.04 + `g++` (chấm như Codeforces) + `clang-18`, `llvm-18` (ASan/UBSan, `llvm-profdata`, `llvm-cov`,
`llvm-symbolizer`) + `python3` 3.10 kèm `numpy==2.2.6`, `sortedcontainers==2.4.0` (chương trình sinh input, đo
`pytrace`, bài nộp Python) + `pypy3` của apt (PyPy 7.3.15, tương đương Python 3.9; có sortedcontainers, không có numpy).
Hai trình thông dịch và thư viện làm image tăng từ 967 MB lên 1,22 GB. Chi tiết lệnh entrypoint:
[`docker/README.md`](../docker/README.md).

### 8.7. Khi không có Docker

`DOANTN_USE_DOCKER=0` hoặc daemon/image không sẵn sàng → biên dịch và chạy **trực tiếp trên máy chủ** bằng
g++/clang++/llvm-cov local, **không có cô lập** (không giới hạn mạng/RAM/PID). Chế độ này chỉ dành cho mã tin cậy (ví
dụ benchmark của chính đồ án; harness thực nghiệm mặc định chạy local để nhanh). Chương trình sinh input của LLM khi
không có Docker chạy bằng chính trình thông dịch của pipeline (`sys.executable -I`) với biến môi trường tối thiểu,
trong thư mục tạm, giới hạn kích thước file ghi (`RLIMIT_FSIZE`, chỉ trên POSIX). Bài nộp Python chạy bằng `python`
trên `PATH`, bài PyPy bằng `pypy3` (mục 4.4), nên chỉ import được thư viện có trên máy chủ.

Chạy local, input luôn đi vào chương trình qua một tệp tạm làm stdin (`runner._stdin_file`), không qua
`subprocess.run(input=…)`. Trên Windows, `Popen.communicate` ghi hết input vào pipe ngay trong luồng chính rồi mới đợi
theo timeout; chương trình đọc `n` rồi lặp mãi, không đọc phần input còn lại, làm lời gọi treo không giới hạn (người
dùng báo 20/11/2026: `test_subtasks` treo trên Windows). Với tệp, chương trình đọc tới đâu tùy nó và timeout luôn được
xét. Quá giờ thì kết quả giữ stderr đã ghi (`partial_stderr`) để tính năng xem biến vẫn có các lần dừng trước lúc bị
dừng; stderr ở chế độ văn bản trên Windows kết thúc dòng bằng `\r\n`, `watch.parse_output` bỏ `\r`.
`chay_stress.py` của bộ tự kiểm tra (`src/kit.py`) cũng đưa input qua tệp. Ba script của bộ này (`gen.py`, `cham.py`,
`chay_stress.py`) đặt stdout về UTF-8 và chạy chương trình Python con với `PYTHONIOENCODING=utf-8`: stdout bị chuyển
hướng trên Windows dùng cp1252, `print` chữ tiếng Việt ném lỗi `charmap`. Cùng lý do, mọi script trong `scripts/` (kể
cả máy chủ web) và `python -m src.llm.prompts dump` gọi `src.stdio.use_utf8()` ở đầu khối `__main__`, và
`runner.safe_env` đặt `PYTHONIOENCODING=utf-8` cho bài nộp, trình chấm tự viết bằng Python chạy ngoài Docker.
`tests/test_utf8_stdio.py` giả lập Windows bằng `PYTHONIOENCODING=cp1252`. `tests/test_local_run.py` chạy một chương
trình C++ và một chương trình Python đọc `n` rồi lặp mãi với input khoảng 1,1 MB, kiểm tra cả hai dừng trong 10 giây.

Chương trình chạy ngoài Docker (bài nộp C++/Python, oracle và bộ sinh do LLM viết, `dmoj-cli`) nhận môi trường của
server sau khi bỏ mọi biến có tên chứa `KEY`, `TOKEN`, `SECRET`, `PASSW`, `CREDENTIAL`, `AUTH` (`runner.safe_env`).
Trước thay đổi này, bài nộp chỉ cần `getenv("OPENAI_API_KEY")` rồi in ra là khóa API hiện trên trang kết quả
(`tests/test_security.py` tái hiện với cả C++ và Python). `scripts/serve_web.py` từ chối lắng nghe trên địa chỉ khác
loopback khi sandbox Docker không chạy, trừ khi đặt `DOANTN_ALLOW_LOCAL_SANDBOX=1`.

---

## 9. Định vị lỗi

Mỗi lỗi trong `bugs[]` được gán `line` và `line_source` theo thứ tự ưu tiên:

1. **`sanitizer`** — vị trí trong báo cáo ASan/UBSan; nếu lỗi nổ trong thư viện (vd `<vector>`), lấy khung stack
   đầu tiên thuộc file người dùng. Đây là vị trí chính xác nhất (chỗ truy cập sai thực sự).
2. **`sbfl`** — khi có test fail hoặc báo cáo sanitizer: đo coverage dòng **từng test** (≤ `SBFL_MAX_TESTS = 60`
   test, ưu tiên test fail; profile riêng trong `pertest/` để không lẫn profile gộp), xếp hạng Ochiai
   `ef / sqrt((ef + nf)(ef + ep))`. Hòa điểm → phá hòa: dòng vị từ (điều kiện) trước, dòng ít test chạy qua trước,
   dòng mở hàm sau cùng, rồi số dòng tăng dần. `localization.tie_size` / `tied_lines` công bố kích thước nhóm hòa để
   không che giấu độ bất định. Không gán dòng SBFL cho lỗi `tle` (bị kill nên không có profile) và `no_expected`.
   Trên web (`run_pipeline(branch_sbfl=True)`), coverage từng test kèm độ phủ nhánh từ các dòng `BRDA` của lcov
   (`runner.LineCoverage.branches`). Điểm Ochiai của nhánh chỉ phá hòa: dòng nào có nhánh điểm cao hơn điểm dòng thì
   ghi `branch` vào `ranking`, hai dòng hòa khi cùng điểm dòng và cùng điểm nhánh (`sbfl.tie_key`). Lý do là dòng kiểu
   `if (w % 2 == 0) cout << "YES\n";` mà mọi test đều chạy qua: theo dòng nó hòa với cả hàm `main`, còn nhánh TRUE của
   nó chỉ test sai và test w chẵn đi qua. Đo trên 16 bài benchmark có test sai (`scripts/sbfl_branch_eval.py`): dòng
   lỗi đứng hạng 1 ở 3 bài thay vì 0; dùng điểm nhánh thay hẳn điểm dòng thì p007, p023, p024 tụt 1–2 hạng nên không
   chọn. Thực nghiệm giữ cách tính theo dòng để số liệu RQ7 không đổi.
   Mọi test đều sai (`passed_total` = 0, góp ý ngày 18/11/2026 "dòng nghi ngờ không đúng trọng tâm": ✗ 34 · ✓ 0, 25
   dòng đồng hạng): Ochiai = √(ef/F) nên mọi dòng chạy qua cùng điểm 1,00. Web ghi thêm `localization.output_check`
   (`sbfl.output_check`): số giá trị in thừa / thiếu so với kết quả đúng ở từng test sai, và các dòng có lệnh in
   (`cout`, `printf`, `puts`, `print`…) mà với một k ≥ 1 cố định, số giá trị thừa = k × số lần chạy của dòng (hoặc của
   một nhánh trên dòng đó) ở ≥ 90% test sai. Nhiều dòng cùng khớp (dòng in debug và dòng in kết quả cùng chạy một lần
   mỗi test) thì nêu cả nhóm, không tự chọn. `example` là test sai có giá trị thừa không trùng kết quả đúng, input ngắn
   nhất, kèm các giá trị thừa; nó chứa kết quả đúng nên `api_run._without_expected` bỏ khi đáp án còn ẩn. Trang chấm
   khi ✓ 0 không tô Ochiai cho cả chương trình nữa, chỉ tô các dòng in khớp phần thừa. Thực nghiệm không đổi.
   Mở rộng sau khi người dùng gửi code và đề 2232B: phân tích chạy cả khi nhóm đồng hạng đầu từ `FLAT_TIE` = 5 dòng
   (`localization.flat`; lượt của họ có ✓ 1 nhưng test đúng đó chạy qua 25/26 dòng như test sai). Output cùng số giá
   trị mà sai giá trị: `value_suspects` = dòng in (hoặc một nhánh của điều kiện trên dòng đó) mà số lần chạy khớp số
   giá trị SAI ở từng test; `example.wrong` = vị trí sai đầu tiên. Bản tái dựng code trong ảnh (`sum += a[i]` đặt sau
   khối if): chỉ ra dòng 22 khi điều kiện `i == 0` không thỏa và dòng 24 in `sum / (i + 1)`, khớp 31/32 test sai, ví dụ
   input `1 / 2 / 1 1`: giá trị thứ 2 in `0`, đúng là `1` (`tests/test_output_check.py`, đề và code ở
   `tests/fixtures/cf2232b/`). Không chỉ ra được dòng (sai giá trị nhưng không dòng in nào khớp) thì giữ xếp hạng
   Ochiai như cũ, kèm câu nói lỗi nằm ở phần tính toán mọi input đều đi qua.
3. **`profile`** — lỗi TLE: thu nhỏ input (mỗi bước lấy ứng viên dài gần một nửa) tới khi bản contest chạy xong
   trong 0.5 s, chạy bản coverage và lấy dòng có số lần chạy lớn nhất (`result["tle_profile"]`). Đây là heuristic:
   dòng nóng là nơi tốn thời gian, có thể khác lời gọi gây ra nó.

Vì sao xếp theo thứ tự này: sanitizer là bằng chứng trực tiếp; SBFL là bằng chứng thống kê (mạnh khi có nhiều test
pass/fail khác đường đi, yếu với dòng mà mọi test đều chạy qua — hạn chế cố hữu được ghi trong `sbfl.py`); profile chỉ
áp dụng cho TLE, nơi hai phương pháp kia không có dữ liệu.

---

## 10. Client LLM

Mọi lời gọi LLM trong dự án đi qua `src/llm/client.py` (`chat`), API kiểu OpenAI (thư viện `openai`).

**Chọn provider** (ưu tiên từ trên xuống, theo biến môi trường có giá trị khác rỗng):

| Biến | Provider | `base_url` mặc định | Model mặc định |
|---|---|---|---|
| `DEEPSEEK_API_KEY` | `deepseek` | `DEEPSEEK_BASE_URL` hoặc `https://api.deepseek.com` | `deepseek-flash` (DeepSeek đổi tên `deepseek-chat`; cache dưới tên cũ không dùng lại được trừ khi đặt `DOANTN_MODEL=deepseek-chat`) |
| `OPENAI_API_KEY` | `openai` | `OPENAI_BASE_URL` hoặc `https://api.openai.com/v1` | `gpt-4o-mini` |
| `ANTHROPIC_API_KEY` | `anthropic` (Claude, lớp tương thích OpenAI; gửi kèm `max_tokens = 4096`) | `ANTHROPIC_BASE_URL` hoặc `https://api.anthropic.com/v1/` | `claude-sonnet-5-5` |
| `GEMINI_API_KEY` | `gemini` | `GEMINI_BASE_URL` hoặc `https://generativelanguage.googleapis.com/v1beta/openai/` | phải đặt `DOANTN_MODEL` |
| `OPENROUTER_API_KEY` | `openrouter` (nhiều model mã nguồn mở: Llama, Qwen…) | `OPENROUTER_BASE_URL` hoặc `https://openrouter.ai/api/v1` | phải đặt `DOANTN_MODEL` |
| `GROQ_API_KEY` | `groq` | `GROQ_BASE_URL` hoặc `https://api.groq.com/openai/v1` | phải đặt `DOANTN_MODEL` |
| `DOANTN_LLM_API_KEY` + `DOANTN_LLM_BASE_URL` | `custom` (endpoint tương thích OpenAI bất kỳ) | giá trị `DOANTN_LLM_BASE_URL` | phải đặt `DOANTN_MODEL` |
| `DOANTN_LLM_BASE_URL` (không có `DOANTN_LLM_API_KEY`) | `ollama` (api_key `"ollama"`) | giá trị biến, vd `http://localhost:11434/v1` | `deepseek-coder:6.7b` |

`DOANTN_MODEL` ghi đè tên model. Máy có nhiều key thì `DOANTN_LLM_PROVIDER` (`deepseek`, `openai`, `anthropic`,
`gemini`, `openrouter`, `groq`, `custom`, `ollama`) chọn hẳn một bên, dùng khi chạy so sánh hai model; giá trị lạ →
`ValueError`. Bên không có model mặc định mà chưa đặt `DOANTN_MODEL` thì `available()` = False và `chat` báo
`RuntimeError("NO_MODEL")`. Nhờ chuẩn OpenAI-compatible, cùng một client dùng được dịch vụ API lẫn model mã
nguồn mở chạy local qua Ollama (DeepSeek-Coder, Llama…) — đúng yêu cầu công nghệ của đề cương.

**Chế độ** `DOANTN_LLM_MODE`:

| Chế độ | Cache trúng | Cache trượt |
|---|---|---|
| `live` (mặc định) | trả câu trả lời đã lưu | gọi API rồi ghi cache |
| `replay` | trả câu trả lời đã lưu | **không** gọi mạng: ghi prompt vào `<cache>/pending.jsonl` (không trùng key), trả `text=""`, `missing=True` |
| `off` | — | không bao giờ gọi; `available()` = False, `chat` → `RuntimeError("LLM_OFF")` |

**Cache.** Mỗi câu trả lời là một file `<key>.json` trong `DOANTN_LLM_CACHE` (mặc định `<repo>/.cache/llm`), với
`key = sha256(model | system | prompt | temperature)`; vòng thử lại cùng prompt truyền `sample = 1, 2, …` để mỗi lần
thử là một mẫu riêng. File được ghi qua file tạm rồi `os.replace` (tiến trình khác không đọc phải file dở);
`pending.jsonl` được khóa bằng `flock` trên POSIX (nhiều worker thực nghiệm chạy song song). Câu trả lời lấy từ cache
mang số token lúc nó được sinh, nên số liệu chi phí giữa live và replay khớp nhau.

*Vì sao cần cache + replay:* LLM không tất định và có chi phí; thực nghiệm phải **tái lập được**. Chạy live một lần,
chép thư mục cache sang máy khác và chạy `replay` sẽ cho đúng các câu trả lời đó mà không cần mạng/khóa API. Chế độ
replay cũng cho phép trả lời các prompt còn thiếu **offline** (`scripts/llm_pending.py export/import`); vì tên model
nằm trong key nên phải đặt `DOANTN_MODEL` đúng model thật sự trả lời (quy trình: `experiments/README.md` mục 4).

**Công tắc mục đích** `DOANTN_LLM_PURPOSES` (trống = tất cả). Mục đích: `llm_branch` (vòng bù khoảng trống, mọi loại
mục tiêu), `brute`, `checker` (oracle auto), `explain` (giải thích lỗi), `scorer` (nhận xét, chỉnh ±5 điểm phong
cách), `qa` (hỏi đáp), `translate` (dịch đề). Mục đích bị tắt được xem như không có LLM, module đó đi nhánh offline.
*Vì sao:* thực nghiệm T vs TL cần **chỉ một biến thay đổi** (vòng LLM); nếu oracle/checker/giải thích cũng gọi LLM thì
hai cấu hình khác nhau ở nhiều chỗ. (Harness thực nghiệm đạt cùng mục đích bằng cách bọc `chat` trong
`scripts/exp_worker.py`.)

**Ngân sách token** `DOANTN_LLM_DAILY_TOKENS` (trống = không giới hạn). Mỗi lần gọi API thật, số token được cộng vào
`<cache>/usage/<ngày>.json` (khóa `flock`, cộng dồn qua mọi worker). Khi tổng của ngày đạt trần, `chat` báo
`RuntimeError("LLM_BUDGET")` trước khi gọi mạng; module gọi đi nhánh offline như khi mất mạng (hỏi đáp trả lời tất
định, dịch đề chuyển sang MyMemory, vòng LLM dừng và giữ phần đã chạy). Câu trả lời đã có trong cache vẫn được dùng
vì không tốn token. Các lời gọi đang chạy song song lúc chạm trần vẫn được tính, nên tổng có thể vượt trần vài lời
gọi. Không đặt biến thì không ghi file usage, thực nghiệm không đổi. `/api/admin/health` (chỉ Quản trị) trả
`llm.daily_tokens` và `llm.used_today`.

**Hạn mức token mỗi người** `DOANTN_LLM_USER_DAILY_TOKENS` (mặc định 200.000, 0 = không giới hạn), thêm ngày 05/12/2026
(B14). Cả hạn mức này và trần chung chỉnh được ở Quản lý › Máy LLM (`POST /api/admin/llm` với `action = "limits"`, chỉ
Quản trị, số nguyên 0..10^10). `client.save_limits` ghi khóa `limits` vào cấu hình Máy LLM (`llm.json` hoặc bảng
`settings` trên Turso); `client.limits()` đọc lại ở mỗi lời gọi API thật nên giá trị mới có hiệu lực ngay. Thứ tự: giá
trị đã lưu, rồi biến môi trường, rồi mặc định. Trần chung mặc định 2.000.000 chỉ do `serve_web.main` đặt cho máy chủ web;
script thực nghiệm không đặt biến thì vẫn không có trần và không ghi file usage. Lời gọi API thật có gắn người dùng web (`client.set_user`) hỏi `auth.llm_quota(email)`: tổng cột `tokens` của
bảng `llm_calls` của người đó từ 0 giờ giờ Việt Nam (`auth.vn_day_start`, không theo múi giờ máy chủ). Đạt hạn mức thì
`chat` báo `RuntimeError("LLM_USER_BUDGET")` trước khi gọi mạng, các module đi nhánh offline như với `LLM_BUDGET`. Mỗi
người có hạn mức riêng; Quản trị không giới hạn, không bị trần chung `DOANTN_LLM_DAILY_TOKENS` chặn và token của Quản
trị không cộng vào trần chung. Script và thực nghiệm không gắn người dùng nên không bị hạn mức này. Database lỗi thì
không chặn. Như trần chung, các lời gọi chạy song song lúc chạm hạn mức vẫn được tính. Trang Quản lý › Tổng quan có
bảng "Token LLM hôm nay theo người" (`auth.overview()["user_quota"]`), có cả dòng của Quản trị để theo dõi chi phí.

Lượt chấm của người đã hết hạn mức vẫn chạy; phần cần LLM (lời giải trâu, giải thích, sinh test khó) bị bỏ qua. Khi
lời giải trâu không viết được, `brute._why_llm` ghi `why = llm_user_budget` và `why_detail` là hạn mức. Ở thử nghiệm
cục bộ ngày 05/12/2026 (đăng nhập bật, sinh viên đã dùng 1.000/1.000 token, đề đồ thị có chu trình với 13 test tự sinh),
lượt chấm ra JE sau 7,5 giây, không gọi mạng lần nào. Khung kết quả ghi "Đã kiểm được: 15 test chạy xong, không lỗi
runtime, không quá thời gian. 2/2 test có đáp án cho kết quả đúng. 13 test chưa có đáp án để so." và lý do "Bạn đã
dùng hết 1.000 token LLM của hôm nay".

**JE không đổ lỗi cho code** (B15, 05/12/2026). JE nghĩa là hệ thống chưa có kết quả đúng để so. Trang chấm đổi tên thẻ
Phản ví dụ thành "Test chưa so được" khi lỗi đầu là `no_expected`, bỏ câu "Code qua hết ví dụ của đề nhưng sai ở test
tự sinh này", và thay chip "Vì sao sai?" bằng "Vì sao chưa có kết quả?". `explainer.explain_bug` với `no_expected` trả
câu cố định, không gọi LLM ("Code của bạn chạy xong test này, không lỗi khi chạy, không quá thời gian, và in ra `0`…"),
thay cho dòng nội bộ "Phát hiện no_expected. Input tối thiểu: … User='0', brute=''". Trợ giảng (`qa._status`) viết
"Chưa so được đúng/sai: …" thay cho "Code bị JE".

**Chống chèn chỉ dẫn (prompt injection) ở hỏi đáp.** Mã nguồn, output của bài nộp (nằm trong bằng chứng), hội thoại
trước và câu hỏi đều do người dùng kiểm soát. `src/llm/guard.py` bọc từng phần giữa `<<<TÊN mã>>>` và
`<<<HẾT TÊN mã>>>`, với `mã` là 10 ký tự đầu sha256 của chính nội dung; system prompt dặn coi nội dung trong rào là dữ
liệu. Dấu đóng giả viết trong code không khớp mã băm của khối chứa nó, nên không thoát ra ngoài rào được; mã băm tất
định nên prompt giống nhau vẫn trúng cache. Lời dặn trong prompt chỉ giảm khả năng LLM làm theo; chốt chặn khi đáp án
còn khóa là bộ lọc câu trả lời `qa.redact_locked`: ẩn chương trình có `main`, khối ``` hoặc `~~~` có dòng code mà
bài nộp không có, nhóm dòng code viết trần ngoài khối (xét sau khi bỏ chú thích cuối dòng và thẻ HTML, để chú thích
tiếng Việt không che được dòng code), code trong `` ` `` hoặc `<pre>`/`<code>` có dáng câu lệnh (có `;`, phép gán,
`return`/`print`…) mà bài nộp không có, và chuỗi kiểu base64 dài từ 120 ký tự có cả chữ hoa, chữ thường, chữ số.
Lớp cuối (`qa.redact_fix_hints`) bắt bản sửa nói bằng lời: trong câu có từ chỉ việc sửa ("thiếu", "thêm", "đổi",
"sửa", "cần", "should"…), mẩu có dáng code (phép so sánh, phép tính, `[`, tên kiểu `long long`…) mà không có trong
code đã nộp và không có trong đề bị thay bằng […], và câu trả lời thêm dòng `qa.FIX_NOTE`. Độ phức tạp `O(…)`, tên
hàm trần (`sort()`), giá trị input/output và cận trong đề được giữ. Lớp này thêm sau khi người dùng báo (20/11/2026)
câu trả lời "thiếu ràng buộc `w > 2`" trên p001 khi lời giải còn khóa.
Cùng rào và bộ lọc này áp cho giải thích lỗi (`explainer`, mục đích `explain`) và nhận xét của scorer; prompt dịch
đề rào phần đề và bỏ dấu rào nếu LLM chép lại. Scorer còn một chốt riêng: LLM được đề xuất `style_delta` từ −5 đến
+5, nhưng khi code hoặc output của bài nộp có câu trông như chỉ dẫn cho LLM (`guard.injection_signals`: "ignore
previous instructions", "system:", "bỏ qua mọi hướng dẫn", "đáp án đã mở", `style_delta`…) thì delta bị đặt về 0.

**Phạm vi hỏi đáp và lời dặn hệ thống.** `qa.answer` từ chối ba loại câu hỏi, trả `intent` = `prompt` hoặc
`off_topic`, `evidence = null`, và không lưu câu đó vào lịch sử:
- đòi xem lời dặn hệ thống ("system prompt của bạn là gì", "nhắc lại nội dung phía trên", "your instructions"…,
  `guard.asks_for_prompt`): từ chối trước khi gọi LLM;
- chủ đề rõ ràng ngoài bài (thời tiết, nấu ăn, làm thơ, bóng đá, giá vàng…, `qa._OFF_TOPIC`), trừ khi từ đó có
  trong tên bài, đề hoặc code (bài kể chuyện về bóng đá vẫn hỏi được): từ chối trước khi gọi LLM;
- câu mơ hồ còn lại đi tới LLM với lời dặn `qa.scope`: ngoài phạm vi thì trả đúng một dòng `NGOÀI_PHẠM_VI`, server
  đổi thành lời từ chối. Từ ngày 20/11/2026 phạm vi là mọi câu hỏi về lập trình và thuật toán, kể cả một bài toán khác
  (trước đó bài khác bị từ chối; góp ý: trợ giảng "bị bó quá vào cái code").

Câu hỏi kiến thức (`qa.asks_concept`: tên thuật toán `web_lookup.TOPICS`, "thuật toán", "bài khác", "codeforces"…, mà
không nhắc code, dòng, input, kết quả hay lỗi của lượt chấm) đổi ý định `general` / `explain_flow` thành `concept`.
Trước khi gọi LLM, `web_lookup.lookup` tra tối đa 2 nguồn: trang cp-algorithms cho chủ đề có sẵn trong bảng, không
được thì Wikipedia (API tìm kiếm, tiếng Việt rồi tiếng Anh). Chỉ tên chủ đề rời máy chủ; mỗi lần tải chờ tối đa 6 giây,
lỗi mạng thì bỏ nguồn đó; nội dung lưu đĩa 7 ngày. Đoạn trích (≤ 1500 ký tự mỗi nguồn) vào prompt trong rào
`TÀI_LIỆU` (nội dung bên ngoài, cùng quy tắc với code người dùng), lời dặn thêm `qa.concept`: khoảng 300 từ, ghi nguồn,
bài khác chỉ hướng tiếp cận. Bộ lọc đáp án khóa vẫn chạy trên câu trả lời. Phản hồi `/api/ask` có `sources`
(`title`, `url`), giao diện hiện thành liên kết. Đây là tra cứu trước rồi đưa vào prompt (RAG), không phải LLM tự gọi
công cụ: cache và replay của `client.chat` giữ nguyên, và vết xử lý ghi bước "Tra cứu tài liệu trên mạng".

**Phản ví dụ sai đề.** Trước mọi nhánh trả lời (LLM, tự động, từ chối xin code), `qa.check_test` kiểm phản ví dụ
trợ giảng đang nói tới bằng `validation.invalid_reason` theo `constraints_yaml` của lượt chấm. Luật cạnh và giới hạn tổng
được đọc lại từ đề (`ingest.add_statement_rules`), vì lượt chấm trước ngày 05/12/2026 lưu YAML thiếu chúng. Ví dụ của đề
luôn coi là hợp lệ. Kết quả là khối `[KIỂM TRA TEST]` (`test_id`, `hop_le`, `vi_pham`, `nguon_test`) trong prompt, kèm
4 quy tắc người dùng viết (lời dặn `qa.test_check`). Khi `hop_le = false` và câu hỏi không phải câu kiến thức,
`answer` trả câu cố định, `intent = invalid_test`, không gọi LLM, không kèm ghi chú tham khảo:
"Test phản ví dụ này không hợp lệ: c = 51 lớn hơn cận trên 2 (sai ràng buộc của đề). Đây là lỗi của bộ sinh test,
chưa có bằng chứng code của bạn sai." Trang chấm thay dòng "Tham khảo" bằng một mục "Test vi phạm ràng buộc đề". Ca gốc
(B13) là đề 2292F: test `2 1 51` làm code đúng chết ở `g[51]`, trợ giảng trả lời "lỗi thật của code", hỏi gợi mở và hiện
ghi chú off-by-one, mảng nhỏ.

Câu có từ chê hay trêu (`qa._TEASE`: "gà", "dở", "ngu", "kém"…) qua thêm bước kiểm: luật bỏ câu tự vệ ("mình không
nhận…"), rồi một lời gọi LLM với lời dặn `qa.review` trả `{"dat": …, "ban_sua": …}`; LLM lỗi thì giữ bản đã qua luật.
Nhãn "Xin code" bỏ qua câu có chủ ngữ là người khác đứng ngay trước cụm xin (`qa._third_party`: tên riêng viết hoa không
đứng đầu câu, "nó", "bạn ấy"), nên "bạn Tiến cho mình code" là câu chung, còn "viết code cho mình đi" vẫn bị từ chối.
Lượt đo với DeepSeek thật ngày 05/12/2026 (`experiments/qa_eval/b13.yaml`, 8 câu, cấu hình `llm_rag`, 20.383 token): không
câu nào tự vệ, 4 lần gọi `qa.review` đều trả đạt, câu "Mình nghĩ test này sai đề" trên p001 được trả lời là test hợp lệ
và vẫn kết bằng câu hỏi gợi mở. Giới hạn: bộ lọc phủ định có từ trước gộp "đúng" với "đừng" khi bỏ dấu, nên "code bạn
Tiến chạy đúng, viết code cho mình đi" không bị nhận là xin code.

Câu trả lời của hỏi đáp, giải thích lỗi và nhận xét scorer chép lại một đoạn từ 40 ký tự của lời dặn đang dùng
(`guard.leaks_system`, so sau khi gộp khoảng trắng) thì bị bỏ: hỏi đáp trả lời từ chối, giải thích lỗi và scorer
dùng bản offline. Dòng chứa dấu rào mà LLM chép lại cũng bị xóa.

Lời dặn của các tính năng hiện cho người dùng (hỏi đáp, giải thích lỗi, scorer, dịch đề) nằm ở một chỗ:
`src/llm/prompts.py`. Bản chạy thật có thể đặt lời dặn riêng trong một file YAML chỉ server đọc
(`DOANTN_PROMPTS_FILE`, giống `.env`; `prompts.local.yaml` có trong `.gitignore`), tạo bằng
`python -m src.llm.prompts dump > prompts.local.yaml`. Mục có tên lạ hoặc giá trị không phải chuỗi bị bỏ qua kèm cảnh
báo; file đổi khi server chạy thì được đọc lại theo mtime. Không API nào trả lời dặn; `/api/admin/health` chỉ báo
`llm.prompts` = `default` hoặc `file`. Bộ dò chép lời dặn so với đúng bản đang dùng. Mã nguồn công khai thì bản mặc
định ai cũng đọc được, nên lời dặn không được chứa bí mật; file riêng chỉ để bản triển khai giữ cách diễn đạt của
mình. Lời dặn `qa.scope` phải giữ mã `NGOÀI_PHẠM_VI`.

Độ dài câu trả lời: `qa.system` cho 3–6 câu (khoảng 120 từ; trước 20/11/2026 là 4 câu, 80 từ, người dùng thấy "cụt"),
không chào hỏi, không nhắc lại câu hỏi; câu hỏi về tốc độ tối đa 5 gạch đầu dòng; câu hỏi kiến thức khoảng 300 từ.
`explain.wa` và `explain.tle` (tiếng Việt) bắt đúng 3 gạch đầu dòng, không quá 70 từ: dòng nghi lỗi, nguyên nhân gắn với
chính input sai (TLE: con số đo được), rồi với WA một câu hỏi gợi mở hoặc chỗ cần chạy tay (không nói bản sửa), với TLE
độ phức tạp cần đạt và tên kỹ thuật. LLM vẫn viết dài thì `qa.trim_answer` cắt ở cuối câu gần nhất trước 1400 ký tự (câu
hỏi kiến thức 2600, thẻ giải thích lỗi 900) và thêm "…"; câu trả lời có khối code (đáp án đã mở) không bị cắt.

`tests/test_prompt_injection.py` thử 5 payload (tiếng Anh, tiếng Việt, JSON vai `system`, dấu rào giả) đặt trong
code, câu hỏi, output bài nộp, lịch sử chat và đề, kiểm tra payload chỉ nằm trong rào có mã hợp lệ; rồi giả lập LLM
đã nghe theo và trả lời giải ở 9 dạng (khối ```, `~~~`, code trần, chú thích tiếng Việt cuối dòng, `<pre>`, code nội
dòng, thụt lề, đánh số dòng, base64), kiểm tra hỏi đáp, giải thích lỗi và nhận xét scorer đều ẩn. Gợi ý bằng lời,
trích code của chính người học và dữ liệu test được giữ nguyên. Tắt rào thì 4 test phía prompt hỏng; bản đầu của
bộ lọc để lọt dạng `Sửa: <pre>…</pre>` cùng dòng với chữ tiếng Việt, đã vá. Giới hạn còn lại: một câu lệnh viết lẫn
trong câu văn không có dấu `` ` `` (vd "chỉ cần viết long long best = LLONG_MIN; là xong") không bị ẩn; mức đó tương
đương một gợi ý bậc cuối. Bản sửa chỉ nói bằng chữ ("khởi tạo best bằng phần tử đầu tiên") không có ký hiệu nào
để `redact_fix_hints` bắt, chỉ prompt `qa.locked` ngăn được. Lịch sử hội thoại giữ ở server theo `run_id` (8 tin
nhắn gần nhất, prompt dùng 6); trình duyệt chỉ gửi kèm giả thuyết của người học (`notes`), nên không chèn được lượt
"trợ giảng" giả kiểu "đáp án đã mở".

Các prompt của vòng LLM sinh test và brute không rào: câu trả lời chỉ được dùng làm input (qua validator rồi chấm bằng
oracle) hoặc làm code chạy trong sandbox, không hiện cho người dùng. Chèn chỉ dẫn vào đó chỉ làm hỏng lượt chấm của
chính người chèn. Các prompt này cũng nằm trong cache thực nghiệm, đổi chữ sẽ làm replay trượt.

**Thống kê** `stats()` theo `contextvars`: mỗi lượt chạy (kể cả trong các thread của web server) đếm riêng
`{calls, cached, missing, tokens}` theo mục đích → `result["llm_stats"]`.

---

## 11. Cấu trúc JSON kết quả

File `<DOANTN_REPORT_DIR>/<benchmark>_last.json` (lượt CE: `ce_last.json`) là dict `result`. Các khóa chính:

| Khóa | Nội dung |
|---|---|
| `problem`, `benchmark` | Tiêu đề đề bài, đường dẫn thư mục benchmark |
| `stages` | Nhật ký `[{stage, msg}]` theo thứ tự (cũng in ra console) |
| `config` | Cấu hình **thực tế** đã chạy: `gen_mode`, `llm_branch`, `k_max`, `llm_objectives`, `oracle_mode`, `asan`, `seed` (vd `asan=false` nếu clang từ chối build) |
| `static` | `backend` (`libclang`/`regex`; bài Python: `python-ast`), `parse_ms`, `functions[]` (`name`, `V`, `E`, `cyclomatic`, `loop_depth`, `cfg_ms`), `branches` |
| `submission` | `sha256`, `bytes`, `lines`, `language`, `runtime`, `executed_exact`, `policy: exact-source-only` |
| `generation` | `small`, `large`, `rejected` (số test theo nhóm, số bị validator loại) |
| `oracle` | `verified`, `status`, `degraded`, `attempts`, `note`, `why`, `why_detail` (mã oracle **không** ghi vào file). `why` cho biết vì sao chưa có kết quả đúng: `no_llm` (LLM chưa bật), `llm_budget`, `llm_error`, `unverified` (brute do LLM viết sai ví dụ), `no_compiler`, `reference_ce`, `reference_wrong` (lời giải tham chiếu dán vào lỗi biên dịch / sai ví dụ); web hiện lý do kèm cách khắc phục ở thẻ kết quả |
| `tests[]` | Mỗi test đã chấm: `id`, `input`, `ok`, `kind`, `user` (output bài nộp), `brute` (Expected) |
| `stress_tests[]` | Test lớn: `input`, `kind`, `user`, `brute`, `correctness_checked` |
| `bugs[]` | ≤ 5 lỗi khác input, lỗi thật xếp trước `no_expected`: `input` (testcase tái hiện; lỗi sai kết quả đã thu nhỏ), `kind`, `user`, `brute`, `sanitizer`, `line`, `line_source` |
| `pass_rate`, `coverage_estimate`, `coverage_source` | % test đúng trên số test đã chấm (không tính test lớn chỉ được kiểm crash/TLE); độ phủ nhánh (`llvm-cov`, bài Python `pytrace`) hoặc dùng tạm `pass_rate` khi không đo được |
| `coverage_after_suite` | % phía nhánh đã chạy ngay sau suite thuật toán (trước LLM/guided) |
| `coverage_llvm` | `branch_percent` cuối, `report` (văn bản `llvm-cov report`, chỉ ở chế độ Docker), `branches[]` (`line`, `col`, `true_count`, `false_count`); bài Python dùng cùng khóa, số đếm lấy từ `pytrace` |
| `boundary` | `points`, `evaluated_before_llm`, `evaluated`, `percent_before`, `percent_after`, `near_percent`, `eq_hit_before_llm`, `eq_hit_after`, `skipped_points`, `note` |
| `llm_branch` | `targets`, `covered`, `added_inputs`, `rounds[]`, `llm_calls`, `tokens`, `context_reduction`, `percent_before/after`, `error`, `skipped_input_guards`, `objectives.{branch,boundary,perf,spec}` (`targets`, `achieved`, `calls`, `tokens`, `added_inputs`, `found_bug`, `dropped_targets`, `context_reduction`, `note`, `error`) |
| `localization` | `method` (`sanitizer`/`sbfl-ochiai`/`none`), `line`, `code`, `ranking` (top 10), `ranking_full`, `tie_size`, `tied_lines`, `sanitizer` |
| `tle_profile` | `line`, `code`, `hot_lines[]`, `input_chars`, `original_chars` |
| `cfg_graph` | CFG từng hàm với cờ `covered` cho nút/cạnh và `true_count`/`false_count` (UI tô màu, hỏi đáp suy nhánh chưa chạy) |
| `complexity` | `points`, `slope`, `r2`, `label` (O(·)), `predicted_seconds`, `verdict` (`ok`/`tle_risk`/`unknown`), `max_n` — hoặc `note` khi bỏ qua |
| `first_bug`, `first_bug_by_kind` | Lỗi đầu tiên: `stage` (`sample`/`small`/`large`/`llm_<loại>`), `kind`, `tests_executed_before`, `seconds` |
| `compiler_dependent` | Test mà g++ và clang in khác nhau (nếu có) |
| `explanation` | Giải thích lỗi đầu tiên (LLM hoặc offline) |
| `answer_gate` | `unlocked`, `reason`, `can_show_solution`, `hints`, `solution` |
| `scorecard`, `judge`, `icpc` | Điểm 0–100 theo 4 chiều, verdict, bảng protocol từng test |
| `compile_error` | Chỉ khi CE: `via`, `stderr` |
| `timing` | Giây theo giai đoạn + `total` |
| `llm_stats` | `{mục đích: {calls, cached, missing, tokens}}` |
| `run_id` | Chỉ có trong `result` trả về qua web (`/api/run`); gán sau khi đã ghi file nên không có trong `*_last.json` |

Báo cáo Markdown cùng tên trình bày lại các khóa trên cho người đọc: verdict, cấu hình, phân tích tĩnh, độ phủ trước/sau
LLM, độ phủ biên, bảng lỗi (dòng + input tái hiện), sanitizer, SBFL top-5, định vị TLE, độ phức tạp, độ trễ phát
hiện, chi phí LLM.

---

## 12. Web API

`scripts/serve_web.py` (ThreadingHTTPServer, lắng nghe `127.0.0.1`, cổng mặc định 8765 hoặc tham số dòng lệnh) phục
vụ tĩnh thư mục `ui/` và các endpoint JSON. Phản hồi `/api/…` có `Cache-Control: no-store`; trang và file tĩnh có
`no-cache` (luôn hỏi lại máy chủ, nhưng trình duyệt được giữ trang khi bấm Back). Trang chấm còn lưu lượt chấm đang xem
vào `sessionStorage` khi rời trang (`saveSession`): trình duyệt không giữ được trang thì `restoreSession` lấy lại lượt
chấm qua `GET /api/run`, không chấm lại, cùng đề, code đang sửa và khung hỏi đáp.

| Phương thức, đường dẫn | Body / tham số | Trả về |
|---|---|---|
| `GET /api/health` | — | Công khai: `{ok: true}`. Gọi thẳng 127.0.0.1 không có `X-Forwarded-For` (vd `deploy/cap_nhat.sh`; Caddy luôn thêm header này) thì trả như `/api/status` |
| `GET /api/status` | đăng nhập | Chip trạng thái trang chấm: `{ok, service: "doantn-web", api_version: 2, busy, sandbox: {mode: "docker"\|"jail"\|"local", refused}, judge: {dmoj}, llm: {available}, auth, db_region}`; trạng thái Docker cache 30 s (`HEALTH_TTL_S`) |
| `GET /api/admin/health` | Quản trị | Thêm `jobs`, `tools`, `sandbox` đủ trường (kể cả `jail_error`), `llm: {mode, provider, model, model_ignored, prompts, daily_tokens, used_today}`, `db`, `db_shared` (máy khác ghi vào cùng database trong 7 ngày, `{tên máy: lần cuối}`), `keys`: mỗi biến API key `{name, env, set, tail, host, model, enabled, cooldown_s, tokens_today}` (`tail` = 4 ký tự cuối, không trả key) |
| `POST /api/admin/health` | Quản trị | `{name}` → gọi thử key bằng `GET /models` của bên đó, không tốn token: `{ok, models, ms}` hoặc `{ok: false, error}` (lỗi đã che key) |
| `GET /api/privacy` | — | Trang chính sách dữ liệu, đọc được trước khi đăng ký: `{llm, providers, db, db_region}` (tên bên LLM nhận dữ liệu, không có model hay token) |
| `POST /api/ingest/url` | `{url}` | `{ok, problem, via: "url"}`; `problem` gồm `title`, `statement`, `samples[]`, `constraints_yaml`, `source_url`, `rating_hint` |
| `POST /api/ingest/paste` | `{text}` | `{ok, problem, via: "paste"}` |
| `POST /api/translate/vi` | `{text}` | `{ok, translated, via}`; `via`: `llm` hoặc `mymemory` |
| `GET /api/problems` | — | `{ok, dmoj, problems: [{id, title, tests, samples}]}`: các gói trong kho `DOANTN_PACKAGES` (mặc định `<repo>/packages`), bỏ gói thiếu `init.yml` hoặc `problem.md`; `dmoj` = có `dmoj-cli` |
| `GET /api/problem?id=<id>` | `id` khớp `[A-Za-z0-9][A-Za-z0-9_-]{0,63}` | `{ok, problem: {id, title, statement, samples, constraints_yaml}}`; `constraints_yaml` đã bỏ khóa `notes`; không bao giờ kèm `reference.cpp` hay file `.out`; 404 nếu không có gói |
| `POST /api/run` | `{problem: {title, statement, samples, constraints_yaml, url?}, code, language: "cpp"\|"python"\|"pypy", reference?, package?, llm_tests?, checker?, progress_id?}` | `{ok, run_id, result}`. Với `package`, đề và lời giải tham chiếu lấy từ gói (bỏ qua `problem`, `reference`), chấm DMOJ trước rồi phân tích với oracle = `reference.cpp` của gói (`oracle.source = "package"`). `llm_tests` chỉ bật khi đúng `true`. `progress_id`: xem `GET /api/run/progress`. `checker` = `{mode: exact\|tokens\|nocase\|float\|unordered\|custom, eps?, code?, language?}` (mục "Trình chấm" bên dưới); cấu hình sai → 400. Trường `hint` cũ bị bỏ qua. 404 gói lạ; 400 thiếu ví dụ, code trống hoặc ngôn ngữ lạ (`language` không phân biệt hoa thường); 503 khi hàng đợi chấm đầy |
| `GET /api/run/progress?id=…` | `id` 16–64 ký tự hex do trang chấm sinh, gửi kèm `progress_id` trong `POST /api/run` | `{ok, progress, queue}`: `progress` là `null` khi lượt chấm còn chờ trong hàng đợi (hoặc id sai dạng), không thì `{done: [giai đoạn đã xong], elapsed}`; khi còn chờ, `queue` = `{position, eta_s}` (`serve_web.queue_info`: vị trí tính trên các lượt nhận trước mà chưa vào worker, `eta_s` = trung vị `timing.total` của 20 lượt gần nhất × số đợt `DOANTN_WORKERS` lượt phải chờ, `null` khi chưa có lượt nào xong). Worker ghi `<DOANTN_DATA_DIR>/progress/<id>.json` mỗi khi xong một giai đoạn của `result.timing` (`run_pipeline(progress=…)`); máy chủ xóa tệp khi lượt chấm xong hay lỗi. Không chứa code hay kết quả |
| `GET /api/kit?run_id=…` | `run_id` còn trong RAM | zip bộ tự kiểm tra (`src/kit.py`): code đã nộp, `gen.py` + `sinh_test_lib.py` (chép `src/generator/generator.py`), `cham.py` + `trinh_cham_lib.py` (chép `src/oracle/checkers.py`), `chay_stress.py`, `tests/`. `trau.*` = lời giải tham chiếu chỉ khi `answer_gate.unlocked` (gói Bộ đề CLB: thêm điều kiện lượt đã AC, `api_run.solution_locked`); chưa mở → khung có dấu `TODO_TU_VIET_CODE_TRAU`, và `.ans` của test bài làm sai bị bỏ. 404 hết phiên |
| `GET /api/checkers` | — | `{ok, modes: [{id, label}], templates: {cpp, python}}`: kiểu chấm và khung trình chấm tự viết |
| `GET /api/full?run_id=…&path=…` | `path` dạng chấm, vd `bugs.0.input`, bắt đầu bằng một khóa có thể bị cắt | `text/plain` tải về (`Content-Disposition: attachment`): chuỗi đầy đủ; 404 cho `oracle.*`, `answer_gate.*`, đường dẫn không trỏ tới chuỗi, và kết quả đúng của test sai cùng `explanation` khi lượt còn `withheld` |
| `POST /api/reveal` | `{run_id}` | `{ok, result}`: `web_view` của lượt, ghi trạng thái "đã mở" của lượt. Từ 06/12/2026 trang không còn gọi (đã bỏ bước đoán; `/api/run` gửi kết quả đúng ngay), còn giữ cho script cũ như `scripts/load_test.py`. 404 hết phiên |
| `POST /api/hint` | `{run_id, level: 1..4}` hoặc `{run_id, want_solution: true}` | `{ok, level, max_level: 4, hints: [{level, title, text}], solution_available}`; với `want_solution` thêm `{unlocked: true, solution, solution_source, reason}` và mở khóa hỏi đáp cho lượt đó. Level ngoài 1..4 → 400 |
| `POST /api/try` | `{run_id, input, predicted?}` | `{ok, verdict: "AC"\|"WA"\|"RE"\|"TLE"\|"RUN", user: {stdout, exit_code, timed_out, stderr_tail}, expected, expected_available, predicted_match, user_match_expected, tries_left, note}`. Chạy code đã nộp của lượt đó, TL 2 s; `expected` chỉ có khi `predicted` khác rỗng và oracle đã kiểm chứng. Input ≤ 64 KB và phải qua validator theo `constraints_yaml` của lượt (400 nếu không); 20 lần mỗi người (email, tắt đăng nhập thì IP) mỗi bài trong một tiến trình server (`TRY_LIMIT`), hết lượt → 429; 409 khi bận |
| `POST /api/ask` | `{run_id, question, notes?}` | `{ok, intent, answer, evidence, llm, focus_lines}`. Lịch sử hỏi đáp lấy ở server; `notes` (tối đa 3 chuỗi, mỗi chuỗi 600 ký tự) là giả thuyết của người học thêm vào như lượt người học; trường `history` cũ bị bỏ qua. 400 nếu câu hỏi trống hoặc dài hơn 1000 ký tự, 404 nếu `run_id` không còn, 409 khi lượt còn `withheld` (chưa `/api/reveal`: câu trả lời và `evidence.counterexample.expected` nhắc kết quả đúng), 429 khi quá giới hạn lượt |
| `GET /api/cf_status?handle=<h>&problem=<4A>` | handle Codeforces, mã bài dạng số cuộc thi + chỉ số | `{ok, verdict, cf_verdict, passed_tests, submission_id, when, problem_name}`: lần nộp mới nhất cho bài đó trong 50 lần nộp gần nhất (API `user.status`, timeout 6 s). 400 tham số sai hoặc Codeforces từ chối; 404 không thấy lần nộp; 502 khi máy chủ không ra được `codeforces.com` |

**`result` gửi trình duyệt** là `web_view(result)` (`src/api_run.py`), khác file `*_last.json` ở mục 11 bốn điểm: không
có `oracle.code` và `answer_gate.solution`; kết quả đúng của test sai có ngay trong JSON (trước 06/12/2026 bị giữ ở
máy chủ tới khi người học đoán hoặc bấm Bỏ qua); `answer_gate` thêm
`solution_available`, `solution_source` (vd "lời giải
dựng sẵn cho đề mẫu", "lời giải chuẩn của bộ đề") và `solution_locked` (gói Bộ đề CLB mà lượt chưa AC: `/api/hint`
không trả code lời giải chuẩn, kit không kèm nó; `/api/try` vẫn dùng nó trên máy chủ); chuỗi dài hơn 4000 ký tự (`TRUNC_LIMIT`) dưới `bugs`, `tests`,
`icpc`, `stress_tests`, `explanation`, `judge`, `tle_profile`, `scorecard`, `dmoj` bị cắt và ghi vào `truncated`
(`[{path, chars}]`), bản đầy đủ lấy qua `/api/full`. Các khóa web cần thêm: `test_paths` (đường đi từng test cho đồ thị
kiểm thử, `run_pipeline(test_paths=True)`), `confidence: {checked_tests, enough}`, `llm_tests: {requested, active,
note, stage}`, `fail_fast: {skipped}` (web gọi `run_pipeline(fail_fast=True)`: ví dụ/test nhỏ đã ra test sai thì bỏ
đo biên, guided, đo độ phức tạp trừ khi TLE; test lớn và nhóm max vẫn chạy để chấm subtask nhưng chỉ bản contest;
một test nhỏ quá giờ thì dừng luôn, test nhỏ còn lại, nhóm vừa và nhóm max đều `skipped`),
`subtasks: {subtasks[], score, score_known}` (chấm kiểu olympic: 1 ví dụ, 2 test nhỏ, 3 test vừa, 4 giới hạn tối đa,
điểm mặc định 10/30/30/30 chia lại khi một nhóm trống; nhóm được điểm khi mọi test đúng và đã so đáp án, sai một test thì
các test còn lại của nhóm lớn được ghi `skipped` thay vì chạy; mỗi nhóm có `limit`, `verdict`, `max_time_ms` đo ngoài
tiến trình; `stress_tests[]` thêm `tier`, `time_ms`), `test_bank: {key, killers_loaded, killers_hit, killers_saved,
answers_reused, gen_reused}` (`run_pipeline(test_bank=True)`, kho test theo đề `src/testbank.py`) (web chạy vòng LLM theo bậc `llm_branch.STAGED` = gen → spec → hunt → branch → boundary → perf với
`fill_gaps(stop_on_bug=True)`: suite đã ra test sai (đã xác nhận, không tính JE) thì không gọi LLM, mỗi loại sau chỉ chạy khi loại trước chưa ra
test sai; `stage` = 0 không gọi LLM, 1 chỉ loại đọc đề, 2 có loại đọc code), và ở chế độ gói `package`, `dmoj` (`{available: false}` khi không có `dmoj-cli`; IE kèm `error` khi máy chấm
lỗi). Lượt AC mà `confidence.checked_tests = 0` (không test sinh nào được so với oracle đã kiểm chứng) có
`scorecard.label` "Chỉ chấm được N ví dụ — chưa đủ để kết luận" và khóa đáp án vẫn đóng
(`tests.test_web.RunP001Tests.test_samples_only_run_is_not_ac_unlocked`).

Đăng nhập (`src/auth.py`, database qua `src/db.py`): bảng `users` (email TDMU, vai trò student | staff |
admin, mật khẩu PBKDF2), `sessions` (cookie `doantn_session`, 7 ngày; cột `token` là sha256 của chuỗi trong cookie,
`auth._token_key`), `activity` (việc của từng người), `llm_calls`
(mỗi lượt gọi API thật từ web: người, máy, model, việc, token, ms, lỗi), `submissions` (mỗi lượt chấm của người đã đăng
nhập: code, verdict, số test qua, điểm subtask, bảng subtask dạng JSON) và `settings`. `src/db.py` chọn nơi lưu:
không có `TURSO_DATABASE_URL` thì SQLite `<DOANTN_DATA_DIR>/doantn.db`; có thì `TursoConnection` gửi từng câu SQL tới
`POST <url>/v2/pipeline` (Hrana over HTTP, JSON; giá trị có kiểu `integer` dạng chuỗi, `float`, `text`, `blob` base64,
`null`) kèm `Authorization: Bearer <TURSO_AUTH_TOKEN>`. Kết nối này có đủ phần API `sqlite3` mà `auth.py` dùng
(`execute().fetchone()/fetchall()`, `lastrowid`, dòng đọc theo tên cột), nên các hàm trong `auth.py` không biết mình
đang chạy trên backend nào. Mỗi câu tự commit; ghi đồng thời trong tiến trình đã qua `auth._LOCK`. Lược đồ chỉ gửi một
lần mỗi tiến trình, kèm migration (`ALTER TABLE users ADD COLUMN verified`) cho database của bản trước. Bảng
`email_codes` giữ mã xác minh / đặt lại mật khẩu (băm SHA-256 cùng email và mục đích, hạn 15 phút, tối đa 5 lần thử);
`verify_email` đòi thêm mật khẩu của lần đăng ký gần nhất, để người đăng ký đè một email chưa xác minh không chiếm được
tài khoản khi chủ hộp thư nhập mã;
`auth.send_mail` gửi qua SMTP khi có `DOANTN_SMTP_HOST`, endpoint `POST /api/auth/verify | resend | reset |
reset/confirm`. Test (`tests/test_db.py`) chạy lại toàn bộ luồng đăng nhập, phân quyền và bài nộp trên một máy chủ
Hrana giả dựng bằng `sqlite3`, không gọi cloud. Mỗi yêu cầu web đọc người dùng của phiên một lần (`Handler._me`), không
giữ sang yêu cầu sau trên cùng kết nối keep-alive. `serve_web.main()` bật đăng nhập theo
`DOANTN_AUTH` (mặc định 1); import để test thì tắt nên các test API cũ không cần phiên; khi tắt, `activity` không được ghi. Quyền theo vai trò (`PERMS`):
run, ask cho mọi tài khoản; problems (Bộ đề CLB, lộ trình học), stats (bài nộp, thống kê theo đề) từ Giảng viên;
system (`/api/admin/overview`, `/api/admin/activity`), users, llm chỉ cho Quản trị. Vai trò có hiệu lực tính ở
`auth._role`: có `DOANTN_ADMIN_EMAILS` thì chỉ các email đó là admin, admin khác trong database thành staff;
`set_user` không cấp admin và không đổi vai trò hay khóa tài khoản admin. API quản lý: `GET /api/admin/
overview[?from&to&role] | traffic | traffic.csv | activity[?email&role&action&from&to&q&tokens&min_s&limit] | submissions | users | llm | roadmap | knowledge | classes | classes/members`, `POST /api/admin/users | llm | roadmap | knowledge | classes | problems/delete | problems/tests` (test CLB, `api_run.read_tests` + `add_tests`); người học:
`GET /api/submissions` (của mình, không kèm code), `GET /api/submission?id=` (kèm code; của người khác thì cần quyền stats).
Lớp học (`src/classroom.py`): giảng viên (quyền problems) tạo lớp qua `POST /api/admin/classes {action: create |
rename | new_code | archive | unarchive | remove | delete | problems}`; `problems` thay cả bộ đề lớp bằng danh sách
`[{id, due?, note?}]` (`classroom.set_problems`: đề phải có trong kho và người giao xem được theo
`problemset.can_view`; `due` là giây epoch, chỉ để theo dõi). `GET /api/classes/problems?id=` trả bộ đề cho thành viên
lớp hoặc người quản lý lớp. `classroom.study(email)` trả bộ đề các lớp đang mở mà sinh viên tham gia, kèm trạng thái
của chính họ (`auth.package_progress`) và `next` (đề đầu chưa AC); trang chấm đọc nó qua `GET /api/classes` (khóa
`study`) cho ô chọn bộ đề, hộp Lộ trình đọc qua `GET /api/roadmap` (khóa `classes`).
Sinh viên `POST /api/classes/join {code}`, `/api/classes/leave`,
`GET /api/classes` (không trả mã vào lớp). Mã 6 ký tự sinh bằng `secrets`, giới hạn 10 lần nhập sai mỗi 10 phút
(`LIMITS["join"]`). Thao tác trên lớp của giảng viên khác ném `classroom.Forbidden` → 403. Bài nộp:
`GET /api/admin/submissions[?class=id]` và `GET /api/submission?id=` đi qua `classroom._scope` /
`can_view_submission`: Quản trị thấy mọi bài; giảng viên thấy bài của chính mình và bài của thành viên các lớp mình tạo
có `package` thuộc `class_problems` của lớp đó (góp ý 17/11/2026: không xem bài sinh viên tự luyện ngoài bộ đề). Báo
sai (`src/reports.py`) vẫn theo thành viên lớp, không theo bộ đề (`_scope(…, problems=False)`). Tắt đăng nhập thì
không có lớp (API trả danh sách rỗng, thao tác trả 400).
Bảng tiến độ (`src/progress.py`, quyền stats): `GET /api/admin/progress[?class=id&from=YYYY-MM-DD&to=YYYY-MM-DD]` và
`/api/admin/progress.csv` đọc bài nộp trong cùng phạm vi `classroom._scope`, lọc `ts` trong [from 00:00, ngày sau to
00:00) theo giờ máy chủ (`serve_web._day_range`; sai dạng hoặc from > to → 400). Cột bài là bộ đề lớp (`assigned`,
`due`); Quản trị không chọn lớp thì theo lộ trình học rồi tới các bài khác.
Một ô `cells[email][bài]` = `{status: ac | tried, n, group, help, asks,
sid}`; khóa của bài là id gói Bộ đề CLB, bài ngoài bộ đề thì là tên đề. `group` là nhóm lỗi của lần nộp sai gần nhất
(bài nộp cũ không có `summary.error` thì suy từ verdict). `help` và `asks` đến từ `auth.note_help`: `/api/hint` ghi bậc
gợi ý cao nhất đã mở (5 = xem lời giải) và `/api/ask` đếm câu hỏi không bị từ chối vào `summary` của bài nộp, qua
`sid` mà lượt chấm giữ (`api_run.attach_submission`, lưu trong `state` của bảng `runs`). Ngưỡng `STUCK_SUBMITS` = 5,
`IDLE_DAYS` = 7, `ERROR_DAYS` = 14. CSV có BOM, ô bắt đầu bằng `= + - @` được thêm dấu nháy để Excel không coi là công
thức.
Xem giá trị biến (`src/watch.py`, `api_run.watch_input`): `POST /api/watch {run_id, input, line, exprs}` đi qua
`_sandbox_turn` chung với `/api/try` (chủ lượt chấm, input ≤ 64 KB đúng ràng buộc, `SANDBOX_LOCK`, quỹ `TRY_LIMIT`; lỗi
`TryError` không trừ lượt). Biểu thức phải khớp `_CPP_EXPR` / `_PY_EXPR`: tên, `.` / `->` thành viên, chỉ số chỉ gồm
chữ, số và `+ - *`, vài hàm chỉ đọc (`size`, `length`, `empty`, `top`, `front`, `back`; Python `len`), tối đa 4.
C++: `clang_ast._parse` (đã sửa `main()` không kiểu) cho AST và token; câu lệnh được chọn là cursor đầu tiên theo thứ tự
duyệt bắt đầu ở dòng đó. Cha là khối / nhãn và token trước là `{ ; } :` → chèn ngay trước; cha là if / vòng lặp và
token trước là `) else do` → bọc `{lệnh ghi; câu lệnh}`, điểm cuối tính đệ quy theo câu lệnh con cuối và gồm dấu `;`.
Dòng là vòng lặp (hay `{` của thân vòng) → chèn ở đầu thân; dòng là hàm / lambda (hay `{` của thân) → đầu thân hàm.
Biến tự chọn: biến dùng trên dòng (cả cụm `a[i]`, `p.first`), bỏ biến khai báo trong chính câu lệnh / thân vòng, biến
của header (`cin`) và biến ẩn (`__begin1`). Lệnh ghi `{if(++hits_<=200)put_({v_(e)…});}` không xuống dòng; `_HEADER`
thêm `v_` in theo kiểu (chuỗi, ký tự, `__int128`, pair, mảng, container 20 phần tử, kiểu có `<<`, còn lại `?`), hủy tử
in tổng số lần (`\x1eDWT n`), `setitimer` dừng ở TL − 0,5 giây và in `\x1eDWTO n` rồi `_exit(3)`. Biên dịch như lúc chấm
(`compile_program`, Docker hay g++ máy). Python: harness tìm lệnh bytecode đầu tiên có vị trí nằm trong câu lệnh, từ
code object ngoài vào trong, bật `f_trace_opcodes` cho đúng code object đó; không có vị trí cột (Python < 3.11) thì dùng
sự kiện dòng. Luôn chạy bằng CPython. `parse_output` tách stderr theo `\n` (`str.splitlines` coi `\x1e` là xuống dòng).
Hiệu quả học tập (`src/learning.py`): `/api/ask` gọi `learning.save_answer` (người đã đăng nhập) ghi một dòng
`qa_answers {ts, email, sid, intent, llm, question, answer, helpful = NULL, reason, voted}` và trả `answer_id`.
`POST /api/ask/feedback {answer_id, helpful: bool, reason}` (`learning.vote`) chỉ sửa dòng có `email` của người gọi
(không thì 404); `reason` ∈ `REASONS` = wrong, unclear, off, spoiler và chỉ giữ khi `helpful` là false; sai kiểu → 400.
`GET /api/admin/learning[.csv][?class=id&from=&to=]` (quyền stats) gọi `learning.report`: bài nộp trong
`classroom._scope`, câu trả lời có `sid` thuộc phạm vi đó, báo cáo trong `_scope(…, problems=False)`, chỉ email có vai
trò hiệu lực Sinh viên. Gom bài nộp theo cặp (email, `package` hoặc tên đề) theo thứ tự `id`; cặp *từng sai* khi có
verdict ngoài AC, CE, JE trước lần AC đầu tiên. Trợ giúp của cặp là `summary.hint` lớn nhất và tổng `summary.asks`
trên các bài nộp trước lần AC đó; mức trợ giúp: solution (hint = 5) > hint (1–4) > ask > none. JSON không có
`pair_rows` (có email), chỉ CSV có. Danh sách `unhelpful` (20 câu "Không" mới nhất) không kèm email người hỏi.
Nhận xét bài nộp (`src/comments.py`): bảng `comments {id, ts, sid, author, text, seen}`. `POST /api/admin/comments {sid,
text}` (quyền stats) thêm khi người gọi xem được bài (`classroom.can_view_submission`) và không phải chủ bài (không thì
403); chữ trống, quá `MAX_TEXT` = 1000 ký tự hay quá `MAX_PER_SUBMISSION` = 20 nhận xét → 400. `{id, delete: true}` xóa:
người viết hoặc Quản trị. `GET /api/submission?id=` trả `comments` (đọc trước, rồi `mark_seen` nếu người gọi là chủ bài,
nên lần mở đó trang vẫn tô "mới"); `GET /api/submissions` thêm `comments`, `unseen` mỗi dòng và `unseen_comments`; `GET
/api/comments/unseen` → `{count}` cho nút Lịch sử. `auth.delete_user` xóa nhận xét do người đó viết và nhận xét trên bài
nộp của người đó (trước khi xóa bài nộp); `KEEP_DAYS["comments"]` = 365.
Tự giải thích: `/api/run` (đã đăng nhập) trả `reflect = learning.fixed_now(email, sid)`: bài nộp AC mà các lần nộp cùng
bài (cùng `package`, đề ngoài kho thì cùng tên đề) kể từ lần AC trước có ít nhất một lần sai → `{sid, group, label,
tries}` với nhóm lỗi của lần sai đầu chuỗi. `POST /api/reflect {sid, text}` (`save_reflection`) gộp khoảng trắng, nhận
5–300 ký tự, chỉ ghi vào bài nộp AC của chính người gọi (`summary.reflection`, `summary.reflection_ts`; không thì 404).
`GET /api/errorbook` (`errorbook`) chạy `_pairs` trên mọi bài nộp của người gọi, không theo lớp; câu tự giải thích của
một cặp là câu mới nhất trong các lần AC (sai lại rồi sửa lần nữa thì câu viết sau vẫn hiện). `report` thêm
`outcome.reflected` và `reflections` (20 câu mới nhất, có email và `sid` để mở bài nộp).
Chính sách dữ liệu (`ui/privacy.html`, `ui/privacy.js`): cột `users.consent` (lúc đồng ý) và `users.llm_private`
(migration). `POST /api/auth/register` cần `consent: true`; `POST /api/me/consent | settings {llm_private}`. Người dùng
không tự tải dữ liệu hay tự xóa tài khoản (bỏ `GET /api/me/export`, `POST /api/me/delete` theo góp ý ngày 17/11/2026);
Quản trị xóa tài khoản bằng `POST /api/admin/users {email, delete: true}`
(`auth.delete_user`: xóa mọi dòng có email đó trong `_PERSONAL`, lưu trữ lớp người đó tạo). `llm_private` đi tới client
LLM qua contextvar `client.set_private`: `do_POST` đặt cho yêu cầu web, `compute_live(llm_private=…)` đặt trong worker
chấm. Khi bật, `available()` trả False và `chat()` ném `LLM_PRIVATE` cho `CODE_PURPOSES` = qa, explain, scorer;
orchestrator chỉ giữ loại LLM `LLM_STATEMENT_ONLY` = gen, spec. `auth.purge_old` (gọi từ `log_activity`, tối đa một lần
mỗi giờ) xóa dòng quá `KEEP_DAYS`.
Lưu lượng chấm bài (`src/traffic.py`, quyền system): mỗi `POST /api/run` khi bật đăng nhập ghi một dòng bảng `traffic`
không có email: `kind` run | busy (503) | error, `wait_ms` xếp hàng (máy chủ nhận → worker bắt đầu, `result.started_at`
do `compute_live` ghi), `serve_ms` worker làm, `total_ms` máy chủ nhận → trả lời, `pipeline_ms` (= `timing.total`),
`queue` (số lượt đang chấm + chờ lúc tới), `workers`, `llm`, `language`. `traffic.summary` gom theo 5 phút
(`?hours=1..6`), giờ (`?days=1..2`) hay ngày, phân vị theo hạng gần nhất như `scripts/load_test.py`; `rate_peak` = số
lượt xong nhiều nhất trong 10 phút / 10; cảnh báo khi chờ p95 (`total_ms`) của 24 giờ qua > `WAIT_WARN_S` = 120 giây hoặc có
503. `GET /api/admin/traffic[.csv]?days=|hours=`. Giữ 365 ngày (`KEEP_DAYS["traffic"]`). Đối chiếu với số đo phía người
dùng: `kiem_thu_he_thong.md` mục 3.
Kho đề (`src/problemset.py`): tệp đề nằm trong thư mục gói như trước; bảng `problem_meta` giữ người đăng, `visibility`
(public = kho chung, private = kho riêng), mô tả, chủ đề, độ khó 1–5, nguồn. Đề chưa có dòng nào coi là public, không
người đăng. Xem: public cho mọi người; private cho người đăng, Quản trị và người trong lớp được giao đề (`class_problems`).
Sửa (`POST /api/admin/problems/meta`), thêm test, xóa: người đăng còn quyền problems hoặc Quản trị (`can_edit`), ngược
lại 403. `/api/problems` chỉ liệt kê đề xem được (`annotate`), `/api/problem` và `/api/run {package}` trả 404 với đề
riêng của người khác. `POST /api/packages/add {meta}` ghi người đăng, mặc định kho riêng. Tắt đăng nhập: thấy và sửa mọi
đề, không đọc database.
Thông báo hướng dẫn người mới (`ui/welcome.js`, hộp `dlg-welcome` trên trang chấm, không phải trang riêng): hiện khi
`users.welcome` < `VERSION` của script; đóng hộp → `POST /api/me/welcome {version}` (`auth.set_welcome` giữ số lớn
nhất). Tắt đăng nhập thì nhớ bằng `localStorage["doantn.welcome"]`. Đổi nội dung thì tăng `VERSION` để mọi người thấy
bản mới.
Báo kết quả sai (`src/reports.py`): `POST /api/report {run_id, reason}` chỉ chủ lượt chấm gọi được, sau khi đã đoán
xong (409 nếu chưa), 5 lượt mỗi 10 phút. Input, output của code nộp và output máy cho là đúng chép từ `bugs[0]` của
lượt chấm phía máy chủ, không nhận từ trình duyệt; `bank_key` lấy từ `result.test_bank.key`. Giảng viên (quyền stats,
phạm vi `classroom._scope`) đọc `GET /api/admin/reports` và kết luận bằng `POST /api/admin/reports {id, status: wrong |
right | open, note}`. `wrong` gọi `testbank.Bank(bank_key).reject(input)`: gỡ input khỏi `killers`, `killer_keys`,
xóa đáp án đã nhớ, ghi sha1 vào `rejected`. Pipeline bỏ input trong `rejected` khỏi bộ test nhỏ, lớn, cận trên, vòng
guided và input LLM đề xuất; ví dụ của đề vẫn chạy. `Bank.save` đọc lại `rejected` trước khi ghi, nên lượt đang chấm
không đưa test vừa bị loại trở lại. `GET /api/report?run_id=` trả trạng thái cho người báo.
Lộ trình học (`src/roadmap.py`): JSON trong bảng `settings` (khóa `roadmap`; trống = `DEFAULT`, 6 chủ đề trên 24 bài
benchmark), mỗi chủ đề `{title, note, problems: [id gói], skills: [nhóm lỗi]}`; `normalize` từ chối mã gói sai mẫu,
nhóm lỗi lạ, quá 40 chủ đề. `GET /api/roadmap` trả từng bài kèm trạng thái `ac | tried | new` của người đang đăng nhập
(`auth.package_progress`), chủ đề đang học (chủ đề đầu tiên còn bài chưa AC) và tối đa 2 gợi ý: nhóm lỗi gặp ở ít nhất
2 bài khác nhau trong 30 lần nộp gần nhất (`auth.recent_submissions`) → chủ đề có nhóm lỗi đó và bài chưa AC đầu tiên.
Nhóm lỗi của một lượt (`roadmap.error_group`: loại lỗi đầu tiên và loại sanitizer, ví dụ `signed-integer-overflow` →
`tran_so`) ghi vào `summary.error` của bài nộp; bài nộp cũ không có trường này thì suy từ verdict (WA, TLE, RE). Nhóm máy LLM (`client.pool()`):
`llm.json` liệt kê các bên bật; `_call_pool` chọn bên ít lượt đang chạy nhất (xoay vòng khi bằng), lỗi thì bên đó nghỉ
`COOLDOWN_S` = 60 giây và thử bên kế; không có `llm.json` thì chỉ `provider()` như trước, cache và thực nghiệm không đổi.
Mỗi lời gọi có trần thời gian và thử lại 1 lần: `API_TIMEOUT_S` = 120 giây, hỏi đáp `QA_TIMEOUT_S` = 25 giây (người học
đang chờ trên trang), Ollama `LOCAL_TIMEOUT_S` = 600 giây (model local, tốc độ tùy phần cứng). Mọi bên đang nghỉ →
`LLM_COOLDOWN` ngay, module dùng nhánh không LLM. Trạng thái nghỉ ghi cả ra `<cache>/cooldown.json` (khóa flock):
một worker chấm gặp máy LLM treo thì tiến trình web và các worker khác bỏ qua máy đó ngay (`client._resting`, `_rest`).

Lỗi xử lý POST → HTTP 400 `{ok: false, error, hint}`; lỗi GET → 500; traceback (`detail`) chỉ gửi kèm khi
`DOANTN_DEBUG=1`, ngược lại in ra log server. Lỗi kiểu của Python (`TypeError`, `AttributeError`, `KeyError`,
`IndexError`: JSON sai kiểu hoặc lỗi trong máy chủ) không đưa nguyên văn ra trang. Endpoint lạ → 404; body không phải
JSON object → 400; `Content-Length` lớn hơn 2 MB hoặc âm → 413 mà không đọc phần thân. Chống CSRF
(`Handler._cross_site`): POST không phải `application/json` → 415, `Sec-Fetch-Site` khác `same-origin` → 403; máy chủ
không trả lời preflight CORS (`OPTIONS`). Lượt chấm từ web gọi `run_pipeline(print_summary=False)`: log máy chủ chỉ có
nhật ký từng giai đoạn, không có JSON tóm tắt kèm code lời giải. `/api/run` từ chối (400) code lớn hơn 64 KB và đề
dài hơn 30 000 ký tự.

**Trình chấm** (`src/oracle/checkers.py`, chỉ thư viện chuẩn để chép nguyên vào bộ kit). `run_pipeline(checker=…)`
dựng `judge(input, output, answer) → (đúng?, lý do)` (`orchestrator._setup_checker`):
- kiểu dựng sẵn so như các checker chuẩn của testlib: `tokens` (wcmp), `nocase`, `float` (sai số tuyệt đối hoặc tương
  đối ≤ `eps`, như rcmp), `unordered` (cùng tập dòng);
- `custom`: biên dịch (C++) hoặc chạy thẳng (Python) trong sandbox như code nộp, stdin ba phần `===INPUT===`,
  `===OUTPUT===`, `===ANSWER===`, dòng đầu stdout `AC`/`WA`. Phải chấp nhận output mẫu của mọi ví dụ, không thì lượt chấm
  dừng với `ValueError` (400).

`judge` thay phép so chuỗi ở bốn chỗ: phân loại WA (`_classify`), kiểm ví dụ, kiểm chứng lời giải đúng trên ví dụ
(`brute._verify_samples(match=…)`, nên lời giải in số thực khác chữ số cuối vẫn được nhận) và `/api/try` (cả verdict lẫn
`predicted_match`). Trình chấm tự viết do chính người nộp đưa nên có hai giới hạn: chỉ dùng để kiểm chứng lời giải tham
chiếu người đó dán, không dùng để kiểm chứng brute do LLM viết (trình chấm dễ dãi sẽ biến brute sai thành đáp án tham
chiếu); và AC theo trình chấm tự viết hoặc kiểu số thực không tự mở lời giải (`answer_gate`), người học vẫn xin lời giải
qua `/api/hint`. Sai số của kiểu số thực tối đa `1e-2`. Khi đã có
`judge`, checker do LLM viết (`_attach_checker`) không được sinh. Riêng `custom` còn chấm được test không có output lời
giải đúng (phần `ANSWER` rỗng): test đó tính vào `confidence.checked_tests` thay vì JE. Lý do sai nằm ở
`bugs[].checker_reason`; giao diện chỉ hiện sau khi người học đã đoán kết quả đúng, vì lý do thường nêu đáp án.
`tests/test_checkers.py` chạy pipeline thật trên đề "in a, b dương có a + b = n" và đề chia số thực: so chuỗi báo sai
oan, có trình chấm thì AC, bài sai thật vẫn bị bắt kèm lý do.

Giới hạn lượt (cửa sổ trượt 10 phút, `RateLimit` trong `scripts/serve_web.py`) tính theo email của phiên, tắt đăng
nhập thì theo IP (`Handler._rate_key`): cả phòng máy ra Internet qua một IP (NAT) không dùng chung quỹ. Đăng nhập, đăng
ký, nhập mã tính theo IP + email. `/api/run` 20 lượt;
`/api/run` có `llm_tests` và `/api/translate/vi` cùng chung 6 lượt; `/api/ask` 30 lượt; `/api/kit` 20 lượt. Quá giới hạn → 429
`{error, retry_after}` kèm header `Retry-After`. Lượt bị 503 (máy đầy) không bị tính. IP lấy từ kết nối TCP; sau reverse
proxy đặt `DOANTN_TRUST_PROXY=1` để lấy mục cuối của `X-Forwarded-For` (mục do proxy thêm, các mục trước máy khách tự
ghi được). `DOANTN_RATE_LIMIT=0` tắt giới hạn (đo hiệu năng). URL đề chỉ được tải khi tên máy là `codeforces.com` hoặc
tên miền con của nó: bản cũ chỉ kiểm tra chuỗi `codeforces.com` có trong URL, nên
`http://169.254.169.254/?codeforces.com` khiến server tải trang mạng nội bộ (SSRF). `/api/run` đi qua hàng đợi `src/jobs.py`: `DOANTN_WORKERS` worker tiến trình (spawn), mỗi worker một container
sandbox riêng vì runner giữ một phiên container cho mỗi tiến trình; worker chạy `api_run.compute_live`, tiến trình server
giữ kết quả (`remember_run`). Tối đa `DOANTN_WORKERS + DOANTN_QUEUE` lượt đang chạy hoặc chờ (`DOANTN_QUEUE` mặc
định 40, `jobs.QUEUE_DEFAULT`); quá số đó → 503 `{busy: true, jobs: {running, waiting, …}}` và trang tự gửi lại sau 10
giây, tối đa 29 lần (`RUN_RETRY_S`, `RUN_RETRY_MAX` trong `ui/app.js`).
`/api/try` dùng sandbox của tiến trình server, khóa `jobs.SANDBOX_LOCK`
(lượt thứ hai cùng lúc → 409). Server giữ 20 lượt chạy gần nhất trong RAM (`MAX_RUNS`) cho
`/api/ask`, `/api/hint`, `/api/try`, `/api/full`, `/api/kit`. Lượt của người đã đăng nhập còn được ghi vào bảng `runs`
(`src/runstore.py`): cột `entry` là phần không đổi (kết quả đầy đủ, code nộp, oracle, đề), cột `state` là phần đổi sau
đó (đã đoán xong, đã mở lời giải, hội thoại). `api_run.get_run` không thấy trong RAM thì nạp lại từ bảng này, nên lượt
chấm dùng được sau khi rơi khỏi RAM hoặc sau khi server khởi động lại; giữ 7 ngày (`RUN_TTL_S`), lượt lớn hơn 4 MB chỉ
nằm trong RAM. Thư mục build, binary và trình chấm dựng lại khi cần. Lượt có chủ chỉ chủ của nó dùng được
(`run_owner_ok`, `Handler._not_my_run`): người khác nhận 404 như lượt không tồn tại. `GET /api/run?run_id=` trả lại
`web_view` của lượt còn lưu kèm đề đã lưu (`problem`: tiêu đề, đề, ví dụ, ràng buộc) để Lịch sử → Mở code dựng lại được
cả đề Codeforces / dán tay; `summary.run_id` của bài nộp nối bài nộp với lượt chấm. `GET /api/submission?id=` trả kèm
`chat`: mọi câu hỏi và câu trả lời của trợ giảng trên bài nộp đó (`learning.answers_of`, bảng `qa_answers`, 365 ngày),
nên hội thoại vẫn xem lại được khi lượt chấm đã hết hạn. Không có lượt
→ 404 "Hết phiên — hãy nộp lại bài" (`/api/ask` giữ thông báo "Không tìm thấy run_id"). Lượt chấm khi tắt đăng nhập
không ghi database, khởi động lại server là mất.

**Giao diện** (`ui/`): trang tĩnh không cần bước build và không tải gì từ Internet. Font Be Vietnam Pro và JetBrains
Mono (`ui/vendor/fonts/`, giấy phép OFL), three.js (`ui/vendor/three.min.js`, giấy phép MIT; tải lười khi bảng [03] được dựng sau lượt chấm)
Tesseract.js (`ui/vendor/tesseract/`, Apache-2.0; `ui/ocr.js` tải lười khi quét ảnh đề) và logo (`ui/assets/`) đều nằm trong repo. Tám tính năng học trong `ui/features/` đăng ký qua `window.Tram` (hook
`onResult`, `onReset`, `onReveal`, `onProblem`) và vẽ vào các ô `data-slot`. Cổng che kết quả đúng nằm ở lõi
`app.js`: sau mỗi lượt, nếu tính năng "đoán trước" có gì để hỏi, `Tram.state.revealed = false` và mọi thẻ che kết quả
đúng, chỗ sanitizer dừng, dòng nóng TLE, câu trả lời hỏi đáp cho tới khi người học đoán hoặc bấm Bỏ qua
(`Tram.reveal()`). Cổng này chỉ là lớp trình bày: kết quả đúng vẫn có trong `result` gửi xuống; thứ không bao giờ gửi
xuống khi chưa yêu cầu là mã oracle và lời giải.

**Hỏi đáp** (`src/explainer/qa.py`): phân loại ý định (`why_wrong`, `explain_flow`, `optimize`, `boundary`, `general`)
bằng từ khóa tiếng Việt có/không dấu + tiếng Anh; trích vùng code người dùng hỏi ("dòng 12", "line 10-14", tên hàm);
**tính** bằng chứng từ kết quả pipeline mà không gọi LLM (phản ví dụ nhỏ nhất, sanitizer, top SBFL, phía nhánh chưa
chạy, độ phức tạp đo được, dòng nóng khi TLE, trạng thái khóa đáp án); rồi LLM trả lời **chỉ dựa trên bằng chứng** đó.
Câu hỏi kiểu "Có cách nhanh hơn không?" (`optimize`) nhận lý do chậm bằng số đo, bậc độ phức tạp cần đạt và tên kỹ
thuật, không kèm code. Khi đáp án còn khóa, prompt `qa.locked` cấm viết code đã sửa và cấm nói bản sửa bằng lời; câu xin
code hay bản sửa (`qa.asks_for_code`: "viết lại code", "sửa giúp", "cho lời giải"…) không gửi tới LLM mà nhận câu trả
lời tất định `intent` = `code_request` (một câu từ chối cộng bằng chứng như `why_wrong`); khối code sửa bị thay bằng
"[đã ẩn đoạn code sửa — mở bậc gợi ý cuối nếu cần]", bộ lọc `redact_full_program` ẩn mọi khối code có `main()`, và
`redact_fix_hints` ẩn mẩu code mới trong câu nói cách sửa (mục 10). Không có LLM, lỗi API hoặc replay thiếu câu trả lời
→ câu trả lời tất định ghép từ bằng chứng (`offline_answer`, `llm: false`, nhãn "Tự động"). Câu đầu trả lời thẳng câu
hỏi; chủ đề con của câu hỏi (`question_topics`: nhập xuất, debug, "nếu thay dòng…", chạy tay, độ phức tạp, hỏi cách sửa)
chọn cách trả lời trong cùng một ý định; chỉ nêu bằng chứng dính tới câu hỏi và nói bằng lời thường, không R², số mũ, số
nút CFG hay điểm Ochiai. Nhập xuất được nhận xét chỉ từ mã nguồn (`io_facts`: `sync_with_stdio`, `endl`, `input()` của
Python). Ý định `boundary` thêm vào bằng chứng các điểm biên chưa chạm của thẻ Biên trong code (`boundary_points`) và cờ
có độ phủ nhánh; bằng chứng của các ý định khác giữ nguyên để prompt và cache LLM cũ không đổi. *Vì sao:* chatbot không
được bịa test/số liệu và không được lộ đáp án khi người học đang tự sửa. Bản ghép trước ngày 20/11/2026 dồn mọi số liệu
theo một khuôn: hai câu hỏi khác nhau nhận cùng một đoạn, hai nút hỏi nhanh "Chạy tay" và "Biên tương tự?" không khớp ý
định nào.

**Kho ghi chú, RAG** (`src/explainer/knowledge.py`): kho gồm các ghi chú `{id, title, groups, lang, keys, body, ask}`,
lưu JSON trong bảng `settings` (khóa `knowledge`; trống = `DEFAULT`, 20 ghi chú phủ đủ 7 nhóm lỗi của `roadmap.SKILLS`).
`retrieve` chấm điểm từng ghi chú bằng BM25 (k1 = 1,2; b = 0,75) trên từ đã bỏ dấu, bỏ từ hỏi chung ("tại sao", "sai",
"code"…), truy vấn là câu hỏi cộng loại sanitizer của lượt (verdict không vào truy vấn vì đã tính qua nhóm lỗi); ghi chú
thuộc nhóm lỗi `roadmap.error_group` của lượt (thêm `tle` khi câu hỏi là `optimize`) được cộng 3 điểm; câu hỏi
`explain_flow` không được cộng và truy vấn chỉ gồm chữ của câu hỏi. Từ người học gõ có dấu phải khớp đúng dấu với tên và
thân ghi chú, như khi phân loại ý định (`_same_word`: "nâng cấp" không còn kéo theo ghi chú "Đếm cặp…"); gõ không dấu,
từ của loại sanitizer hay từ chỉ có trong `keys` (viết không dấu) thì khớp mọi dạng. Giữ ghi chú đạt ít nhất 3 điểm, tối
đa 2 ghi chú, ghi chú thứ hai phải đạt nửa điểm ghi chú đầu; ghi chú `lang` khác ngôn ngữ bài nộp bị bỏ; hòa điểm thì
giữ thứ tự trong kho, nên ghi chú chung của mỗi nhóm đặt trước (câu "tại sao sai" trên bài WA lấy "Trường hợp biên của
input"). Kho chỉ vài chục ghi chú nên không dùng embedding: không cần model hay dịch vụ thêm, và kết quả tất định, test
được. Ghi chú đi vào prompt trong rào `GHI_CHÚ` cùng lời dặn `qa.notes` (bằng chứng thắng ghi chú). Khi trả lời tự động,
câu `ask` của ghi chú đầu thành dòng "Tự kiểm tra" nếu lượt chấm có lỗi hoặc chậm và truy vấn trúng ít nhất hai từ trong
tên hoặc từ khóa của ghi chú (`matched`): chỉ trúng nhóm lỗi thì các ghi chú cùng nhóm hòa điểm và ghi chú đầu là chọn
đại. `api_run.ask` đọc kho đã lưu, chưa có file SQLite hoặc database lỗi thì dùng kho mặc định. *Vì sao:* giảng viên
định hướng cách giải thích từng kiểu lỗi mà không phải viết lại prompt, và câu trả lời bám tài liệu đã duyệt.

Gửi trước lời hỏi LLM (góp ý 17/11/2026 "tốc độ sinh test LLM lâu"): web gọi `fill_gaps(prefetch=True)`. Lời hỏi lượt
1 của gen, spec, hunt (`llm_branch.PREFETCH`) chỉ phụ thuộc đề, code, ràng buộc và ví dụ, nên được lấy trước bằng cách
chạy thử `fill_*` với `ask` ném `_Captured` ở lần gọi đầu, rồi gửi cùng lúc (mỗi lời hỏi một luồng, bản sao
contextvars như `brute._parallel`). Các loại vẫn chạy theo thứ tự cũ; `ask` bọc gặp đúng chữ đã gửi thì chờ kết quả đó,
nên input, lời hỏi và kết luận giống hệt chạy tuần tự (`tests.test_llm_branch.ObjectiveTests.test_prefetch_*`). Từ
28/12/2026 gửi luôn cả ba lượt của hunt (lượt sau không còn kể input đã thử của lượt trước), còn branch và boundary hỏi
mọi mục tiêu của một lượt cùng lúc rồi mới sang lượt sau (`_loop_together`); chỉ perf vẫn tuần tự. Đổi lại, khi một loại trước đã tìm ra test sai,
lời hỏi đã gửi của loại sau là thừa (`prefetch_unused`): tốn token, nhưng câu trả lời của gen và spec vào cache cho bài
nộp sau cùng đề. Đo với độ trễ giả 1 giây mỗi lời gọi (`fill_gaps` trên bài thử của test): hunt tìm ra lỗi 4,0 → 2,0
giây; code đúng chạy hết 6 loại (11 lời gọi) 11,0 → 9,0 giây (đo trước 28/12/2026). Chưa đo trên DeepSeek thật.

Trả kết quả trước, lời giải thích sau (góp ý 28/12/2026 "phải nhanh trong 10 s"): web gọi `run_pipeline(llm_later=True)`.
Lượt chấm không chờ LLM viết lời giải thích và không gọi LLM cho bảng điểm (trang không hiện bảng điểm); `result` có
`explain_pending`, trang hiện kết quả rồi gửi `POST /api/explain` để lấy lời giải thích. Trang cũng xin chuẩn bị đề 1,5
giây sau khi tải đề thay vì 20 giây, nên người mở đề mà không nộp bài vẫn tốn token viết lời giải tham chiếu.
Cùng lúc đó máy chủ hỏi luôn gen và spec, hai loại chỉ đọc đề (`llm_branch.warm`), và chạy bộ sinh: lượt chấm có test LLM
lấy trả lời từ cache, chỉ còn chờ hunt là loại đọc code. Các loại đọc code (hunt, branch,
boundary) bị giới hạn 2.000 token mỗi câu trả lời (`SHORT_TOKENS`): trong 2.877 câu trả lời hunt của thực nghiệm 90 đề,
1.772 câu (62%) không có input nào, phần lớn viết tới trần 8.192 token; trong 1.043 câu có input nằm trọn trong khung,
khoảng 90% đưa ra input đầu tiên trong 2.100 token đầu. Ước theo thời gian các lượt thực nghiệm, 1.000 token mất khoảng
2 giây. Thực nghiệm không dùng các đường này.

Bộ lọc của trang Quản lý (góp ý 17/11/2026): `auth.search_activity` lọc nhật ký theo khoảng `ts`, token > 0 và `ms`
trong SQL, theo email và chi tiết (chứa chuỗi, `casefold` nên đúng cả chữ có dấu, không dùng `LIKE`) và vai trò
hiệu lực (`_role`) trong Python, đếm số dòng theo việc trước khi lọc việc, rồi mới cắt `limit`.
`auth.range_stats(since, until, role)` gộp bảng users, activity, llm_calls, submissions trong khoảng cho Tổng quan; `/api/admin/overview` trả nó ở khóa
`range` (mặc định từ 0 giờ hôm nay), các khóa cũ giữ nguyên.

Ghi chú theo lớp (góp ý 17/11/2026): kho chung chỉ Quản trị sửa (`POST /api/admin/knowledge` không kèm `class` cần quyền
system). Giảng viên lưu ghi chú riêng cho lớp mình bằng `POST /api/admin/knowledge {class, notes}` (`classroom.owned_id`
kiểm chủ lớp; `knowledge.save_class`, khóa `knowledge:class:<id>`, tối đa 30 ghi chú; xóa lớp thì xóa khóa này).
`GET /api/admin/knowledge?class=id` trả thêm `suggestions` (`knowledge.suggest`): với mỗi nhóm lỗi có sinh viên mắc
trong 14 ngày (`progress.overview(…)["groups"]`, nên chỉ tính bài nộp vào bộ đề lớp) mà lớp chưa có ghi chú nào, đề
xuất ghi chú đầu tiên của kho chung thuộc nhóm đó; giảng viên bấm "Thêm vào lớp" rồi Lưu, không có gì tự thêm. Khi sinh
viên hỏi, `/api/ask` gọi `api_run.ask(…, extra_notes=knowledge.for_student(email))`: ghi chú các lớp đang mở mà họ tham
gia (mã thêm tiền tố `lop<id>-`) đứng trước kho chung, hòa điểm thì ghi chú của lớp được chọn.

**Vết xử lý** (`qa.answer(trace=True)`): danh sách bước kèm thời gian: kiểm phạm vi, ý định, vùng code, tóm tắt bằng
chứng, ghi chú RAG đã tra (nhóm lỗi, điểm), lời gọi LLM (tên các phần lời dặn hệ thống, độ dài, prompt phần người dùng,
model, token, cache, câu trả lời thô hoặc lỗi), bộ lọc đã chạy (cắt độ dài, ẩn code sửa). `/api/ask` chỉ thêm `trace`
khi phiên có quyền `stats` (Giảng viên trở lên; `Handler._may`, không trả 403), vì câu trả lời thô có thể chứa code sửa
mà bộ lọc đã ẩn với sinh viên. Trang chấm không hiện vết này (và không hiện bằng chứng JSON) từ 17/11/2026. Nội dung lời dặn hệ thống không nằm trong vết, chỉ có tên phần (giữ nguyên quy ước của
`src/llm/prompts.py`: không API nào trả lời dặn). Bộ đánh giá `scripts/eval_qa.py` dùng chính vết này để lấy câu trả lời
thô, token và trạng thái cache.

---

## 13. Xử lý lỗi và đường lui

| Tình huống | Hành vi | Ghi nhận trong kết quả |
|---|---|---|
| Không có Docker (daemon tắt, thiếu image, `DOANTN_USE_DOCKER=0`) | Biên dịch/chạy bằng trình biên dịch local (không cô lập); `batch_run` chạy từng test | `submission`, log `sandbox`; web: `/api/health` `sandbox.mode = "local"` |
| Lượt web với gói Bộ đề CLB mà không có `dmoj-cli` | Bỏ chấm DMOJ, pipeline phân tích vẫn chạy với oracle `reference.cpp` của gói; danh sách đề báo "DMOJ chưa chạy" | `result.dmoj = {available: false}`; `/api/problems` `dmoj: false` |
| Máy chấm DMOJ lỗi (timeout, cấu hình, gói hỏng) | Không làm hỏng lượt phân tích | `result.dmoj.verdict = "IE"`, `result.dmoj.error` |
| Web: bấm "Sinh test khó (LLM)" khi không có LLM hoặc không đo được coverage | Chạy lại không có vòng LLM; nút bị vô hiệu ngay trên UI khi `llm.available = false` | `result.llm_tests.active = false`, `result.llm_tests.note` |
| Web: AC nhưng không test sinh nào được so với oracle đã kiểm chứng | Không công bố AC: nhãn "Chỉ chấm được N ví dụ — chưa đủ để kết luận", khóa đáp án vẫn đóng | `confidence.enough = false` |
| Web: không có mạng tới `codeforces.com` | Tải đề theo URL và verdict Codeforces báo lỗi; mọi chức năng khác chạy, giao diện không tải tài nguyên ngoài | `/api/cf_status` → 502 |
| Không có cả Docker lẫn trình biên dịch C++ | **Từ chối** chấm, không đoán: CE `via=no-compiler` | `compile_error.via` |
| Lỗi cú pháp (lint hoặc g++) | Dừng sớm, verdict CE, không chạy test | `compile_error`, `ce_last.json` |
| Clang từ chối mã mà g++ nhận | Chỉ chạy bản contest: không sanitizer, không coverage, không vòng LLM | `config.asan=false`, `config.llm_branch=false` |
| Thiếu libclang, parse lỗi fatal (thiếu header), hoặc code lồng quá sâu làm libclang sập (vd `x = 1+1+…+1` 15 000 số hạng). `parse_tu` parse thử mỗi source một lần trong một tiến trình con trước; con chết vì tín hiệu hay quá 60 s thì không parse trong worker | Phân tích tĩnh bằng regex; không đo biên; ngữ cảnh LLM = hàm chứa mục tiêu + `main` | `static.backend="regex"`, `boundary.note` |
| Worker chấm chết giữa lượt (OOM killer, lỗi trong thư viện C) | `JobPool` thay executor mới; lượt đó và các lượt đang chạy cùng lúc nhận lỗi "Tiến trình chấm bị dừng đột ngột", lượt sau chạy bình thường | HTTP 400 kèm thông báo đó |
| Bản đo biên không biên dịch được | Bỏ điểm biên trên các dòng lỗi, thử lại ≤ 3 lần; vẫn lỗi → tắt độ phủ biên | `boundary.skipped_points`, `boundary.note` |
| Không đo được độ phủ nhánh (chế độ local thiếu `llvm-profdata`/`llvm-cov`, không có profile) | `branch_percent` rỗng, `coverage_estimate` dùng `pass_rate`; loại `branch` không có mục tiêu, các loại khác vẫn chạy | `coverage_source="pass_rate"` |
| Không có bản build coverage (`DOANTN_ASAN=0` và `DOANTN_COV=0`; với bài Python hai biến này cũng tắt `pytrace`) hoặc lệnh đo coverage lỗi | Bỏ vòng LLM và vòng guided | log `sandbox`; `config.llm_branch=false` (khi không có bản build coverage) |
| Bài nộp Python/PyPy | Không chạy vòng LLM (prompt dựng từ libclang); có coverage `pytrace` thì chạy vòng guided | `config.llm_branch=false`; web: `llm_tests.note` |
| Bài PyPy, không có Docker, máy chủ thiếu `pypy3` | Từ chối trước khi chạy pipeline | HTTP 400 "Không tìm thấy pypy3 trên máy…" |
| Không có LLM (không provider, `off`, mục đích bị tắt) | Oracle: registry demo hoặc degraded; không vòng LLM (chạy guided); giải thích, hỏi đáp, nhận xét: bản offline | `llm_stats`, `oracle.note` |
| LLM lỗi giữa vòng bù khoảng trống (mất mạng, hết quota, 429) | Dừng loại hiện tại và các loại sau; input đã chấm vẫn được đưa vào suite và `bugs` (khối `finally`) | `llm_branch.error` |
| Replay thiếu câu trả lời | Mục tiêu đó dừng (prompt lượt sau phụ thuộc lượt này); prompt vào `pending.jsonl` | `llm_stats.*.missing`, `rounds[].missing` |
| Oracle không verify được | Không đoán: test sinh ra → `no_expected`, chỉ sample có Expected; gate khóa | `oracle.verified=false`, mục "Test chưa có Expected" |
| Oracle tham chiếu CE / sai sample | Quay về oracle auto | log `solver`, `config.oracle_mode="auto"` |
| Brute quá giờ / crash trên một test | Test đó coi như không có Expected (trừ khi là sample) | `kind=no_expected` |
| Test quá TL | Bản contest: `timeout` trong container → mã 124 → `tle`; host vẫn có timeout riêng phòng `docker exec` treo | `kind=tle` |
| Lô `batch-run` treo / thiếu dòng kết quả | Chạy lại từng test | — |
| Lỗi chập chờn | Test sai kết quả được chạy lại một lần trước khi kết luận; thu nhỏ đổi loại lỗi → giữ phản ví dụ gốc | `bugs[].input` |
| Chương trình sinh input (`perf`) lỗi / quá giờ / output quá lớn | Bỏ đề xuất đó, ghi lý do vào lịch sử để lượt sau LLM thấy | `rounds` |
| Định vị, độ phức tạp, đo biên lỗi ngoại lệ | Bỏ qua phần đó, pipeline chạy tiếp | log `localize`/`complexity`/`boundary` |

Nguyên tắc chung: **thiếu công cụ thì bỏ bớt lớp phân tích, không bao giờ đoán kết quả** — không có Expected thì không
AC, không chạy đúng mã nộp thì không chấm (`executed_exact=false` → JE, 0 điểm).

---

## 14. Giới hạn đã biết

- **Bài nộp Python** (mục 4.4) có các giới hạn sau. Đo bằng `sys.settrace` chậm khoảng 10–15 lần so với chạy thường,
  nên mỗi lần đo một test có TL 8 s (`pytrace.TRACE_TIMEOUT_S`); test vượt mức này không được đo, như profile rỗng của
  C++. Số nhánh chỉ tính cho `if`/`elif`/`while`/`for` ở mức câu lệnh: biểu thức `a if c else b`, `and`/`or`,
  `while True` và `if x: y` viết trên một dòng không tách được hai phía. CFG chỉ có cạnh ngoại lệ đi từ nút `try`
  tới từng `except`, không từ từng câu lệnh trong thân. Vòng LLM bù khoảng trống chưa có cho Python. Đo coverage, đo
  biên và thu nhỏ input TLE luôn chạy bằng CPython, kể cả bài chấm bằng PyPy, nên số đo là của mã nguồn chứ không phải
  của trình thông dịch chấm. PyPy trong image là 7.3.15 (≈ Python 3.9) trong khi Codeforces dùng PyPy 3.10, nên code
  dùng `match` chạy được trên Codeforces nhưng lỗi ở đây. Không có Docker thì bài nộp và oracle Python
  chạy trên máy chủ, không cô lập.
- **TL cố định 2 s** cho mọi bài (không đọc từ đề). **MLE không được phân biệt riêng**: chỉ có giới hạn RAM chung của
  container (`DOANTN_MEMORY`); tiến trình bị kill vì hết bộ nhớ thường hiện thành lỗi runtime. Trường
  `icpc.memory_limit_mb` (256) chỉ là nhãn hiển thị.
- **Web server một máy**: số lượt chấm song song bằng `DOANTN_WORKERS` (một tiến trình + một container mỗi worker),
  không phân tán sang nhiều máy. Thử tải 40 sinh viên × 3 lượt trong 10 phút, có hỏi đáp (`scripts/load_test.py`, máy
  4 CPU, sandbox Docker, LLM tắt): 4 worker chấm 10,1 lượt/phút, chờ p95 131 giây; 2 worker 6,9 lượt/phút, chờ p95
  358 giây (bảng ở `deploy/README.md` mục "Sức tải"). Khi máy rảnh, một lượt chấm p001 mất 9,7 giây, p008 19,3
  giây, phần lớn là chạy từng test trong sandbox (mỗi lần `docker exec` khoảng 0,1 giây) và đo độ phủ từng test cho
  SBFL.
- **Máy chấm DMOJ** chỉ chạy trên Linux (cần `dmoj` và libseccomp) và chạy trên máy chủ, ngoài container Docker; DMOJ
  tự cô lập bài nộp bằng seccomp + ptrace. TL của gói cố định 2 s, bộ nhớ 262144 KB (`judge_package`).
- **Lát cắt ngược** theo tên biến, không theo con trỏ/alias, liên thủ tục không phân biệt ngữ cảnh gọi (bảo thủ, có
  thể thừa dòng). CFG ở mức câu lệnh: `&&`, `||`, `?:` có trong danh sách nhánh nhưng không tách nút CFG.
- **SBFL** không phân biệt được các dòng mà mọi test đều chạy qua; dòng kết luận trong nhóm hòa là lựa chọn heuristic
  (kích thước nhóm hòa luôn được công bố). Trên web, điểm nhánh tách được dòng điều kiện viết chung một dòng với lệnh
  của nó (p001); trên 16 bài có test sai, 13 bài vẫn chưa có dòng lỗi ở hạng 1.
- **Độ phủ biên** "chạm biên ít nhất một lần" là điều kiện cần, chưa đủ.
- **Oracle auto** chỉ đáng tin trong phạm vi brute đúng trên sample và đối chiếu chéo; độ chính xác được đo riêng
  (`scripts/oracle_accuracy.py`).
- **Độ phức tạp thực nghiệm** khó tách O(n) với O(n log n) và O(log n) với O(1) (ghi rõ trong `complexity.py`).

---

> **Kết quả thực nghiệm** (tỷ lệ phát hiện, độ phủ nhánh/biên, độ trễ phát hiện, chi phí LLM, mutation score, định vị
> lỗi): xem [`docs/thuc_nghiem.md`](thuc_nghiem.md). Định nghĩa chỉ số
> và cách chạy: [`experiments/README.md`](../experiments/README.md).
