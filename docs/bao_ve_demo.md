# Kịch bản demo bảo vệ và câu hỏi hội đồng

Mục tiêu của buổi demo: cho hội đồng **thấy tận mắt** từng cam kết của đề cương chạy trên mã thật, với lệnh cụ thể và
benchmark cụ thể, rồi trả lời câu hỏi một cách trung thực. Mỗi bước dưới đây ghi: cam kết của đề cương (ID theo
[`doi_chieu_de_cuong.md`](doi_chieu_de_cuong.md)) → lệnh → điều cần chỉ ra → câu nói gợi ý.

> **Trạng thái của kịch bản.** Các lệnh dưới đây đúng với mã nguồn hiện tại, nhưng **chưa được diễn tập trong môi
> trường phát triển** (môi trường đó không có Docker daemon và không chạy pipeline trong lúc viết tài liệu này). Phần
> "kỳ vọng" lấy từ điều mà test tự động đã khẳng định. Bắt buộc diễn tập toàn bộ trên **chính máy dùng để bảo vệ**,
> ghi lại thời gian từng bước và kết quả thật; chỗ nào kết quả khác kỳ vọng thì sửa lời nói theo kết quả thật.

Lệnh viết cho bash (Linux/macOS/WSL). PowerShell: đặt biến bằng `$env:TEN_BIEN="giá trị"; python scripts\run_one.py …`
([`huong_dan_su_dung.md`](huong_dan_su_dung.md)).

---

## 1. Chuẩn bị (trước buổi bảo vệ ít nhất một ngày)

| Việc | Lệnh / thao tác | Kiểm tra |
|---|---|---|
| Cài môi trường | `python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt` | `python -c "import clang.cindex, yaml, openai"` |
| Dựng image sandbox | `docker build -t doantn-sandbox docker/` (Windows: `.\scripts\build_sandbox.ps1`) | `python scripts/docker_status.py` báo daemon chạy, có image |
| Kiểm thử tự động | `python -m unittest discover -s tests -v` | Ghi lại số test chạy / bỏ qua / lỗi để trả lời nếu được hỏi |
| Chạy trước các bài demo | Các lệnh ở mục 3 | Giữ lại `experiments/results/<bài>_last.md` làm phương án dự phòng |
| Ghi cache LLM cho demo | Mục 3, bước 6 (chế độ live, cache riêng) | Lượt replay sau đó có `llm_stats.llm_branch.missing = 0` |
| Kết quả thực nghiệm | `python scripts/summarize_experiments.py experiments/results/full` | `summary.md`, `charts/*.png`; số liệu khớp [`thuc_nghiem.md`](thuc_nghiem.md) |
| Hình CFG | Mục 3, bước 1 (cần Graphviz) | `isPrime.png` mở được |
| Tắt mạng thử | Chạy lại bước 2–6 khi ngắt mạng | Mọi bước trừ "tải đề theo URL" và "LLM live" vẫn chạy |

Nếu file `.env` có khóa API mà bước demo không cần LLM, luôn đặt `DOANTN_LLM_MODE=off` trước lệnh (biến đặt trên
dòng lệnh được ưu tiên hơn `.env`).

---

## 2. Bản rút gọn 3 phút

1. **Mở web, nộp p001** (mục 3, bước 8): "Đầu vào chỉ là đề + mã, không cần đáp án." Chỉ verdict WA, input tái hiện
   `2`, dòng 8, CFG 3D, câu trả lời của chatbot cho "Tại sao sai?".
2. **Báo cáo p013** đã chạy sẵn (bước 3): lỗi bộ nhớ, ASan chỉ đúng dòng 6 — lớp 1.
3. **Báo cáo p017 replay** (bước 6): suite thuật toán không lộ lỗi; mục tiêu `boundary` của LLM "làm số chia bằng 0"
   lộ lỗi UB — LLM bù đúng khoảng trống mà thuật toán để lại, với số lời gọi có chặn.
4. **Một biểu đồ thực nghiệm** (bước 10): T so với TL.

