# Use case của hệ thống

Tài liệu mô tả hệ thống theo góc nhìn người dùng: ai dùng, làm được gì, và các bước của những use case chính. Mỗi use
case trỏ tới API và file mã thực hiện nó, nên đọc kèm [`kien_truc.md`](kien_truc.md) khi cần chi tiết. Nội dung khớp
mã nguồn ngày 16/11/2026.

## 1. Tác nhân

| Tác nhân | Là ai | Quyền (`src/auth.py`, `PERMS`) |
|---|---|---|
| Khách | Người chưa đăng nhập | Đọc trang Dữ liệu của bạn, đăng ký, đăng nhập |
| Sinh viên | Tài khoản `@student.tdmu.edu.vn` | `run`, `ask`: chấm bài, hỏi đáp, gợi ý, thử input, vào lớp |
| Giảng viên | Tài khoản `@tdmu.edu.vn` | Thêm `problems`, `stats`: lớp học, tiến độ, Bộ đề CLB, lộ trình, kho ghi chú, bài nộp của lớp |
| Quản trị | Một email trong `DOANTN_ADMIN_EMAILS` | Thêm `system`, `users`, `llm`: tổng quan, nhật ký, người dùng, máy LLM |

Giảng viên làm được mọi việc của Sinh viên; Quản trị làm được mọi việc của Giảng viên (quan hệ kế thừa trong biểu đồ).

Hệ thống ngoài mà các use case gọi tới:

| Hệ thống | Dùng khi |
|---|---|
| Codeforces | Nạp đề từ link |
| Nhà cung cấp LLM (DeepSeek, OpenAI, Ollama…) | Dựng lời giải tham chiếu, sinh test khó, hỏi đáp, giải thích lỗi, dịch đề |
| Sandbox Docker | Biên dịch và chạy code nộp, lời giải do LLM viết, bộ sinh test |
| Máy chấm DMOJ | Chấm bài trong Bộ đề CLB bằng test chính thức |
| Máy chủ email (SMTP) | Mã xác minh khi đăng ký, quên mật khẩu |

## 2. Biểu đồ use case

Biểu đồ tổng quát. Ký hiệu: mũi tên liền là tác nhân dùng use case; nét đứt `include` là use case luôn chạy kèm;
nét đứt `extend` là use case chạy thêm khi người dùng chọn.

```mermaid
flowchart LR
    K((Khách))
    SV((Sinh viên))
    GV((Giảng viên))
    QT((Quản trị))
    GV -. kế thừa .-> SV
    QT -. kế thừa .-> GV

    subgraph TK[Tài khoản và dữ liệu]
        UC01([UC01 Đăng ký, đăng nhập])
        UC02([UC02 Quản lý dữ liệu của tôi])
    end
    subgraph HT[Học và tìm lỗi]
        UC03([UC03 Nạp đề])
        UC04([UC04 Nộp bài và chấm])
        UC05([UC05 Đoán output phản ví dụ])
        UC06([UC06 Sinh test khó bằng LLM])
        UC07([UC07 Xin gợi ý, xem lời giải])
        UC08([UC08 Hỏi trợ giảng])
        UC09([UC09 Thử input của mình])
        UC10([UC10 Tải bộ tự kiểm tra])
        UC11([UC11 Báo kết quả chấm sai])
        UC12([UC12 Xem lịch sử, mở lại lượt chấm])
        UC13([UC13 Vào lớp, rời lớp])
        UC14([UC14 Xem lộ trình học])
    end
    subgraph GD[Giảng dạy]
        UC15([UC15 Quản lý lớp])
        UC16([UC16 Xem tiến độ lớp])
        UC17([UC17 Kết luận báo cáo chấm sai])
        UC18([UC18 Quản lý Bộ đề CLB])
        UC19([UC19 Soạn lộ trình, kho ghi chú])
        UC20([UC20 Xem vết xử lý hỏi đáp])
    end
    subgraph QL[Quản trị hệ thống]
        UC21([UC21 Quản lý người dùng])
        UC22([UC22 Cấu hình máy LLM])
        UC23([UC23 Xem tổng quan, nhật ký])
    end

    K --> UC01
    SV --> UC02 & UC03 & UC04 & UC07 & UC08 & UC09 & UC10 & UC11 & UC12 & UC13 & UC14
    GV --> UC15 & UC16 & UC17 & UC18 & UC19 & UC20
    QT --> UC21 & UC22 & UC23

    UC04 -. include .-> UC05
    UC06 -. extend .-> UC04
    UC11 -. extend .-> UC04
    UC17 -. include .-> UC11
```

