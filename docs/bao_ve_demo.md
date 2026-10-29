# Kịch bản demo bảo vệ và câu hỏi hội đồng

Mục tiêu của buổi demo: cho hội đồng **thấy tận mắt** từng cam kết của đề cương chạy trên mã thật, với lệnh cụ thể và
benchmark cụ thể, rồi trả lời câu hỏi một cách trung thực. Mỗi bước dưới đây ghi: cam kết của đề cương (ID theo
[`doi_chieu_de_cuong.md`](doi_chieu_de_cuong.md)) → lệnh → điều cần chỉ ra → câu nói gợi ý.

> **Trạng thái của kịch bản.** Các lệnh dưới đây đúng với mã nguồn hiện tại. Riêng đường Docker (bước 7) đã chạy trên
> daemon thật ngày 08/10/2026 (Docker 29.6.2, `tests.test_localize.DockerIsolationTests`, xem
> [`doi_chieu_de_cuong.md` MT2.2](doi_chieu_de_cuong.md)). Các bước còn lại, gồm giao diện web mới (bước 8) và bộ đề
> DMOJ (bước 9), **chưa được diễn tập** theo kịch bản này; phần "kỳ vọng" lấy từ điều mà test tự động đã khẳng định.
> Bắt buộc diễn tập toàn bộ trên **chính máy dùng để bảo vệ**, ghi lại thời gian từng bước và kết quả thật; chỗ nào kết
> quả khác kỳ vọng thì sửa lời nói theo kết quả thật.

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
| Tắt mạng thử | Chạy lại bước 2–8 khi ngắt mạng | Mọi bước trừ "tải đề theo URL", "verdict Codeforces" và "LLM live" vẫn chạy |
| Bộ đề DMOJ (nếu demo bước 9) | `pip install dmoj` (Linux, `libseccomp-dev`), `python scripts/make_package.py benchmarks/p001_example` | `packages/p001_example/init.yml` có; web hiện p001 trong **Bộ đề CLB** |

Nếu file `.env` có khóa API mà bước demo không cần LLM, luôn đặt `DOANTN_LLM_MODE=off` trước lệnh (biến đặt trên
dòng lệnh được ưu tiên hơn `.env`).

---

## 2. Bản rút gọn 3 phút

1. **Mở web, bấm Ví dụ mẫu rồi Kiểm tra** (mục 3, bước 8): "Đầu vào chỉ là đề + mã, không cần đáp án." Chỉ verdict sai
   kết quả, input tái hiện `2`, đoán kết quả đúng trước khi xem, dòng 8 trong nhóm nghi ngờ, đồ thị kiểm thử 3D, câu
   trả lời của trợ giảng cho "Vì sao sai?".
2. **Báo cáo p013** đã chạy sẵn (bước 3): lỗi bộ nhớ, ASan chỉ đúng dòng 6 — lớp 1.
3. **Báo cáo p017 replay** (bước 6): suite thuật toán không lộ lỗi; mục tiêu `boundary` của LLM "làm số chia bằng 0"
   lộ lỗi UB — LLM bù đúng khoảng trống mà thuật toán để lại, với số lời gọi có chặn.
