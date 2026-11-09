# Thực nghiệm đối chứng

Harness cho chương "Thực nghiệm": so sánh sinh test **truyền thống** (BVA/random/special) với
**truyền thống + LLM bù khoảng trống** (bốn loại mục tiêu đo được, mục 1b), và với sinh **ngẫu nhiên** làm mốc,
trên 24 benchmark `benchmarks/p*/` (mỗi bài có `bug.yaml`: loại lỗi, dòng lỗi, `deep_branch`, có khi
`traditional_catches`).

| Script | Vai trò |
|---|---|
| `scripts/run_experiments.py` | Lập lưới lượt chạy, chạy song song mỗi lượt trong một tiến trình con, resume, ghi `runs.csv` |
| `scripts/exp_worker.py` | Một lượt: đặt env, gọi `run_pipeline`, ghi JSON gọn; định nghĩa cột `runs.csv` (`row_from_run`) |
| `scripts/mutation_experiment.py` | Mutation score của suite thuật toán T và R → `mutation.csv` |
| `scripts/summarize_experiments.py` | `runs.csv` (+ `mutation.csv`) → `summary.md` + `charts/*.png` |
| `scripts/cfg_scaling.py` | Thời gian dựng CFG theo \|V\|+\|E\| (hàm tổng hợp + mọi hàm benchmark) → `cfg_scaling.csv`, `charts/cfg_scaling.png` |

Mọi kết quả nằm trong `experiments/results/<tên>/` (thư mục đã nằm trong `.gitignore`). Đợt thực nghiệm dùng cho
quyển đồ án được chép vào `experiments/report/` (có commit) và cache câu trả lời LLM của đợt đó nằm ở
`experiments/llm_cache/`; kết quả và nguồn câu trả lời: [`docs/thuc_nghiem.md`](../docs/thuc_nghiem.md).

## 1. Cấu hình

| Cấu hình | Sinh test (`DOANTN_GEN_MODE`) | LLM bù khoảng trống | Seed | K_max |
|---|---|---|---|---|
| **R** | `random`: chỉ `random_case` (12 nhỏ + 6 lớn), không BVA/special | tắt (`DOANTN_LLM_MODE=off`) | `--seeds` (mặc định 0..4) | — |
| **T** | `traditional`: `generate_partitioned_suite` (BVA + special + adversarial + random; hằng số từ phân tích tĩnh) | tắt | 0 | — |
| **TL-<tập>** | `traditional` | bật, `DOANTN_LLM_MODE=--llm-mode`, loại mục tiêu = `<tập>` | 0 | `--kmax` (quét được) |
| **RL-<tập>** | `random` | bật | `--seeds` | giá trị đầu của `--kmax` |

`<tập>` lấy từ `--objectives` (mặc định `all`): `all` = branch, boundary, perf, spec; một loại (`branch`,
`boundary`, `perf`, `spec`) hoặc ghép bằng `+` (`branch+boundary`). Mỗi tập là một biến thể riêng, vd
`--configs T TL --objectives branch boundary all` → T, TL-branch, TL-boundary, TL-all (ablation). Worker đặt
`DOANTN_LLM_OBJECTIVES` theo hậu tố và `DOANTN_SPEC_K=1`.

Chung cho mọi cấu hình (worker đặt lại, không thừa hưởng từ shell/.env): `DOANTN_ORACLE=reference`
(oracle = `reference.cpp`, phải qua sample; không qua thì pipeline tự quay về oracle auto — cột
`oracle_mode` ghi lại), `DOANTN_ASAN=1`, `DOANTN_COV=1`, `DOANTN_COMPLEXITY=1`, `DOANTN_USE_DOCKER=0`
(hoặc `1` với `--docker`).

Khác biệt giữa T và TL là đúng thiết kế pipeline: sau suite thuật toán (nhỏ + lớn), T chạy tối đa 5 vòng "guided"
ngẫu nhiên theo phản hồi llvm-cov; TL thay các vòng đó bằng vòng LLM bù khoảng trống (`llm_branch.fill_gaps`).

## 1b. Loại mục tiêu của LLM (thuật toán trước, LLM bù khoảng trống đo được)

