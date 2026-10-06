# Danh mục benchmark

24 bài trong `benchmarks/p001..p024`, mỗi bài có một **lỗi cài sẵn** (seeded bug) trong `buggy.cpp`. Mọi cột dưới đây
được chép từ `bug.yaml` của từng bài (loại lỗi, dòng lỗi, `deep_branch`, `samples_pass`, `traditional_catches`,
`trigger`) và từ dòng tiêu đề của `problem.md` (mã bài, tên bài); cột "Mã tại dòng lỗi" chép từ `buggy.cpp`. Ý nghĩa
từng trường và cách các tệp được đọc: [README.md](README.md).

Lưu ý về nguồn đề:

- **18 bài** là đề Codeforces thật (có mã bài, vd `4A`, `1474B`).
- **6 bài p013–p018** là đề **tự soạn theo phong cách Codeforces** (`problem.md` ghi `Original (CF-style)`), dùng
  để có đủ lỗi bộ nhớ / UB cài sẵn. Chúng không có mã bài CF.
- Rating của đề **không** được lưu trong repo. Phạm vi thiết kế của hệ thống là đề CF rating 800–1600
  ([`docs/de_cuong.md`](../docs/de_cuong.md)); không dùng bảng này để khẳng định rating từng bài.

## 1. Tổng quan

| Loại lỗi (`type`) | Số bài | Bài | Pipeline phải báo (`detected`) |
|---|---|---|---|
| `logic` | 15 | p001–p012, p022, p023, p024 | `logic_mismatch` (WA) |
| `memory` | 4 | p013, p014, p015, p018 | `memory_error` (ASan, hoặc UBSan `out-of-bounds-index` — `classify_failure` xếp vào `memory_error`); harness còn chấp nhận `undefined_behavior` với loại UBSan `out-of-bounds-index` (quy tắc dự phòng) |
| `ub` | 2 | p016, p017 | `undefined_behavior` (UBSan) |
| `tle` | 3 | p019, p020, p021 | `tle` (bản contest quá TL 2 s) |

Ánh xạ loại lỗi → `kind` lấy từ `EXPECTED_KIND` và `MEMORY_UB_KINDS` trong `scripts/exp_worker.py`.

| Thuộc tính | `true` | `false` | Không khai báo |
|---|---|---|---|
| `deep_branch` | 13 bài: p006–p013, p017, p021–p024 | 11 bài: p001–p005, p014, p015, p016, p018, p019, p020 | — |
| `samples_pass` | 22 bài | 2 bài: p003, p005 (sample đã lộ lỗi) | — |
| `traditional_catches` | 13 bài: p001–p009, p019, p020, p023, p024 | 5 bài: p010, p011, p012, p021, p022 | 6 bài: p013–p018 |

`traditional_catches` là **nhận định của tác giả benchmark** (bộ sinh thuật toán có lộ lỗi hay không, ghi lúc tạo
bài), dùng để chia nhóm trong `summary.md`; nó không thay thế số đo `detected` của cấu hình T. Sáu bài p013–p018
không khai báo trường này nên **không** thuộc nhóm "traditional_catches = false" trong bảng tổng hợp.

## 2. Bảng benchmark