4. **Một biểu đồ thực nghiệm** (bước 11): T so với TL.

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
    S7 --> S8["8. Web + tính năng học<br/>p001"]
    S8 --> S9["9. Bộ đề CLB / DMOJ<br/>p001, p017"]
    S9 --> S10["10. Model mã nguồn mở<br/>(tùy chọn)"]
    S10 --> S11["11. Thực nghiệm"]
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
API (hoặc Ollama, bước 10), ghi cache riêng cho demo:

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
python -m unittest tests.test_localize.DockerIsolationTests -v     # test trên container thật, tự bỏ qua khi thiếu daemon/image
python scripts/serve_web.py                     # rồi chạy một lượt ở bước 8; giữ server chạy
docker ps --filter name=doantn- --format '{{.ID}} {{.Names}} {{.Status}}'
docker inspect --format 'network={{json .HostConfig.NetworkMode}} mem={{json .HostConfig.Memory}} pids={{json .HostConfig.PidsLimit}} capdrop={{json .HostConfig.CapDrop}}' <ID>
docker exec <ID> python3 -c "import urllib.request; urllib.request.urlopen('http://example.com', timeout=3)"
```

**Chỉ ra:** hai test của `DockerIsolationTests` qua: `test_session_flags` đọc `docker inspect` của container do
`_start_session` tạo, `test_network_pids_and_memory_limits_hold` chạy một chương trình thăm dò trong sandbox (mạng bị
chặn, số tiến trình con dừng dưới 128, cấp phát dừng trước 512 MB, mã thoát 137 do OOM killer). Container `doantn-…`
còn sống sau lượt chạy web (một container dài hạn cho mỗi thư mục làm việc, bị xóa khi server tắt hoặc khi lượt sau
bắt đầu); `network="none"`, giới hạn bộ nhớ 512 MB = 536870912 byte, `pids=128`, `capdrop=["ALL"]`; lệnh cuối **phải
lỗi** vì không có mạng.

**Nói (trung thực):** "Cờ cô lập đã được kiểm bằng test trên container thật: ngày 08/10/2026, Docker 29.6.2,
`DockerIsolationTests` qua và `run_one.py` trên p001 với `DOANTN_USE_DOCKER=1` cho cùng kết luận như chạy local
([`doi_chieu_de_cuong.md` MT2.2](doi_chieu_de_cuong.md)). Thực nghiệm 432 lượt vẫn chạy local vì benchmark là mã tin
cậy." Câu "vừa rồi chạy trên chính máy này" chỉ nói khi đã diễn tập bước này trên máy bảo vệ.

### Bước 8 — Giao diện web, tính năng học và hỏi đáp (SP2, phần mở rộng)

```bash
DOANTN_LLM_MODE=off python scripts/serve_web.py     # http://127.0.0.1:8765/
```

Trang chạy được khi ngắt mạng: font, three.js và logo nằm trong `ui/vendor/`, `ui/assets/`.

1. **[01] Đề bài:** chọn "Codeforces / dán đề", bấm "Ví dụ mẫu": trang nạp đề 4A Watermelon và code C++ có lỗi (giống
   `benchmarks/p001_example/buggy.cpp`), không cần mạng. Có mạng thì có thể dán
   `https://codeforces.com/problemset/problem/4/A` rồi bấm "Tải đề". Mở "Ràng buộc đầu vào (YAML)" để chỉ schema
   `w` từ 1 tới 100 mà bộ sinh test dùng.
2. **[02] Bài làm:** bấm "Kiểm tra". Chip trạng thái ở header ghi `LLM tắt`; lượt web mặc định không chạy vòng LLM.
3. **[04] Kết quả, thẻ Phản ví dụ:** verdict sai kết quả, input `2`, output của bài là `YES`, ô kết quả đúng bị che.
   Trong khung "Đoán trước khi xem" gõ `NO` rồi bấm "Kiểm tra": trang so dự đoán rồi mới mở kết quả đúng ở mọi thẻ.
4. **Dòng nghi ngờ:** SBFL (Ochiai) xếp dòng 8 trong một nhóm đồng hạng; thẻ hiện cả nhóm, không gọi một dòng là "dòng
   lỗi".
5. **[03] Đồ thị kiểm thử:** CFG 3D của `main`, các test gom cụm theo đường đi (`result.test_paths`). Chỉ cụm có test
   sai và đường đi của nó qua điều kiện `w % 2 == 0`; diễn tập trước để biết test `2` nằm chung cụm với những test nào.
6. **Hiểu lỗi:** bấm câu hỏi gợi ý "Vì sao sai?" → câu trả lời trích phản ví dụ, output của bài, kết quả đúng và các
   dòng SBFL, nhãn `Tự động` (không có LLM thì câu trả lời ghép tất định từ bằng chứng).
7. **Gợi ý:** bấm "Gợi ý 1/4" (Hiểu kết luận); để mở bậc 2 phải viết giả thuyết "Mình nghĩ lỗi là…" ít nhất 15 ký tự.
   Chỉ ra rằng tới bậc 4 vẫn không có code sửa; "Xem lời giải…" chỉ hiện sau bậc 4 và phải qua hộp xác nhận.
