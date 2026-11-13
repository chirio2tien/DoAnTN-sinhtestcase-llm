# Kế hoạch đưa hệ thống vào dùng thật

Tài liệu này liệt kê việc cần làm để hệ thống phục vụ được một lớp học hoặc một CLB thật, theo thứ tự ưu tiên. Mỗi
việc ghi rõ hiện trạng trong repo, thay đổi dự kiến và cách kiểm chứng. Chưa việc nào trong tài liệu này được làm; khi
làm xong một việc thì chuyển mô tả sang `huong_dan_su_dung.md` và `kien_truc.md`, và xóa mục đó ở đây.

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

- Khái niệm lớp học: database chỉ có `users`, `sessions`, `activity`, `llm_calls`, `submissions`, `settings`,
  `email_codes` (`src/auth.py`).
- Lượt chấm lưu bền: hỏi đáp, gợi ý, thử input đọc lượt chấm từ RAM, giữ 20 lượt gần nhất (`MAX_RUNS` trong
  `src/api_run.py`).
- Bộ triển khai: `docker/docker-compose.yml` chỉ dựng sandbox; repo không có `.github/`, không có script sao lưu.
- Số liệu từ người học thật: mọi số trong `docs/thuc_nghiem.md` đo trên 24 bài benchmark tự soạn lỗi.

## 3. Giai đoạn 1: dùng được cho một lớp

### 3.1. Lớp học

Hiện trạng: tab Bài nộp của trang Quản lý gộp bài của mọi sinh viên. Hai giảng viên dạy hai lớp nhìn thấy cùng một
danh sách và không lọc được lớp mình.

Thay đổi:

- Bảng `classes (id, name, code, owner, created, archived)` và `class_members (class_id, email, joined)`.
- Giảng viên tạo lớp ở trang Quản lý và nhận mã vào lớp 6 ký tự. Sinh viên nhập mã ở trang chấm để vào lớp. Một sinh
  viên vào được nhiều lớp.
- Giảng viên đổi mã (mã cũ hết hiệu lực), xóa sinh viên khỏi lớp, lưu trữ lớp cuối kỳ.
- Tab Bài nộp, thống kê theo đề và bảng tiến độ (mục 3.2) có ô chọn lớp. Giảng viên chỉ thấy lớp của mình; Quản trị
  thấy mọi lớp.
- API: `GET/POST /api/admin/classes`, `POST /api/classes/join`, `GET /api/classes` (lớp của tôi). Quyền `problems`
  cho phần quản lý.

Kiểm chứng: test giảng viên A không đọc được lớp của giảng viên B (403); mã sai trả lỗi tiếng Việt và bị giới hạn số
lần thử; test trên Turso giả lập như `tests/test_db.py`.

### 3.2. Bảng tiến độ theo nhóm lỗi

Hiện trạng: có thống kê theo đề (bao nhiêu người AC trên số người nộp). Chưa có góc nhìn theo người. Dữ liệu cần đã
được lưu: mỗi bài nộp có `summary.error` là một trong 7 nhóm lỗi của `src/roadmap.py`.

Thay đổi:

- Bảng "lớp × nhóm lỗi": mỗi ô là số sinh viên mắc nhóm lỗi đó trong 2 tuần gần nhất. Giảng viên đọc được ngay "12
  bạn đang tràn số, 3 bạn TLE" để chọn nội dung buổi sau.
- Bảng "sinh viên × bài trong lộ trình": trạng thái AC, đã thử, chưa làm; số lần nộp; nhóm lỗi gần nhất. Bấm một ô
  mở bài nộp gần nhất của sinh viên đó.
- Danh sách "cần hỗ trợ": sinh viên nộp cùng một bài từ 5 lần trở lên mà chưa AC, hoặc không nộp gì trong 7 ngày.
  Ngưỡng là hằng số trong code, chỉnh sau buổi chạy thử.
- Lưu thêm vào `summary` của bài nộp bậc gợi ý cao nhất đã mở và số câu đã hỏi, để giảng viên phân biệt "tự sửa
  được" với "phải xem lời giải". Hiện `summary` chưa có hai trường này.
