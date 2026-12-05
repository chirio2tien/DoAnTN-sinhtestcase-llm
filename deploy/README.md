# Triển khai máy chủ

Máy chủ phải chạy Linux: cô lập sandbox chỉ đúng trên Linux (trên Windows với Docker Desktop, bài nộp ghi đè được
chương trình khác; xem `docs/huong_dan_su_dung.md` mục 3). Thư mục này có các file mẫu để chạy hệ thống trên một máy
Ubuntu 22.04 hoặc 24.04: dịch vụ systemd, reverse proxy
Caddy có HTTPS, lịch sao lưu hằng ngày. Các file này **chưa được dựng thử trên một máy thật**; phần đã kiểm thử tự động
là `scripts/preflight.py` (`tests/test_preflight.py`), `scripts/backup.py` (`tests/test_backup.py`) và
`scripts/kiem_production.py` (mục "Kiểm cách ly và HTTPS"). Lần dựng đầu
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

## Trước buổi thực hành đầu tiên

### Tên miền con

Ví dụ dùng tên `kiemtest` dưới tên miền đã mua. Ở trang quản lý DNS của nơi bán tên miền, thêm một bản ghi:

| Loại | Tên (Host) | Giá trị | TTL |
|---|---|---|---|
| A | `kiemtest` | IPv4 của VPS | mặc định |

Chỉ thêm bản ghi AAAA (IPv6) khi đã cấu hình và thử IPv6 trên VPS. Let's Encrypt thử IPv6 trước, nên một bản ghi AAAA
trỏ vào địa chỉ chưa chạy làm Caddy không xin được chứng chỉ. Bản ghi mới thường có hiệu lực sau vài phút. Kiểm bằng
`dig +short kiemtest.<tên miền>`, lệnh phải in đúng IPv4 của VPS. Sau đó:

```bash
sudo ufw allow 80,443/tcp                       # nếu bật ufw; cổng 80 cần cho Let's Encrypt và chuyển sang https
sudo nano /etc/caddy/Caddyfile                  # dòng đầu: kiemtest.<tên miền> {
sudo systemctl reload caddy
sudo timedatectl set-timezone Asia/Ho_Chi_Minh  # trần token LLM tính theo ngày của máy chủ
```

### Kho đề

Đề nằm trên đĩa máy chủ, trong thư mục `DOANTN_PACKAGES` (mặc định `/opt/doantn/packages`), không nằm trong database.
Dùng chung database Turso với máy khác không mang đề theo: ngày 05/12/2026 production trả 0 đề ở `/api/problems`
trong khi máy phát triển cùng database có 7 đề, nên Lộ trình ghi mọi bài "chưa có trong kho". Có hai cách đưa đề lên:

- Quản lý › Kho đề › "Tạo bộ đề mẫu từ benchmarks": máy chủ đóng gói 24 bài trong `benchmarks/` có
  `reference.cpp`, chạy nền vài phút. Chỉ có các bài này, không có đề tự thêm trên máy khác.
- Chép kho từ máy đã có đề (giữ đúng mã đề mà Lộ trình và bộ đề lớp đang trỏ tới):

```bash
rsync -a packages/ <tài khoản>@<máy chủ>:/tmp/packages/                   # trên máy có đề
sudo rsync -a /tmp/packages/ /opt/doantn/packages/                        # trên máy chủ
sudo chown -R doantn: /opt/doantn/packages && rm -rf /tmp/packages
```

Kiểm: tab Bộ đề của trang chấm có đề, Quản lý ghi "Đề trong kho (n)" với n > 0, Lộ trình không còn bài "chưa có trong
kho". Không cần khởi động lại dịch vụ.

### Database riêng cho máy phát triển

Máy phát triển đặt cùng `TURSO_DATABASE_URL` với production thì lượt chấm thử trên máy đó hiện trong Lịch sử và số liệu
Hiệu quả học tập của production, và xóa dữ liệu thử ở máy dev là xóa trên production. Máy chủ ghi tên máy
(`socket.gethostname()`) vào bảng `settings` mỗi lần khởi động và mỗi lần mở Quản lý › Hệ thống › Tình trạng máy chủ.
Khi một máy khác ghi trong 7 ngày gần đây, ba chỗ báo: dòng CẢNH BÁO khi `serve_web.py` khởi động, mục "Database dùng
chung" của `preflight.py`, khung vàng đầu trang Tình trạng máy chủ.