Biểu đồ trên vẽ bằng Mermaid (GitHub hiển thị trực tiếp). Mermaid không có ký hiệu use case chuẩn UML nên tác nhân là
hình tròn, use case là hình bầu dục; khi đưa vào quyển đồ án nên vẽ lại bằng công cụ UML (StarUML, draw.io) theo đúng
danh sách và quan hệ ở đây.

## 3. Danh sách use case

| Mã | Tên | Tác nhân | API chính | Mã nguồn |
|---|---|---|---|---|
| UC01 | Đăng ký, đăng nhập, xác minh email, quên mật khẩu | Khách | `/api/auth/*` | `src/auth.py` |
| UC02 | Quản lý dữ liệu của tôi: tắt gửi code cho LLM, tải về, xóa tài khoản | Sinh viên | `/api/me/*` | `src/auth.py`, `ui/privacy.html` |
| UC03 | Nạp đề: link Codeforces, dán đề, chọn đề Bộ đề CLB, dịch đề | Sinh viên | `/api/ingest/*`, `/api/problem`, `/api/translate/vi` | `src/problem_ingest/` |
| UC04 | Nộp bài và chấm (C++, Python, PyPy 3) | Sinh viên | `POST /api/run` | `src/api_run.py`, `src/orchestrator.py` |
| UC05 | Đoán output đúng của phản ví dụ trước khi xem | Sinh viên | `POST /api/reveal` | `ui/features/predict.js` |
| UC06 | Sinh test khó bằng LLM | Sinh viên | `POST /api/run` (`llm_tests`) | `src/generator/llm_branch.py` |
| UC07 | Xin gợi ý 4 bậc, xem lời giải tham chiếu | Sinh viên | `POST /api/hint` | `src/answer_gate/hints.py` |
| UC08 | Hỏi trợ giảng về lượt chấm | Sinh viên | `POST /api/ask` | `src/explainer/qa.py`, `src/explainer/knowledge.py` |
| UC09 | Thử chạy code đã nộp trên input của mình | Sinh viên | `POST /api/try` | `src/api_run.py` (`try_input`) |
| UC10 | Tải bộ tự kiểm tra (code, bộ sinh test, trình chấm, script stress) | Sinh viên | `GET /api/kit` | `src/kit.py` |
| UC11 | Báo kết quả chấm sai | Sinh viên | `POST /api/report` | `src/reports.py` |
| UC12 | Xem lịch sử bài nộp, mở lại lượt chấm trong 7 ngày | Sinh viên | `/api/submissions`, `GET /api/run` | `src/runstore.py` |
| UC13 | Vào lớp bằng mã, rời lớp | Sinh viên | `/api/classes/*` | `src/classroom.py` |
| UC14 | Xem lộ trình học và gợi ý theo lỗi hay mắc | Sinh viên | `GET /api/roadmap` | `src/roadmap.py` |
| UC15 | Quản lý lớp: tạo, phát mã, đổi mã, xem thành viên, lưu trữ | Giảng viên | `/api/admin/classes` | `src/classroom.py` |
| UC16 | Xem tiến độ lớp theo nhóm lỗi, tải CSV, xem bài nộp | Giảng viên | `/api/admin/progress`, `/api/admin/submissions` | `src/progress.py` |
| UC17 | Kết luận báo cáo chấm sai | Giảng viên | `/api/admin/reports` | `src/reports.py`, `src/testbank.py` |
| UC18 | Quản lý Bộ đề CLB: thêm đề, thêm test, xóa, tạo bộ mẫu | Giảng viên | `/api/packages/*`, `/api/admin/problems/*` | `src/api_run.py`, `src/judge/` |
| UC19 | Soạn lộ trình học và kho ghi chú cho trợ giảng | Giảng viên | `/api/admin/roadmap`, `/api/admin/knowledge` | `src/roadmap.py`, `src/explainer/knowledge.py` |
| UC20 | Xem vết xử lý của câu trả lời hỏi đáp | Giảng viên | `POST /api/ask` (trả `trace`) | `src/explainer/qa.py` |
| UC21 | Quản lý người dùng: đổi vai trò, khóa, xóa tài khoản | Quản trị | `/api/admin/users` | `src/auth.py` |
| UC22 | Cấu hình máy LLM, trần token mỗi ngày | Quản trị | `/api/admin/llm` | `src/llm/client.py` |
| UC23 | Xem tổng quan hệ thống và nhật ký hoạt động | Quản trị | `/api/admin/overview`, `/api/admin/activity` | `src/auth.py` |