- Nút tải bảng tiến độ ra CSV. Đây là dữ liệu theo dõi việc học, không phải bảng điểm.

Kiểm chứng: test dựng 3 sinh viên với chuỗi bài nộp cho trước, so từng ô của bảng; test giao diện Chromium ở 375 px.

### 3.3. Lượt chấm lưu bền

Hiện trạng: `api_run._RUNS` giữ 20 lượt chấm gần nhất trong RAM. Lớp 40 người nộp trong cùng 10 phút thì người nộp
trước nhận "Hết phiên, hãy nộp lại bài" khi hỏi hoặc xin gợi ý. Khởi động lại server cũng mất hết.

Thay đổi:

- Bảng `runs (run_id, email, ts, result_json, source, meta_json)`; ghi khi chấm xong, đọc khi RAM không còn.
- Giữ 7 ngày rồi xóa; dọn khi server khởi động và mỗi ngày một lần. Thời hạn ghi trong mục chính sách dữ liệu (4.4).
- RAM vẫn là cache phía trước để hỏi đáp không chậm đi.
- Nút "Mở code" trong Lịch sử mở lại được cả kết quả chấm của bài nộp trong 7 ngày, không phải nộp lại.

Điểm phải cẩn thận: `result_json` chứa output đúng của phản ví dụ và có khi cả mã oracle. Chỉ đọc qua `api_run`, áp
đúng `web_view` và cổng "đoán trước" như hiện tại. Một người không đọc được lượt chấm của người khác.

Kiểm chứng: test nộp 25 lượt rồi hỏi lượt đầu; test khởi động lại server rồi hỏi; test sinh viên B gọi `/api/ask` với
`run_id` của sinh viên A nhận 404.

### 3.4. Báo "kết quả chấm sai"

Hiện trạng: oracle của đề Codeforces do LLM viết và được kiểm bằng ví dụ mẫu, nên vẫn có thể sai
(`experiments/report/oracle_accuracy.csv`). Sinh viên không có cách báo, giảng viên không biết.

Thay đổi:

- Nút "Tôi nghĩ kết quả này sai" trên thẻ kết luận, kèm một ô lý do. Lưu `run_id`, đề, test bị nghi, lý do.
- Tab mới ở trang Quản lý liệt kê các báo cáo; giảng viên đánh dấu "chấm đúng" hoặc "chấm sai". Báo cáo "chấm sai"
  xóa test đó khỏi kho test của đề (`src/testbank.py`) để không lặp lại với người sau.
- Số báo cáo "chấm sai" trên tổng số lượt chấm là một chỉ số chất lượng cho báo cáo đồ án.

Kiểm chứng: test báo cáo → giảng viên xác nhận → lượt nộp sau không còn gặp test đó.

### 3.5. Trang bắt đầu cho người mới

Hiện trạng: trang chấm có bốn bảng và nhiều tab; `huong_dan_su_dung.md` dài gần 1.000 dòng, viết cho người cài đặt.

Thay đổi:

- Lần đầu đăng nhập: 4 bước chỉ dẫn trên trang (chọn đề, dán code, đọc phản ví dụ, hỏi trợ giảng), bỏ qua được.
- `docs/huong_dan_giang_vien.md`, một trang: tạo lớp, tạo bộ đề, soạn lộ trình, đọc bảng tiến độ, duyệt kho ghi chú.
- `docs/huong_dan_sinh_vien.md`, một trang, có ảnh chụp màn hình.

Kiểm chứng: đưa cho 2–3 sinh viên chưa từng dùng, đo thời gian tới lượt chấm đầu tiên (mục 6).

## 4. Giai đoạn 2: vận hành trên máy chủ

### 4.1. Bộ triển khai trọn gói

Hiện trạng: tài liệu nhắc reverse proxy và systemd nhưng repo không có file cấu hình mẫu nào cho chúng.

Thay đổi:

- `deploy/docker-compose.yml`: web server, reverse proxy có HTTPS tự cấp chứng chỉ, sandbox. Một lệnh là chạy.
- `deploy/.env.example` liệt kê mọi biến bắt buộc, có ghi chú biến nào phải đổi trước khi mở cho người ngoài.
- Script kiểm tra trước khi mở: sandbox Docker chạy, `DOANTN_ADMIN_EMAILS` đã đặt, HTTPS bật, `DOANTN_TRUST_PROXY`
  khớp với việc có proxy hay không, trần token mỗi ngày đã đặt.
- Hướng dẫn cập nhật phiên bản: sao lưu, kéo mã, khởi động lại, kiểm `/api/health`.

Kiểm chứng: dựng trên một máy ảo sạch chỉ bằng tài liệu, ghi lại thời gian và các bước bị vướng.

### 4.2. Sao lưu và khôi phục

Thay đổi:

- `scripts/backup.py`: chép database (SQLite: sao lưu nhất quán khi server đang chạy; Turso: xuất qua API), gói đề,
  kho test, cấu hình máy LLM vào một file nén có ngày. Giữ 14 bản gần nhất.
- `scripts/restore.py` và một mục hướng dẫn khôi phục.
- Lịch chạy hằng ngày trong bộ triển khai.

Kiểm chứng: test sao lưu, xóa thư mục dữ liệu, khôi phục, đăng nhập lại và mở được bài nộp cũ.

### 4.3. CI, log, cảnh báo

- `.github/workflows/test.yml`: chạy bộ test không cần Docker ở mỗi lần push; bộ đầy đủ (Docker, Chromium) mỗi đêm.
- Log ra file có xoay vòng, mỗi dòng có thời gian, người dùng, API, mã trả về, thời gian xử lý. Không ghi code nộp
  hay nội dung câu hỏi vào log.
- Trang Tổng quan thêm cảnh báo: hàng đợi chấm đầy, mọi máy LLM đang nghỉ, đã dùng trên 80% trần token ngày, sandbox
  không chạy. Gửi email cho Quản trị khi một cảnh báo kéo dài quá 10 phút (đã có gửi mail qua SMTP trong
  `src/auth.py`).

### 4.4. Chính sách dữ liệu

Hiện trạng: hệ thống lưu email trường, code nộp, câu hỏi; code và đề được gửi cho nhà cung cấp LLM khi bật LLM. Chưa
có trang thông báo nào nói điều này.

Thay đổi:

- Trang "Dữ liệu của bạn": lưu gì, giữ bao lâu, ai xem được (giảng viên của lớp, Quản trị), gửi gì cho bên LLM.
- Khi đăng ký phải đánh dấu đã đọc. Sinh viên tắt được việc gửi code cho LLM; khi tắt, hỏi đáp và giải thích dùng
  nhánh tự động.
- Sinh viên tải về và xóa được dữ liệu của mình; Quản trị xóa được tài khoản kèm bài nộp.
- Thời hạn lưu: lượt chấm 7 ngày (mục 3.3), nhật ký hoạt động 90 ngày, bài nộp tới khi lớp được lưu trữ một năm.
- Mục này cần người có trách nhiệm ở khoa xem lại câu chữ trước khi mở cho sinh viên.

### 4.5. Thử tải

Hiện trạng: `experiments/report/perf_server.csv` và `perf_server_pool.csv` có số đo, chưa có kết luận dùng được cho
người vận hành.

Thay đổi: kịch bản 40 sinh viên nộp trong 10 phút (mỗi người 3 lượt, có hỏi đáp) trên cấu hình máy dự kiến. Kết quả
ghi thành bảng "số CPU, RAM → số lượt chấm mỗi phút, thời gian chờ ở phân vị 95". Từ đó đặt số worker và độ dài hàng
đợi mặc định. Khi hàng đợi đầy, trang báo vị trí trong hàng và thời gian chờ ước tính.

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
  nộp. Không cần thêm công cụ ngoài mục 3.2.
