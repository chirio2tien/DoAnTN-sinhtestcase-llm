# Đối chiếu đề cương ↔ hiện thực

Ma trận truy vết (traceability) từ **từng cam kết** trong đề cương đồ án *"Xây dựng Hệ thống Sinh Testcase Biên và
Phát hiện Lỗi Logic bằng Mô hình Ngôn ngữ Lớn"* tới: nơi hiện thực trong mã nguồn, cách kiểm chứng, trạng thái, và
các chỗ **lệch** hoặc **chưa đủ** so với câu chữ đề cương kèm lý do. Đối chiếu trên mã nguồn tại commit `a4843e5`.

Tài liệu dùng để: (1) sinh viên tự rà trước khi viết quyển và trước khi bảo vệ; (2) GVHD / hội đồng tra nhanh "cam
kết X nằm ở đâu, được kiểm chứng thế nào"; (3) ghi lại trung thực phần chưa làm được.

Tài liệu liên quan: nội dung đề cương và thiết kế tổng quát — [`de_cuong.md`](de_cuong.md); kiến trúc —
[`kien_truc.md`](kien_truc.md); lý thuyết, mệnh đề và chứng minh — [`thuat_toan.md`](thuat_toan.md); harness và
định nghĩa chỉ số — [`experiments/README.md`](../experiments/README.md); số liệu thực nghiệm —
[`thuc_nghiem.md`](thuc_nghiem.md).

---

## 0. Cách đọc

**Hiện thực** — module / hàm. Đường dẫn tính từ gốc repo; module trong `src/` có thể ghi tắt (`localize/sbfl.py` =
`src/localize/sbfl.py`, `llm_branch` = `src/generator/llm_branch.py`, `clang_ast` = `src/static_analysis/clang_ast.py`).

**Kiểm chứng** gồm hai loại:

- *Test tự động*: ghi theo id của `unittest`, chạy được trực tiếp, ví dụ
  `python -m unittest tests.test_llm_branch.ObjectiveTests.test_objectives_run_in_order_on_remaining_gaps`.
  Test cần công cụ ngoài (libclang, `clang++`, `llvm-cov`) tự bỏ qua khi máy không có.
- *Chỉ số thực nghiệm*: tên cột của `runs.csv` hoặc tên mục của `summary.md` (định nghĩa:
  [`experiments/README.md` mục 2](../experiments/README.md)). Tài liệu này chỉ nhắc lại con số kết luận (vd R² của
  ND5) kèm mục nguồn; bảng đầy đủ và cách tính nằm ở [`thuc_nghiem.md`](thuc_nghiem.md).

**Trạng thái** đánh giá phần **hiện thực + kiểm chứng tự động** (bằng chứng thực nghiệm theo dõi riêng ở mục 8):

| Trạng thái | Nghĩa |
|---|---|
| **Đạt** | Có mã hiện thực, có test tự động hoặc chỉ số đo đã định nghĩa, và không lệch đáng kể so với câu chữ đề cương |
| **Đạt một phần** | Đã hiện thực nhưng (a) diễn giải hẹp hơn / khác câu chữ đề cương, hoặc (b) chưa kiểm chứng trong môi trường đầy đủ, hoặc (c) chỉ đo bằng chỉ số thay thế |
| **Chưa đạt** | Chưa hiện thực, hoặc sản phẩm chưa hoàn thành |

> **Lưu ý về các test có LLM.** Các test trong `tests/test_integration.py` và `tests/test_llm_branch.py` thay LLM
> bằng một hàm `ask` giả (trả về input định sẵn, thường là `trigger` trong `bug.yaml`). Chúng kiểm chứng **cơ chế**
> — chọn mục tiêu, vòng lặp, giới hạn K_max, chấm, ghi sổ, định vị — chứ **không** kiểm chứng năng lực của một mô
> hình LLM thật. Năng lực đó chỉ được đánh giá bằng thực nghiệm cấu hình TL / RL (mục 8).

---

## 1. Bảng tổng hợp

| ID | Cam kết trong đề cương | Trạng thái | Hiện thực chính |
|---|---|---|---|
| MT1.1 | Vòng lặp sinh testcase giá trị biên sử dụng LLM | Đạt | `llm_branch.fill_gaps`, `fill_boundary`; `boundary.py` |
| MT1.2 | Phản hồi khép kín dựa trên độ phủ nhánh | Đạt | `llm_branch.fill_uncovered`, `sandbox.branch_coverage` |
| MT1.3 | Rút gọn ngữ cảnh | Đạt | `llm_branch.reduced_context`, `_slice_context` |
| MT1.4 | Giới hạn K_max vòng cho mỗi nhánh mục tiêu | Đạt | `llm_branch._loop`, `DOANTN_KMAX` |
| MT2.1 | Lỗi vượt biên / bộ nhớ bằng AddressSanitizer | Đạt | `sandbox.compile_program(mode="asan")`, `localize/sanitizer.py` |
| MT2.2 | … trong sandbox Docker | Đạt | `sandbox/runner.py`, `docker/` |
| MT2.3 | Lỗi logic xác nhận bằng kiểm thử đối chứng với bản cài đặt tham chiếu | Đạt | `orchestrator._reference_oracle`, `oracle/differential.py` |
| MT2.4 | Báo cáo định danh vị trí dòng lệnh | Đạt | `localize/sbfl.py`, `orchestrator._profile_tle`, `report/reporter.py` |
| MT2.5 | … kèm testcase tái hiện | Đạt | `bugs[].input`, `differential.minimize_input` |
| ND1 | Phân tích tĩnh → AST | Đạt | `static_analysis/clang_ast.py`, `analyzer.py` |
| ND2 | Phân tích tĩnh → CFG | Đạt | `clang_ast._Cfg`, `to_dot`, `scripts/dump_cfg.py` |
| ND3 | Sinh / đột biến testcase hướng độ phủ với LLM | Đạt một phần | `llm_branch` (bốn loại mục tiêu) |
| ND4 | Loại mã đã kiểm thử khỏi ngữ cảnh | Đạt một phần | `llm_branch._slice_context`, `_loop` (chỉ mục tiêu chưa đạt) |
| ND5 | Phân tích tĩnh O(\|V\|+\|E\|) | Đạt | `clang_ast._Cfg` (một lượt duyệt), `cfg_ms`, `scripts/cfg_scaling.py` |
| ND6 | Vòng lặp kiểm thử O(T_exec · N_iter) | Đạt | `llm_branch._loop`, timeout mọi lần chạy |
| PV1 | Phạm vi: module thuật toán | Đạt | 24 benchmark ([`CATALOG.md`](../benchmarks/CATALOG.md)) |
| PV2 | Phạm vi: cấu trúc dữ liệu | Đạt một phần | validator hỗ trợ mảng/xâu/lưới/cây/đồ thị; benchmark chỉ có mảng, xâu, ngăn xếp tự cài |
| PV3 | Phạm vi: logic backend | Chưa đạt | — (thu hẹp về chương trình stdin/stdout) |
| PV4 | Lỗi bộ nhớ | Đạt | `classify_failure` → `memory_error` |
| PV5 | Vượt mảng | Đạt | ASan heap/stack-buffer-overflow, UBSan `out-of-bounds-index` |
| PV6 | TLE | Đạt | bản contest, mục tiêu `perf`, `complexity.py`, `_profile_tle` |
| PV7 | Vi phạm logic ngầm định | Đạt | đối chứng oracle, UBSan, mục tiêu `spec`, `compiler_dependent` |
| PP1 | Đồ thị gọi hàm | Đạt một phần | `clang_ast` → `call_graph` |
| PP2 | Lát cắt chương trình | Đạt | `clang_ast.backward_slice` + nối liên thủ tục |
| PP3 | Thực nghiệm đối chứng truyền thống vs LLM | Đạt (harness) | `scripts/run_experiments.py`, `exp_worker.py`, `summarize_experiments.py` |
| PP4 | Chỉ số: tỷ lệ kích hoạt đường dẫn sâu | Đạt một phần | chỉ số thay thế: `detected` trên nhóm `deep_branch`, độ phủ |
| PP5 | Chỉ số: độ trễ phát hiện lỗi với mã nhiều lớp | Đạt | `first_bug`, `tests_before_first_bug`, `seconds_to_first_bug` |
| CN1 | LLVM/Clang API (AST) | Đạt | libclang qua `clang.cindex`; clang++, llvm-cov |
| CN2 | ASan + UBSan | Đạt | `-fsanitize=address,undefined` |
| CN3 | LLM mã nguồn mở (DeepSeek-Coder hoặc Llama) | Đạt một phần | `llm/client.py` provider `ollama` |
| CN4 | Docker sandbox | Đạt | như MT2.2 |
| SP1 | Quyển báo cáo | Chưa đạt (đang viết) | dàn ý [`dan_y_bao_cao.md`](dan_y_bao_cao.md) |
| SP1.a | … cơ sở lý thuyết phân tích tĩnh | Đạt một phần | tài liệu nền [`thuat_toan.md` §2](thuat_toan.md) |
| SP1.b | … "định lý hội tụ của hàm mục tiêu" | Đạt một phần | [`thuat_toan.md` §3.9](thuat_toan.md) (diễn giải: dừng + đơn điệu bị chặn) |
| SP1.c | … đánh giá thực nghiệm | Đạt một phần | số liệu 432 lượt → [`thuc_nghiem.md`](thuc_nghiem.md); quyển chưa viết |
| SP2 | Nền tảng: nhận mã, trích AST/CFG, sinh testcase biên, báo cáo dòng lỗi + testcase chứng minh | Đạt | `orchestrator.run_pipeline`, `ui/`, `scripts/serve_web.py`, `scripts/run_one.py` |
| SP3 | Bảng thống kê đối chứng: độ phủ nhánh, tài nguyên, lỗi phát hiện | Đạt một phần | `scripts/summarize_experiments.py` (bảng sinh tự động; "tài nguyên" chưa gồm RAM) |

