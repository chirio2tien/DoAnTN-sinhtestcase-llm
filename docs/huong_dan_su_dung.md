# Hướng dẫn cài đặt và sử dụng

Tài liệu hướng dẫn cài đặt (Linux, Windows), dựng sandbox Docker, cấu hình biến môi trường, chạy một benchmark, dùng
giao diện web và hỏi đáp, chạy thực nghiệm (kể cả quy trình replay LLM, DeepSeek live, model mã nguồn mở qua
Ollama) và xử lý sự cố. Kiến trúc và lý do thiết kế: [`kien_truc.md`](kien_truc.md).

Mục lục

1. [Yêu cầu](#1-yêu-cầu)
2. [Cài đặt trên Linux](#2-cài-đặt-trên-linux)
3. [Cài đặt trên Windows](#3-cài-đặt-trên-windows)
4. [Dựng image sandbox Docker](#4-dựng-image-sandbox-docker)
5. [Biến môi trường](#5-biến-môi-trường)
6. [Chạy một benchmark](#6-chạy-một-benchmark)
7. [Giao diện web](#7-giao-diện-web)
8. [Hỏi đáp về bài nộp](#8-hỏi-đáp-về-bài-nộp)
9. [Chạy thực nghiệm](#9-chạy-thực-nghiệm)
10. [Kiểm thử tự động của dự án](#10-kiểm-thử-tự-động-của-dự-án)
11. [Xử lý sự cố](#11-xử-lý-sự-cố)

---

## 1. Yêu cầu

| Thành phần | Bắt buộc? | Ghi chú |
|---|---|---|
| Python ≥ 3.10 | có | Mã dùng cú pháp kiểu `dict \| None`; dự án được phát triển trên 3.11 |
| Gói Python trong `requirements.txt` | có | `openai`, `python-dotenv`, `pyyaml`, `pandas`, `libclang` (≥ 16, kèm thư viện native), `matplotlib` |
| Docker (Docker Engine trên Linux, Docker Desktop trên Windows) | khuyến nghị | Sandbox cô lập để chạy mã không tin cậy; trong image đã có g++, clang-14, llvm-14 |
| `g++`, `clang++`, `llvm-profdata`, `llvm-cov`, `llvm-symbolizer` trên máy | khi chạy **không** Docker | Harness thực nghiệm mặc định chạy local; `scripts/mutation_experiment.py` luôn cần `g++` local |
| Khóa API LLM hoặc Ollama | không | Thiếu LLM: pipeline vẫn chạy (oracle registry/degraded, giải thích và hỏi đáp offline, không có vòng LLM) |

> Phân tích tĩnh dùng libclang trên **máy chủ** (không trong Docker) — kể cả khi chạy bằng Docker. libclang cần tìm thấy
> header chuẩn C++; xem mục 11 nếu log báo `[regex]`.

---

## 2. Cài đặt trên Linux

Ví dụ trên Ubuntu 22.04/24.04:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git g++ clang llvm
# Docker Engine: làm theo https://docs.docker.com/engine/install/ubuntu/ rồi cho user chạy docker không cần sudo:
sudo usermod -aG docker "$USER"     # đăng xuất / đăng nhập lại để có hiệu lực

git clone <địa-chỉ-repo> DoAnTN-sinhtestcase-llm
cd DoAnTN-sinhtestcase-llm
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                 # sửa .env theo mục 5
```

Kiểm tra công cụ local (cần khi chạy không Docker):

```bash
g++ --version && clang++ --version && llvm-profdata --version && llvm-cov --version
python -c "import clang.cindex as ci; ci.Index.create(); print('libclang OK')"
```

Lưu ý:

- `llvm-cov` / `llvm-profdata` phải có tên **không kèm số phiên bản** trong `PATH` (gói `llvm` của Ubuntu tạo sẵn).
  Nếu chỉ có `llvm-cov-14`… thì tạo liên kết như `docker/Dockerfile` đã làm
  (`sudo ln -s /usr/bin/llvm-cov-14 /usr/local/bin/llvm-cov`, tương tự cho `llvm-profdata`).
- Hãy luôn kích hoạt virtualenv: đường dự phòng chạy Python (bài nộp Python, oracle Python) gọi lệnh `python`, lệnh
  này có trong venv nhưng có thể không có trên Ubuntu gốc (khi đó cài `python-is-python3`).

---

## 3. Cài đặt trên Windows

1. Cài **Python 3.11** (python.org, tích "Add python.exe to PATH") và **Git**.
2. Cài **Docker Desktop** (backend WSL 2) và mở nó lên trước khi chạy pipeline.
3. PowerShell:

```powershell
git clone <địa-chỉ-repo> DoAnTN-sinhtestcase-llm
cd DoAnTN-sinhtestcase-llm
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1          # bị chặn: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
Copy-Item .env.example .env           # sửa .env theo mục 5
.\scripts\build_sandbox.ps1           # dựng image + smoke test (mục 4)
python scripts\docker_status.py
```

Trên Windows hãy giữ `DOANTN_USE_DOCKER=1` (thường không có sẵn g++/llvm-cov local). Đặt biến môi trường cho phiên
PowerShell hiện tại bằng `$env:TEN_BIEN="giá trị"`.

Khuyến nghị cho máy Windows dùng để chạy thực nghiệm hoặc cần phân tích tĩnh đầy đủ: cài **WSL 2 (Ubuntu)** và làm
theo mục 2 bên trong WSL. Lý do: libclang trên Windows có thể không tìm thấy header chuẩn C++ (đặc biệt
`<bits/stdc++.h>` là header riêng của GCC) → phân tích tĩnh rơi về regex và không đo được độ phủ biên; harness thực
nghiệm và mutation cũng cần g++/llvm local.

---

## 4. Dựng image sandbox Docker

```bash
docker build -t doantn-sandbox docker/
# hoặc: docker compose -f docker/docker-compose.yml build
# Windows: .\scripts\build_sandbox.ps1   (build + smoke test biên dịch/chạy một chương trình mẫu)

docker run --rm doantn-sandbox version     # in phiên bản clang++, llvm-cov, python3
python scripts/docker_status.py            # daemon_up, image_present, active
```

`scripts/docker_status.py` tự build image nếu daemon đang chạy mà chưa có image. Tên image đổi được bằng
`DOANTN_SANDBOX_IMAGE`. **Sau khi `docker/entrypoint.sh` thay đổi (vd khi cập nhật repo), phải build lại image** — image
cũ thiếu các lệnh mới (`run-py`, `coverage-json`, `run-prof`, `lcov`). Chi tiết lệnh của container:
[`docker/README.md`](../docker/README.md).

---

## 5. Biến môi trường

`.env` ở gốc repo được nạp bởi `scripts/run_one.py`, `scripts/serve_web.py` và `scripts/run_experiments.py`
(python-dotenv, **không** ghi đè biến đã đặt trong shell). Các script khác (`docker_status.py`, `llm_pending.py`,
`oracle_accuracy.py`, `mutation_experiment.py`, `dump_cfg.py`) **không** đọc `.env` — đặt biến trong shell nếu cần.

Giá trị mặc định dưới đây lấy từ mã (`os.environ.get(...)`):

**Pipeline** (`src/orchestrator.py`, `src/generator/llm_branch.py`)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `DOANTN_ORACLE` | `auto` | `reference` → oracle là `reference.cpp` của thư mục benchmark (phải qua sample, không đạt thì tự về `auto`). Giá trị khác = `auto` |
| `DOANTN_GEN_MODE` | `traditional` | `random` → chỉ sinh ngẫu nhiên (mốc thực nghiệm). Giá trị khác = `traditional` (BVA + special + adversarial + random) |
| `DOANTN_SEED` | `0` | Seed bộ sinh random/guided (tái lập) |
| `DOANTN_ASAN` | `1` | Chỉ `1`, `true`, `True` là bật bản sanitizer (ASan + UBSan + coverage); giá trị khác = tắt lớp sanitizer |
| `DOANTN_COV` | `1` | Bản coverage khi tắt ASan (`1`/`true`/`True` = bật). Khi `DOANTN_ASAN` bật thì luôn có coverage |
| `DOANTN_LLM_BRANCH` | `1` | `0`/`false`/`False` → tắt vòng LLM bù khoảng trống (chạy vòng guided thay thế) |
| `DOANTN_LLM_OBJECTIVES` | `all` | Loại mục tiêu LLM: `all` hoặc tập con của `branch, boundary, perf, spec`, ngăn bằng `,` hoặc `+`. Tên lạ → lỗi `ValueError` |
| `DOANTN_KMAX` | `3` | Số lượt hỏi LLM tối đa cho mỗi mục tiêu |
| `DOANTN_SPEC_K` | `1` | Số lượt cho mục tiêu `spec` (hộp đen) |
| `DOANTN_COMPLEXITY` | `1` | `0`/`false`/`False` → bỏ đo độ phức tạp thực nghiệm (nhanh hơn) |
| `DOANTN_REPORT_DIR` | `<repo>/experiments/results` | Thư mục ghi `<benchmark>_last.json/.md`. Nên dùng đường dẫn tuyệt đối |

**Sandbox** (`src/sandbox/runner.py` — đọc **một lần khi import**, phải đặt trước khi chạy script)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `DOANTN_USE_DOCKER` | `1` | `0`/`false`/`False` → không dùng Docker, chạy bằng trình biên dịch local (không cô lập) |
| `DOANTN_SANDBOX_IMAGE` | `doantn-sandbox` | Tên image |
| `DOANTN_MEMORY` | `512m` | `docker run --memory` |
| `DOANTN_CPUS` | `1` | `docker run --cpus` |
| `DOANTN_PIDS` | `128` | `docker run --pids-limit` |
| `DOANTN_DOCKER_COMPILE_TIMEOUT` | `90` | Giây tối đa cho một lần biên dịch trong Docker |
| `DOANTN_BV_OUT` | — | Nội bộ: sandbox tự đặt cho bản đo biên. **Không** tự đặt |

**LLM** (`src/llm/client.py`)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `DEEPSEEK_API_KEY` | trống | Có giá trị → provider DeepSeek (ưu tiên cao nhất) |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | Endpoint DeepSeek |
| `OPENAI_API_KEY` | trống | Provider OpenAI-compatible (ưu tiên thứ hai) |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Endpoint OpenAI-compatible |
| `DOANTN_LLM_BASE_URL` | trống | Provider Ollama/model local (ưu tiên thứ ba), vd `http://localhost:11434/v1`; không cần khóa |
| `DOANTN_MODEL` | `deepseek-chat` / `gpt-4o-mini` / `deepseek-coder:6.7b` theo provider; replay không có provider: `deepseek-chat` | Tên model — **nằm trong khóa cache** |
| `DOANTN_LLM_MODE` | `live` | `live` (cache trước, trượt thì gọi API), `replay` (chỉ cache, trượt → `pending.jsonl`), `off`. Giá trị khác → `ValueError` |
| `DOANTN_LLM_CACHE` | `<repo>/.cache/llm` | Thư mục cache câu trả lời. **Dùng đường dẫn tuyệt đối** (worker thực nghiệm chạy với thư mục hiện hành là thư mục tạm) |
| `DOANTN_LLM_PURPOSES` | trống (= mọi mục đích) | Chỉ cho phép các mục đích liệt kê gọi LLM: `llm_branch`, `brute`, `checker`, `explain`, `scorer`, `qa`, `translate` |

Ví dụ đặt biến cho một lệnh:

```bash
DOANTN_LLM_MODE=off DOANTN_USE_DOCKER=0 python scripts/run_one.py benchmarks/p001_example      # Linux
```

```powershell
$env:DOANTN_LLM_MODE="off"; python scripts\run_one.py benchmarks\p001_example                   # PowerShell
```

---

## 6. Chạy một benchmark

Mỗi benchmark trong `benchmarks/p001..p024` gồm: `problem.md` (đề + sample), `constraints.yaml` (schema input cho bộ
sinh và validator), `buggy.cpp` (bài nộp có lỗi cài sẵn), `reference.cpp` (lời giải đúng — chỉ đọc khi
`DOANTN_ORACLE=reference`), `bug.yaml` (loại lỗi, dòng lỗi — dùng cho thực nghiệm), `bug_info.md`.

```bash
# Không cần LLM, chạy bằng Docker
DOANTN_LLM_MODE=off python scripts/run_one.py benchmarks/p001_example

# Oracle là bản cài đặt tham chiếu (kiểm thử đối chứng), bài có lỗi bộ nhớ
DOANTN_ORACLE=reference python scripts/run_one.py benchmarks/p013_firstdrop

# Có LLM (DEEPSEEK_API_KEY trong .env): vòng LLM bù khoảng trống, chỉ hai loại mục tiêu, K_max = 2
DOANTN_LLM_OBJECTIVES=branch,boundary DOANTN_KMAX=2 python scripts/run_one.py benchmarks/p005_bear

# Người dùng "xin gợi ý": mở gợi ý và đáp án (nếu oracle đã verify)
python scripts/run_one.py benchmarks/p001_example --hint
```

**Đọc kết quả.** Console in nhật ký từng giai đoạn dạng `[giai đoạn] thông điệp` — `ingest` (cấu hình thực tế),
`static` (backend `libclang`/`regex`), `generator` (số test nhỏ/lớn/bị loại; tóm tắt vòng LLM theo loại mục tiêu),
`solver` (trạng thái oracle), `sandbox`, `boundary` (độ phủ biên sau suite → cuối), `localize` (dòng nghi lỗi),
`complexity`, `judge` (lỗi đầu tiên, verdict), `explainer`, `answer_gate`, `scorer`, `report` — và cuối cùng một JSON
tóm tắt. Báo cáo đầy đủ:

- `experiments/results/<benchmark>_last.json` — cấu trúc ở [`kien_truc.md` mục 11](kien_truc.md#11-cấu-trúc-json-kết-quả);
- `experiments/results/<benchmark>_last.md` — báo cáo đọc được: verdict, độ phủ nhánh/biên, **bảng lỗi kèm dòng và
  input tái hiện**, sanitizer, SBFL top-5, độ phức tạp, độ trễ phát hiện, chi phí LLM.

(Lượt CE ghi `ce_last.json/.md`. Đổi thư mục bằng `DOANTN_REPORT_DIR`. `experiments/results/` nằm trong `.gitignore`.)

Xem AST/CFG của một file (phục vụ hình vẽ cho báo cáo):

```bash
python scripts/dump_cfg.py benchmarks/p005_bear/buggy.cpp                 # tóm tắt |V|, |E|, McCabe, độ sâu lặp
python scripts/dump_cfg.py benchmarks/p005_bear/buggy.cpp --json          # toàn bộ kết quả phân tích
python scripts/dump_cfg.py benchmarks/p005_bear/buggy.cpp --dot --function main > cfg.dot
dot -Tpng cfg.dot -o cfg.png                                               # cần Graphviz
```

Thêm benchmark mới: sao chép một thư mục `pXXX_*`, thay `problem.md`, `constraints.yaml`, `buggy.cpp`, `reference.cpp`,
`bug.yaml`, `bug_info.md`. Cú pháp `constraints.yaml` (kiểu trường, `relations`, `small_budget`/`large_budget`):
[`test_generation.md`](test_generation.md).

> Lưu ý: không viết comment gợi ý lỗi trong `buggy.cpp` (vd. `// Bug: ...`). Mã nguồn được đưa vào prompt
> của LLM, nên comment như vậy làm lộ đáp án và làm sai lệch thực nghiệm. Nếu cần ghi chú, đặt trong `bug_info.md`.

---

## 7. Giao diện web

```bash
python scripts/serve_web.py          # http://127.0.0.1:8765/
python scripts/serve_web.py 8800     # cổng khác
```

Server chỉ nghe `127.0.0.1` (dùng một người, không xác thực). Quy trình trên giao diện:

1. **[01] ĐỀ BÀI CODEFORCES** — nhập URL đề rồi bấm **TẢI ĐỀ**. Codeforces chặn/đổi HTML → mở "Không tải được? Dán tay
   đề bài + sample tại đây", dán đề (có `Input:`/`Output:` của sample) rồi bấm **ÁP DỤNG ĐỀ DÁN**. Nút **TIẾNG VIỆT**
   dịch đề (LLM nếu có, không thì dịch vụ MyMemory). **Kiểm tra ô `constraints.yaml`**: đây là schema mà bộ sinh test
   và validator dùng; trích tự động từ đề có thể thiếu — sửa tay nếu cần.
2. **[02] CODE NGƯỜI DÙNG** — chọn C++ hoặc PYTHON, dán bài nộp. Tùy chọn: mở "Code tham chiếu (tuỳ chọn)" và dán một
   lời giải đúng → oracle chế độ tham chiếu cho lượt chạy này (phải khớp sample). Bấm **NỘP BÀI // ICPC JUDGE**.
3. **[03] PIPELINE** — nhật ký các giai đoạn (phát lại từ `result.stages` sau khi `/api/run` trả kết quả, không phải
   luồng trực tiếp), đồng hồ độ phủ, CFG 3D của chương trình (từ `result.cfg_graph` của libclang; nút xanh = đã
   chạy, đỏ = chưa chạy theo coverage gộp). Kéo để xoay, lăn để zoom, bấm một nút để xem chi tiết. Không có CFG
   (thiếu libclang, bài Python) → bố cục dự phòng "1 nút = 1 test".
4. **[04] ICPC JUDGE** — verdict, bảng protocol từng test (bấm một dòng để xem input/output/Expected), scorecard, danh
   sách lỗi kèm dòng, khung khóa đáp án với nút **CẦN GỢI Ý**, và khung hỏi đáp (mục 8).

Một lượt chạy C++ đầy đủ cần Docker đang chạy với image `doantn-sandbox` (hoặc trình biên dịch local khi
`DOANTN_USE_DOCKER=0`). Không chạy hai lượt cùng lúc (xem [`kien_truc.md` mục 14](kien_truc.md#14-giới-hạn-đã-biết)).

---

## 8. Hỏi đáp về bài nộp

Sau khi chạy xong một lượt trên web, gõ câu hỏi vào khung hỏi đáp, ví dụ:

- "Tại sao sai?" / "lỗi ở đâu?" → ý định `why_wrong`: phản ví dụ nhỏ nhất, output của bạn và Expected, dòng sanitizer,
  các dòng SBFL nghi ngờ nhất.
- "Luồng hàm main chạy như thế nào?" / "nhánh nào chưa chạy?" → `explain_flow`: luồng điều khiển và phía nhánh chưa
  từng chạy (từ coverage thật).
- "Tối ưu được không?" / "vì sao TLE?" → `optimize`: độ phức tạp đo thực nghiệm, độ sâu vòng lặp, dòng nóng.
- Nhắc vị trí cụ thể: "dòng 12", "line 10-14", "dòng 10 đến 14", hoặc tên một hàm có trong code.

Câu trả lời chỉ dựa trên bằng chứng của lượt chạy (mở "bằng chứng (JSON)" để xem), có các chip "dòng N". Khi đáp án
còn khóa, hệ thống không đưa chương trình hoàn chỉnh. Không có LLM → câu trả lời tất định ghép từ bằng chứng.

Gọi API trực tiếp (`run_id` lấy từ phản hồi của `/api/run`; server giữ 20 lượt gần nhất trong RAM):

```bash
curl -s -X POST http://127.0.0.1:8765/api/ask -H "Content-Type: application/json" \
  -d '{"run_id": "<run_id>", "question": "Tại sao sai ở dòng 8?", "history": []}'
```

Hỏi đáp trên báo cáo của một lượt chạy CLI (dùng trực tiếp hàm `answer`):

```bash
python - <<'EOF'
import json, sys
sys.path.insert(0, ".")
from src.explainer.qa import answer
run = json.load(open("experiments/results/p001_example_last.json", encoding="utf-8"))
src = open("benchmarks/p001_example/buggy.cpp", encoding="utf-8").read()
reply = answer("Tại sao sai?", run, src)
print(reply["intent"], reply["llm"])
print(reply["answer"])
EOF
```

---

## 9. Chạy thực nghiệm

Định nghĩa cấu hình (R, T, TL, RL), chỉ số và quy ước tổng hợp: [`experiments/README.md`](../experiments/README.md).
Harness mặc định chạy **local** (`DOANTN_USE_DOCKER=0`, cần g++/clang++/llvm/libclang trên máy — khuyến nghị Linux hoặc
WSL), `--jobs 2`, `--llm-mode replay`; mỗi lượt là một tiến trình con, các biến cấu hình pipeline (`DOANTN_ORACLE=reference`,
`DOANTN_GEN_MODE`, `DOANTN_ASAN`…) được worker đặt lại cho từng lượt, không lấy từ shell/`.env`.

### 9.1. Lệnh cơ bản

```bash
# Thử nhanh trên một bài, không cần LLM
python scripts/run_experiments.py --benchmarks p001_example --configs R T --seeds 0 --out experiments/results/thu
python scripts/summarize_experiments.py experiments/results/thu

# Lưới đầy đủ + mutation + tổng hợp
python scripts/run_experiments.py --out experiments/results/full
python scripts/mutation_experiment.py --out experiments/results/full          # cần g++ local; --max 50 mutant/bài
python scripts/summarize_experiments.py experiments/results/full              # → summary.md + charts/*.png

# Quét K_max; ablation theo loại mục tiêu
python scripts/run_experiments.py --configs TL --kmax 1 2 3 5 --out experiments/results/full
python scripts/run_experiments.py --configs T TL --objectives branch boundary perf spec all --out experiments/results/full

# Độ chính xác oracle auto (brute do LLM viết) so với reference.cpp trên một bài
python scripts/oracle_accuracy.py benchmarks/p001_example
```

Lượt đã có kết quả được bỏ qua (chạy tiếp được sau khi ngắt). Tùy chọn khác: `--docker`, `--timeout` (giây/lượt, mặc
định 600), `--retry-errors`, `--retry-llm-missing`. Phát hiện TLE nhạy với tải CPU: đừng đặt `--jobs` lớn hơn số nhân / 2
và đừng chạy việc nặng khác cùng lúc.

### 9.2. Quy trình replay (không cần mạng khi chạy lưới)

```bash
export DOANTN_MODEL=deepseek-chat                       # tên model THẬT sẽ trả lời (nằm trong khóa cache)
export DOANTN_LLM_CACHE="$PWD/.cache/llm"               # tuyệt đối; llm_pending.py không đọc .env
rm -f "$DOANTN_LLM_CACHE/pending.jsonl"                 # chỉ giữ prompt của vòng này

python scripts/run_experiments.py --out experiments/results/full            # mặc định --llm-mode replay
python scripts/llm_pending.py list
python scripts/llm_pending.py export pending.jsonl
#   → điền "text" (câu trả lời) và "tokens" (số nguyên ≥ 0, tổng token API báo) cho từng dòng, giữ nguyên "key"
python scripts/llm_pending.py import pending.jsonl     # dòng thiếu/sai "tokens" bị từ chối (mã thoát 1)
rm pending.jsonl
python scripts/run_experiments.py --out experiments/results/full --retry-llm-missing
# lặp export → trả lời → import → --retry-llm-missing tới khi runner không còn báo lượt thiếu câu trả lời
```

Vì sao phải lặp: vòng LLM là vòng thích nghi — prompt lượt k chứa các input đã thử ở lượt k−1, và loại mục tiêu sau
phụ thuộc input của loại trước, nên prompt mới chỉ xuất hiện sau khi lượt trước có câu trả lời. Câu trả lời cho mục
tiêu `perf` nên là một khối ```` ```gen ```` chứa chương trình Python in ra input (tối đa 2 khối `gen` mỗi lượt được
chạy; khối ```` ```input ```` viết tay cũng được nhận).

### 9.3. Chạy live với DeepSeek

```bash
# .env: DEEPSEEK_API_KEY=sk-...   (DOANTN_MODEL=deepseek-chat)
python scripts/run_experiments.py --llm-mode live --out experiments/results/full
```

Chế độ live đọc cache trước, trượt mới gọi API rồi ghi cache. Chép thư mục cache sang máy khác và chạy lại bằng
`--llm-mode replay` (cùng `DOANTN_MODEL`) sẽ cho đúng các câu trả lời đó — kết quả tái lập được.

### 9.4. Chạy live với model mã nguồn mở qua Ollama

```bash
# Cài Ollama (https://ollama.com), tải model và chạy server (API mặc định ở cổng 11434)
ollama pull deepseek-coder:6.7b          # hoặc một model Llama, vd: ollama pull llama3.1:8b
ollama serve                             # nếu Ollama chưa chạy nền

# Để TRỐNG DEEPSEEK_API_KEY và OPENAI_API_KEY (chúng được ưu tiên hơn DOANTN_LLM_BASE_URL)
export DOANTN_LLM_BASE_URL=http://localhost:11434/v1
export DOANTN_MODEL=deepseek-coder:6.7b                          # ghi đúng tên vào cache và harness.json
export DOANTN_LLM_CACHE="$PWD/.cache/llm-ollama"                 # tùy chọn: cache riêng cho model này (tuyệt đối)

python scripts/run_experiments.py --configs T TL --llm-mode live --jobs 1 --out experiments/results/ollama
python scripts/summarize_experiments.py experiments/results/ollama
```

Gợi ý `--jobs 1` (hoặc chạy Ollama trên máy/GPU khác): suy luận model local dùng chung CPU với các chương trình đang bị
đo thời gian, có thể gây TLE giả. Thử nhanh trước bằng một bài: `python scripts/run_one.py benchmarks/p005_bear`.

### 9.5. Kết quả

Mỗi thư mục kết quả có `runs/*.json`, `logs/*.log`, `runs.csv`, `harness.json` (argv, git HEAD, model, thời điểm),
`mutation.csv`, `summary.md`, `charts/*.png`. Khi báo cáo phải ghi rõ model nào đã sinh các câu trả lời trong cache
(xem `experiments/README.md` mục 6).

> Số liệu thực nghiệm chính thức của đồ án: [`docs/thuc_nghiem.md`](thuc_nghiem.md) — *sẽ bổ sung sau khi lưới thực
> nghiệm chạy xong*.

---

## 10. Kiểm thử tự động của dự án

```bash
python -m unittest discover -s tests -v
```

Các test tích hợp chạy pipeline thật ở chế độ local và không gọi LLM thật; test cần trình biên dịch hoặc libclang sẽ tự
bỏ qua (`skipUnless`) khi máy không có.

---

## 11. Xử lý sự cố

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| `docker_status.py`: `"daemon_up": false` | Docker chưa chạy / user không có quyền | Mở Docker Desktop; Linux: `sudo systemctl start docker`, thêm user vào nhóm `docker` |
| `"image_present": false` | Chưa build image | `docker build -t doantn-sandbox docker/` (hoặc chạy lại `docker_status.py`) |
| Verdict CE với `via=no-compiler` | Không có Docker và không có g++/clang++ local | Bật Docker hoặc cài trình biên dịch |
| `Cannot start sandbox` | `docker run` bị từ chối (giới hạn tài nguyên không hỗ trợ, image hỏng…) | Đọc stderr kèm theo; thử `docker run --rm doantn-sandbox version`; chỉnh `DOANTN_MEMORY`/`DOANTN_CPUS`/`DOANTN_PIDS` |
| Lỗi lạ sau khi cập nhật repo (thiếu `run-py`, `coverage-json`…) | Image cũ | Build lại image |
| Log `[static] [regex]`, `boundary.note` "bỏ qua…" | Thiếu libclang hoặc libclang không tìm thấy header (parse lỗi fatal) | `pip install libclang`; cài `clang` (dùng để lấy `-print-resource-dir`); trên Windows dùng WSL |
| `coverage_source = "pass_rate"`, không có `branch_percent` | Chế độ local thiếu `llvm-profdata`/`llvm-cov` (tên không kèm số phiên bản) | Cài `llvm` hoặc tạo liên kết (mục 2), hoặc dùng Docker |
| Mọi test (kể cả chương trình đúng) báo `AddressSanitizer:DEADLYSIGNAL` ngay khi chạy | Kinh nghiệm chung: ASan của clang đời cũ (như clang-14) xung đột với ASLR entropy cao trên kernel Linux mới; container dùng chung kernel của máy chủ | Thử `sudo sysctl vm.mmap_rnd_bits=28` trên máy chủ; hoặc tạm `DOANTN_ASAN=0` (mất lớp sanitizer) |
| `RuntimeError: NO_API_KEY` khi gọi trực tiếp; vòng LLM không chạy (`config.llm_branch=false`) | Không có provider, hoặc `DOANTN_LLM_MODE=off`, hoặc `DOANTN_LLM_PURPOSES` không có `llm_branch` | Kiểm tra `.env`; nhớ thứ tự ưu tiên DeepSeek > OpenAI > `DOANTN_LLM_BASE_URL` |
| `ValueError: DOANTN_LLM_MODE=…` / `DOANTN_LLM_OBJECTIVES: không biết …` | Giá trị biến sai | Dùng `live`/`replay`/`off`; `all` hoặc `branch,boundary,perf,spec` |
| `oracle.verified=false`, nhiều test `no_expected` (JE) | Không có LLM để viết brute, hoặc brute không qua sample | Cấu hình LLM; hoặc dán code tham chiếu (web) / `DOANTN_ORACLE=reference` (benchmark) |
| Lượt TL/RL có `llm_missing` > 0 | Replay thiếu câu trả lời | Quy trình mục 9.2 |
| Cache "biến mất", `llm_pending.py list` báo 0 dù runner báo thiếu | `DOANTN_LLM_CACHE` tương đối hoặc chỉ đặt trong `.env` | Dùng đường dẫn tuyệt đối và đặt trong shell cho cả hai lệnh |
| TLE chập chờn giữa các lần chạy | Máy đang tải nặng (jobs song song, Ollama, việc khác) | Giảm `--jobs`, dừng tác vụ nặng, dùng `--docker` (`--cpus=1` cho mỗi container) |
| Web: "Không tìm thấy run_id" / "Hết phiên — hãy chạy lại pipeline" | Server đã khởi động lại, hoặc quá 20 lượt (hỏi đáp) / 8 phiên (gợi ý) | Chạy lại pipeline |
| Web: "Chưa có API — chạy: python scripts/serve_web.py" | Mở `ui/index.html` trực tiếp thay vì qua server | Chạy server và mở `http://127.0.0.1:8765/` |
| Không tải được đề từ URL | Codeforces chặn bot / đổi HTML | Dán tay đề (mục 7) |
| `OSError: [Errno 98] Address already in use` | Cổng 8765 đang bận | `python scripts/serve_web.py 8800` |
| Bài nộp Python / oracle Python: `FileNotFoundError: 'python'` | Linux không có lệnh `python` | Kích hoạt venv hoặc cài `python-is-python3` |
| Windows: `Activate.ps1 cannot be loaded` | Execution policy | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| Windows: ký tự tiếng Việt lỗi trong console | Code page của console | `chcp 65001` và/hoặc `$env:PYTHONIOENCODING="utf-8"` |

## Phụ lục — Môi trường phát triển với Claude Code + Graft

Repo chỉ giữ cấu hình cho Claude Code (`.claude/`, `CLAUDE.md`); cấu hình của các agent khác đã được gỡ. Để Claude Code
không phải đọc lại mã nhiều lần, repo được nối với Graft (đồ thị ngữ cảnh: mỗi node mô tả một phần hệ thống kèm `file:dòng`):

```bash
npm install -g @nanonets/graft
graft telemetry disable        # tắt gửi dữ liệu ẩn danh
graft build                    # dựng đồ thị vào graft/ (cache cục bộ, đã gitignore; không cần API key)
graft ask "vòng LLM bù khoảng trống" --source   # ví dụ truy vấn
```

Hook trong `.claude/settings.json` tự đồng bộ đồ thị sau mỗi lượt sửa mã; MCP server khai báo trong `.mcp.json`.
