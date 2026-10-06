# Bộ benchmark

24 bài (`p001..p024`), mỗi bài là một đề kiểu Codeforces kèm một bài nộp có **lỗi cài sẵn** và metadata mô tả lỗi.
Bộ benchmark phục vụ ba việc:

1. **Chạy thử pipeline** trên một bài: `python scripts/run_one.py benchmarks/p001_example`.
2. **Đơn vị của thực nghiệm đối chứng**: `scripts/run_experiments.py` và `scripts/mutation_experiment.py` mặc định
   lấy mọi thư mục `benchmarks/p*/` **có `bug.yaml`** ([`experiments/README.md`](../experiments/README.md)).
3. **Kiểm thử tự động** của dự án: `tests/test_benchmarks.py` (tính hợp lệ của chính bộ benchmark),
   `tests/test_integration.py` (pipeline thật trên một số bài), `tests/test_boundary.py` (cài đo biên trên cả 24 bài).

Danh sách bài, loại lỗi, dòng lỗi, input kích hoạt: [CATALOG.md](CATALOG.md).

## 1. Cấu trúc một bài

```
benchmarks/p017_water/
  problem.md        đề bài + sample
  constraints.yaml  schema input cho bộ sinh test và validator
  buggy.cpp         bài nộp có lỗi cài sẵn
  reference.cpp     lời giải đúng
  bug.yaml          metadata lỗi (máy đọc)
  bug_info.md       ghi chú lỗi (người đọc)
```

| Tệp | Nội dung | Ai đọc |
|---|---|---|
| `problem.md` | Dòng đầu `# <mã CF> — <tên bài>` (đề tự soạn: `# Original (CF-style) — <tên>`), mô tả, `## Input`, `## Output`, `## Samples` gồm các mục `### Sample k` với `Input:` và `Output:` trong khối ```` ``` ```` | Pipeline: `load_from_benchmark_dir` → `parse_pasted` (`src/problem_ingest/ingest.py`) |
| `constraints.yaml` | `input_format` (trường `int`, `int_array`, `string`…; `role: test_count`), có thể có `relations`, `sum_limits`, `small_budget`, `large_budget`, `notes` — cú pháp: [`docs/test_generation.md`](../docs/test_generation.md) | Pipeline: bộ sinh test, validator, chia small/large, thu nhỏ phản ví dụ |
| `buggy.cpp` | Bài nộp cần kiểm thử | Pipeline (là "mã người dùng"). Chế độ Python đọc `buggy.py` nếu có — hiện không bài nào có |
| `reference.cpp` | Lời giải đúng, phải qua mọi sample | **Chỉ** khi oracle ở chế độ tham chiếu và bởi harness/test — xem mục 3 |
| `bug.yaml` | Loại lỗi, dòng lỗi, input kích hoạt, các nhãn phân nhóm — mục 2 | Harness thực nghiệm và test; pipeline **không** đọc |
| `bug_info.md` | Ghi chú cho người đọc: loại, dòng, test tối thiểu, sample còn pass không, bộ sinh truyền thống có bắt không | Không có mã nào đọc |

## 2. Định dạng `bug.yaml`

```yaml
type: ub                      # logic | memory | ub | tle
bug_lines: [6]                # số dòng (đếm từ 1) trong buggy.cpp
trigger: "5 2 3\n"            # input lộ lỗi; null nếu quá lớn để viết tay
deep_branch: true             # lỗi chỉ lộ trên đường thực thi sâu / hiếm
samples_pass: true            # buggy.cpp có qua mọi sample không
# traditional_catches: false  # tùy chọn
description: "Chia n cho (n-a-b) bị chia cho 0 khi a+b==n; ..."
```

| Trường | Bắt buộc | Ý nghĩa | Được dùng ở |
|---|---|---|---|
| `type` | có | `logic`, `memory`, `ub` hoặc `tle` | `scripts/exp_worker.py`: cột `detected` = 1 khi pipeline báo đúng kind tương ứng — `logic` → `logic_mismatch`, `memory` → `memory_error` (hoặc `undefined_behavior` mà UBSan báo `out-of-bounds-index`), `ub` → `undefined_behavior`, `tle` → `tle` |
| `bug_lines` | có | Danh sách dòng chứa lỗi (một lỗi có thể trải nhiều dòng, vd p006, p010) | Chỉ số định vị: `loc_line_ok`, `sanitizer_line_ok`, hạng tốt nhất/xấu nhất, `exam_score` (dòng lỗi có điểm Ochiai cao nhất được tính); test tích hợp so dòng kết luận với trường này |
| `trigger` | có `trigger` hoặc `trigger_py` | Input (chuỗi YAML, `\n` ngăn dòng) làm lỗi lộ ra | `tests/test_benchmarks.py`; câu trả lời của LLM giả trong `tests/test_integration.py` |
| `trigger_py` | khi `trigger: null` | Đoạn Python chạy trong thư mục bài: stdout là input; không in gì thì giá trị của biểu thức là input | Như trên; p019–p021 (input hàng trăm KB). `test_p021_perf_generator_finds_tle` bọc nó thành chương trình ```` ```gen ```` |
| `deep_branch` | có (bool) | Nhãn do tác giả gán: lỗi chỉ lộ sau điều kiện lồng nhau, ở tổ hợp giá trị hiếm hoặc sâu trong chuỗi gọi hàm | Nhóm "deep_branch" trong bảng tỷ lệ phát hiện của `summary.md` |
| `samples_pass` | có (bool) | `buggy.cpp` cho đúng mọi sample (lỗi không lộ ngay ở sample) | `test_logic_samples_pass_flag` kiểm cờ này với bài `logic` |
| `traditional_catches` | không (bool) | Nhận định của tác giả: bộ sinh thuật toán (cấu hình T) có lộ lỗi không | Nhóm "traditional_catches = false" của `summary.md`; bài không khai báo không thuộc nhóm này |
| `description` | không | Mô tả tự do | Người đọc |