---

## 2. Mục tiêu 1 — vòng lặp sinh testcase biên bằng LLM

### MT1.1 — "Vòng lặp sinh testcase giá trị biên sử dụng LLM"

- **Hiện thực.** `src/generator/llm_branch.py`: `fill_gaps` chạy bốn loại mục tiêu theo thứ tự
  `OBJECTIVES = ("branch", "boundary", "perf", "spec")`; mỗi loại dùng vòng khép kín chung `_loop`. Giá trị biên được
  nhắm ở hai tầng: tầng thuật toán (`generator.boundary_cases` — BVA từ ràng buộc và hằng số trích bởi phân tích tĩnh)
  và tầng LLM (`fill_boundary` — mục tiêu là các phép so sánh `L op R` đã chạy tới mà **chưa từng** có `L == R`, các
  phép chia chưa từng có số chia 0, đo bằng bản cài đo `src/static_analysis/boundary.py`). Điểm gọi trong pipeline:
  `orchestrator._run`, sau suite thuật toán (nhỏ + lớn) và phép đo độ phủ.
- **Kiểm chứng (test).**
  `tests.test_llm_branch.ObjectiveTests.test_objectives_run_in_order_on_remaining_gaps` (thứ tự loại, loại sau chỉ
  nhắm phần còn trống); `tests.test_integration.EndToEndTests.test_p017_boundary_divisor_zero_finds_ub` (mục tiêu
  `boundary` "số chia = 0" lộ lỗi UB của p017 — không nhánh nào dẫn tới lỗi này);
  `tests.test_boundary.TrackerTests.test_targets_summary_and_incremental_runs`,
  `tests.test_boundary.InstrumentTests.test_instrumented_program_behaves_like_original_and_records_events`.
- **Kiểm chứng (thực nghiệm).** Cột `boundary_percent_after_suite`, `boundary_percent_final`, `llm_boundary_*`,
  `found_by_objective`; mục "Độ phủ biên" và "Ablation theo loại mục tiêu LLM" của `summary.md`.
- **Trạng thái.** Đạt.
- **Ghi chú.** Vai trò của LLM là **bù khoảng trống** sau bộ sinh thuật toán, không phải bộ sinh chính (sai khác D1,
  mục 9). Tiêu chí "chạm biên ít nhất một lần" là điều kiện **cần**, chưa đủ để lộ lỗi off-by-one — ví dụ đo được:
  `tests.test_integration.EndToEndTests.test_p012_suite_already_reaches_boundary_without_exposing_bug`.

### MT1.2 — "Phản hồi khép kín dựa trên độ phủ nhánh"

- **Hiện thực.** `llm_branch.fill_uncovered`: mục tiêu = mỗi phía (true/false) chưa chạy của một nhánh theo llvm-cov
  (`uncovered_targets`); sau **mỗi** lượt, `achieved` gọi lại `measure()` = `sandbox.branch_coverage` (gộp mọi
  profile tích lũy) và kiểm tra phía nhánh đã phủ chưa (`is_covered`). Mục tiêu đã phủ nhờ input của mục tiêu trước
  được ghi vòng 0, không hỏi LLM. Nhánh mà điều kiện chính là lệnh đọc input (`is_input_guard`) bị loại vì input hợp
  lệ không phủ được.
- **Kiểm chứng (test).** `tests.test_llm_branch.RealCoverageTests.test_llm_input_covers_branch_random_missed`
  (llvm-cov thật: 50% → 100% sau một lượt);
  `tests.test_integration.EndToEndTests.test_llm_input_covers_hidden_branch_and_exposes_wa` (benchmark tạm có WA nằm
  sau nhánh `n % 97 == 13 && n > 500`); `tests.test_llm_branch.PureHelpersTests.test_each_unrun_side_is_a_target`,
  `test_input_read_guard_is_not_a_target`; `tests.test_integration.EndToEndTests.test_p017_input_guard_is_not_an_llm_target`.
- **Kiểm chứng (thực nghiệm).** `branch_cov_before_llm`, `branch_cov_final`, `llm_branch_targets`,
  `llm_branch_achieved`; mục "Độ phủ nhánh (llvm-cov)".
- **Trạng thái.** Đạt.
- **Ghi chú.** Hệ thống mở rộng tín hiệu phản hồi ngoài độ phủ nhánh: độ phủ biên (`boundary`), thời gian chạy đo
  được (`perf`), lộ lỗi (`spec`) — sai khác D6. Lý do: trên bộ benchmark, suite thuật toán đã phủ gần hết nhánh nên độ
  phủ nhánh một mình gần như không còn mục tiêu cho LLM ([`experiments/README.md` mục 1b](../experiments/README.md));
  số liệu: [`thuc_nghiem.md`](thuc_nghiem.md).

### MT1.3 — "Rút gọn ngữ cảnh"

- **Hiện thực.** `llm_branch.reduced_context`: có libclang → `_slice_context` = lát cắt ngược của dòng mục tiêu
  (`clang_ast.backward_slice`) ∪ dòng đọc input ∪ chữ ký các hàm còn dòng được giữ, nối liên thủ tục qua mọi dòng gọi
  hàm chứa mục tiêu tới `main`; các đoạn bị bỏ thay bằng `// ... (n dòng lược bỏ)`. Không có libclang → hàm chứa mục
  tiêu + `main`; không xác định được hàm → cửa sổ ±15 dòng. `perf` dùng cả hàm chứa dòng nóng + `main` (điều kiện thoát
  sớm trong thân vòng lặp quyết định số vòng nhưng không nằm trong lát cắt ngược); `spec` không gửi mã. Chỉ số
  `context_reduction = 1 − Σ ký tự gửi / Σ ký tự toàn bộ mã` (`_reduction`).
- **Kiểm chứng (test).** `tests.test_llm_branch.SliceContextTests.test_slice_keeps_slice_input_and_signatures_and_elides_the_rest`,
  `test_real_clang_slice_follows_call_chain_to_input` (p009: nối `x ← from ← d ← cin >> d` theo chuỗi gọi `main → smallestAnswer → nextPrime → isPrime`),
  `test_real_clang_slice_drops_untested_code`, `test_slice_error_or_empty_slice_falls_back_to_function_context`,
  `test_fill_without_clang_ast_uses_function_context`, `test_fill_logs_context_sizes_condition_and_attempt`.
- **Kiểm chứng (thực nghiệm).** Cột `context_reduction`; mục "Chi phí LLM (bù khoảng trống)".
- **Trạng thái.** Đạt.

### MT1.4 — "Giới hạn K_max vòng cho mỗi nhánh mục tiêu"

- **Hiện thực.** `_loop`: với mỗi mục tiêu, `for k in range(1, k_max + 1)`; dừng sớm khi đạt, khi replay thiếu câu
  trả lời, hoặc khi API lỗi. `k_max = DOANTN_KMAX` (mặc định 3, đọc trong `orchestrator._run`); `spec` dùng
  `DOANTN_SPEC_K` (mặc định 1). Ngoài K_max còn chặn số mục tiêu mỗi loại (`max_targets = 8` cho `branch`, `boundary`;
  1 cho `perf`, `spec`; phần vượt ghi `dropped_targets`). Cận số lời gọi: `N_calls ≤ K(2M+1) + K_s` — với mặc định
  K = 3, M = 8, K_s = 1 là 52 lời gọi (cận suy từ cấu hình, không phải số đo; chứng minh:
  [`thuat_toan.md` Mệnh đề 3.1](thuat_toan.md)).
- **Kiểm chứng (test).** `tests.test_llm_branch.PureHelpersTests.test_invalid_llm_inputs_are_not_run_and_k_max_bounds_calls`
  (đúng K_max lời gọi khi không đạt), `test_replay_miss_stops_that_target_only`,
  `test_api_error_stops_loop_and_keeps_inputs_already_run`;
  `tests.test_integration.EndToEndTests.test_p010_llm_branch_bookkeeping` (`llm_calls ≤ targets × 3`).
