# Dàn ý quyển báo cáo đồ án

Dàn ý và hướng dẫn viết quyển báo cáo cho đề tài *"Xây dựng Hệ thống Sinh Testcase Biên và Phát hiện Lỗi Logic bằng
Mô hình Ngôn ngữ Lớn"*. Với mỗi mục: **viết gì**, **luận điểm chính** phải bảo vệ được, **nguồn** trong repo để lấy
nội dung, và **hình/bảng** gợi ý. Đây là khung và chỉ dẫn, không phải văn bản hoàn chỉnh.

---

## 0. Nguyên tắc chung

1. **Mọi phát biểu kỹ thuật truy được về mã nguồn.** Tên hàm, biến môi trường, giá trị mặc định, công thức lấy từ mã
   (đối chiếu qua [`kien_truc.md`](kien_truc.md), [`thuat_toan.md`](thuat_toan.md)). Khi mã đổi, sửa quyển theo.
2. **Mọi con số thực nghiệm lấy từ [`thuc_nghiem.md`](thuc_nghiem.md)** (và `summary.md` của lưới đã chạy), kèm n lượt,
   cấu hình máy, ngày chạy, `git_head`. Không làm tròn "cho đẹp", không bỏ lượt bất lợi. Cận lý thuyết (vd ≤ 52 lời
   gọi LLM với cấu hình mặc định) phải ghi rõ là cận, không phải số đo.
3. **Khai báo nguồn câu trả lời LLM** dùng trong thực nghiệm (model nào, live hay nhập offline qua
   `scripts/llm_pending.py import`), không trộn nhiều nguồn trong một bảng ([`experiments/README.md` mục 6](../experiments/README.md)).
4. **Giải thích "vì sao", không chỉ "cái gì".** Mỗi quyết định thiết kế đi kèm lý do và phương án đã cân nhắc; mỗi
   giới hạn đi kèm nguyên nhân. Hội đồng sẽ hỏi "tại sao không làm cách khác".
5. **Phân biệt rõ** (a) cam kết của đề cương, (b) phần mở rộng, (c) phần chưa làm — theo
   [`doi_chieu_de_cuong.md`](doi_chieu_de_cuong.md). Không viết "hệ thống đảm bảo phát hiện mọi lỗi", "đạt 100% độ
   phủ", "hội tụ tới tối ưu".
6. **Thuật ngữ nhất quán.** Lần đầu dùng ghi kèm tiếng Anh trong ngoặc; giữ một bảng thuật ngữ (mục 0.2).

### 0.1. Quan hệ giữa quyển và tài liệu trong repo

```mermaid
flowchart LR
    subgraph Q["Quyển báo cáo"]
        MD["Mở đầu"]
        C1["Ch.1 Cơ sở lý thuyết"]
        C2["Ch.2 Phân tích & thiết kế"]
        C3["Ch.3 Cài đặt"]
        C4["Ch.4 Thực nghiệm"]
        KL["Kết luận"]
        PL["Phụ lục"]
    end
    DC["docs/de_cuong.md<br/>docs/doi_chieu_de_cuong.md"] --> MD
    DC --> KL
    TT["docs/thuat_toan.md"] --> C1
    TT --> C2
    KT["docs/kien_truc.md"] --> C2
    KT --> C3
    SRC["src/, scripts/, tests/"] --> C3
    EX["experiments/README.md"] --> C4
    TN["docs/thuc_nghiem.md<br/>summary.md, charts/"] --> C4
    BM["benchmarks/CATALOG.md"] --> C4
    BM --> PL
    HD["docs/huong_dan_su_dung.md"] --> PL
```

### 0.2. Bảng thuật ngữ (gợi ý)

| Thuật ngữ trong quyển | Tiếng Anh | Nghĩa dùng trong đồ án |
|---|---|---|
| testcase, test | test case | Một input stdin |
| bộ test, suite | test suite | Tập test của một lượt chạy |
| oracle | test oracle | Thành phần cho output đúng (Expected) |
| bản cài đặt tham chiếu | reference implementation | Lời giải đúng dùng làm oracle |
| kiểm thử đối chứng | differential testing | So output bài nộp với output oracle |
| độ phủ nhánh | branch coverage | % phía (true/false) của các nhánh đã chạy |
| độ phủ biên | boundary coverage | % điểm biên đã chạy tới mà đã "chạm biên" (`L == R` / số chia 0) |
| khoảng trống | gap | Mục tiêu đo được mà suite thuật toán chưa đạt |
| lát cắt ngược | backward slice | Các dòng có thể ảnh hưởng tới điều kiện tại một dòng |
| bản contest / bản sanitizer | — | `g++ -O2` / `clang++` ASan + UBSan + coverage |
| phản ví dụ | counterexample | Input làm lộ lỗi; lỗi sai kết quả được thu nhỏ |
| định vị lỗi dựa trên phổ | spectrum-based fault localization (SBFL) | Xếp hạng dòng theo coverage test pass/fail |

---

## 1. Phần đầu quyển

Trang bìa, lời cam đoan, lời cảm ơn, nhận xét của GVHD, mục lục, danh mục hình, danh mục bảng, danh mục từ viết tắt
(AST, CFG, LLM, BVA, SBFL, ASan, UBSan, UB, AC/WA/RE/TLE/CE/JE, ICPC, CF, EXAM…) — theo mẫu trình bày của Viện.

Lời cam đoan và phần mô tả phương pháp phải nói thật về công cụ hỗ trợ đã dùng trong quá trình làm đồ án, theo quy
định hiện hành của trường.

---

## 2. Mở đầu

### 2.1. Lý do chọn đề tài

- **Viết gì:** bối cảnh người học lập trình thi đấu / sinh viên: bài nộp qua sample nhưng sai trên test ẩn; không có
  đáp án để đối chiếu; tự nghĩ test biên tốn công và dễ sót; sinh test truyền thống (random, BVA) khó chạm các điều
  kiện sâu hoặc tổ hợp hiếm; LLM suy luận được về mã và đề nhưng không tất định, tốn chi phí, có thể "bịa" input sai
  đề; người học cần biết **dòng nào sai** và **input nào chứng minh**.