- Sau buổi cuối: phiếu 8–10 câu thang 5 mức (phản ví dụ có giúp tìm lỗi không, gợi ý có lộ quá nhiều không, câu trả
  lời của trợ giảng có đúng không) và 2 câu mở.

Chỉ số báo cáo:

| Chỉ số | Nguồn |
|---|---|
| Tỷ lệ bài AC sau khi từng sai, không mở lời giải | bảng `submissions` + bậc gợi ý (mục 3.2) |
| Số lần nộp trung vị tới khi AC, theo nhóm lỗi | bảng `submissions` |
| Tỷ lệ báo cáo "chấm sai" được xác nhận | mục 3.4 |
| Tỷ lệ câu trả lời hỏi đáp bị sinh viên đánh dấu không giúp ích | thêm nút "có ích / không" dưới câu trả lời |
| Điểm phiếu khảo sát | phiếu |

Giới hạn phải ghi trong báo cáo: mẫu nhỏ, không có nhóm đối chứng, sinh viên CLB không đại diện cho sinh viên nói
chung. Kết quả là quan sát ban đầu, không phải chứng minh hiệu quả học tập.

Việc phần mềm cần làm trước buổi thử: mục 3.1–3.4, nút đánh giá câu trả lời, script
`scripts/tong_hop_chay_thu.py` xuất các chỉ số trên từ database.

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
| 1 | Lớp học (3.1) | — | Hai giảng viên dùng hai lớp không thấy dữ liệu của nhau |
| 2 | Lượt chấm lưu bền (3.3) | — | 25 lượt nộp liên tiếp đều hỏi đáp được; khởi động lại không mất |
| 3 | Bảng tiến độ (3.2) | 1 | Giảng viên đọc được nhóm lỗi của lớp trong một màn hình |
| 4 | Báo kết quả sai (3.4) | 2 | Test bị xác nhận sai không lặp lại |
| 5 | Bộ triển khai, sao lưu (4.1, 4.2) | — | Dựng được trên máy sạch; khôi phục được từ bản sao lưu |
| 6 | Chính sách dữ liệu (4.4) | 2 | Có trang thông báo, có nút xóa dữ liệu, khoa đã xem câu chữ |
| 7 | Trang bắt đầu, hai trang hướng dẫn (3.5) | 1, 3 | Người mới tới được lượt chấm đầu không cần hỏi |
| 8 | CI, log, cảnh báo, thử tải (4.3, 4.5) | 5 | Có bảng sức tải; cảnh báo tới được email Quản trị |
| 9 | Chạy thử với sinh viên (6) | 1–7 | Có số liệu của ít nhất 10 sinh viên |
| 10 | Đề VNOJ, duyệt nội dung, ngôn ngữ (5) | — | Tùy kết quả kiểm điều khoản VNOJ và nhu cầu lớp |

Việc 1, 2 và 5 không phụ thuộc nhau, làm song song được. Việc 9 là mốc để quyết định có làm tiếp việc 10 hay quay
lại sửa những gì buổi thử chỉ ra.

## 9. Rủi ro

| Rủi ro | Hệ quả | Cách giảm |
|---|---|---|
| Oracle sai làm sinh viên sửa code đúng thành sai | Mất lòng tin, học sai | Mục 3.4; thẻ kết luận ghi rõ nguồn đáp án (lời giải chuẩn hay oracle tự sinh) |
| Chi phí LLM tăng theo số sinh viên | Hết hạn mức giữa buổi học | Trần token ngày đã có; thêm trần theo người; mọi tính năng có nhánh không LLM |
| Sinh viên dùng hỏi đáp để xin lời giải | Trái mục tiêu | Bộ lọc đã có; đo bằng `scripts/eval_qa.py` sau mỗi lần sửa prompt |
| Máy chủ một người vận hành | Hỏng là dừng cả lớp | Mục 4.1, 4.2; tài liệu đủ để người thứ hai dựng lại |
| Lưu `result_json` làm lộ đáp án | Sinh viên đọc được output đúng trước khi đoán | Mục 3.3: chỉ đọc qua `api_run`, test truy cập chéo |