Cho máy phát triển một database riêng, hoặc bỏ hai biến `TURSO_*` trong `.env` của máy đó để dùng SQLite tại chỗ:

```bash
turso db create doantn-dev
turso db show doantn-dev --url          # → TURSO_DATABASE_URL trong .env của máy phát triển
turso db tokens create doantn-dev       # → TURSO_AUTH_TOKEN
```

Tên máy cũ còn trong `settings` 7 ngày rồi thôi được báo. Các lượt chấm thử đã lẫn vào production cần dọn riêng: sao
lưu, liệt kê, người quản trị duyệt danh sách rồi mới xóa.

### Kiểm cách ly và HTTPS

Chạy trên chính máy chủ, với một tài khoản đã đăng nhập được (nên dùng tài khoản Quản trị):

```bash
sudo -u doantn .venv/bin/python scripts/preflight.py
sudo -u doantn .venv/bin/python scripts/kiem_production.py --base https://kiemtest.<tên miền> --email <email>
```

`kiem_production.py` báo LỖI và thoát mã 1 khi một trong các điều sau xảy ra:

- `/api/health` qua tên miền trả thêm trường ngoài `ok`, hoặc trang thiếu header `X-Frame-Options` / CSP
  `frame-ancestors`, hoặc header `Server` lộ phiên bản Python.
- `/api/admin/health` báo `sandbox.mode` là `local` (vì vậy `--email` phải là tài khoản Quản trị).
- `DOANTN_ALLOW_UNSAFE_LOCAL=1` có trong môi trường hoặc trong `.env`.
- Cookie phiên thiếu cờ `Secure` hoặc `HttpOnly`.
- `http://` không chuyển sang `https://`.
- Code dò đọc được một trong các tệp `.env`, `scripts/serve_web.py`, `/etc/caddy/Caddyfile`, hoặc tệp đánh dấu
  script vừa tạo trong thư mục repo.
- Code dò mở được kết nối TCP tới 1.1.1.1:443 hay 8.8.8.8:53.

Code dò được nộp như một bài "Tổng hai số" và chạy qua Thử input. Nó chỉ in đọc được hay không và số byte, không in
nội dung tệp. Lượt nộp này nằm trong Lịch sử của tài khoản dùng để kiểm.

Thử trên máy phát triển ngày 04/12/2026:

| Máy chủ | Kết quả |
|---|---|
| Docker sandbox | 5/5 mục đạt (không https nên bỏ qua mục HTTPS) |
| Không Docker, lồng namespace (`jail`) | 5/5 mục đạt |
| Không Docker, `DOANTN_JAIL=0`, `DOANTN_ALLOW_UNSAFE_LOCAL=1` | 1/5. Code dò đọc được tệp đánh dấu và `serve_web.py`, kết nối được 1.1.1.1:443 |
| Docker, sau proxy TLS có gửi `X-Forwarded-Proto: https` | 6/6 mục đạt |
| Docker, sau proxy TLS không gửi header đó | Lỗi "Cookie phiên: thiếu secure" |

`preflight.py` cũng báo LỖI khi `.env` có `DOANTN_ALLOW_UNSAFE_LOCAL=1`. Biến này chỉ dùng khi chạy thử trên máy không
dựng được sandbox, không đặt trên máy chủ thật.

### Chi phí LLM

Hai hạn mức token mỗi ngày chỉnh ở Quản lý › Máy LLM › Hạn mức token mỗi ngày (chỉ Quản trị). Bấm "Lưu hạn mức" là
có hiệu lực từ lượt gọi LLM kế tiếp, không phải khởi động lại. Giá trị lưu cùng cấu hình Máy LLM (`llm.json` trong
thư mục dữ liệu, hoặc bảng `settings` khi chạy Turso), nên deploy lại không mất. 0 nghĩa là không giới hạn.

- **Trần chung của máy chủ**, mặc định 2.000.000 token. Mọi nhà cung cấp LLM cộng chung vào trần này, đếm trong
  `.cache/llm/usage/<ngày>.json`. Chạm trần thì sinh test khó, giải thích và hỏi đáp chuyển sang nhánh tự động như khi
  mất mạng. Lượt chấm vẫn chạy, câu trả lời đã có trong cache vẫn dùng. Các lời gọi đang chạy song song lúc chạm trần
  vẫn được tính, nên tổng có thể vượt trần vài lời gọi.