- **Mục tiêu định hướng (xuyên suốt quyển):** giải pháp LLM hỗ trợ **sinh viên học thuật toán** trong thời kỳ AI đang
  làm thay đổi lập trình thi đấu: khi model có thể giải hộ bài, giá trị cho người học chuyển sang *hiểu vì sao code của
  mình sai*. Hệ thống vì vậy không đưa lời giải mà đưa input phản ví dụ, dòng lỗi và phần hỏi đáp giải thích (chatbot
  `/api/ask`). Nhận định về năng lực AI trong thi đấu phải trích nguồn công bố; không có nguồn thì chỉ nêu định tính.
- **Luận điểm:** cần kết hợp — thuật toán cho phần rẻ và kiểm chứng được, LLM cho phần thuật toán bỏ sót, sandbox và
  sanitizer cho lỗi bộ nhớ, oracle cho lỗi logic.
- **Nguồn:** [`README.md`](../README.md) (tóm tắt); ví dụ cụ thể từ benchmark: p001 (qua sample, sai ở `w = 2`), p010
  (trạng thái rò giữa các test), p013 (đọc ngoài vector) — [`benchmarks/CATALOG.md`](../benchmarks/CATALOG.md).
- **Lưu ý:** số liệu thống kê về Codeforces/người học nếu dùng phải có nguồn trích dẫn; không có thì bỏ.

### 2.2. Mục tiêu

- Chép hai mục tiêu của đề cương ([`de_cuong.md` Phần A](de_cuong.md)) rồi **cụ thể hóa thành tiêu chí đo được**:
  MT1 → vòng bù khoảng trống có K_max, ngữ cảnh rút gọn, phản hồi theo độ phủ; MT2 → phát hiện hai lớp + dòng lỗi +
  input tái hiện. Dẫn tới bảng đối chiếu ở phụ lục.

### 2.3. Đối tượng và phạm vi

- Đối tượng: chương trình C++ một file, stdin/stdout, đề CF rating 800–1600 (phạm vi thiết kế); bài Python/PyPy được
  phân tích như C++; vòng LLM bù khoảng trống chỉ chạy các loại không cần đo độ phủ (gen, spec, hunt)
  ([`kien_truc.md` §4.4](kien_truc.md)). Thực nghiệm 24 bài chỉ dùng C++.
- Loại lỗi: bộ nhớ / vượt mảng, UB, TLE, sai kết quả.
- **Nói rõ phần thu hẹp so với đề cương:** "logic backend" chưa làm (sai khác D5 trong
  [`doi_chieu_de_cuong.md` mục 9](doi_chieu_de_cuong.md)); thực thi ký hiệu, fuzzing cấp sản phẩm chỉ là công trình
  liên quan.

### 2.4. Phương pháp nghiên cứu

- Nghiên cứu lý thuyết (phân tích tĩnh, kiểm thử hướng độ phủ, sanitizer, SBFL, LLM cho kiểm thử).
- Xây dựng hệ thống và kiểm thử tự động.
- Thực nghiệm đối chứng bốn cấu hình R / T / TL / RL trên 24 benchmark có lỗi cài sẵn.
- **Nêu câu hỏi nghiên cứu ở đây** (trả lời ở Chương 4):
  - RQ1: Bộ sinh thuật toán (T) so với ngẫu nhiên (R) — tỷ lệ phát hiện, độ phủ, mutation score?
  - RQ2: LLM bù khoảng trống (TL so với T, RL so với R) có tăng tỷ lệ phát hiện, nhất là nhóm `deep_branch` và nhóm
    `traditional_catches = false`?
  - RQ3: Độ phủ nhánh và độ phủ biên thay đổi thế nào sau vòng LLM?
  - RQ4: Chi phí LLM (lời gọi, token, mức rút gọn ngữ cảnh) so với cận lý thuyết?
  - RQ5: Ảnh hưởng của K_max và của từng loại mục tiêu (ablation)?
  - RQ6: Độ trễ phát hiện lỗi (số test, số giây)?
  - RQ7: Độ chính xác định vị dòng lỗi (sanitizer, SBFL)?

### 2.5. Đóng góp

Liệt kê dạng "đồ án đã xây dựng / đề xuất", tránh khẳng định "lần đầu tiên":

1. Pipeline "thuật toán trước, LLM bù khoảng trống đo được" với bốn loại mục tiêu (`branch`, `boundary`, `perf`,
   `spec`), K_max lượt / mục tiêu và cận trên số lời gọi.
2. Độ phủ biên đo bằng cài đo mã nguồn, dùng vừa làm độ đo vừa làm mục tiêu cho LLM.
3. Ngữ cảnh rút gọn bằng lát cắt ngược nối liên thủ tục.
4. Phát hiện lỗi hai lớp với hai bản build (verdict trung thực, không TLE giả).
5. Định vị dòng lỗi theo thứ tự sanitizer → SBFL có phá hòa → dòng nóng khi TLE.
6. Harness thực nghiệm tái lập được (cache + replay) và bộ 24 benchmark có metadata.

### 2.6. Bố cục quyển

Một đoạn ngắn mô tả nội dung từng chương.

---

## 3. Chương 1 — Cơ sở lý thuyết

**Nguồn chính:** [`thuat_toan.md`](thuat_toan.md) (đã có định nghĩa, mệnh đề, chứng minh và danh mục tài liệu tham
khảo). Chương 1 trình bày lý thuyết **chung**; chi tiết thuật toán của hệ thống để sang Chương 2.