- **Kiểm chứng (thực nghiệm).** `llm_calls`, `llm_<loại>_calls`; quét K_max (`run_experiments.py --kmax 1 2 3 5`,
  mục "Quét K_max" của `summary.md`).
- **Trạng thái.** Đạt.

---

## 3. Mục tiêu 2 — phát hiện lỗi hai lớp

### MT2.1 — "Lỗi vượt biên / vi phạm bộ nhớ bằng AddressSanitizer"

- **Hiện thực.** Bản build sanitizer: `clang++ -O1 -g -std=c++17 -fsanitize=address,undefined
  -fno-sanitize-recover=undefined -fno-omit-frame-pointer` + cờ coverage (`sandbox.compile_program(mode="asan")`,
  `docker/entrypoint.sh`). `src/localize/sanitizer.py` parse báo cáo ASan/UBSan → `{tool, kind, file, line, col,
  message, frames}`, lấy khung stack đầu tiên thuộc file người dùng. `oracle/differential.classify_failure`: báo cáo
  ASan hoặc UBSan "index … out of bounds for type" → `memory_error`; UBSan khác → `undefined_behavior`. Gộp với bản
  contest ở `_merge_builds` (hàm lồng trong `orchestrator._run`); `stack-overflow` chỉ có ở bản ASan trong khi bản contest chạy sạch thì bị bỏ
  (khung stack ASan lớn hơn nhiều).
- **Kiểm chứng (test).** `tests.test_localize.RealSanitizerReportTests` (`test_heap_array_overflow`,
  `test_vector_operator_index_points_to_user_line`, `test_signed_overflow_is_ubsan`, `test_division_by_zero_is_ubsan`);
  `tests.test_localize.ClassifyTests.test_sanitizer_kinds`;
  `tests.test_integration.EndToEndTests.test_p013_memory_reference_sanitizer_line`,
  `test_p016_ub_reference_on_large_test`;
  `tests.test_pipeline_generation.TwoBuildRoutingTests.test_sanitizer_report_fails_test_but_asan_only_stack_overflow_does_not`;
  `tests.test_benchmarks.BenchmarkExecutionTests.test_bug_exposed_on_trigger` (trigger của 6 bài memory/ub cho báo
  cáo sanitizer).
- **Kiểm chứng (thực nghiệm).** `detected` trên nhóm `memory`, `ub`; `sanitizer_line_ok`.
- **Trạng thái.** Đạt.
- **Ghi chú.** Tràn chỉ số mảng tĩnh/trên stack thường bị UBSan (`-fsanitize=bounds`) bắt trước ASan; `classify_failure`
  xếp báo cáo đó vào `memory_error` (`tests.test_localize.ClassifyTests.test_sanitizer_kinds`), và thực nghiệm còn giữ
  quy tắc dự phòng tính là phát hiện lỗi bộ nhớ (`MEMORY_UB_KINDS` trong `exp_worker.py`, test
  `tests.test_experiments.RowFromRunTests.test_memory_bug_caught_by_ubsan_bounds_check`).

### MT2.2 — "… trong sandbox Docker"

- **Hiện thực.** `src/sandbox/runner.py` `_start_session`: một container dài hạn
  `docker run -d --rm --network=none --memory=512m --cpus=1 --pids-limit=128 --cap-drop ALL
  --security-opt no-new-privileges:true --user <uid máy chủ> --tmpfs /tmp:rw,noexec,nosuid,size=64m
  -v <thư mục làm việc>:/work …`, mọi lệnh gửi qua `docker exec … entrypoint.sh`; bài nộp và code LLM viết chạy bằng
  `docker exec --user 65534:65534` (nobody, chỉ ghi được `/work/out`); TL áp **trong** container (`timeout -k 1`). Image: `docker/Dockerfile`
  (Ubuntu 22.04, g++, clang-14/llvm-14, python3 kèm numpy và sortedcontainers, pypy3). Chương trình sinh input do LLM
  viết (`perf`) chạy bằng `run-py`, bài nộp Python/PyPy bằng `run-python` trong cùng container.
- **Kiểm chứng (test).** `tests.test_localize.DockerEntrypointPathTests.test_compile_batch_run_and_per_test_coverage`,
  `test_hung_test_is_stopped_inside_container` — chạy **entrypoint.sh trên máy chủ** thay cho `docker exec` (giả lập
  `_docker_available`, `_start_session`, `_exec`); `tests.test_localize.BatchRunFallbackTests.test_exec_timeout_falls_back_to_single_runs`.
- **Kiểm chứng (container thật).** `tests.test_localize.DockerIsolationTests` (tự bỏ qua khi máy không có daemon
  hoặc image): `test_session_flags` đọc `docker inspect` của container do `_start_session` tạo và khẳng định
  `NetworkMode=none`, `PidsLimit=128`, `CapDrop=[ALL]`, `no-new-privileges`, `/tmp` gắn `noexec`, RAM 512 MB;
  `test_network_pids_and_memory_limits_hold` chạy một chương trình thăm dò trong sandbox: kết nối mạng bị chặn, số tiến
  trình con dừng ở 125 (dưới giới hạn 128), cấp phát dừng trước 512 MB và tiến trình bị OOM killer dừng (mã 137).
  `tests.test_security.DockerSandboxTests` (thêm ngày 29/10/2026): bài nộp không tạo được symlink, thư mục hay tệp
  trong `/work`, không ghi được `/etc`, không đọc được lời giải chuẩn riêng tư, `/api/try` không ghi ra ngoài
  container, server chạy bằng uid 1000 vẫn biên dịch và chạy được.
  Ngày 08/10/2026, Docker 29.6.2: image `doantn-sandbox` build từ `docker/Dockerfile`; `scripts/docker_status.py` báo
  `active: true`; `scripts/run_one.py benchmarks/p001_example` với `DOANTN_USE_DOCKER=1` cho cùng kết luận như chạy local
  (logic_mismatch ở input `2`, 15/16 test đúng); toàn bộ 252 test của repo chạy lại với `DOANTN_USE_DOCKER=1` đều qua
  (371 giây).
- **Trạng thái.** Đạt.
- **Ghi chú.** Thực nghiệm 432 lượt chạy `DOANTN_USE_DOCKER=0` (mã benchmark là mã tin cậy; chạy local để nhanh), nên
  số liệu ASan trong thực nghiệm đến từ clang local với cùng cờ biên dịch, không đến từ container. Container chạy bằng
  root bên trong (đã bỏ mọi capability, không có mạng); chưa dùng user namespace hay root filesystem chỉ đọc.

### MT2.3 — "Lỗi logic xác nhận bằng kiểm thử đối chứng với bản cài đặt tham chiếu"

- **Hiện thực.** `orchestrator._reference_oracle`: biên dịch bản tham chiếu như contest, bắt buộc khớp **mọi** sample,
  không đạt → quay về oracle `auto`. Nguồn: `reference.cpp` khi `DOANTN_ORACLE=reference`, code người dùng dán
  trên web, hoặc `reference.cpp` của gói Bộ đề CLB (`oracle.source = "package"`). Trên web mã oracle không bao giờ gửi
  xuống trình duyệt; lời giải chỉ trả về qua `/api/hint` khi người học yêu cầu (`want_solution`). So sánh `differential.compare_outputs` (chuẩn hóa khoảng trắng/CRLF); đề nhiều đáp án dùng checker; ở suite
  nhỏ, test sai kết quả được **chạy lại** để loại lỗi chập chờn trước khi kết luận `logic_mismatch`. Với oracle tham chiếu, test
  lớn cũng có Expected (bắt được WA trên test lớn).
- **Kiểm chứng (test).** `tests.test_integration.EndToEndTests.test_p013_memory_reference_sanitizer_line`,
  `test_p016_ub_reference_on_large_test`, `test_llm_input_covers_hidden_branch_and_exposes_wa`;
  `tests.test_pipeline_generation.ReferenceOracleTests.test_reference_oracle_gets_checker`;
  `tests.test_pipeline_generation.PipelineRoutingTests.test_oracle_timeout_is_not_wa`,
  `test_real_failure_ranked_before_no_expected`.
- **Kiểm chứng (thực nghiệm).** `detected` nhóm `logic`; cột `oracle_mode` (mọi cấu hình đặt `reference`).
- **Trạng thái.** Đạt.
- **Ghi chú.** Bổ sung chế độ `auto` (brute do LLM viết từ đề, phải qua sample) cho kịch bản không có đáp án (sai khác
  D10). Chế độ `auto` không đọc `reference.cpp`: `tests.test_integration.EndToEndTests.test_p001_logic_auto_oracle_sbfl`
  theo dõi mọi lần đọc file để khẳng định điều này.

