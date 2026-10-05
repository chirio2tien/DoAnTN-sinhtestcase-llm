# Thực nghiệm đối chứng

Harness cho chương "Thực nghiệm": so sánh sinh test **truyền thống** (BVA/random/special) với
**truyền thống + LLM bù nhánh chưa phủ**, và với sinh **ngẫu nhiên** làm mốc, trên 24 benchmark
`benchmarks/p*/` (mỗi bài có `bug.yaml`: loại lỗi, dòng lỗi, `deep_branch`, có khi `traditional_catches`).

| Script | Vai trò |
|---|---|
| `scripts/run_experiments.py` | Lập lưới lượt chạy, chạy song song mỗi lượt trong một tiến trình con, resume, ghi `runs.csv` |
| `scripts/exp_worker.py` | Một lượt: đặt env, gọi `run_pipeline`, ghi JSON gọn; định nghĩa cột `runs.csv` (`row_from_run`) |
| `scripts/mutation_experiment.py` | Mutation score của suite thuật toán T và R → `mutation.csv` |
| `scripts/summarize_experiments.py` | `runs.csv` (+ `mutation.csv`) → `summary.md` + `charts/*.png` |

Mọi kết quả nằm trong `experiments/results/<tên>/` (thư mục đã nằm trong `.gitignore`).

## 1. Cấu hình

| Cấu hình | Sinh test (`DOANTN_GEN_MODE`) | LLM bù nhánh | Seed | K_max |
|---|---|---|---|---|
| **R** | `random`: chỉ `random_case` (12 nhỏ + 6 lớn), không BVA/special | tắt (`DOANTN_LLM_MODE=off`) | `--seeds` (mặc định 0..4) | — |
| **T** | `traditional`: `generate_partitioned_suite` (BVA + special + random + hằng số từ phân tích tĩnh) | tắt | 0 | — |
| **TL** | `traditional` | bật, `DOANTN_LLM_MODE=--llm-mode` | 0 | `--kmax` (quét được) |
| **RL** | `random` | bật | `--seeds` | giá trị đầu của `--kmax` |

Chung cho mọi cấu hình (worker đặt lại, không thừa hưởng từ shell/.env): `DOANTN_ORACLE=reference`
(oracle = `reference.cpp`, phải qua sample; không qua thì pipeline tự quay về oracle auto — cột
`oracle_mode` ghi lại), `DOANTN_ASAN=1`, `DOANTN_COV=1`, `DOANTN_COMPLEXITY=1`, `DOANTN_USE_DOCKER=0`
(hoặc `1` với `--docker`).

Khác biệt giữa T và TL là đúng thiết kế pipeline: sau suite thuật toán (nhỏ + lớn), T chạy tối đa 5 vòng "guided"
ngẫu nhiên theo phản hồi llvm-cov; TL thay các vòng đó bằng vòng LLM bù nhánh (`llm_branch.fill_uncovered`,
tối đa 8 nhánh mục tiêu × K_max lời gọi).

Kiểm soát thực nghiệm trong `exp_worker.py` (không sửa `src/`):

- **LLM chỉ cho bù nhánh.** Lời gọi LLM có mục đích khác `llm_branch` (sinh checker cho oracle,
  giải thích lỗi, nhận xét scorer) nhận câu trả lời rỗng như một lần replay-miss — các module đó đã
  có nhánh dự phòng. Nhờ vậy T và TL dùng cùng oracle (so khớp chính xác, không checker do LLM viết)
  và `pending.jsonl` chỉ chứa prompt bù nhánh.
- **Không ghi vào repo.** Báo cáo `*_last.json/.md` của pipeline ghi vào thư mục tạm (đổi
  `orchestrator.PROJECT_ROOT`) rồi bị xóa; cwd của worker cũng là thư mục tạm.
- **Xếp hạng SBFL đầy đủ.** `result["localization"]["ranking"]` chỉ giữ top-10 với điểm làm tròn;
  worker bọc `sbfl.localize` để lưu toàn bộ xếp hạng Ochiai (điểm gốc) phục vụ hạng/EXAM.

## 2. Chỉ số (cột `runs.csv`)

Ô rỗng = không có dữ liệu (không bao giờ điền giá trị đoán). Lượt hỏng chỉ có cột định danh + `error`.