| Mục | Viết gì | Luận điểm chính | Nguồn | Hình/bảng gợi ý |
|---|---|---|---|---|
| 1.1 Kiểm thử phần mềm và bài toán oracle | Hộp đen / hộp trắng, tiêu chí đầy đủ của test, bài toán oracle; kiểm thử đối chứng; bản cài đặt tham chiếu, brute-force, checker | Không có oracle thì không kết luận được đúng/sai — lý do hệ thống không bao giờ "AC" khi thiếu Expected | `thuat_toan.md` §5.3 | Sơ đồ kiểm thử đối chứng |
| 1.2 Sinh testcase truyền thống | Random theo ràng buộc, phân vùng tương đương, phân tích giá trị biên, ca đặc biệt/đối kháng, validator; thu nhỏ input (delta debugging) | BVA dựa trên giả thuyết lỗi tập trung ở biên; rẻ và tất định nhưng không "nhìn" được điều kiện sâu | `thuat_toan.md` §1 | Ví dụ BVA trên một ràng buộc |
| 1.3 Phân tích tĩnh | AST (Clang), CFG (khối, cạnh), độ phức tạp vòng McCabe, đồ thị gọi hàm, lát cắt chương trình (phụ thuộc dữ liệu/điều khiển, liên thủ tục) | CFG dựng được trong O(\|V\|+\|E\|) bằng một lượt duyệt có cấu trúc — trình bày mệnh đề và chứng minh | `thuat_toan.md` §2 | Hình CFG thật (H8), ví dụ lát cắt (H10) |
| 1.4 Độ phủ mã | Độ phủ câu lệnh/nhánh; source-based coverage của LLVM (branch region); định nghĩa độ phủ biên | Độ phủ là điều kiện cần, không đủ để lộ lỗi | `thuat_toan.md` §4.1 | Bảng so sánh các tiêu chí độ phủ |
| 1.5 Kiểm thử hướng độ phủ và "hội tụ" của hàm mục tiêu | Vòng phản hồi; hàm mục tiêu f(T); tính đơn điệu, bị chặn, sự dừng; điều **không** được đảm bảo | Đây là phần đề cương gọi là "định lý hội tụ": phát biểu chính xác Bổ đề 3.2, Mệnh đề 3.3, Định lý 3.4 kèm chứng minh; nêu vì sao không thể đảm bảo 100% (định lý Rice, nhánh không khả thi); tỷ lệ độ phủ biên có thể giảm còn số điểm đã chạm thì không | `thuat_toan.md` §3.7–§3.9 | Đồ thị minh họa dãy f(T_k) không giảm (vẽ tay, không dùng số liệu giả) |
| 1.6 Phát hiện lỗi bộ nhớ và UB | ASan (vùng nhớ bóng, redzone), UBSan; chi phí thời gian của instrument | Vì sao cần bản build riêng cho sanitizer và không phán TLE trên bản đó | `thuat_toan.md` §5.1–§5.2 | Ví dụ báo cáo ASan có `file:dòng` |
| 1.7 Định vị lỗi dựa trên phổ | Ma trận phổ, Ochiai / Tarantula / DStar, vấn đề đồng hạng, EXAM, hit@k | Đồng hạng là bản chất của SBFL mức dòng → phải công bố kích thước nhóm hòa | `thuat_toan.md` §6 | Ví dụ tính tay Ochiai trên p001 |
| 1.8 LLM cho mã nguồn và kiểm thử | Khái niệm LLM, prompt, cửa sổ ngữ cảnh, nhiệt độ và tính không tất định, "ảo giác"; model mã nguồn mở cho mã (DeepSeek-Coder, Code Llama); công trình sinh test bằng LLM (CodaMosa — gọi LLM khi độ phủ chững lại; CoverUp — sinh test hướng độ phủ bằng LLM) | Định vị đồ án: LLM là bộ bù khoảng trống có kiểm chứng (validator, đo lại), ngữ cảnh rút gọn bằng lát cắt | `thuat_toan.md` §3, tài liệu tham khảo | Bảng so sánh với công trình liên quan |
| 1.9 Kiểm thử đột biến | Toán tử đột biến, mutation score, mutant tương đương | Dùng để **đánh giá** sức mạnh suite, không dùng sinh test | `thuat_toan.md` §8 | — |
| 1.10 (tùy chọn) Độ phức tạp thực nghiệm | Hồi quy log-log, gán nhãn O(·), giới hạn phân biệt O(n) với O(n log n) | Hỗ trợ phát hiện TLE khi không có test đủ lớn | `thuat_toan.md` §7 | — |

**Kết chương:** bảng "khái niệm → nơi dùng trong hệ thống".

---

## 4. Chương 2 — Phân tích và thiết kế hệ thống

**Nguồn chính:** [`kien_truc.md`](kien_truc.md) (sơ đồ và lý do thiết kế), [`thuat_toan.md`](thuat_toan.md) (thuật
toán và mã giả).