### MT2.4 — "Báo cáo lỗi định danh vị trí dòng lệnh"

- **Hiện thực.** Mỗi lỗi trong `bugs[]` có `line` và `line_source`: `sanitizer` (vị trí báo cáo ASan/UBSan) →
  `sbfl` (`localize/sbfl.localize`: Ochiai trên coverage dòng từng test, ≤ `SBFL_MAX_TESTS = 60` test; phá hòa: dòng
  vị từ trước, dòng ít test chạy qua trước, dòng mở hàm sau cùng; công bố `tie_size`, `tied_lines`) → `profile` (TLE:
  `orchestrator._profile_tle` thu nhỏ input tới khi bản contest chạy xong trong 0,5 s rồi lấy dòng chạy nhiều nhất).
  Báo cáo JSON + Markdown: `report/reporter.py` (mục "Lỗi phát hiện", "Sanitizer", "Định vị lỗi (SBFL Ochiai, top-5)",
  "Định vị TLE").
- **Kiểm chứng (test).** `tests.test_integration.EndToEndTests.test_p001_logic_auto_oracle_sbfl` (dòng lỗi 8 trong
  nhóm đồng hạng, phá hòa chọn đúng), `test_p013_memory_reference_sanitizer_line`, `test_p019_tle_reference` (khi
  test lớn TLE: dòng nóng = dòng lỗi 6, `line_source = profile`); `tests.test_localize.SbflMathTests` (công thức Ochiai/Tarantula/DStar tính tay, phá hòa, EXAM);
  `tests.test_localize.EndToEndSbflTests.test_buggy_line_in_top3_and_cumulative_coverage_untouched`;
  `tests.test_reporter.MarkdownTests.test_bug_table_kinds_unchecked_tle_profile_and_coverage_label`.
- **Kiểm chứng (thực nghiệm).** `loc_line_ok`, `sanitizer_line_ok`, `loc_best_rank`, `loc_worst_rank`,
  `loc_hit{1,3,5}_{best,worst}`, `exam_score`; mục "Định vị lỗi".
- **Trạng thái.** Đạt.
- **Ghi chú.** SBFL là bằng chứng thống kê: không phân biệt được các dòng mà mọi test đều chạy qua; dòng kết luận trong
  nhóm hòa là lựa chọn heuristic (kích thước nhóm hòa luôn được công bố, chỉ số "xấu nhất" không hưởng lợi từ phá
  hòa). Dòng nóng của TLE là nơi tốn thời gian, có thể khác chỗ gây ra nó.

### MT2.5 — "… kèm testcase tái hiện"

- **Hiện thực.** `bugs[].input` là input làm lộ lỗi. Lỗi sai kết quả phát hiện ở suite nhỏ (sample + suite thuật
  toán nhỏ + test guided trước vòng đo) được chạy lại để loại lỗi chập chờn rồi thu nhỏ bằng
  `differential.minimize_input` (≤ 60 lần kiểm tra, mỗi ứng viên phải hợp lệ theo validator và giữ nguyên loại lỗi;
  thu nhỏ làm đổi loại lỗi thì giữ input gốc). Báo cáo Markdown in input tái hiện trong bảng lỗi; web hiển thị
  input/output/Expected từng test.
- **Kiểm chứng (test).** `tests.test_generation.MinimizeTests` (8 test: cập nhật trường đếm, giữ lỗi, ngân sách,
  cây, lưới); `tests.test_integration.EndToEndTests.test_p001_logic_auto_oracle_sbfl` (input tái hiện = `2`);
  `tests.test_pipeline_generation.TwoBuildRoutingTests.test_first_bug_latency_excludes_minimization`.
- **Trạng thái.** Đạt.
- **Ghi chú.** Thu nhỏ không cam kết tìm phản ví dụ nhỏ nhất toàn cục. Giữ nguyên input gốc (không thu nhỏ) với: lỗi
  crash/TLE/sanitizer, lỗi ở test lớn, lỗi do input của vòng LLM hoặc vòng guided, và — ở đường chạy theo lô — các lỗi
  sai kết quả sau khi danh sách lỗi đã có từ 3 mục (giới hạn thời gian). Với TLE, input chỉ được thu nhỏ để đo dòng
  nóng; kích thước đã thu nhỏ ghi ở `tle_profile.input_chars`.

---

## 4. Mục 4.1 — Nội dung nghiên cứu

### ND1 — "Phân tích tĩnh → AST"

- **Hiện thực.** `src/static_analysis/clang_ast.py`: libclang (Python bindings `clang.cindex`) parse mã với
  `-x c++ -std=c++17`, chỉ duyệt cursor thuộc file nộp (không đi vào hàng trăm nghìn nút của `<bits/stdc++.h>`); trích
  hàm, nhánh (cùng vị trí với branch region của llvm-cov), hằng số biên, gợi ý BVA, độ sâu vòng lặp, dòng đọc input,
  đồ thị gọi hàm. Cổng vào `analyzer.analyze_file`: thiếu libclang hoặc parse lỗi fatal → regex.
- **Kiểm chứng (test).** `tests.test_static_analysis.ClangStructureTests` (6 test), `AnalyzerFallbackTests` (5 test),
  `tests.test_static_analysis.ClangCrossCheckTests.test_branch_positions_match_llvm_cov_regions`.
- **Trạng thái.** Đạt.

### ND2 — "Phân tích tĩnh → CFG"

- **Hiện thực.** `clang_ast._Cfg`: CFG mỗi hàm dựng bằng **một** lượt duyệt có cấu trúc trên AST (if/else-if,
  for/while/do, switch/case/default, break/continue/return/goto); cạnh `T`/`F`/tuần tự/`back`/`case`; McCabe
  `E − V + 2`. Xuất DOT: `clang_ast.to_dot`, `python scripts/dump_cfg.py <file> --dot --function <hàm>`. CFG kèm cờ
  đã chạy (từ coverage gộp) ở `result["cfg_graph"]` → giao diện web vẽ CFG 3D.
- **Kiểm chứng (test).** `tests.test_static_analysis.ClangCrossCheckTests.test_decisions_and_cyclomatic_match_clang_cfg`
  (đối chiếu với CFG do chính Clang dump: số điểm quyết định khớp; McCabe chỉ chênh đúng 1 cho mỗi `&&`, `||`, `?:`);
  `ClangStructureTests.test_single_if_cyclomatic_two`, `test_loops_switch_break_continue`;
  `ToDotTests.test_dot_shapes_edges_and_escaping`; `DumpCfgScriptTests.test_dot_and_summary`;
  `tests.test_localize.CfgCoverageTests`.
- **Trạng thái.** Đạt.
- **Ghi chú.** CFG ở mức câu lệnh: `&&`, `||`, `?:` có trong danh sách nhánh nhưng không tách thành nút; try/catch coi
  như câu lệnh thường; không gập điều kiện hằng.

### ND3 — "Sinh / đột biến testcase hướng độ phủ với LLM"