8. **Thử input:** nhập `4`, ghi dự đoán `YES`, bấm "Chạy" → hệ thống so output của bài với kết quả đúng.
9. Sửa dòng 8 thành `if (w > 2 && w % 2 == 0)` rồi bấm "Kiểm tra" lại: AC, nút "So sánh lời giải" xuất hiện, thẻ
   Lịch sử nộp so hai lần nộp và nhận xét chỗ sửa có chạm vùng nghi ngờ của lần trước không.
10. Nút "Sinh test khó (LLM)" đang mờ vì `DOANTN_LLM_MODE=off` (tooltip "Máy chủ chưa cấu hình LLM"). Chỉ bấm khi
    server có LLM live hoặc replay đã có cache cho lượt này. Mục "Verdict trên Codeforces" cần mạng tới
    `codeforces.com`; bỏ qua khi demo offline.

**Nói:** "Hệ thống không giải hộ. Kết quả đúng bị che tới khi người học đoán, gợi ý đi từ kết luận tới câu hỏi gợi mở,
còn lời giải chỉ mở sau bậc 4 và một hộp xác nhận. Phản hồi của `/api/run` không chứa mã oracle hay lời giải
(`tests.test_web.RunP001Tests.test_wa_response_hides_oracle_and_ignores_hint`). Trợ giảng chỉ trả lời từ bằng chứng
thực thi; khi đáp án còn khóa thì không được viết lại cả chương trình."

### Bước 9 — Bộ đề CLB chấm bằng DMOJ (phần mở rộng, chỉ Linux)

Cần `pip install dmoj` và `libseccomp-dev` (hướng dẫn: [`huong_dan_su_dung.md` mục 7.7](huong_dan_su_dung.md)).

```bash
python scripts/make_package.py benchmarks/p001_example        # → packages/p001_example + report.json
python scripts/make_package.py benchmarks/p017_water          # validator.py loại input vi phạm a + b ≤ n
python scripts/judge_dmoj.py packages p001_example benchmarks/p001_example/buggy.cpp
python scripts/judge_dmoj.py packages p001_example benchmarks/p001_example/reference.cpp
```

**Chỉ ra:** báo cáo của `make_package.py` (số test, số input bị loại theo ràng buộc / validator / lời giải tham chiếu
lỗi, độ phủ nhánh của lời giải tham chiếu); `judge_dmoj.py` trả verdict từng test, bài có lỗi dừng ở WA với
`first_fail`, lời giải tham chiếu AC. Trên web (tải lại trang sau khi đóng gói để danh sách đề đọc lại kho): chọn
"Bộ đề CLB" → p001 → dán `buggy.cpp` → "Kiểm tra"; thẻ kết luận có dòng verdict DMOJ, phần dưới là phân tích của
pipeline với oracle là `reference.cpp` của gói.

**Nói:** "Gói đề làm việc của Polygon: test do bộ sinh của hệ thống tạo, qua validator theo đề, đáp án lấy từ lời giải
chuẩn. Verdict chính thức do máy chấm DMOJ đưa ra; hệ thống phân tích lỗi đứng sau và không gửi lời giải chuẩn hay file
`.out` xuống trình duyệt." Kỳ vọng WA ở test 2 của gói tí hon `8, 2, 7` có trong
`tests.test_dmoj.DmojJudgeTests` (tự bỏ qua khi thiếu `dmoj-cli`); gói thật có nhiều test hơn nên số thứ tự test sai
khác, nói theo kết quả diễn tập.

### Bước 10 — Model mã nguồn mở qua Ollama (CN3, tùy chọn)

Chỉ làm nếu máy đủ mạnh và đã diễn tập:

```bash
ollama pull deepseek-coder:6.7b
DEEPSEEK_API_KEY= OPENAI_API_KEY= DOANTN_LLM_BASE_URL=http://localhost:11434/v1 DOANTN_MODEL=deepseek-coder:6.7b \
DOANTN_ORACLE=reference DOANTN_LLM_PURPOSES=llm_branch DOANTN_LLM_CACHE="$PWD/.cache/llm-ollama" \
python scripts/run_one.py benchmarks/p017_water
```