| Mục | Viết gì | Luận điểm chính | Nguồn | Hình/bảng gợi ý |
|---|---|---|---|---|
| 2.1 Phân tích yêu cầu | Tác nhân (người học, người ra đề của CLB, người làm thực nghiệm); yêu cầu chức năng (nhận đề + mã từ Bộ đề CLB, URL Codeforces hoặc đề dán; phân tích, sinh test, chấm nội bộ và chấm DMOJ cho gói đề, định vị, báo cáo, hỏi đáp, gợi ý theo bậc, thử input, đóng gói đề, thực nghiệm); yêu cầu phi chức năng (cô lập mã không tin cậy, tái lập, chi phí LLM có chặn, không lộ đáp án và không gửi lời giải xuống trình duyệt, không kết luận AC khi chưa có test sinh nào được kiểm chứng, vẫn chạy khi thiếu LLM/Docker/DMOJ, giao diện chạy offline) | Mỗi yêu cầu phi chức năng dẫn tới một quyết định thiết kế ở các mục sau | `kien_truc.md` §1–§2 | Sơ đồ use case; sơ đồ ngữ cảnh (H2) |
| 2.2 Kiến trúc tổng thể | Bản đồ module, luồng xử lý đầu-cuối, sơ đồ tuần tự lượt chạy từ web | Pipeline tuyến tính, mỗi giai đoạn có thời gian riêng và đường lui riêng | `kien_truc.md` §3–§4 | H1, H3, H4, H5 |
| 2.3 Thiết kế sinh test | Tầng thuật toán; tầng LLM bù khoảng trống; bốn loại mục tiêu; vòng `_loop`; cận số lời gọi | **Vì sao thuật toán trước, LLM sau** (chi phí, tất định, đo được đóng góp); vì sao cần bốn loại mục tiêu chứ không chỉ độ phủ nhánh; vì sao input LLM phải qua validator và cùng đường chấm | `kien_truc.md` §5, `thuat_toan.md` §3 | Bảng bốn loại mục tiêu; H6 (lưu đồ `_loop`); mã giả `_loop` |
| 2.4 Thiết kế độ phủ biên | Ngữ nghĩa của phép cài đo (mỗi toán hạng tính đúng một lần, ghi sự kiện trước khi chia), các ngữ cảnh bị bỏ qua | Đo "chạm biên" độc lập với cấu hình, không làm thay đổi hành vi chương trình | `thuat_toan.md` §4 | H11 (trước/sau khi cài đo) |
| 2.5 Thiết kế phát hiện lỗi hai lớp | Hai bản build, thứ tự phân loại một test, gộp kết quả hai bản | Verdict theo bản contest (trung thực với môi trường chấm), sanitizer chỉ góp bằng chứng | `kien_truc.md` §4.3, §6 | Bảng hai bản build; bảng phân loại |
| 2.6 Thiết kế oracle | Hai chế độ `reference` / `auto`; checker; chế độ suy giảm | Vì sao chế độ `auto` không bao giờ đọc `reference.cpp`; vì sao thực nghiệm dùng `reference` | `kien_truc.md` §7 | H7 |
| 2.7 Thiết kế sandbox | Session container, cờ cô lập, giới hạn thời gian, giao thức `batch-run` | Vì sao TL áp trong container; vì sao một container dài hạn | `kien_truc.md` §8 | Bảng cờ Docker |
| 2.8 Thiết kế định vị lỗi | Thứ tự sanitizer → SBFL → profile; phá hòa | Bằng chứng trực tiếp trước bằng chứng thống kê | `kien_truc.md` §9 | — |
| 2.9 Thiết kế client LLM và tái lập | Chọn provider (gồm Ollama cho model mã nguồn mở), cache, `live`/`replay`/`off`, công tắc mục đích | Tái lập được thực nghiệm với một LLM không tất định; "chỉ một biến thay đổi" giữa T và TL | `kien_truc.md` §10 | Bảng chế độ |
| 2.10 Dữ liệu và giao diện | Cấu trúc JSON kết quả, Web API (12 endpoint, `web_view` bỏ mã oracle và lời giải, khóa một lượt chấm), hỏi đáp bám bằng chứng | Chatbot không được bịa số liệu và không lộ đáp án | `kien_truc.md` §11–§12 | Bảng khóa JSON chính; bảng endpoint |
| 2.11 Xử lý lỗi và đường lui | Bảng tình huống → hành vi | "Thiếu công cụ thì bỏ bớt lớp phân tích, không đoán kết quả" | `kien_truc.md` §13 | Bảng §13 |
| 2.12 Thiết kế giao diện và tính năng học | Bốn bảng [01] Đề bài → [02] Bài làm → [03] Đồ thị kiểm thử → [04] Kết quả; thứ tự thẻ kết quả (phản ví dụ đặt đầu); cổng che kết quả đúng tới khi người học đoán; tám tính năng học (đoán trước rồi xem, gợi ý 4 bậc kèm tự giải thích, dòng nghi ngờ, biên trong code, độ phức tạp, thử input, lịch sử nộp, thuật ngữ) và bằng chứng mỗi tính năng dùng; nhận diện CLB Sáng tạo số TDMU, sáng/tối, khả năng truy cập bằng bàn phím | Mỗi tính năng đưa bằng chứng để người học tự sửa, không đưa code sửa; lời giải chỉ mở sau bậc 4 và hộp xác nhận. Nói rõ hiệu quả học tập chưa được đo với người dùng thật | [`huong_dan_su_dung.md` §7](huong_dan_su_dung.md), `kien_truc.md` §12, `ui/features/*.js` | H12; bảng tính năng → dữ liệu `result` dùng → điều không bao giờ hiện |
| 2.13 Thiết kế Bộ đề CLB | Gói đề định dạng DMOJ; quy trình đóng gói (suite thuật toán → `constraints.yaml` → `validator.py` → đáp án từ lời giải tham chiếu, `--llm` thêm test khó); chấm DMOJ trước, phân tích sau | Verdict chính thức tách khỏi phần phân tích; lời giải chuẩn và file `.out` ở lại máy chủ | `kien_truc.md` §3, §12; `scripts/make_package.py` | Sơ đồ quy trình đóng gói |

**Kết chương:** bảng "quyết định thiết kế → lý do → phương án đã cân nhắc → hệ quả/giới hạn".

---

## 5. Chương 3 — Cài đặt hệ thống