Ba việc vận hành chạy bằng dòng lệnh, không qua web: kiểm cấu hình (`scripts/preflight.py`), sao lưu và khôi phục
(`scripts/backup.py`), dựng máy chủ (`deploy/`).

## 4. Đặc tả use case chính

### UC04. Nộp bài và chấm

| Mục | Nội dung |
|---|---|
| Tác nhân | Sinh viên |
| Mục đích | Biết code đúng hay sai, và nếu sai thì sai ở input nào, dòng nào |
| Tiền điều kiện | Đã đăng nhập (khi máy chủ bật đăng nhập); đã nạp đề có ít nhất một ví dụ (UC03) |
| Hậu điều kiện | Có kết quả chấm; bài nộp lưu vào lịch sử; lượt chấm lưu 7 ngày để hỏi đáp, gợi ý tiếp |

Luồng chính:

1. Sinh viên dán code, chọn ngôn ngữ, bấm **Kiểm tra**.
2. Hệ thống đưa lượt chấm vào hàng đợi (`src/jobs.py`).
3. Hệ thống dựng lời giải tham chiếu: lời giải chuẩn của Bộ đề CLB, lời giải người dùng dán, hoặc nhiều lời giải do
   LLM viết đã qua ví dụ, lấy đáp án theo đa số.
4. Hệ thống sinh test bằng thuật toán (biên, phân hoạch, ngẫu nhiên, cận trên), cộng các test từng bắt lỗi bài nộp
   trước của cùng đề (`src/testbank.py`).
5. Hệ thống chạy code trong sandbox Docker bằng hai bản build: bản `g++ -O2` quyết định kết quả, bản có ASan, UBSan
   và đo độ phủ để tìm lỗi bộ nhớ, lỗi hành vi không xác định và dòng nghi lỗi.
6. Gặp test sai đầu tiên: hệ thống thu nhỏ input, định vị dòng nghi lỗi (dòng sanitizer báo, hoặc SBFL Ochiai), rồi bỏ
   qua các bước tốn thời gian còn lại.
7. Hệ thống hiện kết luận, phản ví dụ, dòng nghi lỗi, đồ thị kiểm thử. Kết quả đúng của phản ví dụ được giữ lại cho
   UC05.

Luồng thay thế:

- 3a. Không dựng được lời giải tham chiếu: kết luận "Chưa có kết quả đúng để so", chỉ bắt được lỗi chạy và quá thời
  gian; trang mời dán lời giải tham chiếu.
- 5a. Code không biên dịch được: kết luận CE kèm thông báo của trình biên dịch.
- 7a. Đề không thuộc Bộ đề CLB mà mọi test đúng: kết luận "Đúng cả N test thường · chưa nên coi là đúng", lời giải
  tham chiếu chưa mở, trang mời chạy UC06.