`DEEPSEEK_API_KEY`, `OPENAI_API_KEY` phải để trống vì được ưu tiên hơn `DOANTN_LLM_BASE_URL`. Kết quả phụ thuộc model;
trình bày đúng như kết quả thật.

### Bước 11 — Kết quả thực nghiệm (PP3, SP3)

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
| Không có `dmoj-cli` | Bỏ bước 9; danh sách Bộ đề CLB báo "DMOJ chưa chạy" và lượt chấm chỉ còn phần phân tích |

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
  được, chỉ gắn thư mục làm việc của lượt chạy, TL áp trong container.
- Bài nộp và code LLM viết chạy bằng `nobody`: đọc được tệp công khai trong thư mục làm việc nhưng không tạo, sửa được
  gì ở đó (chỉ `/work/out`), không đọc được lời giải chuẩn của gói CLB (`0600`/`0700`). Đợt kiểm thử 29/10/2026 tìm ra
  bản trước chạy chúng bằng root: bài nộp cắm được symlink để máy chủ ghi tệp ra ngoài container và đọc được
  `reference.cpp`; đã sửa, kèm test `tests.test_security.DockerSandboxTests`. Không cấu hình thêm hồ sơ seccomp/AppArmor
  riêng ngoài mặc định của Docker.
- Bài nộp Python/PyPy và oracle Python dự phòng cũng chạy trong container (lệnh `run-python`, `run-py`). Không có
  Docker thì mọi thứ chạy local, không cô lập, chỉ dành cho mã tin cậy.

**D2. Đường Docker đã được kiểm thử chưa?**
- Có, trên daemon thật ngày 08/10/2026 (Docker 29.6.2): `DockerIsolationTests` khẳng định cờ cô lập và giới hạn mạng,
  tiến trình, RAM; `run_one.py` trên p001 với Docker cho cùng kết luận như chạy local (MT2.2 của
  [`doi_chieu_de_cuong.md`](doi_chieu_de_cuong.md)). Thực nghiệm 432 lượt vẫn chạy local. Đã/chưa diễn tập trên máy
  bảo vệ: nói đúng tình trạng thật.

**D3. Đề cương có "logic backend", hệ thống có làm không?**
- Không. Phạm vi thu hẹp về chương trình stdin/stdout vì oracle, validator và bộ sinh đều dựa trên đặc tả input của đề.
  Hướng mở rộng: driver chuyển lời gọi API/hàm backend về stdin/stdout (sai khác D5).

**D4. Có hỗ trợ Python không?**
- Có, cả Python (CPython 3.10, có numpy và sortedcontainers) và PyPy 3 (7.3.9, ≈ Python 3.8), chạy trong Docker.
  Bài Python nhận gần đủ phân tích của C++: CFG từ module `ast`, độ phủ nhánh bằng `sys.settrace`, độ phủ biên, dòng
  crash từ traceback (ví dụ "Python: IndexError ở dòng 5"), SBFL, dòng nóng TLE, độ phức tạp.
- Chưa có: vòng LLM bù khoảng trống (prompt dựng từ libclang), nhánh trong `a if c else b` và `and`/`or`. Đo bằng
  settrace chậm khoảng 10–15 lần, test cần quá 8 s để đo thì bỏ không đo. PyPy trong image cũ hơn PyPy 3.10 của
  Codeforces nên `match`, `math.lcm` không chạy. Chi tiết: [`kien_truc.md`](kien_truc.md) mục 4.4 và 14.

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
- "Đã diễn tập trên máy bảo vệ" hoặc "thực nghiệm chạy trong Docker": test trên container thật đã qua (bước 7), nhưng
  thực nghiệm chạy local và diễn tập trên máy bảo vệ là việc riêng.
- "Thực nghiệm dùng DeepSeek-Coder/Llama" — trừ khi đúng như khai báo trong [`thuc_nghiem.md`](thuc_nghiem.md).
- Bất kỳ con số nào không có trong [`thuc_nghiem.md`](thuc_nghiem.md).
- "LLM là thành phần sinh test chính" — sai với thiết kế.