| Mục | Viết gì | Nguồn | Hình/bảng gợi ý |
|---|---|---|---|
| 3.1 Môi trường và công nghệ | Python 3.11, `libclang` ≥ 16, `openai`, `pyyaml`, `pandas`, `matplotlib`, `python-dotenv` (`requirements.txt`); g++, clang-14/llvm-14, Docker (`docker/Dockerfile`) | `requirements.txt`, [`huong_dan_su_dung.md`](huong_dan_su_dung.md) | Bảng công nghệ → vai trò |
| 3.2 Tổ chức mã nguồn | Cây thư mục và vai trò từng module | [`README.md`](../README.md) "Cấu trúc thư mục" | Bảng thư mục |
| 3.3 Phân tích tĩnh | `clang_ast._Cfg` (dựng CFG một lượt), `backward_slice`, `analyzer.analyze_file` (đường lui regex) | `src/static_analysis/clang_ast.py`, `analyzer.py` | Trích ≤ 20 dòng `_Cfg.if_`/`loop`; output `scripts/dump_cfg.py` |
| 3.4 Bộ sinh thuật toán | `boundary_cases`, `special_cases`, `adversarial_cases`, `random_case`, `validate_input`, `generate_partitioned_suite`, `minimize_input` | `src/generator/`, `src/oracle/differential.py`, [`test_generation.md`](test_generation.md) | Ví dụ `constraints.yaml` → test sinh ra |
| 3.5 Vòng LLM bù khoảng trống | `_loop`, `fill_gaps`, bốn hàm dựng prompt, `reduced_context` | `src/generator/llm_branch.py` | Trích `_loop`; mẫu prompt đầy đủ để ở Phụ lục C |
| 3.6 Độ phủ biên | `instrument`, `build` (bỏ điểm trên dòng lỗi biên dịch, ≤ 3 lần), `Tracker` | `src/static_analysis/boundary.py` | H11 |
| 3.7 Sandbox | `_start_session`, `compile_program`, `batch_run`, `run_generator`, `entrypoint.sh` | `src/sandbox/runner.py`, `docker/` | Bảng lệnh entrypoint ([`docker/README.md`](../docker/README.md)) |
| 3.8 Oracle, phân loại, định vị | `_reference_oracle`, `generate_brute_pair`, `classify_failure`, `sbfl.rank_lines`/`localize`, `_profile_tle` | `src/orchestrator.py`, `src/solver/brute.py`, `src/localize/` | Trích khóa sắp xếp của `rank_lines` |
| 3.9 Báo cáo, web, hỏi đáp | `reporter.write_markdown`, `serve_web.py` (khóa `_BUSY`, `/api/try`, `/api/cf_status`), `api_run.web_view`, `ui/app.js` (bốn bảng, đồ thị kiểm thử 3D từ `test_paths`, `window.Tram`), `ui/features/*.js`, `answer_gate/hints.py`, `qa.answer` | `src/report/`, `src/api_run.py`, `ui/`, `src/answer_gate/`, `src/explainer/qa.py` | H12 (ảnh chụp giao diện), ví dụ báo cáo Markdown của p013 |
| 3.10 Harness thực nghiệm | `run_experiments.py`, `exp_worker.py` (kiểm soát biến), `summarize_experiments.py`, `mutation_experiment.py`, `llm_pending.py` | [`experiments/README.md`](../experiments/README.md) | Sơ đồ quy trình replay |
| 3.11 Kiểm thử hệ thống | Chiến lược: test đơn vị (hàm thuần), test tích hợp chạy pipeline thật với LLM giả, test kiểm chứng benchmark, test chạy `entrypoint.sh` trên máy chủ thay cho Docker và test trên container thật (`DockerIsolationTests`), test HTTP của server web gồm cả việc không lộ lời giải (`tests/test_web.py`), test máy chấm DMOJ (`tests/test_dmoj.py`); test tự bỏ qua khi thiếu công cụ | `tests/` | Bảng tệp test → phạm vi → số test (đếm bằng `grep -c "def test_" tests/test_*.py` ở commit cuối) |
| 3.12 Khó khăn và cách giải quyết | Ví dụ thật từ lịch sử commit: chương trình lặp vô hạn làm treo lượt chạy Docker (áp TL trong container); lỗi thật bị đẩy khỏi báo cáo bởi test thiếu Expected (xếp lỗi đã xác nhận trước); TLE giả do instrument (hai bản build); `stack-overflow` chỉ ở bản ASan; LLM lỗi giữa vòng (giữ input đã chấm); prompt thích nghi khi replay (dừng mục tiêu khi thiếu câu trả lời); đồng hạng SBFL | `git log`, [`kien_truc.md` §13](kien_truc.md) | Bảng vấn đề → nguyên nhân → cách xử lý |
| 3.13 Bộ đề CLB và DMOJ | `dmoj.build_package`, `dmoj.judge`, `dmoj.parse_output`, `make_package.build`, `api_run.judge_package`; `validator.py` của p005, p017 | `src/judge/dmoj.py`, `scripts/make_package.py`, `scripts/judge_dmoj.py` | `report.json` của một gói; output `judge_dmoj.py` |

**Lưu ý khi trích mã:** đoạn ngắn, có số dòng, giải thích từng ý; không dán cả tệp. Mã đầy đủ để ở phụ lục hoặc
dẫn tới repo.

---

## 6. Chương 4 — Thực nghiệm và đánh giá

**Nguồn chính:** [`experiments/README.md`](../experiments/README.md) (thiết lập, định nghĩa chỉ số),
[`thuc_nghiem.md`](thuc_nghiem.md) (**mọi con số**), bản chụp `experiments/report/summary.md` và
`experiments/report/charts/*.png`.

### 6.1. Câu hỏi nghiên cứu

Nhắc lại RQ1–RQ7 (mục 2.4), mỗi RQ gắn với chỉ số cụ thể.

### 6.2. Thiết lập thực nghiệm

- **Benchmark:** 24 bài — phân bố loại lỗi, `deep_branch`, `traditional_catches` ([`benchmarks/CATALOG.md`](../benchmarks/CATALOG.md)
  mục 1). Nói rõ 6 bài p013–p018 là đề tự soạn kiểu CF; lỗi do tác giả cài (đe dọa tính hợp lệ, mục 6.6).
- **Cấu hình:** R, T, TL-<tập>, RL-<tập>; seed; K_max; ablation loại mục tiêu ([`experiments/README.md` mục 1](../experiments/README.md)).
- **Kiểm soát biến:** cùng oracle tham chiếu cho mọi cấu hình; LLM chỉ ở vòng bù khoảng trống; báo cáo không ghi vào
  repo; xếp hạng SBFL đầy đủ.
- **Chỉ số:** bảng định nghĩa cột `runs.csv` ([`experiments/README.md` mục 2](../experiments/README.md)).
- **Môi trường:** cấu hình máy, số nhân, `--jobs`, local hay Docker, phiên bản trình biên dịch, `git_head` và
  `llm_model` trong `harness.json`, **nguồn câu trả lời LLM**.