| ID | Mã CF | Tên bài | Loại | Dòng lỗi | `deep_branch` | `samples_pass` | `traditional_catches` |
|---|---|---|---|---|---|---|---|
| p001_example | 4A | Watermelon | logic | 8 | false | true | true |
| p002_elephant | 617A | Elephant | logic | 7 | false | true | true |
| p003_domino | 50A | Domino piling | logic | 7 | false | **false** | true |
| p004_bananas | 546A | Soldier and Bananas | logic | 8 | false | true | true |
| p005_bear | 791A | Bear and Big Brother | logic | 8 | false | **false** | true |
| p006_taxi | 158B | Taxi | logic | 30, 31 | true | true | true |
| p007_odd_selection | 1363A | Odd Selection | logic | 27 | true | true | true |
| p008_advantage | 1760C | Advantage | logic | 19 | true | true | true |
| p009_different_divisors | 1474B | Different Divisors | logic | 6 | true | true | true |
| p010_distracted | 1520A | Do Not Be Distracted! | logic | 6, 8 | true | true | **false** |
| p011_last_year | 1462B | Last Year's Substring | logic | 26 | true | true | **false** |
| p012_make_good | 1385C | Make It Good | logic | 6 | true | true | **false** |
| p013_firstdrop | — (tự soạn) | First Drop | memory | 6 | true | true | — |
| p014_maxfreq | — (tự soạn) | Most Frequent Value | memory | 8 | false | true | — |
| p015_capitalize | — (tự soạn) | Capitalize | memory | 6 | false | true | — |
| p016_area | — (tự soạn) | Rectangle Area | ub | 5 | false | true | — |
| p017_water | — (tự soạn) | Water Drinkers | ub | 6 | true | true | — |
| p018_stackreduce | — (tự soạn) | Stack Reduction | memory | 11 | false | true | — |
| p019_tprimes | 230B | T-primes | tle | 6 | false | true | true |
| p020_distinct_split | 1791D | Distinct Split | tle | 27 | false | true | true |
| p021_odd_divisor | 1475A | Odd Divisor | tle | 8 | true | true | **false** |
| p022_alphabetical | 1547B | Alphabetical Strings | logic | 23 | true | true | **false** |
| p023_increasing | 1742B | Increasing | logic | 11 | true | true | true |
| p024_xxxxx | 1364A | XXXXX | logic | 32 | true | true | true |

## 3. Mô tả lỗi và input kích hoạt

Input kích hoạt (`trigger`) viết theo dòng, các dòng ngăn bằng ` / `. Ba bài TLE có input quá lớn nên `bug.yaml`
dùng `trigger_py` (đoạn Python sinh input); cột ghi tóm tắt nội dung của nó.

