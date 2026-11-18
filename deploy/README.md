# Triển khai máy chủ

Máy chủ phải chạy Linux: cô lập sandbox chỉ đúng trên Linux (trên Windows với Docker Desktop, bài nộp ghi đè được
chương trình khác; xem `docs/huong_dan_su_dung.md` mục 3). Thư mục này có các file mẫu để chạy hệ thống trên một máy
Ubuntu 22.04 hoặc 24.04: dịch vụ systemd, reverse proxy
Caddy có HTTPS, lịch sao lưu hằng ngày. Các file này **chưa được dựng thử trên một máy thật**; phần đã kiểm thử tự động
là `scripts/preflight.py` (`tests/test_preflight.py`) và `scripts/backup.py` (`tests/test_backup.py`). Lần dựng đầu
nên ghi lại bước nào vướng và sửa tài liệu này.

Máy chủ web chạy thẳng trên máy (không nằm trong container) vì nó gọi lệnh `docker` để mở sandbox cho từng lượt chấm.
Chỉ code của sinh viên và code LLM viết chạy trong container.

| File | Dùng làm gì |
|---|---|
| `env.example` | Cấu hình cho máy chủ thật, các dòng "SỬA" phải điền |
| `doantn.service` | Dịch vụ systemd; chạy `preflight.py` trước khi khởi động, cấu hình còn lỗi thì không lên |
| `doantn-backup.service`, `doantn-backup.timer` | Sao lưu lúc 02:30 mỗi ngày, giữ 14 bản |
| `Caddyfile` | Reverse proxy, tự xin chứng chỉ HTTPS |

## Dựng lần đầu

Cần: tên miền trỏ về máy chủ, cổng 80 và 443 mở, tối thiểu 2 CPU và 4 GB RAM (mỗi lượt chấm chạy cùng lúc dùng tới
1 CPU và 512 MB; số lượt cùng lúc đặt ở `DOANTN_WORKERS`). Một lớp 40 sinh viên: xem mục "Sức tải" bên dưới.

```bash
# 1. Gói hệ thống và người dùng chạy dịch vụ
sudo apt update && sudo apt install -y docker.io python3-venv git caddy
sudo useradd --system --create-home --home-dir /opt/doantn --shell /usr/sbin/nologin doantn
sudo usermod -aG docker doantn

# 2. Mã nguồn, môi trường Python, image sandbox
sudo -u doantn git clone <URL repo> /opt/doantn
cd /opt/doantn
sudo -u doantn python3 -m venv .venv
sudo -u doantn .venv/bin/pip install -r requirements.txt
sudo -u doantn docker build -t doantn-sandbox docker/

# 3. Cấu hình
sudo -u doantn cp deploy/env.example .env && sudo chmod 600 .env
sudo -u doantn nano .env                       # điền các dòng SỬA
sudo -u doantn .venv/bin/python scripts/preflight.py

# 4. Dịch vụ, sao lưu, HTTPS
sudo cp deploy/doantn.service deploy/doantn-backup.service deploy/doantn-backup.timer /etc/systemd/system/
sudo cp deploy/Caddyfile /etc/caddy/Caddyfile && sudo nano /etc/caddy/Caddyfile     # đổi tên miền
sudo systemctl daemon-reload
sudo systemctl enable --now doantn doantn-backup.timer
sudo systemctl reload caddy
curl -s https://<tên miền>/api/health
```

`preflight.py` báo từng mục LỖI, CẢNH BÁO hoặc OK: sandbox, đăng nhập, email quản trị, SMTP, cách nghe mạng, trần token
LLM, database, đĩa trống, tuổi bản sao lưu. Lần đầu sẽ có cảnh báo "chưa có bản sao lưu"; chạy
`sudo systemctl start doantn-backup` một lần để hết.

Sau khi máy chủ lên: đăng ký bằng email trong `DOANTN_ADMIN_EMAILS`, vào trang Quản lý, bấm "Tạo bộ đề mẫu" hoặc thêm
đề của lớp, tạo lớp và phát mã cho sinh viên (`docs/huong_dan_su_dung.md` mục 7.8).