- **Hạn mức mỗi người**, mặc định 200.000 token, một số chung cho Sinh viên và Giảng viên, tính từ 0 giờ giờ Việt Nam
  theo bảng `llm_calls`. Hết hạn mức thì lượt chấm của người đó vẫn chạy nhưng bỏ phần LLM, thường ra JE với lý do "Bạn
  đã dùng hết … token LLM của hôm nay".

Tài khoản Quản trị (`DOANTN_ADMIN_EMAILS`) không bị hai hạn mức này chặn, và token của Quản trị không cộng vào trần
chung, nên buổi demo nên chấm bằng tài khoản Quản trị. Quản lý › Tổng quan có bảng token hôm nay theo người.

Máy chủ cài trước ngày 05/12/2026 có thể còn `DOANTN_LLM_DAILY_TOKENS` hoặc `DOANTN_LLM_USER_DAILY_TOKENS` trong `.env`.
Hai biến này chỉ dùng khi Quản lý chưa lưu giá trị nào; lần đầu bấm "Lưu hạn mức" thì giá trị trên trang được dùng.

Theo số đo ngày 04/12/2026, một lượt chấm thường tốn khoảng 700–3.000 token và một vòng "Sinh test khó (LLM)" khoảng
2.500–4.000 token. Trần chung 2.000.000 token vì vậy đủ cho khoảng 500–800 vòng sinh test khó, hoặc khoảng 650–2.850
lượt chấm thường, trong một ngày cho cả lớp. Hạn mức 200.000 token của một người tương đương 50–80 vòng sinh test khó.

Hai việc làm ở tài khoản nhà cung cấp, ngoài máy chủ:

- Chỉ nạp số dư vừa đủ cho một khoảng thời gian, hoặc đặt hạn mức chi tiêu nếu trang quản lý có mục này. Trần ở máy
  chủ không chặn được việc lộ API key: ai cầm key dùng được ở nơi khác.
- Tạo key riêng cho máy chủ, không dùng chung với máy phát triển. `.env` để quyền 600. Kiểm key bằng
  Quản lý › Hệ thống › Tình trạng máy chủ (chỉ Quản trị): dòng của key hiện 4 ký tự cuối, nút Gọi thử báo "được",
  Token hôm nay ghi trần 2.000.000 (hoặc giá trị đã lưu ở Máy LLM) và tăng sau một lượt có LLM. `/api/health` công khai chỉ trả `{"ok": true}`.

### Thử tải