| ID | Mã tại dòng lỗi (`buggy.cpp`) | Bản chất lỗi | Input kích hoạt |
|---|---|---|---|
| p001 | `if (w % 2 == 0) cout << "YES\n";` | Thiếu điều kiện `w > 2`: `w = 2` không chia được thành hai phần chẵn dương nhưng in YES | `2` |
| p002 | `cout << (x / 5) << "\n";` | Chia nguyên thay vì làm tròn lên `(x + 4) / 5`; `x = 1..4` ra 0 | `1` |
| p003 | `cout << (m * n) << "\n";` | Quên chia 2 (in số ô thay vì số domino); sai trên mọi input, kể cả sample | `1 2` |
| p004 | `cout << (need - n) << "\n";` | Thiếu `max(0, …)`: đủ tiền vẫn in số âm | `1 100 1` |
| p005 | `while (a < b) {` | `<` thay cho `<=`: dừng sớm khi `a == b`; sample 2 cũng lộ | `1 1` |
| p006 | `if (ones >= 2) {` / `ones -= 2;` | Nhóm 2 lẻ còn 2 chỗ chỉ ghép thêm nhóm 1 khi còn ≥ 2 nhóm 1; đúng là `ones = max(0, ones - 2)` | `2` / `2 1` |
| p007 | `return p.odd % 2 == 1;` | Nhánh "mọi phần tử lẻ, m < n" dùng nhầm số phần tử lẻ của cả mảng; đúng là `m % 2 == 1` | `1` / `2 1` / `1 1` |
| p008 | `} else if (x > second && x < best) {` | Bỏ qua bản sao thứ hai của giá trị lớn nhất khi tìm phần tử lớn thứ hai | `1` / `3` / `5 5 3` |
| p009 | `for (long long i = 2; i * i < x; i++) {` | `i * i < x` bỏ sót ước `√x`: bình phương số nguyên tố bị coi là nguyên tố (chuỗi gọi `main → smallestAnswer → nextPrime → isPrime`) | `1` / `3` |
| p010 | `char current = 0;`, `void startLog() {` | Trạng thái toàn cục `current` không được đặt lại giữa các test | `2` / `1` / `A` / `3` / `ABA` |
| p011 | `for (int head = 0; head < 4; head++) {` | Thiếu trường hợp `head = 4` (giữ nguyên tiền tố `2020`, xóa trọn phần đuôi) | `1` / `5` / `20201` |
| p012 | `while (pos > 0 && a[pos - 1] > a[pos]) {` | So sánh ngặt dừng sớm ở hai phần tử bằng nhau trong đoạn đuôi giảm dần; đúng là `>=` | `1` / `4` / `3 2 2 1` |
| p013 | `if (a[i] > a[i + 1]) {` | Vòng lặp chạy tới `i = n − 1` và đọc `a[n]`: tràn đọc ngoài vector khi dãy không có điểm tụt | `3` / `1 2 3` |
| p014 | `cnt[a[i]]++;` | Mảng đếm `cnt[100]` bị truy cập ở chỉ số 100 | `1` / `100` |
| p015 | `strcpy(buf, s.c_str());` | `char buf[11]` không đủ cho chuỗi 11 ký tự + `'\0'` | `abcdefghijk` |
| p016 | `long long s = a * b;` | Tích tính trong `int` (tràn số có dấu) trước khi gán vào `long long` | `100000 100000` |
| p017 | `return n / w;` | Chia cho 0 khi `a + b == n` (không ai thích nước) | `5 2 3` |
| p018 | `st[top] = a[i];` | Ngăn xếp thủ công `int st[20]` tràn khi đẩy quá 20 phần tử | `21` / `1 2 … 21` |
| p019 | `for (long long d = 1; d * d <= x; d++) {` | Đếm ước bằng thử chia tới `√x` cho từng số: O(n·√x) | `trigger_py`: n = 20000, mọi số là `999966000289` (= 999983²) |
| p020 | `int right = distinctIn(s, cut, n);` | Đếm lại số chữ khác nhau của hậu tố ở mỗi vị trí cắt: O(n²) | `trigger_py`: 1 test, n = 200000, xâu `ab` lặp 100000 lần |
| p021 | `for (long long d = 2; d * d <= n; d++) {` | Thử mọi `d ≤ √n`; với `n` là lũy thừa của 2 vòng lặp chạy hết | `trigger_py`: 10000 test, mỗi test `n = 70368744177664` (= 2⁴⁶) |
| p022 | `return top - 'a' + 1 == (int)s.size();` | Chỉ kiểm tra chữ lớn nhất, không kiểm tra mỗi chữ xuất hiện đúng một lần | `1` / `cac` |
| p023 | `return false;` | Trả về ngay khi gặp số trùng, bỏ lại phần chưa đọc của test hiện tại → test sau đọc lệch dữ liệu | `2` / `3` / `1 1 3` / `2` / `1 2` |
| p024 | `int dropBack = r + 1;` | Phương án bỏ hậu tố giữ `a[0..r−1]` (độ dài `r`) nhưng code dùng `r + 1` | `1` / `3 3` / `3 1 2` |

Giải thích chi tiết hơn từng lỗi (sample còn pass không, vì sao bộ sinh truyền thống bắt/không bắt): `bug_info.md` của
từng bài.

## 4. Kiểm chứng bộ benchmark

`tests/test_benchmarks.py` kiểm tra cho **mọi** thư mục `benchmarks/p*/` có `bug.yaml`:

- `bug.yaml` đủ trường bắt buộc, `type` hợp lệ, `bug_lines` nằm trong số dòng của `buggy.cpp`;
- `problem.md` có sample, `constraints.yaml` parse được, mọi sample và input kích hoạt đều hợp lệ theo validator;
- `reference.cpp` cho đúng output trên mọi sample;
- với bài `logic`: cờ `samples_pass` khớp thực tế;
- input kích hoạt thật sự lộ lỗi: `logic` → output khác `reference.cpp`; `memory`/`ub` → có báo cáo ASan/UBSan;
  `tle` → `buggy.cpp` chạy quá 2 s trong khi `reference.cpp` xong kịp.

Chạy riêng: `python -m unittest tests.test_benchmarks -v`.
