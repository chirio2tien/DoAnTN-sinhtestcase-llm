# Kế hoạch đưa hệ thống vào dùng thật

Tài liệu này liệt kê việc cần làm để hệ thống phục vụ được một lớp học hoặc một CLB thật, theo thứ tự ưu tiên. Mỗi
việc ghi rõ hiện trạng trong repo, thay đổi dự kiến và cách kiểm chứng. Khi
làm xong một việc thì chuyển mô tả sang `huong_dan_su_dung.md` và `kien_truc.md`, và xóa mục đó ở đây.

Đã xong (mô tả nằm trong `huong_dan_su_dung.md` mục 7.8 và `kien_truc.md`):

- Lớp học (13/11/2026): `src/classroom.py`, tab Lớp học, nút Lớp ở trang chấm; `tests/test_classroom.py`,
  `tests/test_ui_classes.py`.
- Lượt chấm lưu bền (13/11/2026): `src/runstore.py`, `api_run.get_run`, kiểm chủ lượt chấm, Lịch sử mở lại kết
  quả; `tests/test_runstore.py`.
- Bảng tiến độ theo nhóm lỗi (13/11/2026): `src/progress.py`, tab Tiến độ, CSV, `auth.note_help`;
  `tests/test_progress.py`.
- Báo "kết quả chấm sai" (13/11/2026): `src/reports.py`, `testbank.Bank.reject`, nút báo trên thẻ kết luận, tab Báo
  sai; `tests/test_reports.py`, `tests/test_testbank.py`.
- Công cụ đo cho buổi chạy thử (19/11/2026): nút "Có ích / Không" dưới câu trả lời trợ giảng, `src/learning.py`, tab
  Hiệu quả, `scripts/tong_hop_chay_thu.py`; `tests/test_learning.py`, `tests/test_ui_classes.py`.
- Chính sách dữ liệu (16/11/2026): `ui/privacy.html`, đồng ý khi đăng ký, tắt gửi code cho LLM, tải về và xóa dữ liệu,
  dọn dữ liệu quá hạn; `tests/test_privacy.py`. Còn lại: người có trách nhiệm ở khoa xem lại câu chữ.
- Sao lưu, kiểm cấu hình, file triển khai (13/11/2026): `scripts/backup.py`, `scripts/preflight.py`, `deploy/`;
  `tests/test_backup.py`, `tests/test_preflight.py`. Còn lại: dựng thử `deploy/` trên một máy ảo sạch, ghi thời gian
  và bước bị vướng (cần người có máy chủ; trong repo chưa làm được).

## 1. Vai trò của sản phẩm

Hệ thống là trợ giảng tìm lỗi, đứng cạnh các online judge (OJ) như VNOJ hay Codeforces. Nó không thay các OJ đó.

| | OJ (VNOJ, Codeforces) | Hệ thống này |
|---|---|---|
| Câu hỏi trả lời | Bài nộp đúng hay sai | Sai ở đâu, vì sao, tự sửa thế nào |
| Test | Người ra đề soạn, giấu kín | Sinh theo code nộp; đề Codeforces không cần đáp án |
| Khi sai | Báo WA ở test số mấy | Input phản ví dụ, dòng nghi lỗi, gợi ý 4 bậc, hỏi đáp không lộ lời giải |
| Quy mô | Hàng nghìn người, kỳ thi, xếp hạng | Một lớp hoặc CLB vài chục người |

Cách dùng dự kiến: sinh viên luyện trên OJ, bị WA mà không biết vì sao thì mang đề và code sang đây. Giảng viên dùng
hệ thống để biết lớp đang mắc kiểu lỗi nào, không dùng để chấm điểm chính thức.

Từ vai trò này suy ra ba nguyên tắc chọn việc:

1. Việc nào giúp sinh viên tự sửa lỗi hoặc giúp giảng viên thấy lớp kẹt ở đâu thì làm.
2. Việc thuộc về chấm điểm chính thức (kỳ thi, xếp hạng, hạn nộp tính điểm, phát hiện chép bài) thì không làm. Trường
   cần các việc đó thì dùng VNOJ hoặc một máy DMOJ riêng.