### 6.3. Kết quả theo câu hỏi nghiên cứu

| RQ | Bảng / hình | Nguồn | Nội dung cần phân tích |
|---|---|---|---|
| RQ1 | Bảng tỷ lệ phát hiện R vs T; bảng mutation score | `summary.md` "Tỷ lệ phát hiện lỗi cài sẵn", "Mutation score của suite thuật toán"; `charts/detection_rate.png`, `charts/mutation_score.png` | T 75,0% vs R 65,0 ± 8,1%; mutation 92,1% vs 81,1 ± 4,4% ([`thuc_nghiem.md`](thuc_nghiem.md) §4.1) |
| RQ2 | Bảng tỷ lệ phát hiện T vs TL, R vs RL, theo nhóm `deep_branch`, `traditional_catches = false`; bảng theo từng benchmark | như trên | TL 95,8%, RL 95,0 ± 1,9%; 5 lỗi thêm p010, p011, p012, p017, p021; p022 không cấu hình nào bắt ([`thuc_nghiem.md`](thuc_nghiem.md) §4.2) |
| RQ3 | Độ phủ nhánh trước/sau LLM; độ phủ biên sau suite → cuối | "Độ phủ nhánh (llvm-cov)", "Độ phủ biên"; `branch_coverage.png`, `boundary_coverage.png` | Nhánh 89,9% không đổi; biên 84,3% → 94,0% ([`thuc_nghiem.md`](thuc_nghiem.md) §4.3) |
| RQ4 | Lời gọi, token, `context_reduction` theo cấu hình và theo loại mục tiêu; so với cận ≤ K(2M+1)+K_s | "Chi phí LLM (bù khoảng trống)"; `llm_cost.png` | 4,4 lời gọi, ~2.462 token/lượt; tối đa 19 < 52; giảm ngữ cảnh 33,3% ([`thuc_nghiem.md`](thuc_nghiem.md) §4.4) |
| RQ5 | Quét K_max; ablation theo loại mục tiêu, `found_by_objective` | "Quét K_max", "Ablation theo loại mục tiêu LLM"; `kmax_sweep.png` | K = 1 đủ (cùng 95,8%); `spec` đóng góp nhiều nhất, `perf` duy nhất bắt p021 ([`thuc_nghiem.md`](thuc_nghiem.md) §4.5) |
| RQ6 | Số test và số giây tới lỗi đầu tiên; tách thêm theo `deep_branch` từ `runs.csv` | "Độ trễ phát hiện"; `latency.png` | 18/18 lỗi chung không chậm đi; lỗi mới 34–54 test ([`thuc_nghiem.md`](thuc_nghiem.md) §4.6) |
| RQ7 | hit@1/3/5 (tốt nhất/xấu nhất), EXAM, `loc_line_ok`, `sanitizer_line_ok` | "Định vị lỗi"; `localization.png` | Sanitizer 100%; SBFL hit@1 tốt nhất 71–92%, xấu nhất 0% ([`thuc_nghiem.md`](thuc_nghiem.md) §4.7) |
| (bổ sung) | `cfg_ms` theo \|V\|+\|E\| (minh họa O(\|V\|+\|E\|)) | `scripts/cfg_scaling.py`, `cfg_scaling.csv`, `cfg_scaling.png` | R² tuyến tính 0,9999; 21–24 µs mỗi đỉnh/cạnh từ \|V\|+\|E\| = 782 trở lên ([`thuc_nghiem.md`](thuc_nghiem.md) §4.8) |
| (bổ sung) | Độ chính xác oracle `auto` | `scripts/oracle_accuracy.py` → `oracle_accuracy.csv` | 596/606 test khớp (98,3%), 23/24 bài khớp toàn bộ; 10 test lệch đều là input sai đề của p017 ([`thuc_nghiem.md`](thuc_nghiem.md) §4.8) |
| (bổ sung) | Gói đề DMOJ do hệ thống sinh | `scripts/make_package.py`, `scripts/judge_dmoj.py` → `dmoj_packages.csv` | 19/24 lỗi với suite thuật toán, 23/24 khi thêm input LLM ([`thuc_nghiem.md`](thuc_nghiem.md) §4.9) |

### 6.4. Phân tích tình huống (case study)

Chọn 4–5 bài, mỗi bài một đoạn: mục tiêu nào được sinh, LLM đề xuất gì, kết quả. Tám ca đã viết sẵn từ lượt chạy
thật ở [`thuc_nghiem.md` §5](thuc_nghiem.md): p017, p021, p010, p011, p012, p024, p013 (đối chứng) và p022 (thất bại).
Các test tự động kiểm chứng cùng cơ chế với LLM giả:

- **p017** — chia cho 0 không nằm sau nhánh nào: chỉ mục tiêu `boundary` "số chia = 0" nhắm tới
  (`test_p017_boundary_divisor_zero_finds_ub`).
- **p021** — input xấu nhất quá lớn để viết tay: mục tiêu `perf`, LLM viết chương trình sinh (`test_p021_perf_generator_finds_tle`).
- **p010, p022** — rò trạng thái giữa các test, chữ lặp: mục tiêu `spec` hộp đen (`test_spec_black_box_finds_state_leak_and_repeated_letter`).
- **p012** — **giới hạn** của tiêu chí độ phủ biên: suite đã chạm biên ở cả 4 điểm mà không lộ lỗi
  (`test_p012_suite_already_reaches_boundary_without_exposing_bug`).
- **p009** — chuỗi gọi 4 tầng: lát cắt nối `x ← from ← d ← cin >> d` (`test_real_clang_slice_follows_call_chain_to_input`).

### 6.5. Thảo luận

Khi nào LLM giúp, khi nào không; chi phí so với lợi ích; các kiểu thất bại của LLM (input sai đề bị validator loại,
input trùng, không đạt mục tiêu trong K_max lượt); so sánh với kỳ vọng của đề cương.

