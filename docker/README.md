# Docker sandbox (`doantn-sandbox`)

Môi trường cô lập để biên dịch và chạy mã không tin cậy của đồ án: bài nộp (C++, Python, PyPy), brute/checker do LLM
viết, chương trình sinh input của mục tiêu `perf`. Lý do thiết kế: [`docs/kien_truc.md` mục 6 và 8](../docs/kien_truc.md#8-sandbox-docker-cô-lập-và-giới-hạn-tài-nguyên).

## Nội dung image

`Dockerfile`: Ubuntu 24.04 +

- `g++` — bản **contest** `g++ -O2 -std=gnu++17` (như Codeforces): quyết định CE, output, TLE;
- `clang-18`, `llvm-18` — bản **sanitizer/coverage** (ASan + UBSan + `-fprofile-instr-generate -fcoverage-mapping`),
  `llvm-profdata`, `llvm-cov`, `llvm-symbolizer` (liên kết tên không kèm số phiên bản trong `/usr/local/bin`);
- `python3` (3.12) kèm `numpy==2.2.6` và `sortedcontainers==2.4.0` (pip) — chạy bài nộp Python (`run-python python3`)
  và chương trình sinh input do LLM viết (`run-py`);
- `pypy3` (gói apt của Ubuntu 24.04) — bài nộp ngôn ngữ `pypy` (`run-python pypy3`).
  PyPy chỉ có thư viện chuẩn và `sortedcontainers` (thuần Python, chép từ bản cài của CPython); **không có numpy**.
  Phiên bản Python mà PyPy này tương thích có thể cũ hơn PyPy 3.10 của Codeforces; cú pháp mới (vd `match`) cần kiểm
  bằng `docker run --rm --entrypoint pypy3 doantn-sandbox --version`.

Vì sao clang-18: ASan của clang 14–17 crash ngẫu nhiên lúc khởi động (SEGV, cả với chương trình đúng) khi kernel đặt
`vm.mmap_rnd_bits = 32`, mặc định của Ubuntu 24.04. Đo với image cũ (clang-14) trên kernel đặt 32: 25/100 lần chạy
một chương trình đúng bị crash; người dùng đo được khoảng 27%. Crash này làm SBFL mất số đo và có thể chấm RE oan.

Biến môi trường sẵn trong image: `ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:halt_on_error=0`,
`UBSAN_OPTIONS=print_stacktrace=1`, `ASAN_SYMBOLIZER_PATH=/usr/local/bin/llvm-symbolizer`.

## Build

```bash
docker build -t doantn-sandbox docker/
docker compose -f docker/docker-compose.yml build      # tương đương
```

```powershell
.\scripts\build_sandbox.ps1      # Windows: build + smoke test (compile và chạy một chương trình mẫu)
```

Kiểm tra: `docker run --rm doantn-sandbox version` hoặc `python scripts/docker_status.py` (tự build nếu thiếu image).
**Build lại khi `Dockerfile` thay đổi.** `entrypoint.sh` thì không cần: `runner.py` chép bản của repo (bỏ `\r` nếu
checkout trên Windows) ra một thư mục tạm và gắn chỉ đọc đè lên `/opt/doantn/entrypoint.sh`, nên container luôn chạy
đúng bản đi cùng code và code trong container không sửa được nó. Thêm thư viện và PyPy làm image tăng từ 967 MB lên 1,22 GB (`docker images`).

## Pipeline dùng container thế nào

`src/sandbox/runner.py` không dùng compose. Với mỗi thư mục làm việc tạm của một lượt chạy, nó khởi động **một**
container dài hạn rồi gửi từng lệnh bằng `docker exec`:

```bash
docker run -d --rm --name doantn-<id> \
  --network=none --memory=512m --cpus=1 --pids-limit=128 \
  --cap-drop ALL --security-opt no-new-privileges:true \
  --user <uid>:<gid của tiến trình máy chủ> \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  -v <thư mục tạm>:/work -v <bản chép entrypoint.sh>:/opt/doantn/entrypoint.sh:ro -w /work \
  -e ASAN_OPTIONS=... -e UBSAN_OPTIONS=... \
  --entrypoint sleep doantn-sandbox infinity

docker exec -i -e DOANTN_PRIVATE=1 <container> /opt/doantn/entrypoint.sh compile ...  # lời giải chuẩn: uid máy chủ
docker exec -i --user 65534:65534 <container> /opt/doantn/entrypoint.sh compile ...  # code không tin cậy: nobody
docker exec -i --user 65534:65534 <container> /opt/doantn/entrypoint.sh run ...      # chạy code không tin cậy
```

Container bị xóa khi tiến trình Python thoát. Khởi động một container cho mỗi test sẽ tốn hàng trăm ms mỗi lần; một lượt
chạy có hàng chục tới hàng trăm lần biên dịch/chạy nên dùng chung một container.

| Cờ | Mục đích | Biến môi trường (mặc định) |
|---|---|---|
| `--network=none` | Cấm mạng | — |
| `--memory` | Giới hạn RAM của container | `DOANTN_MEMORY` (`512m`) |
| `--cpus` | Giới hạn CPU | `DOANTN_CPUS` (trống = mọi CPU) |
| `--pids-limit` | Chống fork bomb | `DOANTN_PIDS` (`128`) |
| `--cap-drop ALL` | Bỏ mọi Linux capability | — |
| `--security-opt no-new-privileges:true` | Không leo thang quyền | — |
| `--tmpfs /tmp:rw,noexec,nosuid,size=64m` | Thư mục tạm trong RAM, không thực thi được | — |
| `-v <thư mục tạm>:/work` | Chỉ gắn thư mục làm việc của lượt chạy | — |
| `--user <uid>:<gid>` | Lệnh tin cậy chạy bằng chủ thư mục làm việc (root bỏ hết capability không vào được thư mục `0700` của user khác) | — |
| `docker exec --user 65534:65534` | Code không tin cậy (bài nộp, code LLM viết, trình chấm tự viết) biên dịch và chạy bằng nobody: đọc tệp công khai trong `/work`, chỉ ghi được `/work/out` và `/tmp`; bản chạy ghi vào `/work/out`, máy chủ chép sang `/work` dưới quyền của mình | — |

Các biến khác: `DOANTN_USE_DOCKER` (`1`; `0` = chạy local, không cô lập), `DOANTN_SANDBOX_IMAGE` (`doantn-sandbox`),
`DOANTN_DOCKER_COMPILE_TIMEOUT` (`90` giây). Các biến này được đọc khi import `runner.py`.

## Lệnh của entrypoint

| Lệnh | Tác dụng |
|---|---|
| `compile <src.cpp> <out> [--asan\|--cov]` | Không cờ: `g++ -O2 -std=gnu++17 -pipe`. `--asan`: `clang++ -O1 -g -std=c++17 -pipe -fsanitize=address,undefined -fno-sanitize-recover=undefined -fno-omit-frame-pointer -fprofile-instr-generate -fcoverage-mapping`. `--cov`: `clang++ -O1 -g -std=c++17 -pipe` + hai cờ coverage. Mọi lệnh chạy với `umask 022` (tiến trình `docker exec` nhận umask của dockerd, có máy là 0 → tệp `0666`/`0777`); `DOANTN_PRIVATE=1` (lời giải chuẩn của gói Bộ đề CLB): `umask 077`, bản chạy `0700`, nobody không đọc được |
| `run <binary> [timeout_s=2]` | Chạy với stdin; quá TL: `timeout -k 1` gửi TERM, sau 1 s KILL, mã thoát **124** = TLE. Profile ghi vào `/work/out/default_%p.profraw` |
| `batch-run <binary> <tests.txt> <results.txt> [timeout_s=2]` | Nhiều test trong một lần `exec`, TL áp cho **từng** test. Profile: `/work/out/batch_%p_%m.profraw`; `results.txt` nằm trong `/work/out` (người chạy là nobody), máy chủ xóa ngay sau khi đọc; stderr từng test ghi vào tệp `mktemp` riêng của lần chạy |
| `run-python <python3\|pypy3> <script.py> [timeout_s=2]` | Bài nộp Python: chạy bằng trình thông dịch đã chọn (trình khác → mã 2), stdin là input. TL tính bằng **thời gian CPU** (user + sys, lệnh `times` của bash), không phải giờ thực: `--cpus` của container và đĩa nguội làm `import numpy` chờ vài giây dù chương trình không chậm. Vòng lặp vô hạn bị `ulimit -t` cắt ở ⌈TL⌉+1 giây CPU; chương trình ngủ hoặc chờ stdin bị cắt ở 3×TL+1 giây thực. Quá TL → mã **124** |
| `run-py <script.py> [timeout_s=5] [max_bytes]` | Chạy `python3 -I` (cô lập khỏi biến môi trường Python), quá giờ → 124, stdout cắt ở `max_bytes` (mặc định 4194305) |
| `run-prof <binary> <profraw> [timeout_s=2]` | Chạy một test với file profile riêng (coverage từng test cho SBFL; runner đặt `/work/out/t<i>.ptraw`, đuôi khác `.profraw` nên không lẫn vào bản tích lũy); quá giờ → KILL |
| `lcov <binary> <profraw> [profdata=/work/_lcov.profdata]` | Coverage dòng (định dạng lcov) của đúng một profile; profile rỗng (tiến trình bị kill) → `EMPTY_PROFRAW`, mã 2. Tệp gộp ghi vào `/work`, không cạnh profile trong `/work/out` |
| `coverage <binary> [merged=/work/merged.profdata] [profdir=/work/out]` | Gộp mọi `<profdir>/*.profraw` → `llvm-cov report` (pipeline lấy % nhánh ở dòng TOTAL); không có profile → `NO_PROFRAW`, mã 2 |
| `coverage-json <binary>` | Như trên nhưng `llvm-cov export` JSON (số lần chạy từng phía nhánh, từng dòng) cho vòng LLM và tô CFG |
| `version` | In phiên bản clang++, llvm-cov, python3, pypy3 |

TL được thực thi **bên trong** container: nếu chỉ kill tiến trình `docker` phía host thì chương trình trong container
vẫn chạy và chiếm CPU của container dùng chung.

**Định dạng `batch-run`.** `tests.txt`: các test nối tiếp, mỗi test kết thúc bằng một dòng `---`. `results.txt`: mỗi
test một dòng

```
<exit_code>|<base64(stdout)>|<cờ sanitizer 0/1>|<base64(stderr) khi có sanitizer>|<cờ quá TL 0/1>
```

Cờ sanitizer bật khi stderr chứa `AddressSanitizer` hoặc `runtime error:` (UBSan). Base64 tránh xung đột với ký tự
phân cách và xuống dòng. Bản đo biên dùng cùng lệnh `batch-run` với biến `DOANTN_BV_OUT` truyền qua `docker exec --env`.

## Dùng tay (gỡ lỗi)

```bash
docker run --rm doantn-sandbox help
docker run --rm -v "$PWD":/work doantn-sandbox compile /work/a.cpp /work/a.bin
docker run --rm -v "$PWD":/work doantn-sandbox compile /work/a.cpp /work/a.asan --asan
echo 8 | docker run --rm -i -v "$PWD":/work doantn-sandbox run /work/a.bin 2      # TL 2 s; quá giờ → mã 124
docker run --rm -v "$PWD":/work doantn-sandbox batch-run /work/a.bin /work/tests.txt /work/results.txt 2
```

(PowerShell: thay `"$PWD"` bằng `"${PWD}"`.) Ví dụ trên không kèm các cờ giới hạn tài nguyên; pipeline luôn chạy với
đủ cờ ở bảng trên. `docker-compose.yml` chỉ để build và smoke test (`docker compose -f docker/docker-compose.yml run
--rm sandbox version`), gắn repo ở `/host` chế độ chỉ đọc.

## Khi không có Docker

`DOANTN_USE_DOCKER=0`, hoặc daemon/image không sẵn sàng → pipeline biên dịch và chạy bằng `g++`/`clang++`/`llvm-cov`
trên máy chủ, **không cô lập**. Bài nộp Python chạy bằng lệnh `python` của máy (cần `pip install numpy sortedcontainers`
nếu bài dùng hai thư viện này), bài `pypy` chạy bằng `pypy3` trên PATH (`apt install pypy3`; thiếu thì lượt chạy bị từ
chối với thông báo cài pypy3 hoặc bật Docker). Chỉ dùng cho mã tin cậy (vd benchmark của đồ án; harness thực nghiệm mặc định chạy
local). Không có cả Docker lẫn trình biên dịch → pipeline từ chối chấm (CE `no-compiler`), không đoán kết quả.