## Sức tải

Đo bằng `scripts/load_test.py` ngày 16/11/2026 trên máy 4 CPU, 15 GB RAM, sandbox Docker, LLM tắt (mỗi lượt nộp kèm
lời giải tham chiếu). Kịch bản theo `docs/ke_hoach_san_pham.md` mục 4.5: 40 sinh viên, mỗi người nộp 3 lượt trong 10
phút (6 bài benchmark, nửa code sai nửa code đúng) và hỏi trợ giảng sau mỗi lượt. "Chờ" tính từ lúc bấm Kiểm tra tới
lúc có kết quả, gồm thời gian xếp hàng.

| `DOANTN_WORKERS` | Lượt chấm / phút | Chờ p50 | Chờ p95 | Một lượt chấm (p50) | RAM máy chủ + worker | Số lần 503 |
|---|---|---|---|---|---|---|
| 2 | 6,9 | 214 s | 358 s | 17,4 s | 2,2 GB | 0 |
| 4 | 10,1 | 82 s | 131 s | 23,2 s | 2,7 GB | 0 |

Container sandbox nằm ngoài cột RAM, mỗi cái tối đa `DOANTN_MEMORY` (512 MB), nên với 4 worker cần khoảng
2,7 + 4 × 0,5 ≈ 4,7 GB. 120 lượt trong 10 phút là 12 lượt/phút, hơn sức chấm của cả hai cấu hình, nên hàng tồn kéo
dài: hết việc sau 715 giây (4 worker) và 1048 giây (2 worker). Hỏi đáp không qua hàng đợi chấm: 240/240 câu có trả lời,
chậm nhất 5,7 giây. Số liệu từng lượt: `experiments/report/load_plan_w4.csv`, `load_plan_w2.csv`.

Cả lớp bấm Kiểm tra trong cùng 30 giây (40 lượt, 4 worker): mọi lượt được xếp hàng, vị trí lớn nhất trang báo là 34,
chờ p95 194 giây (`load_burst_w4.csv`). Trước khi đổi `DOANTN_QUEUE` mặc định từ 2 × workers sang 40, cùng kịch bản cho
27/40 sinh viên nhận "Máy chủ đang đầy" (`load_burst_w4_queue8.csv`, script nộp lại sau mỗi 5 giây: 462 lần 503).

Đề chưa có lời giải tham chiếu thì mỗi lượt chấm đầu của đề còn chờ LLM viết lời giải (các lời gọi chạy song song,
khoảng một lần trả lời của LLM, thường 10–20 giây). Thời gian đó giữ một worker nhưng không tốn CPU; lượt sau của cùng
đề dùng lại câu trả lời trong cache. Cấu hình 2 worker đo trên cùng máy 4 CPU, máy 2 CPU thật có thể chậm hơn.

Khuyến nghị cho một lớp 40 người: 4 CPU, 8 GB RAM, `DOANTN_WORKERS=4`, `DOANTN_QUEUE=40`; lúc cao điểm sinh viên chờ
1–3 phút và trang hiện vị trí trong hàng cùng thời gian ước tính. Muốn chờ dưới 1 phút ở cùng kịch bản cần nhiều CPU hơn
(chưa đo).

Ngày 17/11/2026, cùng kịch bản với 4 worker trên một máy ảo khác cho 11,6 lượt/phút, chờ p95 45 giây
(`load_dashboard_w4.csv`). Máy đó chấm một lượt p008 nhanh hơn chừng 10% (16,9 so với 19,3 giây), và vì kịch bản đòi
12 lượt/phút, sát sức chấm, chừng đó đủ làm hàng đợi gần như không tồn. Thời gian chờ lúc đông vì vậy phụ thuộc mạnh vào
máy: hãy đo trên chính máy chủ sẽ dùng.

Chạy lại trên máy chủ thật trước buổi học đầu (script tự mở một máy chủ tạm, không đụng dữ liệu thật). Cuối lượt, script
in bảng đối chiếu số nó đo với số trên trang Quản lý của máy chủ tạm, và lưu CSV của trang cạnh CSV của script:

```bash
sudo -u doantn .venv/bin/python scripts/load_test.py --workers 4      # khoảng 15 phút
```

Khi đã dạy thật, theo dõi ở trang Quản lý → Tổng quan → "Lưu lượng chấm bài": chọn "1 giờ" trong buổi học, xem chờ p95
và số lần máy đầy; trang tự cảnh báo khi chờ p95 trong 24 giờ qua vượt 2 phút hoặc có lần máy đầy. "Tải CSV" cho số liệu
từng lượt để đưa vào báo cáo.

## Cập nhật phiên bản

```bash
cd /opt/doantn
sudo systemctl start doantn-backup                 # 1. sao lưu trước
sudo -u doantn git pull                            # 2. kéo mã
sudo -u doantn .venv/bin/pip install -r requirements.txt
sudo -u doantn docker build -t doantn-sandbox docker/      # chỉ cần khi docker/Dockerfile đổi
sudo systemctl restart doantn                      # 3. khởi động lại (lượt đang chấm bị hủy, sinh viên nộp lại)
curl -s https://<tên miền>/api/health              # 4. kiểm
```

Bảng mới của database được tạo khi máy chủ khởi động. Lượt chấm của người đã đăng nhập lưu trong database 7 ngày nên
sinh viên vẫn hỏi đáp tiếp được sau khi khởi động lại.

Bản ngày 17/11/2026 cần thêm hai việc:

- Dựng lại image sandbox (Ubuntu 24.04, clang-18). Image cũ dùng clang-14 làm chương trình đúng crash khoảng một phần
  tư số lần trên kernel đặt `vm.mmap_rnd_bits = 32` (`cat /proc/sys/vm/mmap_rnd_bits`; mặc định của Ubuntu 24.04).
- Không có SMTP thì tài khoản `@tdmu.edu.vn` mới chỉ là Sinh viên, chờ Quản trị duyệt ở tab Người dùng. Tài khoản đã
  thành Giảng viên trước bản này (vd tài khoản thử `giangvien.test@tdmu.edu.vn`) giữ nguyên vai trò: Quản trị rà lại
  danh sách và hạ những tài khoản không phải giảng viên thật về Sinh viên.

## Sao lưu và khôi phục

Một bản sao lưu là một file `backups/doantn-YYYYmmdd-HHMMSS.tar.gz` chứa mọi bảng của database, Bộ đề CLB, kho test và
cấu hình nhóm máy LLM. File **không** chứa `.env` (API key, mật khẩu SMTP): giữ `.env` ở nơi khác. File có băm mật khẩu
và code của sinh viên nên được tạo với quyền 600; chép ra máy khác định kỳ, vì bản sao lưu nằm cùng đĩa với dữ liệu
không cứu được khi hỏng đĩa.

```bash
sudo -u doantn .venv/bin/python scripts/backup.py                              # sao lưu ngay
sudo -u doantn .venv/bin/python scripts/backup.py restore backups/<file>       # xem bản sao lưu có gì, chưa ghi
sudo systemctl stop doantn
sudo -u doantn .venv/bin/python scripts/backup.py restore backups/<file> --yes # ghi đè dữ liệu hiện tại
sudo systemctl start doantn
```

Khôi phục thay toàn bộ nội dung database, thư mục gói đề và kho test bằng nội dung bản sao lưu; dữ liệu tạo sau thời
điểm sao lưu mất. Bản sao lưu đọc database qua cùng lớp truy cập với máy chủ, nên bản lấy từ SQLite khôi phục được vào
Turso và ngược lại (đặt `TURSO_*` trong `.env` trước khi khôi phục).

## Xem log, xử lý sự cố

```bash
journalctl -u doantn -f                 # log máy chủ
journalctl -u doantn-backup -n 20       # lần sao lưu gần nhất
systemctl list-timers doantn-backup.timer
```

Dịch vụ không lên: `journalctl -u doantn -n 30` thường có kết quả của `preflight.py` với mục LỖI cần sửa. Các lỗi khi
chấm: `docs/huong_dan_su_dung.md` mục 11.