Câu chốt: *"Thuật toán sinh phần lớn test vì rẻ và kiểm chứng được; LLM chỉ được hỏi cho những khoảng trống đo được,
tối đa K_max lượt mỗi mục tiêu, với ngữ cảnh là lát cắt của điều kiện; lỗi được phát hiện hai lớp — sanitizer cho bộ
nhớ, đối chứng oracle cho logic — và báo cáo chỉ ra dòng lệnh kèm input tái hiện."*

---

## 3. Bản đầy đủ (10–15 phút)

```mermaid
flowchart LR
    S1["1. AST / CFG<br/>p009"] --> S2["2. Lát cắt<br/>p009"]
    S2 --> S3["3. Lớp 1: ASan<br/>p013, p016"]
    S3 --> S4["4. Lớp 2: đối chứng<br/>p001, p013"]
    S4 --> S5["5. TLE<br/>p019"]
    S5 --> S6["6. LLM bù khoảng trống<br/>p017, p021, p010"]
    S6 --> S7["7. Docker"]
    S7 --> S8["8. Web + hỏi đáp<br/>p001"]
    S8 --> S9["9. Model mã nguồn mở<br/>(tùy chọn)"]
    S9 --> S10["10. Thực nghiệm"]
```

### Bước 1 — Phân tích tĩnh: AST và CFG (ND1, ND2, ND5, PP1)

```bash
python scripts/dump_cfg.py benchmarks/p009_different_divisors/buggy.cpp
python scripts/dump_cfg.py benchmarks/p009_different_divisors/buggy.cpp --dot --function isPrime > isPrime.dot
dot -Tpng isPrime.dot -o isPrime.png
```

**Chỉ ra:** bảng `|V|`, `|E|`, McCabe (`CC`), độ sâu vòng lặp từng hàm; danh sách nhánh với dòng:cột; `call_graph`
(`main → smallestAnswer → nextPrime → isPrime`); hình CFG của `isPrime` (nút điều kiện hình thoi, cạnh `T`/`F`, cạnh
`back` của vòng lặp).

**Nói:** "AST lấy từ libclang, chỉ duyệt phần thuộc file nộp. CFG do hệ thống tự dựng bằng một lượt duyệt có cấu trúc:
mỗi câu lệnh thăm một lần, mỗi cạnh tạo một lần, nên O(|V|+|E|). Số điểm quyết định được đối chiếu với CFG do chính
Clang dump trong test `ClangCrossCheckTests`."

### Bước 2 — Rút gọn ngữ cảnh bằng lát cắt (MT1.3, ND4, PP2)

```bash
python -c "from src.generator import llm_branch as b; s=open('benchmarks/p009_different_divisors/buggy.cpp').read(); print(b.reduced_context(s, {'line': 5, 'col': 9, 'side': 'true'}, [], b._static_info(s)))"
```

**Chỉ ra:** dòng mục tiêu `if (x < 2)` có đánh dấu `TARGET`; các dòng giữ lại nối ngược `x ← from ← d ← cin >> d` qua
bốn hàm; các đoạn không liên quan được thay bằng `// ... (n dòng lược bỏ)`; không còn `#include`.

**Nói:** "Đây chính là ngữ cảnh gửi cho LLM khi mục tiêu là phía TRUE của nhánh này: chỉ phần mã quyết định điều kiện.
Mức rút gọn được đo bằng `context_reduction` trong mọi lượt chạy."

### Bước 3 — Lớp 1: lỗi bộ nhớ / UB bằng sanitizer (MT2.1, PV4, PV5)

```bash
DOANTN_LLM_MODE=off DOANTN_ORACLE=reference python scripts/run_one.py benchmarks/p013_firstdrop
DOANTN_LLM_MODE=off DOANTN_ORACLE=reference python scripts/run_one.py benchmarks/p016_area
```

Mở `experiments/results/p013_firstdrop_last.md` và `experiments/results/p016_area_last.md`.

**Kỳ vọng** (khẳng định bởi `test_p013_memory_reference_sanitizer_line`, `test_p016_ub_reference_on_large_test`):
p013 → lỗi `memory_error`, dòng 6 lấy từ báo cáo sanitizer, verdict RE; p016 → `undefined_behavior`
(`signed-integer-overflow`) ở dòng 5, bắt được trên **test lớn** khi chạy lại bằng bản UBSan, verdict RE.