- 7b. Đề thuộc Bộ đề CLB: kết luận theo máy chấm DMOJ với test chính thức.
- 2a. Hàng đợi đầy: báo máy đang bận và số lượt đang chờ, không tính vào giới hạn lượt nộp.

### UC06. Sinh test khó bằng LLM

| Mục | Nội dung |
|---|---|
| Tác nhân | Sinh viên |
| Mục đích | Tìm input làm code sai khi bộ test thường chưa tìm ra |
| Tiền điều kiện | Đã có một lượt chấm; máy chủ có LLM |
| Hậu điều kiện | Lượt chấm mới có thêm test do LLM đề xuất; ghi chú nêu LLM đã làm gì và số test được so đáp án |

Luồng chính:

1. Sinh viên bấm **Sinh test khó (LLM)**, trên thẻ kết luận hoặc dưới thanh nút.
2. Hệ thống chấm lại như UC04. Nếu bộ test thường đã ra test sai thì dừng, không gọi LLM.
3. Bậc 1, chỉ đọc đề: LLM viết một bộ sinh test, hệ thống chạy nó với 21 cấu hình (nhỏ, biên, cấu trúc đặc biệt, ngẫu
   nhiên, cỡ tối đa); LLM đề xuất thêm vài input hiểm.
4. Bậc 2, chỉ khi bậc 1 không ra test sai: LLM đọc code tìm input làm sai; với C++ có thêm phủ nhánh, chạm biên, input
   xấu nhất về thời gian.
5. Mọi input qua validator theo ràng buộc đề, rồi được chấm như test thường. Input lớn lấy đáp án theo đa số các lời
   giải tham chiếu.
6. Hệ thống hiện kết quả và ghi chú.

Luồng thay thế:

- 3a. Bộ sinh lỗi hoặc in input sai ràng buộc: hỏi lại LLM một lần kèm lỗi; vẫn hỏng thì ghi chú nói rõ.
- 4a. Sinh viên đã tắt gửi code cho LLM (UC02): bỏ bậc 2.
- 5a. Không đủ đa số cho một input lớn: test đó chỉ kiểm lỗi chạy và quá thời gian; ghi chú đếm số test này.

### UC08. Hỏi trợ giảng

| Mục | Nội dung |
|---|---|
| Tác nhân | Sinh viên (Giảng viên nhận thêm vết xử lý, UC20) |
| Mục đích | Hiểu vì sao code sai mà không nhận lời giải |
| Tiền điều kiện | Có lượt chấm của chính mình trong 7 ngày; đã đoán xong output phản ví dụ (UC05) |
| Hậu điều kiện | Câu trả lời và câu hỏi vào hội thoại của lượt chấm |

Luồng chính:

1. Sinh viên gõ câu hỏi hoặc bấm câu hỏi gợi ý ("Vì sao sai?", "Cách nhanh hơn?").
2. Hệ thống kiểm phạm vi: câu hỏi đòi xem lời dặn hệ thống hay chủ đề ngoài bài bị từ chối, không gọi LLM.
3. Hệ thống phân loại ý định, xác định vùng code được hỏi, tính bằng chứng từ lượt chấm (phản ví dụ, sanitizer, dòng
   SBFL, độ phủ, độ phức tạp).
4. Hệ thống tra kho ghi chú (RAG) theo nhóm lỗi của lượt chấm và từ trong câu hỏi, lấy tối đa 2 ghi chú.
5. Hệ thống gửi bằng chứng, ghi chú, code và câu hỏi cho LLM, rồi lọc câu trả lời: khi đáp án còn khóa thì ẩn code sửa
   và chương trình hoàn chỉnh.
6. Trang hiện câu trả lời, nút "Mở dòng N", tên ghi chú đã tham khảo.

Luồng thay thế:

- 5a. Không có LLM, LLM lỗi, hoặc sinh viên đã tắt gửi code: câu trả lời tự động ghép từ bằng chứng, kèm câu tự kiểm
  tra của ghi chú.
- 5b. Câu trả lời chép lại lời dặn hệ thống: bị chặn, trả lời từ chối.