- **Hiện thực.** *Sinh hướng độ phủ*: MT1.1–MT1.4. *Phần "đột biến"* được hiện thực theo nghĩa **tinh chỉnh lặp có
  phản hồi**: prompt lượt k chứa các input đã thử ở lượt trước mà chưa đạt mục tiêu (`_tried_text`, "Already tried,
  did NOT reach the target"); với `perf`, prompt lượt sau chứa chương trình sinh và **số giây đo được** của các lần
  trước (`build_perf_prompt`). Khi không có LLM, vòng "guided" (`generator.next_params`) đổi seed / mẫu sinh /
  `size_bias` theo phản hồi llvm-cov (≤ 5 vòng).
- **Kiểm chứng (test).** `tests.test_llm_branch.PerfObjectiveTests.test_generator_output_validated_and_measured_seconds_fed_back`;
  `tests.test_llm_branch.SliceContextTests.test_fill_logs_context_sizes_condition_and_attempt`;
  `tests.test_integration.EndToEndTests.test_p021_perf_generator_finds_tle`.
- **Trạng thái.** Đạt một phần.
- **Khoảng trống.** Không có toán tử **đột biến input** kiểu fuzzer (lật bit, chèn/xóa token trên input có sẵn). Đột
  biến **mã** (`scripts/mutate.py`: ROR, AOR, COR, UOI, CRP, SDL) chỉ dùng để **đánh giá** sức mạnh suite (mutation
  score), không dùng để sinh test. Sai khác D4.

### ND4 — "Loại mã đã kiểm thử khỏi ngữ cảnh"

- **Hiện thực.** Ba cơ chế: (1) chỉ khoảng trống **chưa** đạt mới thành mục tiêu; mục tiêu đã đạt nhờ input của mục
  tiêu trước được bỏ với chi phí 0 lời gọi (`_loop`, tham số `already`); (2) input trùng với suite đã chấm không chạy
  lại (`seen`); (3) ngữ cảnh gửi LLM chỉ gồm lát cắt ngược của điều kiện mục tiêu (MT1.3) — phần mã còn lại, kể cả mã
  đã được kiểm thử và không liên quan tới điều kiện, bị lược bỏ.
- **Kiểm chứng (test).** `tests.test_llm_branch.SliceContextTests.test_real_clang_slice_drops_untested_code`,
  `test_slice_keeps_slice_input_and_signatures_and_elides_the_rest`;
  `tests.test_llm_branch.PureHelpersTests.test_inputs_already_in_suite_are_not_rerun_or_counted`;
  `tests.test_llm_branch.ObjectiveTests.test_objectives_run_in_order_on_remaining_gaps`.
- **Kiểm chứng (thực nghiệm).** `context_reduction`.
- **Trạng thái.** Đạt một phần.
- **Khoảng trống / diễn giải.** Tiêu chí loại mã là **không liên quan tới điều kiện mục tiêu** (phụ thuộc dữ liệu và
  điều khiển), không phải trạng thái "đã kiểm thử". Các dòng đã được phủ nhưng nằm trong lát cắt **được giữ lại** vì
  chúng quyết định input đi tới điều kiện như thế nào — bỏ chúng thì LLM không suy được input. Sai khác D3.

### ND5 — "Độ phức tạp phân tích tĩnh O(|V| + |E|)"

- **Hiện thực.** `_Cfg` thăm mỗi câu lệnh một lần, tạo mỗi cạnh đúng một lần (docstring `clang_ast.py`; lập luận và
  phân tích chi tiết của cài đặt: [`thuat_toan.md` §2.3, Mệnh đề 2.1](thuat_toan.md)). Thời gian dựng CFG từng hàm
  ghi riêng ở `cfg_ms` (không gồm parse), có trong `result["static"]["functions"]` và báo cáo Markdown.
- **Kiểm chứng.** Lập luận theo cấu trúc thuật toán, cộng phép đo quy mô `scripts/cfg_scaling.py` (hàm tổng hợp
  k = 25…3200 khối, |V| + |E| từ 200 tới 24807, cùng 89 hàm của 24 benchmark) → `experiments/report/cfg_scaling.csv`,
  biểu đồ `charts/cfg_scaling.png`. Khớp tuyến tính `cfg_ms` theo |V| + |E| có R² = 0,9999; từ |V| + |E| = 782 trở lên
  mỗi đỉnh/cạnh tốn 21–24 µs ([`thuc_nghiem.md`](thuc_nghiem.md) §4.8).
- **Trạng thái.** Đạt.
- **Ghi chú.** (1) Phát biểu O(|V| + |E|) áp dụng cho bước dựng CFG từ AST; thời gian parse của libclang (`parse_ms`,
  chủ yếu do header) không thuộc phát biểu này. (2) JSON gọn của harness (`exp_worker.compact`) không giữ `cfg_ms`;
  số liệu theo từng hàm lấy từ `experiments/results/<bài>_last.json` (khóa `static.functions[]`) hoặc
  `python scripts/dump_cfg.py <file> --json`.

### ND6 — "Độ phức tạp vòng lặp kiểm thử O(T_exec · N_iter)"

- **Hiện thực.** `N_iter` = số lượt hỏi LLM, bị chặn bởi hằng số cấu hình (MT1.4). Mỗi lượt chạy tối đa 3 input mới
  (`branch`, `boundary`, `perf`) hoặc 5 (`spec`); mỗi lần chạy đều có timeout (bản contest 2 s, bản sanitizer 6 s,
  chương trình sinh 5 s), cộng một lần đo lại (coverage hoặc bản đo biên). Phân tích: [`thuat_toan.md` §3.8](thuat_toan.md).
- **Kiểm chứng (test).** Như MT1.4 (cận số lời gọi).
- **Kiểm chứng (thực nghiệm).** `llm_calls`, `total_seconds`; thời gian theo giai đoạn ở `result["timing"]`
  (`llm_branch`, `guided`…).
- **Trạng thái.** Đạt.
- **Ghi chú.** `T_exec` phải gồm cả độ trễ của lời gọi LLM (`T_LLM`, đáng kể ở chế độ live, gần 0 ở replay). Phép đo độ
  phủ nhánh gộp **mọi** profile tích lũy nên chi phí đo tăng theo số lần chạy đã tích lũy — ghi chú trung thực ở
  [`thuat_toan.md` §3.8](thuat_toan.md).

---

## 5. Mục 4.2 — Phạm vi

| ID | Cam kết | Hiện thực / bằng chứng | Trạng thái | Ghi chú |
|---|---|---|---|---|
| PV1 | Module thuật toán | Đối tượng là chương trình thi lập trình một file stdin/stdout; benchmark gồm số học (p009, p019, p021), tham lam (p006), xử lý xâu (p011, p020, p022), mảng (p007, p008, p012, p024)… | Đạt | Trong phạm vi đề CF |
| PV2 | Cấu trúc dữ liệu | Validator/bộ sinh hỗ trợ `int_array` (`distinct`, `sorted`, `permutation`), `string`, lưới, `edge_list` (cây, đồ thị, trọng số) — `tests.test_generation.ValidationTests.test_tree_and_weights`, `test_grid_roundtrip`, `MinimizeTests.test_tree_shrink_preserves_tree`; benchmark có mảng đếm (p014), ngăn xếp tự cài (p018), vector (p013) | Đạt một phần | Cả 24 benchmark chỉ dùng trường `int`, `int_array`, `string`; chưa có benchmark cây/đồ thị/lưới |
| PV3 | Logic backend | — | Chưa đạt | Pipeline chỉ nhận chương trình stdin/stdout (oracle, validator, bộ sinh đều dựa trên đặc tả input của đề). Module backend tùy ý cần một driver chuyển lời gọi hàm/API về stdin/stdout — chưa làm. Sai khác D5 |
| PV4 | Lỗi bộ nhớ | `memory_error` (ASan); benchmark p013, p014, p015, p018 | Đạt | MT2.1 |
| PV5 | Vượt mảng | ASan `heap-buffer-overflow`, `stack-buffer-overflow`; UBSan `out-of-bounds-index` | Đạt | p013 (đọc `a[n]`), p014 (`cnt[100]`), p015 (`strcpy`), p018 (`st[20]`) |
| PV6 | TLE | Bản contest `g++ -O2` với TL 2 s quyết định TLE (`tests.test_pipeline_generation.TwoBuildRoutingTests.test_tle_decided_by_contest_build`); mục tiêu `perf` (`test_p021_perf_generator_finds_tle`); độ phức tạp thực nghiệm `complexity.py` (`tests.test_complexity`, 17 test); dòng nóng (`test_p019_tle_reference`) | Đạt | TL cố định 2 s cho mọi bài; MLE không phân biệt riêng (kien_truc mục 14) |
| PV7 | Vi phạm logic ngầm định | Đối chứng oracle (`logic_mismatch`) bắt lỗi không crash: trạng thái không reset giữa các test (p010), đọc lệch dữ liệu (p023), so sánh ngặt/không ngặt (p005, p012); UBSan bắt tràn số có dấu, chia cho 0 (p016, p017); hai bản build in khác nhau → `compiler_dependent`; mục tiêu `spec` hộp đen (`test_spec_black_box_finds_state_leak_and_repeated_letter`) | Đạt | Kết luận WA phụ thuộc oracle đúng; lỗi chỉ lộ nếu có input kích hoạt được sinh ra |

---

## 6. Mục 5.1 — Phương pháp

### PP1 — "Đồ thị gọi hàm"

- **Hiện thực.** `clang_ast` trả `call_graph = {hàm: [hàm được gọi]}` (lời gọi trực tiếp theo tên). Dùng ở hỏi đáp
  (`explainer/qa.py`, ý định `explain_flow`) và `scripts/dump_cfg.py`.
- **Kiểm chứng (test).** `tests.test_static_analysis.ClangStructureTests.test_else_if_chain_with_bits_stdcpp`,
  `test_lambda_method_template` (khẳng định `call_graph`, kể cả đệ quy).
- **Trạng thái.** Đạt một phần.
- **Khoảng trống.** Lát cắt liên thủ tục **không** đi theo `call_graph` mà tìm dòng gọi hàm bằng tên
  (`llm_branch._call_lines`, regex). Không xử lý con trỏ hàm / gọi gián tiếp; các hàm chồng (overload) trùng tên bị
  gộp.

### PP2 — "Lát cắt chương trình"

- **Hiện thực.** `clang_ast.backward_slice(source, line)`: lát cắt ngược trong một hàm — phụ thuộc điều khiển (header
  các cấu trúc bao quanh) và phụ thuộc dữ liệu (khai báo/gán/`++`/`--`/đọc input của các biến cần thiết, kể cả định
  nghĩa nằm sau điều kiện nhưng quay lại qua cạnh back của vòng lặp). Liên thủ tục: `llm_branch._slice_context` nối
  lát cắt của mọi dòng gọi hàm chứa mục tiêu, lặp ngược tới `main` (không phân biệt ngữ cảnh gọi).
- **Kiểm chứng (test).** `tests.test_static_analysis.BackwardSliceTests` (4 test, có `test_loop_carried_definition_after_condition`);
  `tests.test_llm_branch.SliceContextTests.test_real_clang_slice_follows_call_chain_to_input`.
- **Trạng thái.** Đạt.
- **Ghi chú.** Lát cắt theo tên biến, không theo con trỏ/alias; lời gọi đứng thành câu lệnh coi như gán mọi biến nó
  chạm (bảo thủ, có thể thừa dòng); liên thủ tục không phân biệt ngữ cảnh gọi (khác cách tiếp cận dựa trên đồ thị phụ
  thuộc hệ thống của Horwitz–Reps–Binkley).

### PP3 — "Thực nghiệm đối chứng testcase truyền thống vs LLM"

- **Hiện thực.** `scripts/run_experiments.py` lập lưới benchmark × cấu hình × seed × K_max; `scripts/exp_worker.py`
  chạy một lượt trong tiến trình riêng, đặt toàn bộ biến môi trường. Cấu hình: **R** (random), **T** (thuật toán),
  **TL** (thuật toán + LLM bù khoảng trống), **RL** (random + LLM); hậu tố loại mục tiêu cho ablation (`TL-branch`,
  `TL-boundary`, …). Kiểm soát biến: mọi cấu hình cùng oracle tham chiếu; worker chặn mọi mục đích LLM khác
  `llm_branch` nên T và TL chỉ khác nhau ở vòng LLM. `scripts/mutation_experiment.py`: mutation score của suite T và R.
  `scripts/summarize_experiments.py`: `summary.md` + `charts/*.png`.
- **Kiểm chứng (test).** `tests.test_experiments` (20 test: tính cột `runs.csv`, lập lưới, mean ± std theo seed, loại
  lượt lỗi / thiếu câu trả lời LLM, mutation score, `WorkerSmokeTests.test_p001_traditional_detects_logic_bug`).
- **Trạng thái.** Đạt (harness). Kết quả: [`thuc_nghiem.md`](thuc_nghiem.md) (432 lượt, bản chụp `experiments/report/`).

### PP4 — "Tỷ lệ kích hoạt đường dẫn sâu"

- **Hiện thực (chỉ số thay thế).** (1) Tỷ lệ phát hiện trên nhóm benchmark `deep_branch: true` (13/24 bài; cột nhóm
  `deep_branch` trong mục "Tỷ lệ phát hiện lỗi cài sẵn" của `summary.md`); (2) độ phủ nhánh cuối `branch_cov_final` và
  số phía nhánh LLM phủ thêm `llm_branch_achieved`.
- **Trạng thái.** Đạt một phần.
- **Khoảng trống.** Không có chỉ số trực tiếp "đường dẫn sâu đã được kích hoạt". `deep_branch` là nhãn do tác giả
  benchmark gán thủ công. Hướng bổ sung: tính độ sâu lồng nhau / độ sâu chuỗi gọi của từng nhánh từ AST (đã có
  `loop_depth`, `call_graph`) và báo tỷ lệ nhánh sâu được phủ.

### PP5 — "Độ trễ phát hiện lỗi với mã nhiều lớp"

- **Hiện thực.** `result["first_bug"]` = `{stage, kind, tests_executed_before, seconds}` (lỗi đầu tiên theo thứ tự
  chấm: sample → suite nhỏ → test lớn → LLM/guided), `first_bug_by_kind`; cột `first_bug_stage`,
  `tests_before_first_bug`, `seconds_to_first_bug`; mục "Độ trễ phát hiện" của `summary.md`. Benchmark "nhiều lớp":
  p009 (`main → smallestAnswer → nextPrime → isPrime`), p012 (`main → prefixToErase → climbTail`).
- **Kiểm chứng (test).** `tests.test_pipeline_generation.TwoBuildRoutingTests.test_first_bug_latency_excludes_minimization`,
  `test_first_bug_per_kind_and_report_dir`.
- **Kiểm chứng (thực nghiệm).** [`thuc_nghiem.md`](thuc_nghiem.md) §4.6 tách theo `deep_branch` (lọc `runs.csv`):
  nhóm không sâu, T và TL-all cùng trung vị 6 test (11 lỗi); nhóm sâu, T 11 test (7 lỗi), TL-all 16 test (12 lỗi, gồm
  5 lỗi chỉ TL phát hiện).
- **Trạng thái.** Đạt.
- **Ghi chú.** Bảng độ trễ trong `summary.md` vẫn tính trên mọi benchmark; số tách nhóm nằm ở `thuc_nghiem.md`.
  "Mã nhiều lớp" được đại diện bằng nhãn `deep_branch` do tác giả benchmark gán.

---

## 7. Mục 5.2 — Công nghệ và Mục 6 — Sản phẩm

### Công nghệ

| ID | Cam kết | Hiện thực | Kiểm chứng | Trạng thái | Ghi chú |
|---|---|---|---|---|---|
| CN1 | LLVM/Clang API (AST) | libclang qua Python bindings `clang.cindex` (`requirements.txt`); clang++, `llvm-profdata`, `llvm-cov` cho coverage | `tests.test_static_analysis` | Đạt | Dùng C API của libclang qua Python, không dùng LibTooling C++ — cùng AST của frontend Clang (sai khác D9) |
| CN2 | ASan + UBSan | `-fsanitize=address,undefined -fno-sanitize-recover=undefined` | MT2.1 | Đạt | — |
| CN3 | LLM mã nguồn mở (DeepSeek-Coder hoặc Llama) | `src/llm/client.py` provider `ollama`: `DOANTN_LLM_BASE_URL` (vd `http://localhost:11434/v1`), model mặc định `deepseek-coder:6.7b`, đổi bằng `DOANTN_MODEL` | `tests.test_llm_client.ProviderTests.test_local_ollama_without_key` (chỉ kiểm chọn provider, không gọi model) | Đạt một phần | Xem khoảng trống bên dưới (sai khác D7) |
| CN4 | Docker sandbox | Như MT2.2 | `tests.test_localize.DockerIsolationTests` (container thật) | Đạt | Thực nghiệm 432 lượt chạy local (`DOANTN_USE_DOCKER=0`) |

**Khoảng trống của CN3.** Client hỗ trợ model mã nguồn mở qua Ollama nhưng trong môi trường phát triển **chưa có lượt
chạy live nào** với model mã nguồn mở. Thực nghiệm trong repo chạy `--llm-mode replay`: câu trả lời LLM được nạp vào
cache bằng `scripts/llm_pending.py import` (file cache có `"source": "import"`), tên model ghi ở `harness.json`
(`llm_model`). Quyển báo cáo phải khai báo rõ nguồn của các câu trả lời này, ngày chạy và `git_head`
([`experiments/README.md` mục 6](../experiments/README.md)) — xem [`thuc_nghiem.md`](thuc_nghiem.md). Nếu muốn có số
liệu với DeepSeek-Coder/Llama đúng nghĩa đề cương: chạy `run_experiments.py --llm-mode live` với provider Ollama
([`huong_dan_su_dung.md` mục 9.4](huong_dan_su_dung.md)) và báo cáo thành bảng riêng (không trộn model).

### Sản phẩm

| ID | Cam kết | Hiện thực / vị trí | Trạng thái | Ghi chú |
|---|---|---|---|---|
| SP1.a | Quyển: cơ sở lý thuyết phân tích tĩnh | Tài liệu nền [`thuat_toan.md` §2](thuat_toan.md) (AST, CFG một lượt, McCabe, đồ thị gọi hàm, lát cắt) | Đạt một phần | Quyển chưa viết; dàn ý: [`dan_y_bao_cao.md`](dan_y_bao_cao.md) |
| SP1.b | Quyển: "định lý hội tụ của hàm mục tiêu" | [`thuat_toan.md` §3.9](thuat_toan.md): Bổ đề 3.2 (đơn điệu), Mệnh đề 3.3 (bị chặn, ổn định sau hữu hạn bước tăng), Định lý 3.4 (dừng sau ≤ K(2M+1)+K_s vòng) | Đạt một phần | Diễn giải: "hội tụ" = dãy giá trị hàm mục tiêu không giảm, bị chặn nên ổn định; **không** khẳng định hội tụ tới tối ưu hay 100% (sai khác D2) |
| SP1.c | Quyển: đánh giá thực nghiệm | Harness PP3; kết quả → [`thuc_nghiem.md`](thuc_nghiem.md) | Đạt một phần | Đã có số liệu 432 lượt, 8 phân tích tình huống; câu trả lời LLM từ replay, không phải DeepSeek (§1 của tài liệu đó); oracle `auto` khớp `reference.cpp` ở 596/606 test nhỏ (§4.8) |
| SP2 | Nền tảng kiểm thử tự động | **Nhận mã**: web (`ui/`, `scripts/serve_web.py`, `src/api_run.py` — dán mã; đề từ Bộ đề CLB, URL Codeforces hoặc dán đề) và CLI (`scripts/run_one.py <thư mục bài>`). **Trích AST/CFG**: `result["static"]`, `result["cfg_graph"]` (bảng [03] Đồ thị kiểm thử trên web: CFG 3D kèm đường đi từng test), `scripts/dump_cfg.py`. **Sinh testcase biên**: BVA + mục tiêu `boundary` + độ phủ biên. **Báo cáo dòng lỗi + testcase chứng minh**: JSON + Markdown; trên web là thẻ Phản ví dụ, Dòng nghi ngờ và bảng Tất cả test | Đạt | Web nhận mã bằng ô dán (chưa có nút tải file lên); CLI đọc `buggy.cpp` trong thư mục bài. Lượt web mặc định không chạy vòng LLM; bật cho từng lượt bằng nút "Sinh test khó (LLM)". Các tính năng học và máy chấm DMOJ là phần mở rộng (mục 10) |
| SP3 | Bảng thống kê đối chứng: độ phủ nhánh, tài nguyên, lỗi phát hiện | `scripts/summarize_experiments.py`: "Độ phủ nhánh (llvm-cov)", "Độ phủ biên", "Tỷ lệ phát hiện lỗi cài sẵn", "Độ trễ phát hiện", "Chi phí LLM", "Định vị lỗi", "Quét K_max", "Mutation score", "Tổng quan dữ liệu" (thời gian pipeline, tổng wall) | Đạt một phần | "Tài nguyên" hiện gồm thời gian (`total_seconds`, `wall_seconds`), số test, số lời gọi và token LLM; **chưa** đo RAM/CPU của tiến trình. Bảng số: `experiments/report/summary.md` |

---

## 8. Bằng chứng thực nghiệm

Con số lấy từ [`thuc_nghiem.md`](thuc_nghiem.md): lưới 288 lượt (24 bài × R(5 seed) + T + TL-all + RL-all(5 seed)),
thêm quét K_max và ablation, tổng 432 lượt; bản chụp ở `experiments/report/`.

| Cam kết | Chỉ số | Nguồn trong `summary.md` | Kết quả |
|---|---|---|---|
| MT1, PP3: LLM bù khoảng trống có giúp phát hiện lỗi | `detected` T vs TL, R vs RL; `found_by_objective` | "Tỷ lệ phát hiện lỗi cài sẵn", "Ablation theo loại mục tiêu LLM" | Có: T 75,0% → TL 95,8%, R 65,0 ± 8,1% → RL 95,0 ± 1,9% ([`thuc_nghiem.md`](thuc_nghiem.md) §4.2) |
| MT1.2: độ phủ nhánh | `branch_cov_before_llm`, `branch_cov_final` | "Độ phủ nhánh (llvm-cov)" | Không tăng ở TL (89,9%): suite thuật toán đã phủ mọi nhánh khả thi ([`thuc_nghiem.md`](thuc_nghiem.md) §4.3) |
| MT1.1: độ phủ biên | `boundary_percent_after_suite`, `boundary_percent_final`, `boundary_near_percent` | "Độ phủ biên" | 84,3% → 94,0% (T → TL), 85,5% → 94,0% (R → RL) ([`thuc_nghiem.md`](thuc_nghiem.md) §4.3) |
| MT1.3: rút gọn ngữ cảnh | `context_reduction` | "Chi phí LLM (bù khoảng trống)" | Giảm 33,3% ký tự mã (TL-all), 36,3% (RL-all) ([`thuc_nghiem.md`](thuc_nghiem.md) §4.4) |
| MT1.4, ND6: số lời gọi so với cận 52 | `llm_calls`, `llm_tokens` | "Chi phí LLM", "Quét K_max" | Trung bình 4,4 lời gọi/lượt, tối đa 19 < 52 ([`thuc_nghiem.md`](thuc_nghiem.md) §4.4–4.5) |
| MT2.4: độ chính xác định vị | `loc_hit*`, `exam_score`, `loc_line_ok`, `sanitizer_line_ok` | "Định vị lỗi" | Sanitizer đúng dòng 100%; SBFL hit@1 tốt nhất 71–92%, xấu nhất 0% ([`thuc_nghiem.md`](thuc_nghiem.md) §4.7) |
| PP4: đường dẫn sâu | `detected` nhóm `deep_branch` | "Tỷ lệ phát hiện lỗi cài sẵn" | 53,8% → 92,3% (T → TL), 47,7% → 92,3% (R → RL) ([`thuc_nghiem.md`](thuc_nghiem.md) §4.2) |
| PP5: độ trễ | `tests_before_first_bug`, `seconds_to_first_bug` (lọc thêm theo `deep_branch`) | "Độ trễ phát hiện" | Lỗi T đã bắt: số test không đổi (18/18); lỗi mới lộ sau 34–54 test ([`thuc_nghiem.md`](thuc_nghiem.md) §4.6) |
| Sức mạnh suite thuật toán | mutation score T vs R | "Mutation score của suite thuật toán" | T 92,1%, R 81,1 ± 4,4% ([`thuc_nghiem.md`](thuc_nghiem.md) §4.1) |
| ND5: O(\|V\|+\|E\|) | `cfg_ms` theo `V + E` | `scripts/cfg_scaling.py` → `cfg_scaling.csv` | R² tuyến tính 0,9999; 21–24 µs mỗi đỉnh/cạnh từ \|V\|+\|E\| = 782 trở lên ([`thuc_nghiem.md`](thuc_nghiem.md) §4.8) |
| Oracle `auto` | độ chính xác brute so với `reference.cpp` | — (`scripts/oracle_accuracy.py`, chạy riêng) | 596/606 test nhỏ khớp (98,3%), 23/24 bài khớp toàn bộ ([`thuc_nghiem.md`](thuc_nghiem.md) §4.8) |

---

## 9. Sai khác có chủ đích so với câu chữ đề cương

Mỗi mục: sai khác là gì, vì sao, và cách trình bày khi bảo vệ.

| ID | Sai khác | Lý do | Cách trình bày |
|---|---|---|---|
| D1 | LLM là **bộ bù khoảng trống** chạy sau bộ sinh thuật toán, không phải bộ sinh chính | Test thuật toán rẻ, tất định, kiểm chứng được; gọi LLM theo khoảng trống làm chi phí có chặn trên và đóng góp của LLM đo được (T vs TL) | "LLM được dùng ở đúng chỗ thuật toán thất bại, và mỗi lần dùng đều phải trả bằng một sự kiện đo được" |
| D2 | "Định lý hội tụ của hàm mục tiêu" được phát biểu thành: tính **dừng** (ngân sách hữu hạn) + hàm mục tiêu **đơn điệu không giảm, bị chặn** nên ổn định sau hữu hạn lần tăng | Hội tụ tới tối ưu (100% độ phủ) không chứng minh được: tính khả thi của một nhánh là bài toán không quyết định được (định lý Rice); có nhánh không khả thi trên input hợp lệ | Trình bày đúng phạm vi chứng minh ([`thuat_toan.md` §3.9](thuat_toan.md)), nêu rõ điều **không** được đảm bảo. Lưu ý: số điểm biên đã chạm là đơn điệu, còn **tỷ lệ** độ phủ biên có thể giảm (mẫu số tăng) |
| D3 | "Loại mã đã kiểm thử khỏi ngữ cảnh" → lát cắt ngược + chỉ hỏi mục tiêu chưa đạt | Dòng đã phủ nhưng quyết định điều kiện mục tiêu là thông tin cần thiết cho LLM | ND4 |
| D4 | "Đột biến testcase" → tinh chỉnh lặp với lịch sử input đã thử / số giây đo được; đột biến mã chỉ dùng đánh giá | Input của bài thi có cấu trúc chặt (validator); đột biến cấp byte phần lớn sinh input sai đề | ND3 |
| D5 | Phạm vi thu hẹp về chương trình C++ một file stdin/stdout (đề CF rating 800–1600), không gồm module backend tùy ý | Oracle (brute từ đề), validator và bộ sinh đều dựa trên đặc tả input của đề bài | PV3; hướng phát triển: driver chuyển API backend về stdin/stdout |
| D6 | Phản hồi khép kín dùng thêm độ phủ biên, thời gian chạy, lộ lỗi — không chỉ độ phủ nhánh | Suite thuật toán đã phủ gần hết nhánh trên bộ benchmark; lỗi biên/TLE/rò trạng thái không nằm sau nhánh chưa phủ | MT1.2; ablation theo loại mục tiêu |
| D7 | Model mã nguồn mở được **hỗ trợ** (Ollama) nhưng thực nghiệm trong repo dùng câu trả lời phát lại từ cache | Tái lập được, không cần mạng; tách vòng sinh prompt khỏi việc trả lời | CN3; khai báo nguồn câu trả lời trong [`thuc_nghiem.md`](thuc_nghiem.md) |
| D8 | Thực nghiệm chạy local (`DOANTN_USE_DOCKER=0`); sandbox Docker được kiểm riêng bằng test trên container thật | Benchmark là mã tin cậy; chạy local nhanh hơn | MT2.2 |
| D9 | "LLVM/Clang API" hiện thực bằng libclang (C API) qua Python, không phải LibTooling C++ | Cùng AST của frontend Clang; tích hợp trực tiếp vào pipeline Python | CN1 |
| D10 | Thêm oracle `auto` (không cần đáp án) bên cạnh bản cài đặt tham chiếu | Kịch bản sử dụng thật: người dùng không có đáp án | MT2.3 |

---

## 10. Phần mở rộng ngoài đề cương

Không được đề cương yêu cầu; liệt kê để phân biệt rõ với phần cam kết:

- **Giao diện web** (`ui/`, `scripts/serve_web.py`, `src/api_run.py`) theo nhận diện CLB Sáng tạo số TDMU: giao diện
  sáng/tối, chạy offline (font và three.js nằm trong `ui/vendor/`), bốn bảng [01] Đề bài, [02] Bài làm, [03] Đồ thị
  kiểm thử (CFG 3D, các test gom cụm theo đường đi qua code, `result.test_paths`), [04] Kết quả (phản ví dụ đặt đầu).
  Nguồn đề: Bộ đề CLB, URL Codeforces, dán đề, hoặc đề mẫu 4A nhúng sẵn. Nút "Sinh test khó (LLM)" chấm lại cùng code
  với vòng LLM bật cho riêng lượt đó (`llm_tests`); lượt web mặc định không chạy vòng LLM
  (`tests.test_web.RunP001Tests.test_web_runs_default_to_no_llm_loop`). Server không gửi mã oracle hay lời giải trong
  `/api/run` (`test_wa_response_hides_oracle_and_ignores_hint`), chỉ chấm một lượt tại một thời điểm
  (`BusyTests.test_second_job_gets_409`), và không công bố AC khi không có test sinh nào được so với oracle đã kiểm
  chứng (`test_samples_only_run_is_not_ac_unlocked`). `tests/test_web.py` có 39 test.
- **Tính năng học** (`ui/features/*.js`, `src/answer_gate/hints.py`, `POST /api/hint`, `POST /api/try`): đoán trước
  rồi xem (kết quả đúng, loại lỗi khi chạy, thời gian ở n lớn nhất bị che tới khi người học đoán); thang gợi ý 4 bậc
  dựng từ dữ kiện đo được, không gọi LLM, từ bậc 2 bắt viết giả thuyết, lời giải chỉ mở sau bậc 4 và hộp xác nhận
  (`HintTests.test_levels_never_leak_oracle_or_expected`, `test_want_solution_unlocks_qa`); bản đồ dòng nghi ngờ
  (Ochiai, hiện cả nhóm đồng hạng); danh sách kiểm tra biên dạng gợi ý thiết kế test; huấn luyện độ phức tạp (đoán bậc
  rồi xem số đo, giải thích TLE bằng số đo và tên kỹ thuật, không kèm code); thử input của bạn (kết quả đúng chỉ hiện
  sau khi ghi dự đoán và khi oracle đã kiểm chứng, 20 lần mỗi bài, `TryTests`); lịch sử nộp trong trình duyệt; từ điển
  thuật ngữ. Phần này bám mục tiêu định hướng của đồ án: người học nhận bằng chứng để tự sửa, không nhận lời giải khi
  chưa yêu cầu. Hiệu quả học tập của các tính năng **chưa được đo** với người dùng thật.
- **Máy chấm DMOJ cho Bộ đề CLB** (`src/judge/dmoj.py`, `scripts/make_package.py`, `scripts/judge_dmoj.py`): đóng gói
  đề như Polygon (suite thuật toán → lọc theo `constraints.yaml` và `validator.py` của đề → đáp án từ lời giải tham
  chiếu; `--llm` thêm test khó do vòng LLM sinh trên chính lời giải tham chiếu), chấm bằng `dmoj-cli` (chỉ Linux, cần
  libseccomp). Trên web, lượt chạy gói đề có verdict DMOJ chính thức (`result.dmoj`) rồi mới phân tích lỗi. Kiểm chứng:
  `tests.test_dmoj` (5 test; `DmojJudgeTests` tự bỏ qua khi thiếu `dmoj-cli`), `tests.test_web.PackageTests`.
- **Verdict Codeforces theo handle** (`GET /api/cf_status`, `api_run.cf_status`): lấy verdict của lần nộp mới nhất cho
  bài đang mở qua API `user.status` (50 lần nộp gần nhất), cần máy chủ có mạng tới `codeforces.com`
  (`tests.test_web.CfStatusTests`, gọi mạng được giả lập).
- **Chatbot hỏi đáp** (`src/explainer/qa.py`, `POST /api/ask`): phân loại ý định, trích vùng code, trả lời **chỉ** dựa
  trên bằng chứng thực thi; khi đáp án còn khóa thì cấm viết lại cả chương trình, thay khối code sửa bằng thông báo ẩn
  và lọc mọi khối code có `main()`; câu hỏi tối ưu nhận lý do chậm bằng số đo và hướng nhanh hơn không kèm code
  (`tests.test_qa`, 38 test).
- **Khóa/mở đáp án** (`src/answer_gate/`) và **verdict/scorecard kiểu ICPC** (`src/judge/`, `src/scorer/`).
- **Độ phủ biên** như một độ đo (`boundary.py`), đo cho mọi cấu hình kể cả không LLM.
- **Độ phức tạp thực nghiệm** (`complexity.py`): hồi quy log-log, gán nhãn O(·), ngoại suy tới kích thước tối đa.
- **Mutation score** của suite thuật toán (`scripts/mutate.py`, `scripts/mutation_experiment.py`).
- **Oracle `auto`** + đo độ chính xác (`scripts/oracle_accuracy.py`).
- **Tái lập LLM**: cache đĩa, `replay`, `scripts/llm_pending.py export/import`, công tắc mục đích
  `DOANTN_LLM_PURPOSES`.
- **Phát hiện khác biệt giữa hai trình biên dịch** (`compiler_dependent`) như dấu hiệu UB không bị sanitizer bắt.
- **Bài nộp Python và PyPy 3** (`src/sandbox/pytrace.py`, `src/static_analysis/py_cfg.py`, `py_boundary.py`,
  `sanitizer.parse_python_traceback`): đề cương chỉ nhắc C++. `/api/run` nhận `cpp`, `python`, `pypy`; bài Python chạy
  trong Docker bằng CPython 3.12 (có numpy, sortedcontainers) hoặc PyPy 7.3.15. Phần phân tích giống C++: CFG từ module
  `ast`, độ phủ dòng và nhánh bằng `sys.settrace`, độ phủ biên, dòng crash từ traceback, SBFL Ochiai, dòng nóng khi
  TLE, độ phức tạp thực nghiệm. Vòng LLM bù khoảng trống chỉ chạy cho C++. Kiểm chứng: `tests.test_python_runtime`
  (15 test), `tests.test_python_analysis` (16 test). Giới hạn: [`kien_truc.md`](kien_truc.md) mục 4.4 và 14.

---

## 11. Việc cần làm trước khi nộp quyển và bảo vệ

1. ~~Hoàn tất lưới, mutation, tổng hợp, viết [`thuc_nghiem.md`](thuc_nghiem.md)~~: xong (432 lượt).
2. ~~Đo `cfg_ms` theo `|V| + |E|` (ND5)~~: xong (`scripts/cfg_scaling.py`).
3. ~~Tách độ trễ theo `deep_branch` (PP5)~~: xong ([`thuc_nghiem.md`](thuc_nghiem.md) §4.6).
4. ~~Đo độ chính xác oracle `auto`~~: xong, 596/606 test khớp ([`thuc_nghiem.md`](thuc_nghiem.md) §4.8).
5. ~~Kiểm sandbox Docker trên daemon thật (MT2.2, CN4)~~: xong, xem MT2.2.
6. Nếu có thể: một lượt live với model mã nguồn mở qua Ollama (CN3), báo cáo thành bảng riêng.
7. ~~Bổ sung `traditional_catches` cho p013–p018~~: không làm. Trường này là nhận định ghi lúc tạo benchmark; gán sau
   khi đã có kết quả của T thì nhãn trùng với kết quả cần đo. Sáu bài này giữ trạng thái "không khai báo"
   ([`benchmarks/CATALOG.md`](../benchmarks/CATALOG.md)).
8. Viết quyển theo [`dan_y_bao_cao.md`](dan_y_bao_cao.md); diễn tập kịch bản [`bao_ve_demo.md`](bao_ve_demo.md).
