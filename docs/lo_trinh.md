# Lộ trình phát triển

Bản lập ngày 01/11/2026, trên commit `64a87be` của nhánh `myfb/gracious-ride-kcbm35`. Mỗi việc dưới đây lấy từ một chỗ
mà tài liệu của đồ án đang ghi "chưa đạt", "chưa đo" hoặc "còn hở", kèm điều kiện để coi là xong. Thứ tự giai đoạn là
thứ tự ưu tiên. Lộ trình chưa gắn ngày vì chưa có lịch bảo vệ; có lịch thì điền cột hạn cho giai đoạn 1 trước.

## Hiện trạng

| Hạng mục | Số liệu | Nguồn |
|---|---|---|
| Benchmark | 24 bài có lỗi cài sẵn (18 đề Codeforces, 6 đề tự soạn) | [`benchmarks/CATALOG.md`](../benchmarks/CATALOG.md) |
| Thực nghiệm | 432 lượt, RQ1–RQ7, 8 phân tích tình huống; câu trả lời LLM từ replay | [`thuc_nghiem.md`](thuc_nghiem.md) |
| Oracle brute do LLM viết | khớp `reference.cpp` ở 596/606 test nhỏ | [`thuc_nghiem.md`](thuc_nghiem.md) §4.8 |
| Gói đề chấm bằng DMOJ | bắt 19/24 lỗi với suite thuật toán, 23/24 khi thêm test vòng LLM | [`thuc_nghiem.md`](thuc_nghiem.md) §4.9 |
| Kiểm thử toàn hệ thống | 44 lỗi tìm ra và đã sửa; 554 test tự động qua, không test nào bỏ qua | [`kiem_thu_he_thong.md`](kiem_thu_he_thong.md) |
| Quyển báo cáo | chưa viết, mới có dàn ý | [`doi_chieu_de_cuong.md`](doi_chieu_de_cuong.md) SP1 |

## Giai đoạn 1: chốt số liệu và quyển báo cáo

Giai đoạn này quyết định buổi bảo vệ, nên làm trước mọi tính năng mới.

| Việc | Vì sao | Xong khi | Người làm |
|---|---|---|---|
| Chạy LLM thật | Mọi câu trả lời LLM trong thực nghiệm đến từ replay (`agent-replay`), chưa từ DeepSeek; máy phát triển không ra được DeepSeek | `scripts/kiem_tra_llm.py` qua trên máy có key; thêm một lượt `--llm-mode live` trên một phần lưới và ghi số vào `thuc_nghiem.md` | Bạn (cần key và mạng), Claude viết phần số liệu |
| Viết quyển | SP1 "Chưa đạt (đang viết)" | Đủ các chương của [`dan_y_bao_cao.md`](dan_y_bao_cao.md), số nào cũng truy được về `thuc_nghiem.md` hoặc `kiem_thu_he_thong.md` | Bạn viết, Claude rà số và văn phong |
| Diễn tập demo | Kịch bản ở [`bao_ve_demo.md`](bao_ve_demo.md) | Chạy trọn kịch bản trên máy bảo vệ với bản mới nhất, có phương án khi mất mạng (Ví dụ mẫu, Bộ đề CLB) | Bạn |
| Đưa nhánh vào `main` | `main` đang chậm 106 commit so với nhánh làm việc; người clone `main` không có các bản sửa | Mở PR, rà, gộp | Bạn quyết, Claude mở PR khi được yêu cầu |

## Giai đoạn 2: vá phần còn hở của sản phẩm

Các mục lấy từ [`kiem_thu_he_thong.md`](kiem_thu_he_thong.md) mục 4.

| Việc | Vì sao | Xong khi |
|---|---|---|
| Bộ test ẩn cho Bộ đề CLB | Một lượt nộp sai đã cho thấy 20/39 cặp input/output chính thức; nộp nhiều lần gom dần được đáp án | Gói có nhóm test chỉ dùng cho verdict DMOJ, input và output của nhóm này không bao giờ rời máy chủ; có test kiểm JSON của `/api/run` |
| Lưu đề vào bản ghi bài nộp | "Mở code" một bài nộp Codeforces chỉ thay code, đề đang mở giữ nguyên | Bản ghi giữ link hoặc đề; "Mở code" mở lại đúng đề đã chấm |
| Một worker chết không kéo lượt khác | `ProcessPoolExecutor` dừng mọi worker khi một worker chết (còn lại là trường hợp hết RAM) | Lượt của người khác đang chạy vẫn trả kết quả; có test giết một worker giữa chừng |
| Kiểm Turso từ môi trường phát triển | Mạng chặn host database nên chưa đọc được bảng bài nộp thật | Host được thêm vào Allowed domains, đọc được bảng `submissions` bằng token chỉ đọc |

## Giai đoạn 3: tính năng hỗ trợ học

Chỉ làm các tính năng giúp người học tự sửa bài hoặc giúp giảng viên biết cần giảng lại gì.

| Việc | Vì sao | Xong khi |
|---|---|---|
| "Lỗi hay gặp theo bài" cho giảng viên | Trang Quản lý mới có số lượt nộp và "x/y người AC" trong 30 ngày (`auth.problem_stats`) | Mỗi bài có bảng loại lỗi (tràn số, vượt biên, TLE…) và các dòng hay bị nghi, lấy từ kết quả chấm đã lưu |
| Tiến bộ của từng người | Lịch sử trong trình duyệt đã ghi số lần nộp, bậc gợi ý đã mở, đoán đúng hay sai | Trang hiện số lần nộp trước khi AC, số gợi ý đã dùng, tỉ lệ đoán đúng; so với chính mình, không so với người khác |
| Đo hiệu quả học với người dùng thật | Dàn ý ghi rõ "hiệu quả học tập của các tính năng trên web chưa đo với người dùng thật" | Một buổi thử với sinh viên CLB: cùng bộ bài, có và không có phản ví dụ hoặc gợi ý; ghi thời gian tới AC và số lần nộp, kèm khảo sát ngắn |

## Giai đoạn 4: hướng phát triển sau bảo vệ

Các hướng đã nêu ở [`dan_y_bao_cao.md`](dan_y_bao_cao.md) mục 7, chưa có kế hoạch làm trong đồ án:

- driver đưa module backend về stdin/stdout (PV3, đang "Chưa đạt");
- đột biến input có cấu trúc;
- lát cắt có phân tích alias và phân biệt ngữ cảnh gọi;
- kết hợp thực thi ký hiệu cho mục tiêu `branch`;
- giới hạn thời gian và bộ nhớ theo đề (hiện cố định 2 giây, chưa phân biệt MLE);
- đánh giá trên nhiều model mã nguồn mở;
- mở rộng benchmark sang cây, đồ thị, lưới (validator đã hỗ trợ, benchmark chưa có bài nào).

## Không đưa vào lộ trình

Bảng xếp hạng và tổ chức contest. Hệ thống đưa phản ví dụ, dòng nghi ngờ, giải thích và gợi ý, nên trong một cuộc
thi mỗi thứ đó là một lần nhắc bài; input của mọi test lại luôn xem được. Một lượt chấm đầy đủ mất khoảng 30 giây
(bài 231A: 34,1 giây), và mặc định chạy tối đa 4 lượt song song cộng 8 lượt chờ. CLB muốn thi thì tổ chức trên DMOJ hoặc
VNOJ (gói đề đã theo định dạng của máy chấm DMOJ), rồi dùng hệ thống này để luyện lại bài sau contest.