3. Mọi tính năng mới giữ ràng buộc hiện có: không lộ lời giải khi đáp án còn khóa, chạy được khi không có LLM.

## 2. Hiện trạng

Đã có và đã kiểm thử (605 test tự động, xem `docs/kiem_thu_he_thong.md`):

- Chấm bài C++, Python, PyPy 3 trong sandbox Docker; đề lấy từ link Codeforces, dán tay, hoặc Bộ đề CLB (máy chấm DMOJ).
- Sinh test tự động, oracle nội bộ, vòng LLM bù khoảng trống; kho test từng bắt lỗi theo đề (`src/testbank.py`).
- Tính năng học: đoán trước output, gợi ý 4 bậc, dòng nghi lỗi, thử input, hỏi đáp có RAG và vết xử lý.
- Tài khoản email trường, ba vai trò (Sinh viên, Giảng viên, một Quản trị), trang Quản lý, lộ trình học, kho ghi chú.
- Database SQLite hoặc Turso; nhiều máy LLM với tự chuyển khi lỗi và trần token mỗi ngày.

Chưa có, là nội dung của các mục dưới:

- CI: repo không có `.github/`.
- Số liệu từ người học thật: mọi số trong `docs/thuc_nghiem.md` đo trên 24 bài benchmark tự soạn lỗi.

## 3. Giai đoạn 1: dùng được cho một lớp

### 3.5. Trang bắt đầu cho người mới

Hiện trạng: trang chấm có bốn bảng và nhiều tab; `huong_dan_su_dung.md` dài gần 1.000 dòng, viết cho người cài đặt.

Thay đổi:

- Lần đầu đăng nhập: 4 bước chỉ dẫn trên trang (chọn đề, dán code, đọc phản ví dụ, hỏi trợ giảng), bỏ qua được.
- `docs/huong_dan_giang_vien.md`, một trang: tạo lớp, tạo bộ đề, soạn lộ trình, đọc bảng tiến độ, duyệt kho ghi chú.
- `docs/huong_dan_sinh_vien.md`, một trang, có ảnh chụp màn hình.

Kiểm chứng: đưa cho 2–3 sinh viên chưa từng dùng, đo thời gian tới lượt chấm đầu tiên (mục 6).

Đã làm (17/11/2026), theo yêu cầu không thêm trang mới: hướng dẫn là hộp thông báo trên trang chấm (`ui/welcome.js`),
hiện lần đầu, bỏ qua được, mở lại ở nút "Hướng dẫn". Bốn bước cho sinh viên; giảng viên thấy thêm năm việc ở trang Quản
lý thay cho `huong_dan_giang_vien.md`. Chưa viết hai tệp hướng dẫn riêng, chưa đo thời gian tới lượt chấm đầu.

## 4. Giai đoạn 2: vận hành trên máy chủ

### 4.3. CI, log, cảnh báo

- `.github/workflows/test.yml`: chạy bộ test không cần Docker ở mỗi lần push; bộ đầy đủ (Docker, Chromium) mỗi đêm.
- Log ra file có xoay vòng, mỗi dòng có thời gian, người dùng, API, mã trả về, thời gian xử lý. Không ghi code nộp
  hay nội dung câu hỏi vào log.
- Trang Tổng quan thêm cảnh báo: hàng đợi chấm đầy, mọi máy LLM đang nghỉ, đã dùng trên 80% trần token ngày, sandbox
  không chạy. Gửi email cho Quản trị khi một cảnh báo kéo dài quá 10 phút (đã có gửi mail qua SMTP trong
  `src/auth.py`).

Đã làm một phần (17/11/2026): mục "Lưu lượng chấm bài" trong tab Tổng quan (`src/traffic.py`) lưu từng lượt chấm và
từng lần máy đầy, hiện chờ / xếp hàng / chấm p50–p95, hàng đợi dài nhất, giờ cao điểm, tải CSV, và cảnh báo khi chờ p95
trong 24 giờ qua vượt 2 phút hoặc có lần máy đầy. Số trên trang khớp số đo phía người dùng khi thử tải
(`kiem_thu_he_thong.md` mục 3). Còn lại: CI, log xoay vòng, cảnh báo LLM / token / sandbox, gửi email.