**Nói:** "Verdict do bản `g++ -O2` như Codeforces quyết định; bản `clang++` ASan + UBSan chạy cạnh để lấy loại lỗi và
dòng chính xác. Không phán TLE trên bản sanitizer vì instrument làm chậm."

### Bước 4 — Lớp 2: lỗi logic bằng kiểm thử đối chứng (MT2.3, MT2.4, MT2.5)

```bash
DOANTN_LLM_MODE=off python scripts/run_one.py benchmarks/p001_example
```

**Kỳ vọng** (`test_p001_logic_auto_oracle_sbfl`): oracle chế độ `auto` dùng bản dựng sẵn offline (không có LLM),
**không đọc** `reference.cpp`; lỗi `logic_mismatch` với input tái hiện `2`; định vị SBFL (Ochiai) chọn dòng 8 trong
nhóm đồng hạng, báo cáo ghi kích thước nhóm hòa.

**Nói:** "Lỗi logic không làm chương trình crash nên chỉ phát hiện được bằng đối chứng với oracle. Ở bước 3 oracle là
bản cài đặt tham chiếu đúng như đề cương; ở bước này là chế độ không cần đáp án. Phản ví dụ sai kết quả được chạy lại
để loại lỗi chập chờn rồi thu nhỏ."

### Bước 5 — TLE (PV6)

```bash
DOANTN_LLM_MODE=off DOANTN_ORACLE=reference python scripts/run_one.py benchmarks/p019_tprimes
```

**Kỳ vọng** (`test_p019_tle_reference` chấp nhận một trong hai): (a) test lớn TLE trên bản contest, mục "Định vị TLE"
chỉ dòng 6 (vòng thử chia) với `line_source = profile`; hoặc (b) ít nhất mục "Độ phức tạp (thực nghiệm)" phán
`tle_risk`. Nói đúng trường hợp xảy ra trên máy demo.

**Nói:** "Tiến trình bị kill khi quá giờ không ghi profile, nên hệ thống thu nhỏ input tới khi chạy xong trong 0,5 s rồi
mới đếm số lần chạy từng dòng. Dòng nóng là nơi tốn thời gian, có thể khác chỗ gây ra nó."

### Bước 6 — LLM bù khoảng trống (MT1.1, MT1.2, MT1.4, ND3)

**Phương án chính: phát lại câu trả lời đã ghi** (không phụ thuộc mạng). Trước buổi bảo vệ, trên máy có mạng và khóa
API (hoặc Ollama, bước 9), ghi cache riêng cho demo:

```bash
export DOANTN_LLM_CACHE="$PWD/.cache/llm-demo" DOANTN_ORACLE=reference DOANTN_LLM_PURPOSES=llm_branch
python scripts/run_one.py benchmarks/p017_water          # live: gọi LLM, ghi cache
python scripts/run_one.py benchmarks/p021_odd_divisor
python scripts/run_one.py benchmarks/p010_distracted
```

Tại buổi bảo vệ:

```bash
export DOANTN_LLM_MODE=replay DOANTN_LLM_CACHE="$PWD/.cache/llm-demo" DOANTN_ORACLE=reference DOANTN_LLM_PURPOSES=llm_branch
python scripts/run_one.py benchmarks/p017_water
```

**Chỉ ra** trong console và `p017_water_last.md`: dòng `[generator] LLM bù khoảng trống: …` và từng loại mục tiêu
`branch/boundary/perf/spec: đạt/mục tiêu, số lời gọi, số input mới`; mục "Độ phủ biên" (trước → sau); lỗi đầu tiên ở
giai đoạn `llm_<loại>`; mục "Chi phí LLM" (lời gọi, token).

**Lưu ý khi phát lại:**

- Phải giữ nguyên `DOANTN_MODEL` (tên model nằm trong khóa cache), mã nguồn và benchmark giữa lúc ghi và lúc phát lại.
- Prompt của mục tiêu `perf` từ lượt thứ 2 chứa **số giây đo được** ở lượt trước, nên có thể khác giữa hai máy → trượt
  cache, mục tiêu đó dừng. Ghi cache trên **chính máy demo**.