## 3. `reference.cpp` được đọc ở đâu

Kịch bản sản phẩm là **người dùng không có đáp án**, nên chế độ mặc định của pipeline (`DOANTN_ORACLE=auto`) **không
bao giờ** đọc `reference.cpp`. Tệp này chỉ được đọc ở:

| Nơi đọc | Mục đích |
|---|---|
| `src/orchestrator.py` `run_pipeline`, **chỉ khi** `DOANTN_ORACLE=reference` và không có code tham chiếu từ UI | Oracle = bản cài đặt tham chiếu (kiểm thử đối chứng). Harness thực nghiệm (`scripts/exp_worker.py`) đặt chế độ này cho mọi cấu hình để mọi cấu hình dùng cùng một oracle. Tham chiếu phải qua mọi sample, không thì quay về oracle `auto` |
| `scripts/oracle_accuracy.py` | Đo độ chính xác của oracle `auto` (brute do LLM viết) so với `reference.cpp` |
| `scripts/mutation_experiment.py` (+ `scripts/mutate.py`) | Sinh mutant từ `reference.cpp`; hằng số cho suite T trích từ `reference.cpp` |
| `tests/test_benchmarks.py`, `tests/test_mutate.py`, `tests/test_integration.py` (khi đặt `oracle="reference"`) | Kiểm chứng benchmark, toán tử đột biến, pipeline đầu-cuối |

Bằng chứng: `tests.test_integration.EndToEndTests.test_p001_logic_auto_oracle_sbfl` theo dõi mọi lần đọc file trong
một lượt chạy chế độ `auto` và khẳng định `reference.cpp` không được đọc. Trên giao diện web, pipeline chạy trên một
thư mục tạm không có `reference.cpp`; oracle tham chiếu chỉ tồn tại khi người dùng **tự** dán code tham chiếu.

## 4. Thêm một bài

1. Sao chép một thư mục cùng loại lỗi (vd `p017_water`) thành `pNNN_<tên>`.
2. Viết `problem.md` đúng định dạng mục 1 (sample trong khối ```` ``` ````) và `constraints.yaml`; kiểm tra sample
   hợp lệ theo validator.
3. Viết `reference.cpp` (đúng mọi sample) và `buggy.cpp` (một lỗi duy nhất). Dòng lỗi chỉ ghi ở `bug.yaml` /
   `bug_info.md`; **không** để comment chỉ ra lỗi trong `buggy.cpp` — mã này được đưa vào prompt LLM (p001–p005 đã bỏ
   các comment như vậy, giữ nguyên số dòng).
4. Điền `bug.yaml` (mục 2) và `bug_info.md`.
5. Chạy `python -m unittest tests.test_benchmarks -v` — bài mới phải qua mọi kiểm tra (trigger hợp lệ và thật sự lộ
   lỗi). Với bài `memory`/`ub`, máy cần `clang++` có ASan/UBSan, nếu không phần kiểm tra lộ lỗi bị bỏ qua.
6. Bài có `bug.yaml` tự động vào lưới thực nghiệm ở lần chạy sau.
