# Đề cương đồ án tốt nghiệp

| | |
|---|---|
| **Tên đề tài** | Xây dựng Hệ thống Sinh Testcase Biên và Phát hiện Lỗi Logic bằng Mô hình Ngôn ngữ Lớn |
| **Đơn vị** | Trường Đại học Thủ Dầu Một — Viện Công nghệ số |
| **Sinh viên** | Phan Trọng Tiến — MSSV 2224801030035 — Lớp D22KTPM03 |
| **Giảng viên hướng dẫn** | ThS. Trần Hữu Duật |

Tài liệu gồm hai phần. **Phần A** tóm tắt nội dung đề cương đã đăng ký, giữ đúng cấu trúc mục của đề cương. **Phần
B** mô tả thiết kế đã chọn để hiện thực các nội dung đó. Đối chiếu từng câu của đề cương với mã nguồn, cách kiểm
chứng và trạng thái: [`doi_chieu_de_cuong.md`](doi_chieu_de_cuong.md). Kiến trúc chi tiết:
[`kien_truc.md`](kien_truc.md). Cơ sở lý thuyết và thuật toán: [`thuat_toan.md`](thuat_toan.md).

---

## Phần A. Nội dung đề cương

### Mục tiêu

1. **Vòng lặp sinh testcase giá trị biên sử dụng LLM** với phản hồi khép kín dựa trên **độ phủ nhánh**, **rút gọn
   ngữ cảnh** gửi cho LLM, và giới hạn **K_max** vòng cho mỗi nhánh mục tiêu.
2. **Phát hiện lỗi hai lớp**:
   - lỗi vượt biên / vi phạm bộ nhớ bằng **AddressSanitizer** trong **sandbox Docker**;
   - lỗi logic, xác nhận bằng **kiểm thử đối chứng** với **bản cài đặt tham chiếu**;
   - báo cáo lỗi **định danh vị trí dòng lệnh** kèm **testcase tái hiện**.

### 4.1. Nội dung nghiên cứu

- Phân tích tĩnh mã nguồn → **AST** và **CFG**.
- Sinh / đột biến testcase **hướng độ phủ** với LLM; **loại mã đã kiểm thử khỏi ngữ cảnh** gửi cho LLM.
- Độ phức tạp: phân tích tĩnh **O(|V| + |E|)**; vòng lặp kiểm thử **O(T_exec · N_iter)**.

### 4.2. Phạm vi

- Đối tượng: module thuật toán, cấu trúc dữ liệu, logic backend.
- Loại lỗi: lỗi bộ nhớ, vượt mảng, quá thời gian (TLE), vi phạm logic ngầm định.

### 5.1. Phương pháp

- Mô hình hóa ngữ nghĩa mã: **đồ thị gọi hàm**, **lát cắt chương trình**.
- Thực nghiệm **đối chứng** sinh testcase **truyền thống** với sinh testcase **bằng LLM**: tỷ lệ kích hoạt đường dẫn
  sâu, độ trễ phát hiện lỗi với mã nhiều lớp.

### 5.2. Công nghệ

LLVM/Clang API (AST); AddressSanitizer + UndefinedBehaviorSanitizer; LLM mã nguồn mở (DeepSeek-Coder hoặc Llama);
Docker sandbox.

### 6. Sản phẩm dự kiến

1. **Quyển báo cáo**: cơ sở lý thuyết phân tích tĩnh; "định lý hội tụ của hàm mục tiêu" trong kiểm thử hướng độ phủ;
   đánh giá thực nghiệm.
2. **Nền tảng kiểm thử tự động**: nhận mã nguồn, trích AST/CFG, sinh testcase biên, báo cáo định danh dòng lỗi kèm
   testcase chứng minh.
3. **Bảng thống kê đối chứng**: độ phủ nhánh, tài nguyên, lỗi phát hiện.

---

## Phần B. Thiết kế hiện thực

### B.1. Đầu vào và đầu ra của sản phẩm