### 6.6. Các mối đe dọa đến tính hợp lệ

- **Nội tại:** lỗi do tác giả cài và nhãn `deep_branch`, `traditional_catches` do tác giả gán; oracle là bản tham
  chiếu (không đo chất lượng oracle `auto` trong cùng thực nghiệm); TLE nhạy với tải máy (`--jobs`).
- **Ngoại tại:** 24 chương trình nhỏ, một phong cách (CF), rating thấp–trung bình; một nguồn câu trả lời LLM.
- **Cấu trúc:** `detected` yêu cầu đúng loại lỗi; `deep_branch` là chỉ số thay thế cho "đường dẫn sâu"; độ phủ biên
  là điều kiện cần.
- **Kết luận:** số bài nhỏ; số seed; báo mean ± std, không suy diễn quá dữ liệu.

**Kết chương:** trả lời ngắn gọn từng RQ bằng một câu có số liệu (từ `thuc_nghiem.md`).

---

## 7. Kết luận và hướng phát triển

- **Kết quả đạt được:** tóm tắt theo mục tiêu đề cương, dùng bảng trạng thái của
  [`doi_chieu_de_cuong.md` mục 1](doi_chieu_de_cuong.md) (Đạt / Đạt một phần / Chưa đạt) — viết trung thực.
- **Hạn chế:** [`kien_truc.md` §14](kien_truc.md), [`doi_chieu_de_cuong.md` mục 9](doi_chieu_de_cuong.md): phạm vi
  stdin/stdout, lát cắt không theo alias và không phân biệt ngữ cảnh gọi, SBFL đồng hạng, TL cố định 2 s, không phân
  biệt MLE, web một người dùng (một lượt chấm tại một thời điểm), thực nghiệm chạy local chứ không trong Docker (Docker
  chỉ được kiểm bằng test trên container thật), DMOJ chỉ chạy trên Linux, hiệu quả học tập của các tính năng trên web
  chưa đo với người dùng thật, chưa có lượt chạy live với model mã nguồn mở (nếu đến lúc nộp vẫn chưa có).
- **Hướng phát triển:** driver đưa module backend về stdin/stdout; đột biến input có cấu trúc; lát cắt có phân tích
  alias / phân biệt ngữ cảnh gọi; chỉ số đường dẫn sâu tính tự động từ AST; kết hợp thực thi ký hiệu cho mục tiêu
  `branch`; TL và giới hạn bộ nhớ theo đề; đánh giá trên nhiều model mã nguồn mở; mở rộng benchmark (cây, đồ thị, lưới).

---

## 8. Tài liệu tham khảo

- Lấy danh mục trong [`thuat_toan.md` "Tài liệu tham khảo"](thuat_toan.md) làm nền (kiểm thử, phân tích tĩnh, LLM sinh
  test, sanitizer, SBFL, độ phức tạp thực nghiệm, kiểm thử đột biến).
- Bổ sung nếu dùng trong Chương 1: Barr và cộng sự, *The Oracle Problem in Software Testing: A Survey* (IEEE TSE,
  2015); McKeeman, *Differential Testing for Software* (Digital Technical Journal, 1998); Cadar, Dunbar, Engler,
  *KLEE* (OSDI, 2008); Böhme, Pham, Roychoudhury, *Coverage-based Greybox Fuzzing as Markov Chain* (CCS, 2016);
  Schäfer và cộng sự, *An Empirical Evaluation of Using Large Language Models for Automated Unit Test Generation*
  (IEEE TSE, 2024); Guo và cộng sự, *DeepSeek-Coder* (arXiv, 2024); Rozière và cộng sự, *Code Llama* (arXiv, 2023);
  tài liệu chính thức của Clang/LLVM (libclang, AddressSanitizer, UndefinedBehaviorSanitizer, Source-based Code
  Coverage) và Ollama.
- **Kiểm tra lại** tác giả, năm, nơi công bố của từng mục trước khi đưa vào quyển; định dạng theo quy định của Viện
  (thống nhất một chuẩn, vd IEEE hoặc APA).

---

## 9. Phụ lục

| Phụ lục | Nội dung | Nguồn |
|---|---|---|
| A | Hướng dẫn cài đặt và chạy (Linux, Windows, Docker, biến môi trường) | [`huong_dan_su_dung.md`](huong_dan_su_dung.md) |
| B | Danh mục 24 benchmark và định dạng `bug.yaml` | [`benchmarks/CATALOG.md`](../benchmarks/CATALOG.md), [`benchmarks/README.md`](../benchmarks/README.md) |
| C | Mẫu prompt bốn loại mục tiêu (`build_prompt`, `build_boundary_prompt`, `build_perf_prompt`, `build_spec_prompt`) + một prompt thật đã gửi | `src/generator/llm_branch.py`; prompt thật lấy từ file cache của lượt chạy |
| D | Cấu trúc JSON kết quả + một báo cáo Markdown mẫu | [`kien_truc.md` §11](kien_truc.md); `experiments/results/p013_firstdrop_last.md` |
| E | Tham số mặc định | [`thuat_toan.md` Phụ lục A](thuat_toan.md) |
| F | Danh sách tệp test và phạm vi | `tests/` |
| G | Định nghĩa cột `runs.csv` | [`experiments/README.md` mục 2](../experiments/README.md) |
| H | Bảng đối chiếu đề cương ↔ hiện thực | [`doi_chieu_de_cuong.md`](doi_chieu_de_cuong.md) |
| I | Cấu hình lượt thực nghiệm (`harness.json`) và nguồn câu trả lời LLM | `experiments/results/<tên>/harness.json`, [`thuc_nghiem.md`](thuc_nghiem.md) |

---

## 10. Danh mục hình gợi ý và cách tạo

Các lệnh dưới đây nhẹ (không chạy pipeline), trừ H12–H13 cần một lượt chạy / lưới thực nghiệm đã có.

