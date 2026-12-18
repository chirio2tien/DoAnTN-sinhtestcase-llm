# Bộ benchmark chuẩn v2

Bộ benchmark dùng để so sánh các cách sinh test (R, T, TL và các đối thủ như stress test, fuzzing, LLM sinh thẳng).
Đề lấy từ Olympic Tin học Sinh viên Việt Nam 2024–2026, ICPC Việt Nam và một số bài ICPC khu vực trên Codeforces Gym.
Bộ 24 bài cũ trong `benchmarks/` giữ nguyên để số liệu Chương 4 của báo cáo vẫn tái lập được.
Cách thêm bài để đủ 100 bài (tập phát triển 10 bài, tập kiểm 90 bài): [HUONG_DAN_MO_RONG.md](HUONG_DAN_MO_RONG.md).

## Cấu trúc một bài

```
benchmarks_v2/<pid>/
  source.yaml        kỳ thi, năm, mã bài, link đề, giới hạn thời gian và bộ nhớ, chủ đề
  problem.md         đề nguyên văn có ví dụ, KHÔNG commit (bản quyền thuộc ban tổ chức, xem .gitignore)
  constraints.yaml   đặc tả input cho bộ sinh, cùng định dạng với benchmarks/
  validator.py       đọc input từ stdin, exit 0 nếu đúng đề (kể cả ràng buộc giữa các biến)
  reference.cpp      lời giải tham chiếu
  brute.py           lời giải vét cạn, chỉ dùng cho input nhỏ
  gen.py             `gen.py <seed> small|max` in một input, như generator của Polygon
  tests/*.in         test vàng viết tay theo kiểu người ra đề: biên, ca đặc biệt
  tests/*.py         script in một test vàng ra stdout, cho test max quá lớn để commit
  bugs/<bid>/buggy.cpp
  bugs/<bid>/bug.yaml
```

Trường bắt buộc của `source.yaml`: `contest`, `year`, `problem_code`, `url`, `time_limit_s`, `memory_mb`, `topics`.

Trường bắt buộc của `bug.yaml`: `type` (logic, memory, ub, tle), `category`, `bug_lines`, `trigger` hoặc `trigger_py`,
`origin` (`handwritten` hoặc `codeforces_submission`, khi đó thêm `submission_url`), `samples_pass`, `description`.

## Bảng phân loại lỗi

| `category` | `type` | Ví dụ |
|---|---|---|
| `off_by_one` | logic | `i < n` thay vì `i <= n`, chỉ số lệch một |
| `wrong_comparison` | logic | `>` thay vì `>=` |
| `missing_case` | logic | thiếu n = 1, mảng rỗng, mọi phần tử âm |
| `overflow` | logic | `int` thay vì `long long`, kết quả sai mà sanitizer không báo |
| `no_reset` | logic | không đặt lại mảng, biến toàn cục giữa các test con |
| `wrong_algorithm` | logic | tham lam sai, công thức đúng trên một lớp input |
| `precision` | logic | chia nguyên thay vì chia thực, làm tròn sai |
| `complexity` | tle | O(n²) khi cần O(n log n) |
| `out_of_bounds` | memory | đọc, ghi ngoài mảng |
| `undefined` | ub | chia cho 0, tràn số có dấu bị UBSan bắt, biến chưa khởi tạo |

## Kiểm một bài

```bash
python scripts/bench_v2.py check --stress 2000            # mọi bài
python scripts/bench_v2.py check --stress 2000 olp24_a    # một bài
python scripts/bench_v2.py materialize --out /tmp/bv2     # trải phẳng cho scripts/run_experiments.py
```

`check` từ chối một bài khi:

1. thiếu tệp, thiếu trường hoặc `category` không khớp `type`;
2. validator từ chối một ví dụ, một test vàng hay một input của `gen.py`;
3. `reference.cpp` sai một ví dụ, hoặc khác `brute.py` trên một trong `--stress` input nhỏ;
4. `reference.cpp` không xong trong `time_limit_s` trên test vàng hoặc trên 3 input `gen.py max`;
5. một bản lỗi sai ví dụ khi ghi `samples_pass: true`, hoặc không lộ lỗi đúng loại trên trigger và trên ít nhất
   một test vàng (logic: output khác reference; tle: quá giới hạn; memory, ub: ASan hoặc UBSan báo).

Giới hạn của phép kiểm: không có test chính thức và không nộp được lên judge, nên độ đúng của `reference.cpp` chỉ được
so với `brute.py` trên input nhỏ. Một lời giải đúng ở input nhỏ mà sai ở input lớn (ví dụ tràn số) chỉ lộ nếu test vàng
có ca đó.

Bài mẫu dùng cho test đơn vị: `tests/fixtures/bench_v2/q001_maxsub` (đề tự soạn, commit được cả `problem.md`).