- Câu trả lời LLM là ngẫu nhiên: lượt ghi có thể không tìm ra lỗi. Khi đó trình bày đúng như vậy (mục tiêu, số lời gọi,
  vì sao không đạt) — đó cũng là kết quả hợp lệ.
- `DOANTN_LLM_PURPOSES=llm_branch` để LLM chỉ chạy ở vòng bù khoảng trống (giống thực nghiệm); giải thích lỗi dùng
  bản offline.

**Phương án dự phòng: test tự động với LLM giả.** Nói rõ trước khi chạy: *"đây là LLM giả trả về input định sẵn, dùng
để chứng minh cơ chế, không phải năng lực của LLM"*. Cần `g++`, `clang++`, `llvm-profdata`, `llvm-cov` trên máy (không
cần Docker).

```bash
python -m unittest -v \
  tests.test_integration.EndToEndTests.test_p017_boundary_divisor_zero_finds_ub \
  tests.test_integration.EndToEndTests.test_p021_perf_generator_finds_tle \
  tests.test_integration.EndToEndTests.test_spec_black_box_finds_state_leak_and_repeated_letter \
  tests.test_integration.EndToEndTests.test_llm_input_covers_hidden_branch_and_exposes_wa
```

Đọc docstring của từng test khi giải thích: p017 — phép chia là điểm biên chưa từng có số chia 0, không nhánh nào dẫn
tới; p021 — input xấu nhất cỡ 150 KB, LLM trả chương trình sinh; p010/p022 — mục tiêu hộp đen đọc đề; benchmark tạm —
WA nằm sau nhánh `n % 97 == 13 && n > 500` mà suite thuật toán không phủ.

**Nói:** "Mỗi mục tiêu tối đa K_max lượt, số mục tiêu mỗi loại bị chặn, nên với cấu hình mặc định cả vòng tối đa 52
lời gọi — đây là cận suy từ cấu hình, số đo thực tế nằm trong chương thực nghiệm."

### Bước 7 — Sandbox Docker (MT2.2, CN4)

```bash
python scripts/docker_status.py
python scripts/serve_web.py                     # rồi chạy một lượt ở bước 8; giữ server chạy
docker ps --filter name=doantn- --format '{{.ID}} {{.Names}} {{.Status}}'
docker inspect --format 'network={{json .HostConfig.NetworkMode}} mem={{json .HostConfig.Memory}} pids={{json .HostConfig.PidsLimit}} capdrop={{json .HostConfig.CapDrop}}' <ID>
docker exec <ID> python3 -c "import urllib.request; urllib.request.urlopen('http://example.com', timeout=3)"
```

**Chỉ ra:** container `doantn-…` còn sống sau lượt chạy (một container dài hạn cho mỗi thư mục làm việc, bị xóa khi
server tắt hoặc khi lượt sau bắt đầu); `network="none"`, giới hạn bộ nhớ (512 MB = 536870912 byte), `pids=128`,
`capdrop=["ALL"]`; lệnh cuối **phải lỗi** vì không có mạng.

**Nói (trung thực):** "Môi trường phát triển không có Docker daemon; đường Docker được test tự động bằng cách chạy
`entrypoint.sh` trực tiếp, và thực nghiệm chạy local vì benchmark là mã tin cậy. Đây là lần chạy trên Docker thật." —
chỉ nói câu cuối nếu đã diễn tập thành công.

### Bước 8 — Giao diện web và chatbot (SP2, phần mở rộng)

```bash
DOANTN_LLM_MODE=off python scripts/serve_web.py     # http://127.0.0.1:8765/
```

1. **[01] Đề bài:** nhập `https://codeforces.com/problemset/problem/4/A` → **TẢI ĐỀ** (cần mạng). Không có mạng: mở
   "Dán tay", dán nội dung `benchmarks/p001_example/problem.md` → **ÁP DỤNG ĐỀ DÁN**. Kiểm tra ô `constraints.yaml`
   (trích tự động có thể thiếu — dán nội dung `benchmarks/p001_example/constraints.yaml` nếu cần).