### 4.5. Thử tải

Hiện trạng: `experiments/report/perf_server.csv` và `perf_server_pool.csv` có số đo, chưa có kết luận dùng được cho
người vận hành.

Thay đổi: kịch bản 40 sinh viên nộp trong 10 phút (mỗi người 3 lượt, có hỏi đáp) trên cấu hình máy dự kiến. Kết quả
ghi thành bảng "số CPU, RAM → số lượt chấm mỗi phút, thời gian chờ ở phân vị 95". Từ đó đặt số worker và độ dài hàng
đợi mặc định. Khi hàng đợi đầy, trang báo vị trí trong hàng và thời gian chờ ước tính.

Đã làm (16/11/2026): `scripts/load_test.py` chạy đúng kịch bản trên. Bảng nằm ở `deploy/README.md` mục "Sức tải": trên
máy 4 CPU, 4 worker chấm 10,1 lượt/phút, chờ p95 131 giây; 2 worker 6,9 lượt/phút, chờ p95 358 giây. `DOANTN_QUEUE`
mặc định thành 40; trang báo vị trí trong hàng và thời gian ước tính, và tự gửi lại khi máy vẫn đầy. Chưa đo trên máy
chủ thật của khoa.

## 5. Giai đoạn 3: nối với OJ và nội dung

### 5.1. Nhận đề từ VNOJ

Hiện trạng: `src/problem_ingest/ingest.py` chỉ nhận link `codeforces.com`.

Thay đổi: nhận thêm link đề `oj.vnoi.info`. Việc này phụ thuộc VNOJ có cho đọc đề tự động và điều khoản sử dụng có
cho phép không; **chưa kiểm**. Nếu không được thì giữ cách dán đề tay và ghi rõ trong tài liệu.

### 5.2. Duyệt nội dung dạy học

- 20 ghi chú trong kho RAG (`src/explainer/knowledge.py`) và lộ trình mặc định 6 chủ đề (`src/roadmap.py`) là bản
  nháp, chưa giảng viên nào duyệt. Cần một giảng viên đọc, sửa ở trang Quản lý và ghi nhận ngày duyệt.
- Bộ đề CLB hiện là 24 bài benchmark có lỗi cài sẵn. Lớp thật cần đề theo giáo trình của lớp đó; giảng viên thêm
  bằng chức năng "thêm đề" đã có.

### 5.3. Ngôn ngữ

Hiện chấm C++, Python, PyPy 3. Lớp nhập môn dùng C thuần chạy được qua trình biên dịch C++ trong đa số trường hợp
nhưng chưa được kiểm thử. Java chưa hỗ trợ: phần chấm thêm được, nhưng định vị dòng lỗi và đo độ phủ dựa trên
clang nên sẽ thiếu với Java. Chỉ làm khi có lớp cần.

## 6. Chạy thử với sinh viên thật

Đây là phần biến đồ án từ "chạy được trên benchmark" thành "đã có người dùng". Phần này cần người tổ chức; phần mềm
chỉ chuẩn bị công cụ đo.

Thiết kế đề xuất:

- 10–20 sinh viên CLB, 2–3 buổi, mỗi buổi 60–90 phút, 4–5 bài theo một chủ đề của lộ trình.
- Trước buổi đầu: hỏi mức độ quen lập trình thi đấu (tự đánh giá, số bài đã giải).
- Trong buổi: hệ thống ghi sẵn số lần nộp tới khi AC, bậc gợi ý đã mở, số câu hỏi, nhóm lỗi, thời gian giữa các lần
  nộp. Tab Tiến độ đã có các số này.
- Sau buổi cuối: phiếu 8–10 câu thang 5 mức (phản ví dụ có giúp tìm lỗi không, gợi ý có lộ quá nhiều không, câu trả
  lời của trợ giảng có đúng không) và 2 câu mở.

Chỉ số báo cáo:

| Chỉ số | Nguồn |
|---|---|
| Tỷ lệ bài AC sau khi từng sai, không mở lời giải | bảng `submissions`, `summary.hint` |
| Số lần nộp trung vị tới khi AC, theo nhóm lỗi | bảng `submissions` |
| Tỷ lệ báo cáo "chấm sai" được xác nhận | bảng `reports` |
| Tỷ lệ câu trả lời hỏi đáp bị sinh viên đánh dấu không giúp ích | bảng `qa_answers` (nút "Có ích / Không") |
| Điểm phiếu khảo sát | phiếu |

