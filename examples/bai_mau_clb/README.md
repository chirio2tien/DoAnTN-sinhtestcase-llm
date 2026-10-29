# Bài mẫu CLB: Đoạn con có tổng lớn nhất

Bộ mẫu để thử toàn bộ đường đi của hệ thống: thêm đề vào Bộ đề CLB kèm test của CLB, rồi nộp lời giải đúng và bốn
bài sai, mỗi bài một loại lỗi. Đề: cho n ≤ 10^5 số nguyên |a_i| ≤ 10^9, in tổng lớn nhất của một đoạn con liên tiếp
khác rỗng.

| File | Nội dung |
|---|---|
| `de_bai.md` | Đề kèm 2 ví dụ, dán vào ô "Đề bài kèm ví dụ" |
| `rang_buoc.yaml` | Ràng buộc đầu vào (hệ thống tự trích được từ đề, file này để đối chiếu) |
| `loi_giai.cpp` | Lời giải đúng: Kadane O(n), tổng kiểu `long long` |
| `bai_sai_1_bien.cpp` | `best` khởi tạo 0: dãy toàn số âm in 0 (WA) |
| `bai_sai_2_tran_so.cpp` | Tổng kiểu `int`: tràn khi tổng vượt 2^31 − 1 (WA) |
| `bai_sai_3_cham.cpp` | Thử mọi đoạn, O(n^2): quá thời gian ở n = 10^5 (TLE) |
| `bai_sai_4_mang.cpp` | Mảng cố định 1005 phần tử: ghi tràn khi n lớn (RE) |
| `tests.zip` | 12 test của CLB kiểu Themis (`TestXX/MAXSUB.INP`, `.OUT`), 5 test có n = 10^5 |
| `tao_test.py` | Sinh lại `tests.zip`, đáp án lấy từ `loi_giai.cpp` |

Cả bốn bài sai đều qua hai ví dụ trong đề. Chạy trực tiếp trên 12 test CLB:

| Bài | Test sai |
|---|---|
| `bai_sai_1_bien` | 02, 04, 09 (dãy toàn số âm) |
| `bai_sai_2_tran_so` | 07, 08, 10, 11 (tổng lớn) |
| `bai_sai_3_cham` | 08 đến 12 (n = 10^5) |
| `bai_sai_4_mang` | 08 đến 12 (n = 10^5) |

## Cách thử trên web

1. Đăng nhập tài khoản Giảng viên, mở Quản lý → Bộ đề CLB.
2. Dán nội dung `de_bai.md` vào ô đề, chọn `tests.zip` ở ô "Test của CLB", dán `loi_giai.cpp` vào ô lời giải (có thể
   bỏ trống), bấm "Thêm vào bộ đề".
3. Trên trang chấm, chọn Bộ đề CLB → "Đoạn con có tổng lớn nhất", dán từng file `bai_sai_*.cpp`, bấm Kiểm tra.

## Kết quả đo

Chạy ngày 29/10/2026, LLM tắt, sandbox Docker. Ba cách dùng:

- A. Bộ đề CLB: gói có lời giải + test CLB, máy chấm DMOJ chấm mọi test của gói, phần phân tích dùng cả test của gói.
- B. Người học tự dán đề và lời giải đúng (không có test CLB).
- C. Người học chỉ dán đề, không có lời giải đúng, LLM tắt.

| Bài | A: DMOJ | A: phân tích | B | C |
|---|---|---|---|---|
| `loi_giai` | AC 71/71 | AC, 100 điểm | AC, 100 điểm | JE: không có đáp án để so |
| `bai_sai_1_bien` | WA, sai từ test 3 | WA, phản ví dụ `n = 1, a = -5` | WA, phản ví dụ n = 1 | JE |
| `bai_sai_2_tran_so` | WA, sai từ test 8 | WA, phản ví dụ n = 1000 | WA, phản ví dụ n = 300 | JE |
| `bai_sai_3_cham` | TLE, sai từ test 9 | TLE ở n = 10^5, dòng 16 | TLE ở n = 10^5, dòng 16 | TLE ở n = 10^5 |
| `bai_sai_4_mang` | RE, sai từ test 9 | RE ở n = 10^5 | RE ở n = 10^5 | RE ở n = 10^5 |

Gói đề tạo ra có 71 test: 2 ví dụ, 11 test CLB (test 01 trùng ví dụ 1 nên bỏ), 58 test máy sinh từ lời giải.

Nhận xét:

- Lỗi TLE và RE lộ ra ở nhóm test chạm cận trên (n = 10^5) trong cả ba cách, kể cả khi không có đáp án.
- Lỗi WA (biên, tràn số) cần đáp án để so: có test CLB hoặc lời giải đúng thì bắt được; chỉ có đề và LLM tắt thì hệ
  thống báo JE (chưa có kết quả đúng để so), không kết luận sai. Bật LLM thì oracle đồng thuận viết lời giải để so.
- Định vị dòng: TLE chỉ đúng vòng lặp trong (dòng 16). Lỗi tràn mảng cần bản ASan: với `DOANTN_ASAN=1` (mặc định)
  hệ thống báo `global-buffer-overflow` ở dòng 10. Hai lỗi WA nằm trong đoạn code chạy thẳng, mọi test đi qua cùng các
  dòng 6 đến 9, nên SBFL xếp đồng hạng bốn dòng này và giao diện ghi "đồng hạng, chưa chắc là dòng lỗi".

Lỗi của hệ thống tìm ra nhờ bộ mẫu này (đã sửa cùng lúc thêm bộ mẫu):

- Trích ràng buộc từ đề làm mất dấu trừ của cận dưới (`-1000000000 ≤ a_i` thành `1000000000 ≤ a_i`), nên bộ sinh chỉ
  sinh số dương và bỏ lọt bài sai biên ở cách B. Nay đọc được `-10^9`, `−10^9`, `-1e9`.
- Ở cách A, phần phân tích không dùng test của gói nên báo AC 100 điểm trong khi DMOJ báo WA. Nay test của gói (tối
  đa 60, luôn gồm test DMOJ báo sai đầu tiên) được chạy như ví dụ: có đáp án sẵn, xếp vào nhóm nhỏ, lớn, cận trên.
- Id gói đề từ tiêu đề tiếng Việt bị mất chữ (`on_con_c_tng_ln_nht`); nay bỏ dấu đúng thành `doan_con_co_tong_lon_nhat`.