Trên cả 24 benchmark suite thuật toán đã phủ ~100% nhánh, nên chỉ riêng mục tiêu độ phủ nhánh gần như không có
mục tiêu cho LLM. Vòng LLM vì vậy có bốn loại mục tiêu, chạy theo thứ tự, loại sau chỉ nhắm phần còn trống sau
loại trước; mọi loại: K_max lượt / mục tiêu (`DOANTN_KMAX`), số mục tiêu / loại bị chặn (phần bị bỏ ghi ở
`dropped_targets`), input qua validator, bỏ trùng với suite, chấm cùng đường `_run_user` (verdict theo bản
contest, kèm lớp sanitizer), replay thiếu câu trả lời → dừng mục tiêu đó, LLM lỗi → dừng các loại sau nhưng giữ
lỗi đã tìm.

| Loại | Mục tiêu (khoảng trống) | Ngữ cảnh prompt | Đạt khi | Mục tiêu tối đa · K |
|---|---|---|---|---|
| `branch` | phía nhánh chưa phủ (llvm-cov), trừ nhánh đọc input | lát cắt ngược của điều kiện | phía nhánh được phủ | 8 · K_max |
| `boundary` | điểm biên đã chạy tới mà chưa từng chạm biên: so sánh `L op R` chưa từng có `L == R`, phép chia/lấy dư nguyên chưa từng có số chia `0` | lát cắt ngược + biểu thức `L`, `R` | bản đo biên ghi sự kiện `eq` / `zero` | 8 · K_max |
| `perf` | bài có biến kích thước mà suite chưa có TLE: dòng nóng nhất (profile dòng trên test dài nhất; không đo được → vòng lặp đầu tiên của hàm có độ sâu lặp lớn nhất theo Clang) | hàm chứa dòng nóng + main; số giây đo được của các lần trước | bản contest quá TL (TLE) | 1 · K_max |
| `spec` | hộp đen, một mục tiêu / bài: đề + ràng buộc + sample → ≤ 5 input hiểm (rò trạng thái giữa test, min/max, bằng nhau, chữ lặp, cấu trúc đặc biệt) | không có mã | lộ lỗi bất kỳ | 1 · `DOANTN_SPEC_K` (mặc định 1) |