Giới hạn phải ghi trong báo cáo: mẫu nhỏ, không có nhóm đối chứng, sinh viên CLB không đại diện cho sinh viên nói
chung. Kết quả là quan sát ban đầu, không phải chứng minh hiệu quả học tập.

Bốn chỉ số đầu hiện ở tab Hiệu quả của trang Quản lý; `scripts/tong_hop_chay_thu.py --class <id> --from <ngày đầu>
--to <ngày cuối>` in chúng ra Markdown để đưa vào báo cáo. Phần mềm đã sẵn cho buổi thử; còn lại là người tổ chức,
lịch buổi và phiếu khảo sát.

## 7. Việc không làm

| Việc | Lý do |
|---|---|
| Kỳ thi, xếp hạng | Việc của OJ; xếp hạng còn đẩy người học về phía nộp cho qua thay vì hiểu lỗi |
| Hạn nộp tính điểm, bảng điểm chính thức | Hệ thống tự sinh test và oracle có thể sai; không đủ căn cứ để tính điểm |
| Phát hiện chép bài | Chỉ cần khi chấm điểm chính thức |
| Fine-tune model | Dữ liệu ít, dễ trùng đề với benchmark, LLM không phải chỗ yếu nhất |
| Kho bài lớn | VNOJ và Codeforces đã có; hệ thống nhận đề từ link |

## 8. Thứ tự và phụ thuộc

| Thứ tự | Việc | Phụ thuộc | Xong khi |
|---|---|---|---|
| 7 | Trang bắt đầu, hai trang hướng dẫn (3.5) | — | Người mới tới được lượt chấm đầu không cần hỏi |
| 8 | CI, log, cảnh báo, thử tải (4.3, 4.5) | — | Có bảng sức tải; cảnh báo tới được email Quản trị |
| 9 | Chạy thử với sinh viên (6) | 7 | Có số liệu của ít nhất 10 sinh viên |
| 10 | Đề VNOJ, duyệt nội dung, ngôn ngữ (5) | — | Tùy kết quả kiểm điều khoản VNOJ và nhu cầu lớp |

Việc 1 (lớp học), 2 (lượt chấm lưu bền), 3 (bảng tiến độ), 4 (báo kết quả sai), 5 (sao lưu, triển khai) và 6 (chính sách dữ liệu) đã xong, số thứ tự các việc còn lại giữ nguyên. Của việc 8, phần thử tải (4.5) đã xong, còn CI, log và cảnh báo (4.3). Việc 7 đã có thông báo hướng dẫn trên trang
chấm, còn phép đo với sinh viên chưa từng dùng (làm cùng việc 9). Việc 9 là mốc để quyết định có
làm tiếp việc 10 hay quay lại sửa những gì buổi thử chỉ ra.

## 9. Rủi ro

| Rủi ro | Hệ quả | Cách giảm |
|---|---|---|
| Oracle sai làm sinh viên sửa code đúng thành sai | Mất lòng tin, học sai | Báo kết quả sai (đã làm); thẻ kết luận ghi rõ nguồn đáp án (lời giải chuẩn hay oracle tự sinh) |
| Chi phí LLM tăng theo số sinh viên | Hết hạn mức giữa buổi học | Trần token ngày đã có; thêm trần theo người; mọi tính năng có nhánh không LLM |
| Sinh viên dùng hỏi đáp để xin lời giải | Trái mục tiêu | Bộ lọc đã có; đo bằng `scripts/eval_qa.py` sau mỗi lần sửa prompt |
| Máy chủ một người vận hành | Hỏng là dừng cả lớp | `deploy/README.md`, sao lưu hằng ngày; tài liệu đủ để người thứ hai dựng lại |
| Lưu `result_json` làm lộ đáp án | Sinh viên đọc được output đúng trước khi đoán | Đã làm: chỉ đọc qua `api_run`, `tests/test_runstore.py` kiểm truy cập chéo |