2. **[02] Code:** giao diện đã nạp sẵn bài Watermelon có lỗi (C++). Bấm **NỘP BÀI // ICPC JUDGE**.
3. **[03] Pipeline:** nhật ký từng giai đoạn, đồng hồ độ phủ, CFG 3D (nút đã chạy / chưa chạy theo coverage gộp).
4. **[04] Kết quả:** verdict WA, bảng protocol (bấm một dòng để xem input/output/Expected), danh sách lỗi với dòng 8 và
   input `2`, khung đáp án **đang khóa**.
5. **Hỏi đáp:** gõ "Tại sao sai?" → câu trả lời trích phản ví dụ, output của bài và Expected, dòng SBFL; gõ "nhánh nào
   chưa chạy?" → phía nhánh chưa chạy theo coverage thật (nếu còn). Không có LLM thì câu trả lời ghép tất định từ bằng chứng.
6. Bấm **CẦN GỢI Ý** → mở gợi ý bậc thang và đáp án.

**Nói:** "Chatbot chỉ trả lời từ bằng chứng thực thi; khi đáp án còn khóa thì không được viết lại cả chương trình."

### Bước 9 — Model mã nguồn mở qua Ollama (CN3, tùy chọn)

Chỉ làm nếu máy đủ mạnh và đã diễn tập:

```bash
ollama pull deepseek-coder:6.7b
DEEPSEEK_API_KEY= OPENAI_API_KEY= DOANTN_LLM_BASE_URL=http://localhost:11434/v1 DOANTN_MODEL=deepseek-coder:6.7b \
DOANTN_ORACLE=reference DOANTN_LLM_PURPOSES=llm_branch DOANTN_LLM_CACHE="$PWD/.cache/llm-ollama" \
python scripts/run_one.py benchmarks/p017_water
```

`DEEPSEEK_API_KEY`, `OPENAI_API_KEY` phải để trống vì được ưu tiên hơn `DOANTN_LLM_BASE_URL`. Kết quả phụ thuộc model;
trình bày đúng như kết quả thật.

### Bước 10 — Kết quả thực nghiệm (PP3, SP3)

Mở `experiments/results/full/summary.md` và `charts/`: `detection_rate.png` (T vs TL, nhóm `deep_branch`),
`branch_coverage.png`, `boundary_coverage.png`, `latency.png`, `llm_cost.png`, `localization.png`, `kmax_sweep.png`,
`mutation_score.png`. Mọi con số nói ra phải khớp [`thuc_nghiem.md`](thuc_nghiem.md); bản chụp dữ liệu và biểu đồ
nằm ở `experiments/report/`.

**Nói:** nêu cấu hình (R, T, TL, RL), số lượt, nguồn câu trả lời LLM, một hoặc hai kết luận chính kèm số liệu, và một
hạn chế.

---

## 4. Phương án khi sự cố

| Sự cố | Cách xử lý |
|---|---|
| Không có mạng | Bỏ tải đề theo URL (dán tay), dùng LLM ở chế độ replay (bước 6) hoặc test LLM giả |
| Docker không chạy | Pipeline tự chạy local (không cô lập); nói rõ điều này; bỏ bước 7 |
| Thiếu libclang | Phân tích tĩnh lùi về regex (`static.backend = regex`), không có CFG thật, không đo biên; dùng hình CFG đã xuất sẵn |
| Lượt chạy quá lâu | Mở báo cáo `experiments/results/<bài>_last.md` đã chạy sẵn |
| Replay báo thiếu câu trả lời (`missing`) | Nói rõ prompt đã khác lượt ghi (thường do `perf`); chuyển sang test LLM giả |
| Web lỗi | Dùng CLI `scripts/run_one.py` và báo cáo Markdown |

---

## 5. Câu hỏi hội đồng có thể đặt và ý trả lời

Mỗi câu: ý trả lời ngắn → bằng chứng trong repo. Nguyên tắc: trả lời đúng phạm vi đã làm, chủ động nêu hạn chế,
không khẳng định điều chưa đo.

### A. Vai trò của LLM