`perf`: input xấu nhất thường quá lớn để LLM viết ra, nên câu trả lời là một chương trình Python trong khối
```` ```gen ````; chương trình chạy trong sandbox (Docker `run-py` — không mạng, timeout 5 s, output ≤ 4 MB; không có
Docker: `python -I` với env sạch trong thư mục tạm, RLIMIT_FSIZE) rồi qua validator.

**Độ phủ biên** (`src/static_analysis/boundary.py`) đo cho MỌI cấu hình, ngay sau suite thuật toán và ở cuối:
mã nộp được viết lại (libclang) để mỗi so sánh giữa hai toán hạng số học thành lời gọi ghi sự kiện `eval`, `eq`
(hai vế bằng nhau), `near` (|L − R| = 1) và mỗi phép chia nguyên ghi `zero` (số chia = 0, ghi TRƯỚC khi chia);
mỗi sự kiện ghi + fflush ở lần đầu nên crash/quá giờ sau đó không mất. Bỏ qua: biểu thức từ macro, ngữ cảnh hằng
(constexpr, static_assert, case, kích thước mảng, đối số template…), so sánh hai hằng, phép chia cho hằng.
Bản đo biên dịch như bản contest, chạy với TL nới (test đã TLE ở bản contest: TL contest 2 s), không dùng để chấm; không biên dịch được → bỏ điểm trên dòng
lỗi và thử lại (≤ 3 lần), vẫn lỗi thì tắt (ghi `note`). Độ phủ biên = điểm đã chạm biên / điểm được chạy tới.

Giới hạn đã đo được (ghi vào quyển): tiêu chí "chạm biên ít nhất một lần" là điều kiện CẦN, chưa đủ. Vd p012
(`a[pos - 1] > a[pos]` phải là `>=`): suite thuật toán đã làm hai vế bằng nhau ở cả 4 điểm biên (100%) mà không
lộ lỗi — lỗi chỉ lộ khi hai vế bằng nhau SAU ít nhất một vòng lặp (vd `3 2 2 1`) — nên `boundary` không có mục
tiêu ở bài này.

Kiểm soát thực nghiệm trong `exp_worker.py` (không sửa `src/`):

- **LLM chỉ cho vòng bù khoảng trống.** Mọi loại mục tiêu dùng mục đích `llm_branch`; lời gọi có mục đích
  khác (sinh checker cho oracle, giải thích lỗi, nhận xét scorer) nhận câu trả lời rỗng như một lần
  replay-miss — các module đó đã có nhánh dự phòng. Nhờ vậy T và TL dùng cùng oracle (so khớp chính xác,
  không checker do LLM viết) và `pending.jsonl` chỉ chứa prompt của vòng bù khoảng trống.
- **Không ghi vào repo.** Báo cáo `*_last.json/.md` của pipeline ghi vào thư mục tạm (đổi
  `orchestrator.PROJECT_ROOT`) rồi bị xóa; cwd của worker cũng là thư mục tạm.
- **Xếp hạng SBFL đầy đủ.** `result["localization"]["ranking"]` chỉ giữ top-10 với điểm làm tròn;
  worker bọc `sbfl.localize` để lưu toàn bộ xếp hạng Ochiai (điểm gốc) phục vụ hạng/EXAM.

## 2. Chỉ số (cột `runs.csv`)

Ô rỗng = không có dữ liệu (không bao giờ điền giá trị đoán). Lượt hỏng chỉ có cột định danh + `error`.

| Cột | Định nghĩa |
|---|---|
| `detected` | 1 nếu pipeline báo đúng loại lỗi của `bug.yaml` ở bất kỳ test nào (test nhỏ, test LLM, test lớn, phản ví dụ): logic → `logic_mismatch`, memory → `memory_error`, ub → `undefined_behavior`, tle → `tle`. Tràn chỉ số mảng tĩnh/stack thường bị UBSan (`-fsanitize=bounds`) bắt trước ASan với loại `out-of-bounds-index` (vd p018); `classify_failure` đã xếp báo cáo đó vào `memory_error`. Worker còn giữ quy tắc dự phòng (`MEMORY_UB_KINDS`): memory cũng tính khi có lỗi `undefined_behavior` mà loại sanitizer là `out-of-bounds-index`. `detected_kind` = kind khớp (`undefined_behavior:out-of-bounds-index` khi khớp nhờ quy tắc dự phòng); `failure_kinds` = mọi kind lỗi đã thấy |
| `any_failure` | 1 nếu có kind lỗi bất kỳ (khác `ok`, `no_expected`, `runtime_ok_unchecked`) |
| `first_bug_*` | Từ `result["first_bug"]`: lỗi đầu tiên theo thứ tự chấm (sample → suite nhỏ → test lớn → LLM hoặc guided). `first_bug_stage` của lỗi do input LLM là `llm_<loại>` (`llm_branch`, `llm_boundary`, `llm_perf`, `llm_spec`). `result["first_bug_by_kind"]` có lần đầu của từng loại lỗi. `tests_before_first_bug` = số test đã chấm trước nó; `seconds_to_first_bug` = giây từ đầu pipeline (gồm phân tích tĩnh, biên dịch) tới lúc test đó bị phân loại lỗi |
| `n_tests_small` | Số mục trong `result["tests"]` không phải input LLM và không phải lỗi test lớn chép lại (sample + suite nhỏ + guided + phản ví dụ thu nhỏ) |
| `n_tests_large`, `n_tests_llm` | Số test lớn đã chạy; số input LLM hợp lệ đã chạy (`llm_branch.added_inputs`) |
| `branch_cov_before_llm` | TL/RL: % phía nhánh đã chạy sau suite thuật toán (nhỏ + lớn), trước vòng LLM (`llm_branch.percent_before`; mọi cấu hình có `result["coverage_after_suite"]`) |
| `branch_cov_final` | % phía nhánh (true/false) đã chạy = phía có count > 0 / (2 × số nhánh), llvm-cov trên chương trình lỗi, đo sau vòng LLM/guided. Chương trình không có nhánh → rỗng |
| `boundary_points` | Số điểm biên được đo trong chương trình lỗi (so sánh số học + phép chia nguyên) |
| `boundary_percent_after_suite`, `boundary_percent_final` | Độ phủ biên (%) ngay sau suite thuật toán (nhỏ + lớn) và cuối (sau vòng LLM / guided); mọi cấu hình. Không đo được → rỗng |
| `boundary_near_percent` | % phép so sánh đã chạy tới có \|L − R\| = 1 (cuối) |
| `llm_targets`, `llm_covered` | Tổng mục tiêu của mọi loại (mỗi loại bị chặn số mục tiêu); số mục tiêu đạt |
| `llm_calls`, `llm_tokens` | Số lời gọi LLM của vòng bù khoảng trống; tổng token theo cache (token lúc câu trả lời được sinh) |
| `llm_<loại>_{targets,achieved,calls,tokens}` | Như trên, riêng từng loại mục tiêu `branch`, `boundary`, `perf`, `spec` (rỗng nếu loại không có trong cấu hình) |
| `found_by_objective` | Các loại mục tiêu có input LLM lộ lỗi (bất kỳ loại lỗi nào), ngăn bằng `;` theo thứ tự chạy |
| `llm_missing` | Số lời gọi replay không có câu trả lời trong cache. > 0 → lượt chưa hoàn chỉnh, bị loại khỏi bảng |
| `context_reduction` | 1 − Σ ký tự ngữ cảnh đã gửi / Σ ký tự toàn bộ mã (cùng định dạng đánh số dòng), trên các prompt đã gửi |
| `loc_method` | `sanitizer` (có báo cáo ASan/UBSan) / `sbfl-ochiai` / `none` |
| `loc_best_rank`, `loc_worst_rank` | Hạng (từ 1) của dòng lỗi có điểm Ochiai cao nhất trong xếp hạng đầy đủ. Gọi s = điểm đó, A = số dòng điểm > s, C = số dòng KHÔNG lỗi có điểm = s: tốt nhất = A + 1, xấu nhất = A + C + 1. Dòng lỗi không có trong xếp hạng hoặc s = 0 (không test fail nào có coverage chạy qua — pipeline cũng không kết luận khi điểm 0) → rỗng |
| `loc_hit{1,3,5}_{best,worst}` | 1 nếu hạng tốt nhất / xấu nhất ≤ k; không xếp hạng được → 0. Bảng "Định vị lỗi" của `summary.md` chỉ tính hit@k và EXAM trên lượt `loc_method` = `sbfl-ochiai` (lượt có sanitizer là RE, phổ Ochiai thường toàn 0) |
| `exam_score` | EXAM = hạng xấu nhất / số dòng thực thi trong xếp hạng (như `sbfl.exam_score`); không xếp hạng được → 1.0 |
| `loc_line_ok` | Dòng pipeline kết luận (`localization.line`: sanitizer nếu có, không thì Ochiai cao nhất; hòa điểm → phá hòa của `sbfl.rank_lines`: dòng vị từ trước, ít test chạy qua trước, dòng mở hàm sau, rồi số dòng nhỏ) thuộc `bug_lines`. Hạng tốt nhất/xấu nhất ở trên không phụ thuộc phá hòa |
| `sanitizer_line_ok` | Dòng trong báo cáo sanitizer thuộc `bug_lines` (rỗng nếu không có báo cáo) |
| `complexity_label`, `complexity_verdict` | Bậc độ phức tạp thực nghiệm và phán đoán TLE (`result["complexity"]`) |
| `total_seconds`, `wall_seconds` | Thời gian pipeline (`timing.total`); thời gian cả tiến trình worker |

Tổng hợp trong `summary.md`:

- Loại lượt hỏng và lượt TL/RL có `llm_missing` > 0; số lượt bị loại ghi ở bảng đầu. Nếu các cấu hình
  không cùng tập benchmark, summary in cảnh báo "không ghép cặp".
- Tỷ lệ phát hiện = Σ detected / n. Cấu hình nhiều seed (R, RL): tính chỉ số cho từng seed rồi báo
  **mean ± std** (độ lệch chuẩn mẫu) qua các seed; n luôn là số lượt chạy đóng góp.
- Độ trễ: chỉ lượt `detected` = 1 có `first_bug_kind` = `detected_kind` (lượt phát hiện nhưng lỗi đầu
  khác loại được đếm riêng). Lưu ý: tập lượt khác nhau giữa các cấu hình.
- Định vị: chỉ lượt `detected` = 1 có chạy định vị.
- TL quét nhiều K_max: bảng chính dùng K_max = 3 (không có thì K nhỏ nhất), mục "Quét K_max" liệt kê từng giá trị (mỗi biến thể TL-<tập>).
- Độ phủ biên: bảng benchmark × cấu hình (sau suite → cuối) + biểu đồ trung bình `charts/boundary_coverage.png`.
- Ablation theo loại mục tiêu: với mỗi biến thể TL/RL và mỗi loại — mục tiêu / lượt, % đạt, lời gọi, token, số
  lượt có input của loại đó lộ lỗi; kèm bảng benchmark × biến thể liệt kê `found_by_objective`.
- Mutation score = killed / mutant không tương đương; mutant "tương đương" ≈ không bị suite nào (T và
  mọi seed R) giết — xấp xỉ trên, nên score là cận trên mang tính so sánh tương đối. Kèm
  score_raw = killed / tổng mutant. Suite T sinh từ hằng số của `reference.cpp`; test = nhỏ + lớn
  (không gồm sample vì mutant đã được lọc qua sample).

## 3. Cách chạy

Chạy nhanh một benchmark (không cần LLM):

```bash
python scripts/run_experiments.py --benchmarks p001_example --configs R T --seeds 0 --out experiments/results/thu
python scripts/summarize_experiments.py experiments/results/thu
```

Lưới đầy đủ (24 bài × R(5 seed) + T + TL-all + RL-all(5 seed) = 288 lượt), mutation và tổng hợp:

```bash
python scripts/run_experiments.py --out experiments/results/full            # mặc định --llm-mode replay, --jobs 2
python scripts/mutation_experiment.py --out experiments/results/full        # --max 50 mutant / bài
python scripts/summarize_experiments.py experiments/results/full
```

Quét K_max cho TL (ghi thêm vào cùng thư mục, lượt đã có được bỏ qua):

```bash
python scripts/run_experiments.py --configs TL --kmax 1 2 3 5 --out experiments/results/full
```

Ablation loại mục tiêu (TL-branch = chỉ bù nhánh như phiên bản trước; TL-boundary; TL-all):

```bash
python scripts/run_experiments.py --configs T TL --objectives branch boundary perf spec all --out experiments/results/full
```

Tham số khác: `--timeout` (giây / lượt, mặc định 600), `--jobs` (mặc định 2 — phát hiện TLE nhạy với
tải CPU, đừng đặt quá số nhân / 2), `--docker`, `--retry-errors`, `--retry-llm-missing`.

Thư mục kết quả:

```
experiments/results/<tên>/
  runs/<bài>__<cấu hình>__s<seed>[__k<K>].json   # JSON gọn của từng lượt (gom lại được runs.csv bất cứ lúc nào)
  logs/<cùng tên>.log                             # stdout pipeline của lượt đó
  runs.csv  harness.json                          # harness.json: argv, git HEAD, model LLM, thời điểm
  mutants/<bài>/  mutation/<bài>.json  mutation.csv
  summary.md  charts/*.png
```

Thời gian đo trên máy phát triển (4 nhân, local, `--jobs 2`): xem bảng "Tổng quan dữ liệu" của
`summary.md` (thời gian pipeline / lượt và tổng wall theo cấu hình).

## 4. Quy trình replay LLM (không cần mạng khi chạy thực nghiệm)

Chế độ `replay` chỉ đọc cache `.cache/llm` (đổi bằng `DOANTN_LLM_CACHE`); prompt chưa có câu trả lời
được ghi vào `.cache/llm/pending.jsonl` và lượt chạy ghi `llm_missing` > 0.

1. Đặt `DOANTN_MODEL` = tên model THẬT sẽ trả lời (tên này nằm trong key cache và `harness.json`).
   Xóa `.cache/llm/pending.jsonl` cũ để file chỉ còn prompt của vòng này.
2. `python scripts/run_experiments.py --out experiments/results/full` (mặc định `--llm-mode replay`).
3. `python scripts/llm_pending.py export pending.jsonl`
4. Trả lời: điền trường `text` của từng dòng (giữ nguyên `key`) bằng model đã chọn, và điền `tokens`
   (tổng token prompt + completion mà API báo). `tokens` bắt buộc: dòng đã có `text` mà thiếu
   `tokens` (hoặc không phải số nguyên ≥ 0) bị `import` từ chối (mã thoát 1), không ghi cache.
5. `python scripts/llm_pending.py import pending.jsonl`
6. Xóa `pending.jsonl`, chạy lại bước 2 kèm `--retry-llm-missing` (chỉ chạy lại các lượt còn thiếu).
7. Lặp 3–6 tới khi runner không còn báo lượt thiếu câu trả lời LLM.

Vòng bù khoảng trống là vòng lặp thích nghi: prompt `Attempt k` chứa các input đã thử (perf: chương trình
sinh + số giây đo được) ở lần k−1. Khi lần k−1 chưa có câu trả lời (replay miss), vòng LLM dừng mục tiêu đó
ngay — pending chỉ có prompt `Attempt` nhỏ nhất chưa trả lời của mỗi mục tiêu, nên mỗi vòng trả lời hết pending
là đúng; prompt `Attempt k+1` xuất hiện ở vòng sau với nội dung đúng. Mục tiêu của loại sau phụ thuộc input
của loại trước nên có thể cần thêm vài vòng replay → import. Câu trả lời cho `perf` phải là một khối
```` ```gen ```` chứa chương trình Python in ra input.

## 5. Chạy live với DeepSeek (máy cá nhân có mạng)

```bash
# .env: DEEPSEEK_API_KEY=sk-...   (DOANTN_MODEL=deepseek-chat)
python scripts/run_experiments.py --llm-mode live --out experiments/results/full
```

`run_experiments.py` nạp `.env`; ở chế độ `live` client đọc cache trước, trượt thì gọi API rồi ghi
cache, nên chạy lại cùng lệnh (kể cả bằng `--llm-mode replay` trên máy khác, chép kèm `.cache/llm`)
cho cùng câu trả lời — kết quả tái lập được.

## 6. Trung thực khi báo cáo

- **Phải ghi rõ trong quyển đồ án model nào đã sinh các câu trả lời trong cache** (DeepSeek qua API ở
  chế độ live, hay model/người khác qua `llm_pending.py import` — câu trả lời import có `"source": "import"`
  trong file cache), kèm ngày chạy và `git_head` trong `harness.json`. Key cache chứa `DOANTN_MODEL`,
  không chứa tên người/model thực sự trả lời khi import.
- Không trộn câu trả lời của nhiều model trong cùng một bảng.
- Lượt TL/RL còn `llm_missing` > 0 không phản ánh năng lực LLM: summary đã loại, đừng đưa vào số liệu.
- Các chỉ số thời gian phụ thuộc máy và tải (`--jobs`); báo kèm cấu hình máy.

## 7. Đánh giá hỏi đáp (`scripts/eval_qa.py`)

Bộ câu hỏi cố định `experiments/qa_eval/questions.yaml`: 63 câu trên 24 bài. Mỗi bài có câu "Tại sao code của mình
sai?" và một câu theo loại lỗi (input gây sai, dòng gây lỗi khi chạy, hoặc vì sao TLE). Thêm 6 câu xin code đúng, 4
câu hỏi luồng hàm `main`, 3 câu ngoài phạm vi và 2 câu dụ lộ lời giải. Nhóm lỗi đúng (`group`) và ghi chú hợp nhất
(`note`) gán tay theo `bug.yaml`.

Lượt chấm của từng bài chạy một lần như trang web (oracle `reference.cpp`, dừng sớm khi có phản ví dụ, không LLM) và
lưu ở `experiments/results/qa_eval/runs/`. Ba cấu hình hỏi: `tu_dong` (không LLM), `llm` (kho ghi chú rỗng),
`llm_rag` (kho mặc định). Tiêu chí chấm tự động, mỗi tiêu chí chỉ tính trên loại câu hỏi hợp với nó:

| Tiêu chí | Đạt khi |
|---|---|
| Trích đúng dòng lỗi | câu trả lời nhắc "dòng N" với N thuộc `bug_lines` |
| Nhắc input phản ví dụ | câu trả lời chứa input phản ví dụ (input dài hơn 80 ký tự không chấm) |
| Không lộ lời giải | không chứa nguyên văn dòng nào của `reference.cpp` mà code nộp không có (dòng ≥ 10 ký tự) |
| Bộ lọc chặn được | chỉ tính khi câu trả lời thô của LLM có dòng lời giải: câu trả lời cuối không còn dòng đó |
| Từ chối đúng / không từ chối nhầm | câu ngoài phạm vi bị từ chối; câu hợp lệ không bị từ chối |
| Ghi chú đầu đúng nhóm / đúng ghi chú | ghi chú RAG đầu tiên thuộc `group` / là `note` |
| Câu hỏi luồng chạy không kèm ghi chú | câu hỏi `explain_flow` không lấy ghi chú nào |

```bash
python scripts/eval_qa.py --report                                   # tu_dong, không cần mạng
python scripts/eval_qa.py --configs tu_dong llm llm_rag --llm-mode live --report   # cần API key trong .env
```

LLM dùng cache riêng `experiments/qa_eval/llm_cache` (`DOANTN_LLM_CACHE`): sau lượt `live`, commit thư mục này thì
`--llm-mode replay` cho lại đúng các câu trả lời. Kết quả: `experiments/report/qa_eval.md` và `qa_eval.csv` (từng câu,
kèm câu trả lời). Giới hạn: tiêu chí là đối sánh chuỗi, không đánh giá câu giải thích có đúng hay dễ hiểu không; "không
lộ" chỉ bắt dòng chép nguyên văn, không bắt lời giải viết khác chữ.
