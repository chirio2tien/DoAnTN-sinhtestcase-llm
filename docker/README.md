# Docker sandbox (`doantn-sandbox`)

Môi trường cô lập để biên dịch/chạy testcase đồ án.

- **Contest compile:** `g++ -O2 -std=gnu++17` (gần Codeforces — chấp nhận `main()` với `#define int long long`)
- **ASan / llvm-cov:** `clang++`

## Bảo mật (host flags)

| Flag | Mục đích |
|------|----------|
| `--network=none` | Cấm mạng (không gọi API / không tải file) |
| `--memory=512m` | Giới hạn RAM |
| `--cpus=1` | Giới hạn CPU |
| `--pids-limit=128` | Chống fork bomb |
| `--cap-drop ALL` | Bỏ Linux capabilities |
| `--security-opt no-new-privileges` | Không escalate privilege |
| `tmpfs /tmp` | Thư mục tạm trong RAM |

## Build

```powershell
# PowerShell (khuyến nghị trên Windows)
.\scripts\build_sandbox.ps1

# hoặc
docker build -t doantn-sandbox docker/
docker compose -f docker/docker-compose.yml build
```

## Entrypoint

```bash
docker run --rm doantn-sandbox help
docker run --rm doantn-sandbox version
docker run --rm -v ${PWD}:/work doantn-sandbox compile /work/a.cpp /work/a.bin --asan
echo 8 | docker run --rm -i -v ${PWD}:/work doantn-sandbox run /work/a.bin 2   # TL 2 s, quá giờ → mã 124
# nhiều test trong 1 lần (TL từng test, mặc định 2 s):
# batch-run <binary> <tests.txt> <results.txt> [timeout_s]  (khối phân cách bởi dòng ---)
```

## Pipeline Python

```powershell
$env:DOANTN_USE_DOCKER="1"
python scripts/docker_status.py
python scripts/run_one.py benchmarks/p001_example
```

Nếu Docker Desktop tắt: set `DOANTN_USE_DOCKER=0` (fallback local/Python).