**A1. Đề tài là sinh testcase bằng LLM, sao phần lớn test do thuật toán sinh?**
- LLM chậm, tốn chi phí, không tất định, có thể sinh input sai đề; thuật toán rẻ, tất định, kiểm chứng được.
- LLM chỉ được hỏi cho khoảng trống **đo được** → số lời gọi có chặn (≤ K(2M+1)+K_s), đóng góp đo được bằng T vs TL.
- Ý tưởng gọi LLM khi bộ sinh truyền thống "chững lại" cũng có trong công trình liên quan (CodaMosa).
- Bằng chứng: [`kien_truc.md` §5.1](kien_truc.md), [`thuat_toan.md` §3.1, §3.7](thuat_toan.md), sai khác D1.

**A2. Suite thuật toán đã phủ gần hết nhánh thì LLM còn để làm gì?**
- Độ phủ nhánh là điều kiện cần, không đủ. Ba loại mục tiêu còn lại nhắm lỗi không nằm sau nhánh chưa phủ: `boundary`
  (p017 — chia cho 0 khi `a + b == n`), `perf` (p021 — input xấu nhất quá lớn để viết tay), `spec` (p010 — rò trạng
  thái giữa các test; p022 — chữ lặp).
- Cơ chế được kiểm chứng bằng test với LLM giả; hiệu quả với LLM thật là số liệu ablation trong
  [`thuc_nghiem.md`](thuc_nghiem.md). Nếu số liệu cho thấy LLM ít tác dụng ở nhóm nào thì nói thẳng.

**A3. LLM sinh input sai đề hoặc "bịa" thì sao?**
- Mọi input qua validator theo `constraints.yaml`; sai thì không chạy và không tính
  (`test_invalid_llm_inputs_are_not_run_and_k_max_bounds_calls`); trùng suite thì không chạy lại.
- Input LLM được chấm cùng đường với test thuật toán; không có Expected thì không bao giờ là AC.

**A4. Thực nghiệm dùng model nào? Có dùng DeepSeek-Coder hoặc Llama như đề cương không?**
- Client hỗ trợ model mã nguồn mở qua Ollama (mặc định `deepseek-coder:6.7b`).
- Thực nghiệm chạy chế độ replay; nguồn câu trả lời được khai báo trong [`thuc_nghiem.md`](thuc_nghiem.md) và
  `harness.json`. Trả lời đúng như đã khai báo; nếu chưa có lượt live với model mã nguồn mở thì nói đó là việc chưa
  làm (CN3 trong [`doi_chieu_de_cuong.md`](doi_chieu_de_cuong.md)).

**A5. LLM không tất định, làm sao tái lập kết quả?**
- Cache khóa `sha256(model | system | prompt | temperature)`; chế độ `replay` chỉ đọc cache; `harness.json` ghi argv,
  `git_head`, model. Prompt thích nghi: thiếu câu trả lời lượt k thì dừng mục tiêu, không sinh prompt sai.

### B. Lý thuyết

**B1. "Định lý hội tụ của hàm mục tiêu" là gì, chứng minh thế nào?**
- Hai hàm mục tiêu: f_B(T) = số phía nhánh đã phủ (tính trên profile tích lũy), f_Π(T) = số điểm biên đã chạm (đếm,
  không phải tỷ lệ). Test chỉ được thêm ⇒ f không giảm (Bổ đề 3.2); f nguyên và bị chặn ⇒ chỉ tăng ngặt hữu hạn
  lần rồi đứng yên (Mệnh đề 3.3); vòng lặp dừng sau ≤ K(2M+1)+K_s lượt bất kể LLM trả lời gì (Định lý 3.4).
- **Không** đảm bảo đạt 100% hay tối ưu: tính khả thi của một nhánh không quyết định được (định lý Rice); có nhánh
  không khả thi trên input hợp lệ. Tỷ lệ độ phủ biên có thể giảm (mẫu số tăng); số điểm đã chạm thì không.
- Bằng chứng: [`thuat_toan.md` §3.9](thuat_toan.md).

**B2. Vì sao dựng CFG là O(|V|+|E|)?**
- Một lượt duyệt có cấu trúc trên AST, mỗi câu lệnh thăm một lần, mỗi cạnh tạo một lần. Không tính thời gian parse của
  libclang (phụ thuộc header). `cfg_ms` ghi thời gian dựng từng hàm; số đo theo |V|+|E|: [`thuc_nghiem.md`](thuc_nghiem.md)
  nếu đã đo, chưa đo thì nói chưa đo.

