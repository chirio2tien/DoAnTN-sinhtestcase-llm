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
1 CPU và 512 MB; số lượt cùng lúc đặt ở `DOANTN_WORKERS`).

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