| Cột | Định nghĩa |
|---|---|
| `detected` | 1 nếu pipeline báo đúng loại lỗi của `bug.yaml` ở bất kỳ test nào (test nhỏ, test LLM, test lớn, phản ví dụ): logic → `logic_mismatch`, memory → `memory_error`, ub → `undefined_behavior`, tle → `tle`. Riêng memory còn tính khi UBSan báo `out-of-bounds-index` (tràn chỉ số mảng tĩnh/stack bị `-fsanitize=bounds` bắt trước ASan, pipeline phân loại `undefined_behavior`; vd p018). `detected_kind` = kind khớp (`undefined_behavior:out-of-bounds-index` cho trường hợp này); `failure_kinds` = mọi kind lỗi đã thấy |
| `any_failure` | 1 nếu có kind lỗi bất kỳ (khác `ok`, `no_expected`, `runtime_ok_unchecked`) |
| `first_bug_*` | Từ `result["first_bug"]`: lỗi đầu tiên theo thứ tự chấm (sample → suite nhỏ → test lớn → LLM hoặc guided). `result["first_bug_by_kind"]` có lần đầu của từng loại lỗi. `tests_before_first_bug` = số test đã chấm trước nó; `seconds_to_first_bug` = giây từ đầu pipeline (gồm phân tích tĩnh, biên dịch) tới lúc test đó bị phân loại lỗi |
| `n_tests_small` | Số mục trong `result["tests"]` không phải input LLM và không phải lỗi test lớn chép lại (sample + suite nhỏ + guided + phản ví dụ thu nhỏ) |
| `n_tests_large`, `n_tests_llm` | Số test lớn đã chạy; số input LLM hợp lệ đã chạy (`llm_branch.added_inputs`) |
| `branch_cov_before_llm` | TL/RL: % phía nhánh đã chạy sau suite thuật toán (nhỏ + lớn), trước vòng LLM (`llm_branch.percent_before`; mọi cấu hình có `result["coverage_after_suite"]`) |
| `branch_cov_final` | % phía nhánh (true/false) đã chạy = phía có count > 0 / (2 × số nhánh), llvm-cov trên chương trình lỗi, đo sau vòng LLM/guided. Chương trình không có nhánh → rỗng |
| `llm_targets`, `llm_covered` | Số phía nhánh chưa phủ được chọn làm mục tiêu (≤ 8); số mục tiêu phủ được |
| `llm_calls`, `llm_tokens` | Số lời gọi LLM bù nhánh; tổng token theo cache (token lúc câu trả lời được sinh) |
| `llm_missing` | Số lời gọi replay không có câu trả lời trong cache. > 0 → lượt chưa hoàn chỉnh, bị loại khỏi bảng |
| `context_reduction` | 1 − Σ ký tự ngữ cảnh đã gửi / Σ ký tự toàn bộ mã (cùng định dạng đánh số dòng), trên các prompt đã gửi |
| `loc_method` | `sanitizer` (có báo cáo ASan/UBSan) / `sbfl-ochiai` / `none` |
| `loc_best_rank`, `loc_worst_rank` | Hạng (từ 1) của dòng lỗi có điểm Ochiai cao nhất trong xếp hạng đầy đủ. Gọi s = điểm đó, A = số dòng điểm > s, C = số dòng KHÔNG lỗi có điểm = s: tốt nhất = A + 1, xấu nhất = A + C + 1. Dòng lỗi không có trong xếp hạng hoặc s = 0 (không test fail nào có coverage chạy qua — pipeline cũng không kết luận khi điểm 0) → rỗng |
| `loc_hit{1,3,5}_{best,worst}` | 1 nếu hạng tốt nhất / xấu nhất ≤ k; không xếp hạng được → 0 |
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
- TL quét nhiều K_max: bảng chính dùng K_max = 3, mục "Quét K_max" liệt kê từng giá trị.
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

Lưới đầy đủ (24 bài × R(5 seed) + T + TL + RL(5 seed) = 288 lượt), mutation và tổng hợp:

```bash
python scripts/run_experiments.py --out experiments/results/full            # mặc định --llm-mode replay, --jobs 2
python scripts/mutation_experiment.py --out experiments/results/full        # --max 50 mutant / bài
python scripts/summarize_experiments.py experiments/results/full
```

Quét K_max cho TL (ghi thêm vào cùng thư mục, lượt đã có được bỏ qua):

```bash
python scripts/run_experiments.py --configs TL --kmax 1 2 3 5 --out experiments/results/full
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

Vòng bù nhánh là vòng lặp thích nghi: prompt `Attempt k` chứa các input đã thử ở lần k−1. Khi lần
k−1 chưa có câu trả lời (replay miss), `fill_uncovered` dừng nhánh mục tiêu đó ngay — pending chỉ có
prompt `Attempt` nhỏ nhất chưa trả lời của mỗi nhánh, nên mỗi vòng trả lời hết pending là đúng; prompt
`Attempt k+1` xuất hiện ở vòng sau với nội dung đúng.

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