Lệnh ở mục "Sức tải" bên dưới đo sức chấm của máy khi LLM tắt: mỗi lượt nộp kèm lời giải tham chiếu và không bật vòng
sinh test khó. Lượt có LLM chậm hơn nhiều: ngày 04/12/2026, trên máy 4 worker, một lượt thường mất 56 giây và một lượt
có vòng LLM mất 96 giây. `load_test.py` hiện chưa có chế độ gọi LLM thật, nên thời gian chờ khi cả lớp cùng bật LLM
chưa đo được.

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
sudo -u doantn git rev-parse HEAD | sudo tee -a /opt/doantn-ban-on-dinh.txt  # 0. ghi commit đang chạy ổn
sudo systemctl start doantn-backup                 # 1. sao lưu trước
sudo -u doantn git pull                            # 2. kéo mã
sudo -u doantn .venv/bin/pip install -r requirements.txt
sudo -u doantn docker build -t doantn-sandbox docker/      # chỉ cần khi docker/Dockerfile đổi
sudo systemctl restart doantn                      # 3. khởi động lại (lượt đang chấm bị hủy, sinh viên nộp lại)
curl -s http://127.0.0.1:8765/api/health          # 4. kiểm (gọi thẳng mới có sandbox.mode)
```

Bước 4 đủ khi: `/api/health` trả `ok` với `sandbox.mode` là `docker`; trang chủ mở được và đăng nhập được; một bài
trong Bộ đề CLB chấm xong có kết quả; `scripts/kiem_production.py` (mục "Kiểm cách ly và HTTPS") không báo LỖI.

### Quay về bản trước

Bước 4 không đạt thì quay về commit cuối trong `/opt/doantn-ban-on-dinh.txt` (nằm ngoài repo để `git` không thấy):

```bash
cd /opt/doantn
C=$(tail -1 /opt/doantn-ban-on-dinh.txt)
sudo -u doantn git checkout "$C"
sudo -u doantn .venv/bin/pip install -r requirements.txt
sudo -u doantn docker build -t doantn-sandbox docker/      # chỉ khi bản mới đã dựng lại image
sudo systemctl restart doantn
curl -s https://<tên miền>/api/health
```

Bảng mới mà bản mới tạo trong database không cản bản cũ chạy. Chỉ khôi phục bản sao lưu ở bước 1 (mục "Sao lưu và
khôi phục") khi bản mới đã ghi hỏng dữ liệu; mọi bài nộp sau thời điểm sao lưu sẽ mất. Sau khi sửa xong, cập nhật lại
bằng `git checkout <nhánh>` rồi làm từ bước 0.

Bảng mới của database được tạo khi máy chủ khởi động. Lượt chấm của người đã đăng nhập lưu trong database 7 ngày nên
sinh viên vẫn hỏi đáp tiếp được sau khi khởi động lại.

Bản ngày 17/11/2026 cần thêm hai việc:

- Dựng lại image sandbox (Ubuntu 24.04, clang-18). Image cũ dùng clang-14 làm chương trình đúng crash khoảng một phần
  tư số lần trên kernel đặt `vm.mmap_rnd_bits = 32` (`cat /proc/sys/vm/mmap_rnd_bits`; mặc định của Ubuntu 24.04).
- Không có SMTP thì tài khoản `@tdmu.edu.vn` mới chỉ là Sinh viên, chờ Quản trị duyệt ở tab Người dùng. Tài khoản đã
  thành Giảng viên trước bản này (vd tài khoản thử `giangvien.test@tdmu.edu.vn`) giữ nguyên vai trò: Quản trị rà lại
  danh sách và hạ những tài khoản không phải giảng viên thật về Sinh viên.

### Tự cập nhật bằng GitHub Actions

`.github/workflows/ci-cd.yml` chạy toàn bộ test (`python -m unittest discover -s tests`, Python 3.10, Docker và image
sandbox) cho mỗi lần push và pull request. Push vào `main` mà test qua thì Actions SSH vào máy chủ và chạy
`deploy/cap_nhat.sh <SHA vừa test>`. Script làm đúng các bước 0–4 ở trên: ghi commit đang chạy vào
`/opt/doantn-ban-on-dinh.txt`, sao lưu, chuyển sang SHA đó, dựng lại image khi `docker/` đổi, khởi động lại và chờ
`/api/health` báo `ok` với `sandbox.mode` là `docker` trong 60 giây. Không đạt thì script tự quay về commit cũ, in 30
dòng log dịch vụ và báo lỗi, nên lượt chạy trên GitHub có màu đỏ. Bước cuối của workflow gọi
`https://svtdmu.id.vn/api/health` từ ngoài; từ ngoài chỉ thấy `{"ok": true}`, `sandbox.mode` chỉ đọc được khi gọi thẳng
127.0.0.1 trên máy chủ.

Máy chủ phải theo dõi `main` (`git checkout -B main origin/main` trong `/opt/doantn`). Cài một lần:

```bash
# Trên máy chủ: script nằm ngoài repo để một commit mới không tự đổi được lệnh chạy bằng root
sudo install -m 755 /opt/doantn/deploy/cap_nhat.sh /usr/local/sbin/doantn-cap-nhat

# Trên máy có gh: khóa riêng cho Actions, chỉ chạy được script trên
ssh-keygen -t ed25519 -N "" -C github-actions-deploy -f gha_deploy
echo "command=\"/usr/local/sbin/doantn-cap-nhat\",restrict $(cat gha_deploy.pub)" | ssh root@<máy chủ> 'cat >> ~/.ssh/authorized_keys'
ssh-keyscan -p <cổng SSH> <IP máy chủ> > kh
gh secret set DEPLOY_SSH_KEY < gha_deploy
gh secret set DEPLOY_KNOWN_HOSTS < kh
gh secret set DEPLOY_HOST --body <IP máy chủ>
gh secret set DEPLOY_PORT --body <cổng SSH>
rm gha_deploy
```

Với khóa này, lệnh SSH nào khác SHA 40 ký tự đều bị từ chối ("Cần SHA đủ 40 ký tự"); khóa lộ thì người cầm chỉ cập
nhật được máy chủ sang một commit trong 50 commit gần nhất của `main`. Khi sửa `deploy/cap_nhat.sh` phải chạy lại lệnh `install` ở trên.
Tắt tự cập nhật: xóa dòng `github-actions-deploy` trong `/root/.ssh/authorized_keys`. Cách cập nhật bằng tay ở trên vẫn
dùng được, chạy tay script: `sudo doantn-cap-nhat <SHA>`.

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