**B3. O(T_exec · N_iter) cụ thể là gì?**
- N_iter = số lượt hỏi, bị chặn bởi cấu hình; mỗi lượt ≤ 3 input (spec ≤ 5), mỗi lần chạy có timeout, cộng một lần đo
  lại. T_exec gồm cả độ trễ LLM. Chi phí đo độ phủ tăng theo số profile tích lũy ([`thuat_toan.md` §3.8](thuat_toan.md)).

**B4. Lát cắt có làm mất thông tin LLM cần không?**
- Lát cắt ngược giữ phụ thuộc dữ liệu và điều khiển (kể cả qua cạnh back của vòng lặp), nối liên thủ tục tới `main`;
  bảo thủ — có thể thừa dòng. Hạn chế: theo tên biến, không theo con trỏ/alias, không phân biệt ngữ cảnh gọi. Lỗi
  hoặc lát cắt rỗng thì lùi về cả hàm + `main`.

**B5. Độ phủ biên khác BVA thế nào?**
- BVA chọn input ở biên **miền input** (hộp đen theo ràng buộc); độ phủ biên đo **bên trong** chương trình xem mỗi phép
  so sánh đã từng có hai vế bằng nhau, mỗi phép chia đã từng có số chia 0 chưa (hộp trắng, cài đo mã nguồn).
- Hạn chế đã đo: p012 — suite đã chạm biên cả 4 điểm mà không lộ lỗi.

### C. Phát hiện lỗi

**C1. Vì sao cần hai bản build?**
- `g++ -O2` như Codeforces quyết định verdict; ASan/UBSan làm chương trình chậm đáng kể (chú thích trong mã ước khoảng
  2–3 lần) nên phán TLE trên bản đó sẽ báo oan; báo cáo sanitizer cần `-g`, `-O1`; coverage nguồn cần clang; hai bản in
  khác nhau là dấu hiệu UB.

**C2. Không có đáp án thì oracle ở đâu? Oracle sai thì sao?**
- Chế độ `auto`: LLM viết brute **từ đề** (không xem mã bài nộp), phải qua mọi sample, có cặp brute đối chiếu chéo.
  Không verify được → test sinh ra mang `no_expected` (JE), không bao giờ AC. Độ chính xác đo riêng bằng
  `scripts/oracle_accuracy.py`.

**C3. Thực nghiệm dùng `reference.cpp` có phải "ăn gian"?**
- Mọi cấu hình dùng **cùng** oracle tham chiếu để chỉ đo chất lượng sinh test. Chế độ sản phẩm `auto` không bao giờ đọc
  `reference.cpp` — test `test_p001_logic_auto_oracle_sbfl` theo dõi mọi lần đọc file để khẳng định.

**C4. SBFL chỉ đúng dòng lỗi đến đâu?**
- Là bằng chứng thống kê; đồng hạng phổ biến ở mức dòng → hệ thống công bố kích thước nhóm hòa, phá hòa ưu tiên dòng
  điều kiện; chỉ số báo cả hạng tốt nhất và xấu nhất. Có báo cáo sanitizer thì dùng vị trí sanitizer. Số liệu hit@k,
  EXAM: [`thuc_nghiem.md`](thuc_nghiem.md).

**C5. TLE phát hiện thế nào? Giới hạn thời gian bao nhiêu?**
- Bản contest với TL cố định 2 s cho mọi bài (hạn chế: không đọc TL từ đề); mục tiêu `perf`; độ phức tạp thực nghiệm
  (hồi quy log-log, ngoại suy); dòng nóng sau khi thu nhỏ input. MLE không được phân biệt riêng.

### D. Hệ thống và an toàn

**D1. Docker cô lập những gì?**
- `--network=none`, RAM 512 MB, 1 CPU, 128 tiến trình, bỏ mọi capability, `no-new-privileges`, `/tmp` không thực thi
  được, chỉ gắn thư mục làm việc của lượt chạy, TL áp trong container. Không cấu hình thêm hồ sơ seccomp/AppArmor
  riêng ngoài mặc định của Docker.