### UC11 và UC17. Báo kết quả chấm sai, kết luận báo cáo

| Mục | Nội dung |
|---|---|
| Tác nhân | Sinh viên báo (UC11); Giảng viên của lớp kết luận (UC17) |
| Mục đích | Sửa trường hợp lời giải tham chiếu tự dựng sai, để người sau không gặp lại |
| Tiền điều kiện | UC11: lượt chấm của chính mình có test sai, đã xem kết quả đúng. UC17: báo cáo của sinh viên trong lớp mình |
| Hậu điều kiện | Kết luận "máy chấm sai" loại input đó khỏi kho test của đề |

Luồng chính:

1. Sinh viên bấm **Báo kết quả sai**, viết lý do (5–500 ký tự).
2. Hệ thống chép input, output của sinh viên và output máy cho là đúng từ lượt chấm phía máy chủ.
3. Giảng viên mở tab **Báo sai**, đọc ba phần đó, bấm **Máy chấm sai** hoặc **Máy chấm đúng**, kèm ghi chú.
4. Với "Máy chấm sai", hệ thống gỡ input khỏi kho test của đề; các lượt chấm sau không chạy input đó (trừ ví dụ của đề).
5. Sinh viên thấy kết luận dưới thẻ kết quả khi mở lại lượt chấm.

Luồng thay thế:

- 1a. Chưa đoán xong output phản ví dụ: từ chối, yêu cầu đoán hoặc bấm Bỏ qua trước.
- 1b. Quá 5 báo cáo trong 10 phút: từ chối tạm thời.
- 4a. Input dài hơn 64 KB hoặc lượt chấm không dùng kho test: lưu kết luận, không có gì để gỡ.

### UC16. Xem tiến độ lớp

| Mục | Nội dung |
|---|---|
| Tác nhân | Giảng viên |
| Mục đích | Biết lớp đang mắc nhóm lỗi nào, ai đang kẹt, để chọn nội dung buổi sau |
| Tiền điều kiện | Đã tạo lớp, sinh viên đã vào lớp (UC13, UC15) |
| Hậu điều kiện | Không đổi dữ liệu; tùy chọn tải CSV |

Luồng chính:

1. Giảng viên mở tab **Tiến độ**, chọn lớp.
2. Hệ thống đếm số sinh viên mắc mỗi nhóm lỗi (sai kết quả, tràn số, chia 0, ngoài mảng, đệ quy, quá thời gian, lỗi
   chạy khác) trong 14 ngày.
3. Hệ thống liệt kê sinh viên cần hỗ trợ: nộp một bài từ 5 lần chưa AC, 7 ngày không nộp, hoặc chưa nộp bài nào.
4. Hệ thống dựng bảng sinh viên × bài: đã AC hay chưa, số lần nộp, bậc gợi ý cao nhất đã mở.
5. Giảng viên bấm một ô để xem bài nộp gần nhất, hoặc bấm **Tải CSV**.

Luồng thay thế:

- 1a. Chọn lớp của giảng viên khác: từ chối (403).
- 1b. Quản trị: thấy mọi lớp.

## 5. Ràng buộc chung

- Không lộ lời giải khi sinh viên đang sửa: kết quả đúng của phản ví dụ chỉ gửi sau khi đoán xong (UC05); lời giải
  tham chiếu chỉ mở qua gợi ý bậc cuối, hoặc khi AC với test đủ tin (UC04, 7a).
- Code người nộp và code LLM viết chỉ chạy trong sandbox Docker trên Linux (`scripts/preflight.py` báo lỗi nếu khác).
- Mọi tính năng dùng LLM có nhánh chạy được khi không có LLM.
- Giới hạn lượt trong 10 phút: 20 lượt nộp, 6 lượt có LLM, 30 câu hỏi, 10 lần nhập mã lớp sai, 5 báo cáo.
- Giảng viên chỉ thấy dữ liệu của sinh viên trong lớp mình tạo (UC12, UC16, UC17).