| Hình | Nội dung | Cách tạo |
|---|---|---|
| H1 | Pipeline tổng thể | Sơ đồ mermaid trong [`README.md`](../README.md) "Pipeline" hoặc [`de_cuong.md` B.2](de_cuong.md); xuất ảnh bằng Mermaid CLI (`mmdc -i in.mmd -o out.png`) hoặc trình soạn mermaid trực tuyến |
| H2 | Sơ đồ ngữ cảnh | [`kien_truc.md` §2](kien_truc.md) |
| H3 | Bản đồ module | [`kien_truc.md` §3](kien_truc.md) |
| H4 | Luồng xử lý đầu-cuối | [`kien_truc.md` §4.1](kien_truc.md) |
| H5 | Sơ đồ tuần tự một lượt chạy từ web | [`kien_truc.md` §4.2](kien_truc.md) |
| H6 | Lưu đồ vòng `_loop` | [`kien_truc.md` §5.3](kien_truc.md) |
| H7 | Lưu đồ chọn oracle | [`kien_truc.md` §7](kien_truc.md) |
| H8 | CFG thật của `isPrime` (p009) và `main` (p005) | `python scripts/dump_cfg.py benchmarks/p009_different_divisors/buggy.cpp --dot --function isPrime > isPrime.dot && dot -Tpng isPrime.dot -o isPrime.png` (cần Graphviz); tương tự `benchmarks/p005_bear/buggy.cpp --function main` |
| H9 | Bảng tóm tắt phân tích tĩnh (\|V\|, \|E\|, McCabe, độ sâu lặp, nhánh, đồ thị gọi hàm) | `python scripts/dump_cfg.py benchmarks/p009_different_divisors/buggy.cpp` |
| H10 | Ngữ cảnh rút gọn (lát cắt) gửi LLM cho nhánh `x < 2` của p009 | `python -c "from src.generator import llm_branch as b; s=open('benchmarks/p009_different_divisors/buggy.cpp').read(); print(b.reduced_context(s, {'line': 5, 'col': 9, 'side': 'true'}, [], b._static_info(s)))"` (cần libclang) |
| H11 | Mã trước/sau khi cài đo biên (p017, dòng `return n / w;`) | `python -c "from src.static_analysis import boundary; code, pts = boundary.instrument(open('benchmarks/p017_water/buggy.cpp').read()); print(code); print(pts)"` (cần libclang) |
| H12 | Ảnh chụp giao diện mới (sáng và tối): [01] Đề bài với Bộ đề CLB, [03] Đồ thị kiểm thử, [04] Kết quả gồm thẻ Phản ví dụ khi đang che kết quả đúng và sau khi đoán, Dòng nghi ngờ, Gợi ý ở bậc 2 kèm ô giả thuyết, Độ phức tạp, Thử input, Lịch sử nộp, hỏi đáp | `python scripts/serve_web.py` → `http://127.0.0.1:8765/`, nút **Ví dụ mẫu** rồi **Kiểm tra** (kịch bản: [`bao_ve_demo.md` bước 8–9](bao_ve_demo.md)); nút **Trình bày** phóng chữ khi chụp |
| H13 | Biểu đồ thực nghiệm | `python scripts/summarize_experiments.py experiments/results/full` → `charts/detection_rate.png`, `branch_coverage.png`, `boundary_coverage.png`, `latency.png`, `llm_cost.png`, `localization.png`, `kmax_sweep.png`, `mutation_score.png` |
| H14 | `cfg_ms` theo \|V\|+\|E\| | Chưa có script: lấy `static.functions[]` từ `experiments/results/<bài>_last.json` hoặc `dump_cfg.py --json` của 24 bài rồi vẽ scatter |

## 11. Danh mục bảng gợi ý

| Bảng | Nội dung | Nguồn |
|---|---|---|
| Đối chiếu đề cương | Cam kết → hiện thực → trạng thái | [`doi_chieu_de_cuong.md` mục 1](doi_chieu_de_cuong.md) |
| Bốn loại mục tiêu LLM | Khoảng trống, ngữ cảnh, điều kiện đạt, giới hạn | [`kien_truc.md` §5.2](kien_truc.md) |
| Hai bản build | Trình biên dịch, cờ, vai trò | [`kien_truc.md` §6](kien_truc.md) |
| Phân loại một test | Điều kiện → kind → verdict | [`kien_truc.md` §4.3](kien_truc.md) |
| Cờ cô lập Docker | Cờ → giá trị → mục đích | [`kien_truc.md` §8.2](kien_truc.md) |
| Tham số mặc định | K_max, M, TL, ngân sách… | [`thuat_toan.md` Phụ lục A](thuat_toan.md) |
| Benchmark | ID, mã CF, loại lỗi, dòng lỗi, nhãn | [`benchmarks/CATALOG.md`](../benchmarks/CATALOG.md) |
| Cấu hình thực nghiệm | R / T / TL / RL | [`experiments/README.md` mục 1](../experiments/README.md) |
| Chỉ số | Cột `runs.csv` | [`experiments/README.md` mục 2](../experiments/README.md) |
| Kết quả | Theo RQ | [`thuc_nghiem.md`](thuc_nghiem.md) |

## 12. Danh sách kiểm tra trước khi nộp

- [ ] Mọi con số trong Chương 4 và Kết luận có trong `thuc_nghiem.md` và khớp `summary.md`.
- [ ] Đã khai báo nguồn câu trả lời LLM, ngày chạy, `git_head`, cấu hình máy.
- [ ] Phần "định lý hội tụ" phát biểu đúng phạm vi (dừng + đơn điệu bị chặn), có chứng minh, có mục "điều không được
      đảm bảo".
- [ ] Các sai khác so với đề cương (D1–D10) được nêu và giải thích, không bị giấu.
- [ ] Tên hàm, biến môi trường, giá trị mặc định trong quyển khớp mã ở commit nộp.
- [ ] Hình CFG, lát cắt, cài đo biên tạo từ mã thật (lệnh ở mục 10), không vẽ tay khác mã.
- [ ] Tài liệu tham khảo đã kiểm tra lại thông tin xuất bản.