- Ngoài Docker: bài nộp Python và oracle Python dự phòng chạy trên máy chủ (không cô lập); không có Docker thì mọi thứ
  chạy local — chỉ dành cho mã tin cậy.

**D2. Đường Docker đã được kiểm thử chưa?**
- Trung thực: môi trường phát triển không có daemon; `entrypoint.sh` được test bằng cách chạy trực tiếp trên máy; thực
  nghiệm chạy local. Đã/chưa diễn tập trên máy có Docker — nói đúng tình trạng thật.

**D3. Đề cương có "logic backend", hệ thống có làm không?**
- Không. Phạm vi thu hẹp về chương trình stdin/stdout vì oracle, validator và bộ sinh đều dựa trên đặc tả input của đề.
  Hướng mở rộng: driver chuyển lời gọi API/hàm backend về stdin/stdout (sai khác D5).

**D4. Có hỗ trợ Python không?**
- Chế độ rút gọn: chạy trên máy chủ, không sanitizer, không coverage, không vòng LLM, không đo độ phức tạp.

### E. Thực nghiệm

**E1. Lỗi do chính em cài vào benchmark — có thiên lệch không?**
- Có rủi ro (đe dọa tính hợp lệ nội tại). Giảm bớt bằng: nhiều loại lỗi (logic, bộ nhớ, UB, TLE), metadata lỗi công
  khai trong `bug.yaml` và được test tự động kiểm chứng (`tests/test_benchmarks.py`), mutation score với các toán tử
  đột biến thông dụng (ROR, AOR, COR, UOI, CRP, SDL) như một thước đo độc lập, báo cáo theo từng benchmark.

**E2. 24 bài có đủ để kết luận?**
- Đủ cho so sánh cặp có kiểm soát trong phạm vi đồ án; kết luận giới hạn ở loại bài này; cấu hình ngẫu nhiên báo
  mean ± std qua 5 seed. Mở rộng benchmark là hướng phát triển.

**E3. `deep_branch` định nghĩa thế nào? "Tỷ lệ kích hoạt đường dẫn sâu" đo ra sao?**
- Nhãn do tác giả gán (lỗi chỉ lộ sau điều kiện lồng nhau / tổ hợp hiếm / chuỗi gọi sâu); chỉ số là tỷ lệ phát hiện
  trên nhóm này — một chỉ số thay thế, chưa phải phép đo đường dẫn tự động (PP4).

**E4. Có so sánh với KLEE, AFL, EvoSuite?**
- Không so sánh trực tiếp (khác ngôn ngữ / thiết lập: chương trình thi đấu stdin/stdout có đặc tả input). Mốc so sánh
  là R và T; các công cụ trên được trình bày như công trình liên quan.

**E5. Một lượt chạy tốn bao lâu, bao nhiêu lời gọi LLM?**
- Lấy từ "Tổng quan dữ liệu" và "Chi phí LLM" của `summary.md` / [`thuc_nghiem.md`](thuc_nghiem.md); cận lý thuyết 52
  lời gọi với cấu hình mặc định.

### F. Đóng góp

**F1. Khác gì các công trình sinh test bằng LLM đã có?**
- Không khẳng định "lần đầu". Điểm riêng của đồ án trong bối cảnh chương trình thi đấu: LLM là bộ bù khoảng trống với
  nhiều loại mục tiêu đo được (nhánh, biên, hiệu năng, đặc tả), độ phủ biên bằng cài đo, ngữ cảnh là lát cắt liên thủ
  tục, phát hiện hai lớp với hai bản build, định vị dòng, oracle không cần đáp án, harness tái lập.

---

## 6. Không nên khẳng định

- "Hệ thống phát hiện mọi lỗi" / "đạt 100% độ phủ" / "hội tụ tới tối ưu".
- "Đã kiểm thử trên Docker thật" — trừ khi đã diễn tập thành công.
- "Thực nghiệm dùng DeepSeek-Coder/Llama" — trừ khi đúng như khai báo trong [`thuc_nghiem.md`](thuc_nghiem.md).
- Bất kỳ con số nào không có trong [`thuc_nghiem.md`](thuc_nghiem.md).
- "LLM là thành phần sinh test chính" — sai với thiết kế.