**Đầu vào:** (1) mã nguồn bài nộp — C++ (đầy đủ chức năng) hoặc Python (chế độ rút gọn, xem
[`kien_truc.md` mục 14](kien_truc.md#14-giới-hạn-đã-biết)); (2) đề bài Codeforces — URL, dán tay, hoặc thư mục
benchmark.

**Không** yêu cầu người dùng cung cấp đáp án: nếu đã có đáp án chuẩn thì bài toán kiểm thử gần như đã được giải.
Bản cài đặt tham chiếu của đề cương (Mục tiêu 2) được dùng khi **có** (thực nghiệm, hoặc người dùng tự dán lời giải
đúng); khi không có, hệ thống dùng oracle tự sinh (B.5).

**Đầu ra:** verdict kiểu ICPC (AC/WA/RE/TLE/CE…), danh sách lỗi với **dòng nghi lỗi** và **testcase tái hiện** (phản
ví dụ sai kết quả được thu nhỏ), độ phủ nhánh, độ phủ biên, giải thích bằng tiếng Việt, báo cáo JSON + Markdown.

### B.2. Nguyên tắc: thuật toán sinh phần lớn test, LLM bù khoảng trống đo được

LLM **có** sinh testcase, nhưng ở vị trí xác định trong pipeline: **sau** bộ sinh thuật toán, và chỉ cho những
**khoảng trống đo được** mà bộ sinh thuật toán để lại.

```mermaid
flowchart LR
    A["Đề + mã nguồn"] --> B["Phân tích tĩnh<br/>AST, CFG, hằng số,<br/>đồ thị gọi hàm, lát cắt"]
    B --> C["Bộ sinh thuật toán<br/>BVA, special, adversarial,<br/>random theo ràng buộc"]
    C --> D["Chạy + chấm<br/>2 bản build, oracle"]
    D --> E{"Đo khoảng trống<br/>độ phủ nhánh, độ phủ biên,<br/>TLE, đặc tả"}
    E -- "còn khoảng trống" --> F["LLM bù khoảng trống<br/>branch → boundary → perf → spec<br/>≤ K_max lượt / mục tiêu"]
    F --> D
    E -- "hết mục tiêu / hết ngân sách" --> G["Định vị lỗi + báo cáo"]
```

Lý do chọn thứ tự này (trình bày đầy đủ trong [`kien_truc.md` mục 5](kien_truc.md#5-sinh-test-thuật-toán-trước-llm-bù-khoảng-trống)):

- Test thuật toán **rẻ, tất định, kiểm chứng được**; LLM chậm, tốn chi phí, không tất định.
- Gọi LLM theo **khoảng trống** chứ không theo số test ⇒ số lời gọi bị chặn trên bởi cấu hình (K_max × số mục tiêu).
- Mọi mục tiêu của LLM là một **sự kiện đo được** (phía nhánh được phủ, hai vế so sánh bằng nhau, TLE, lỗi lộ ra),
  nên đóng góp của LLM trả lời được bằng số liệu thực nghiệm (cấu hình T so với TL).
- Input LLM đề xuất qua cùng validator và cùng đường chấm như test thuật toán: LLM không thể đưa input sai đề vào
  hay tạo "AC giả".

### B.3. Bộ sinh test

**Tầng thuật toán** (luôn chạy, `src/generator/`):

- Random theo ràng buộc (kiểu testlib) — `random_case`.
- Phân tích giá trị biên (BVA) từ ràng buộc + hằng số do phân tích tĩnh trích ra — `boundary_cases`.
- Ca đặc biệt và ca đối kháng — `special_cases`, `adversarial_cases`.
- Validator theo schema `constraints.yaml`; chia **small** (chạy được oracle chậm) / **large** (chỉ kiểm crash, TLE,
  lỗi bộ nhớ, trừ khi có oracle tham chiếu) — `validation.py`, `suites.py`.
- Thu nhỏ phản ví dụ kiểu delta debugging — `minimize_input`.

**Tầng LLM bù khoảng trống** (`src/generator/llm_branch.py`, `fill_gaps`), bốn loại mục tiêu theo thứ tự:

| Loại | Khoảng trống | Ngữ cảnh gửi LLM | Đạt khi |
|---|---|---|---|
| `branch` | Phía nhánh chưa chạy (llvm-cov) | Lát cắt ngược của điều kiện | Phía nhánh được phủ |
| `boundary` | So sánh `L op R` đã chạy tới mà chưa từng có `L == R`; phép chia chưa từng có số chia 0 | Lát cắt ngược + biểu thức `L`, `R` | Bản đo biên ghi sự kiện `eq` / `zero` |
| `perf` | Bài có biến kích thước mà chưa có TLE | Hàm chứa dòng nóng nhất + `main` | Bản contest quá TL |
| `spec` | Hộp đen, một mục tiêu / bài | Đề + ràng buộc + sample, không có mã | Lộ lỗi bất kỳ |

Mỗi mục tiêu tối đa **K_max** lượt (`DOANTN_KMAX`, mặc định 3; `spec` dùng `DOANTN_SPEC_K`, mặc định 1). Không có LLM:
thay bằng tối đa 5 vòng random "guided" theo phản hồi llvm-cov.

**Không hiện thực** (trình bày như công trình liên quan): thực thi ký hiệu (KLEE), fuzzing cấp sản phẩm
(AFL++/libFuzzer), kiểm thử biến hình (metamorphic testing).

### B.4. Phát hiện lỗi hai lớp và hai bản build

- **Lớp 1 — lỗi bộ nhớ / UB:** bản build `clang++ -fsanitize=address,undefined -g` (+ coverage). Báo cáo sanitizer
  cho loại lỗi và vị trí `file:dòng`.
- **Lớp 2 — lỗi logic:** kiểm thử đối chứng: output bài nộp so với output oracle (B.5); đề nhiều đáp án dùng checker.
- **Bản contest** `g++ -O2` (như Codeforces) quyết định verdict, output và TLE; bản sanitizer chỉ góp báo cáo
  sanitizer và độ phủ — tránh TLE giả do instrument làm chậm. Chi tiết: [`kien_truc.md` mục 6](kien_truc.md#6-thiết-kế-hai-bản-build).

### B.5. Oracle

| Chế độ (`DOANTN_ORACLE`) | Nguồn | Dùng khi |
|---|---|---|
| `reference` | Bản cài đặt tham chiếu (`reference.cpp` của benchmark, hoặc code người dùng dán trên web); phải qua mọi sample | Thực nghiệm (mọi cấu hình cùng một oracle); người dùng có lời giải đúng |
| `auto` (mặc định) | Brute-force do LLM viết **từ đề** (không xem mã bài nộp), phải qua mọi sample, có cặp brute để đối chiếu chéo | Kịch bản sản phẩm: người dùng không có đáp án |

Oracle không verify được thì **không đoán**: test sinh ra mang `no_expected` (JE), không bao giờ tính AC.

**Đáp án / gợi ý hiển thị** cho người dùng chỉ mở khi (1) bài nộp đạt toàn bộ test theo hệ thống, hoặc (2) người
dùng bấm "Cần gợi ý" (`src/answer_gate/`). Oracle là thành phần nội bộ, không bị lộ khi người học đang sửa bài.

### B.6. Định vị lỗi và báo cáo

Mỗi lỗi được gán dòng theo thứ tự ưu tiên: vị trí trong báo cáo **sanitizer** → **SBFL** (Ochiai, phá hòa ưu tiên
dòng điều kiện) → **dòng nóng nhất** khi TLE. Báo cáo JSON + Markdown liệt kê lỗi kèm dòng, nguồn của dòng
(`line_source`) và input tái hiện (`src/localize/`, `src/report/reporter.py`).

### B.7. Sandbox

Một container Docker dài hạn cho mỗi lượt chạy: `--network=none`, giới hạn RAM (512 MB), CPU (1), số tiến trình
(128), bỏ mọi capability, `/tmp` không thực thi được; TL được áp **bên trong** container. Không có Docker: chạy
bằng trình biên dịch trên máy (không cô lập — chỉ cho mã tin cậy). Chi tiết: [`kien_truc.md` mục 8](kien_truc.md#8-sandbox-docker-cô-lập-và-giới-hạn-tài-nguyên).

### B.8. LLM

- Một client duy nhất (`src/llm/client.py`), API kiểu OpenAI: DeepSeek API, dịch vụ tương thích OpenAI, hoặc **model
  mã nguồn mở chạy local qua Ollama** (`DOANTN_LLM_BASE_URL`, mặc định `deepseek-coder:6.7b`; đổi sang Llama bằng
  `DOANTN_MODEL`).
- Cache đĩa + chế độ `live` / `replay` / `off` để thực nghiệm **tái lập được** không cần mạng.
- Ngoài sinh test, LLM còn được dùng (có nhánh dự phòng offline cho từng việc) để: viết brute cho oracle `auto`, viết
  checker, giải thích lỗi, trả lời hỏi đáp về bài nộp (`src/explainer/qa.py`, chỉ dựa trên bằng chứng thực thi), dịch
  đề. Thực nghiệm T vs TL khóa mọi mục đích khác, chỉ để LLM chạy ở vòng bù khoảng trống.

### B.9. Phạm vi áp dụng

- Chương trình **một file**, đọc **stdin**, ghi **stdout** — dạng bài thi lập trình. Bài Codeforces rating **800–1600**
  là phạm vi thiết kế (oracle brute viết được và chạy kịp trên test nhỏ).
- Bài khó hơn hoặc oracle không verify được → **chế độ suy giảm**: chỉ sample có Expected; test sinh ra vẫn kiểm
  crash, TLE, lỗi bộ nhớ/UB nhưng không kết luận đúng/sai.
- "Logic backend" của đề cương được thu hẹp về logic xử lý của chương trình stdin/stdout; module backend tùy ý
  (API, cơ sở dữ liệu) cần một driver chuyển về dạng này — chưa làm (xem
  [`doi_chieu_de_cuong.md`](doi_chieu_de_cuong.md)).

### B.10. Thực nghiệm đối chứng

24 benchmark có lỗi cài sẵn ([`benchmarks/CATALOG.md`](../benchmarks/CATALOG.md)); bốn cấu hình: **R** (random), **T**
(thuật toán truyền thống), **TL** (thuật toán + LLM bù khoảng trống), **RL** (random + LLM); chỉ số: tỷ lệ phát hiện
(cả nhóm `deep_branch`), độ phủ nhánh, độ phủ biên, độ trễ phát hiện, chi phí LLM, độ chính xác định vị, mutation
score. Harness: [`experiments/README.md`](../experiments/README.md). Kết quả: [`thuc_nghiem.md`](thuc_nghiem.md)
— *sẽ bổ sung sau khi lưới thực nghiệm chạy xong*.

---

## Phần C. Thay đổi so với bản v4 của tài liệu này

| Bản v4 | Hiện tại | Lý do |
|---|---|---|
| "Stack sinh test (không dùng LLM)"; "LLM không sinh test, chỉ giải thích"; "LLM sinh test" xếp vào related work | LLM sinh test ở **vòng bù khoảng trống** sau bộ sinh thuật toán (B.2, B.3) | Đúng Mục tiêu 1 của đề cương (vòng lặp sinh testcase biên bằng LLM), đồng thời giữ ưu điểm rẻ/tất định của bộ sinh thuật toán |
| Trọng tâm nghiên cứu: (1) sinh test thuật toán thuần, (2) LLM giải thích lỗi | (1) Sinh test: thuật toán + LLM bù khoảng trống có K_max, rút gọn ngữ cảnh; (2) phát hiện lỗi hai lớp + định vị dòng | Bám mục tiêu đề cương |
| Docker: "clang + ASan + llvm-cov" cho mọi lần chạy | Hai bản build: `g++ -O2` quyết định verdict/TLE, `clang++` ASan + UBSan + coverage góp sanitizer và độ phủ | Verdict trung thực với môi trường chấm, không TLE giả |
| Oracle nội bộ chỉ là brute do LLM sinh | Thêm chế độ `reference` (bản cài đặt tham chiếu) | Mục tiêu 2 của đề cương; cô lập biến trong thực nghiệm |
| Coverage-guided search chỉ dùng phản hồi llvm-cov | Thêm độ phủ biên (cài đo mọi phép so sánh/phép chia), mục tiêu TLE và mục tiêu đặc tả | Trên bộ benchmark, suite thuật toán đã phủ gần hết nhánh nên độ phủ nhánh một mình gần như không còn mục tiêu cho LLM ([`experiments/README.md` mục 1b](../experiments/README.md)) |

## Phần D. Lộ trình (giữ nguyên từ bản v4 để tham chiếu)

T1–2 Docker+ingest · T3–4 skeleton Tier S · T5–6 solver+unlock đáp án · T6–10 AST/BVA/coverage · T11–12 explainer ·
T13–14 thực nghiệm · T15–16 quyển+demo
