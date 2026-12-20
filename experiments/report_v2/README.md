# Kết quả so sánh trên tập kiểm 90 bài (Chương 4 báo cáo)

Thư mục này lưu số liệu của Chương 4: chín cách sinh test chạy trên 90 bài Olympic Tin học Sinh viên và ICPC Việt Nam
2024–2026 trong `benchmarks_v2/`, mỗi bài ba bản lỗi (270 bản lỗi) và một bản code đúng (90 bản). Mười bài của tập
phát triển (`icpc24_k`, `icpc25_d`, `icpc25_f`, `icpc26_k`, `olp24_kc1`, `olp24_kc2`, `olp25_kc3`, `olp26_ct1`,
`olp26_kc1`, `olp26_kc2`) không có ở đây.

Các lượt chạy ngày 19/12/2026 ở commit `3273401`, LLM là DeepSeek `deepseek-chat`, `--jobs 2`, không Docker.

## Nội dung

| Đường dẫn | Nội dung |
|---|---|
| `ketqua/free/` | H, T, ST, FZ, seed 0, không LLM |
| `ketqua/free_r/` | R, seed 0–4 |
| `ketqua/full_r1/` | TL-full (sáu mục tiêu), oracle `reference` |
| `ketqua/comp_r1/` | LG, L0 |
| `ketqua/cb_r1/` | CB trên 270 bản lỗi và 90 bản đúng |
| `ketqua/full_auto/` | TL-full, oracle `auto`, trên 270 bản lỗi và 90 bản đúng |
| `ketqua/comp_auto/` | LG và CB, oracle `auto`, trên 270 bản lỗi và 90 bản đúng (lời giải vét cạn lấy lại từ cùng bộ nhớ đệm câu trả lời LLM với `full_auto`) |
| `runs_json.tar.xz` | JSON từng lượt của bảy thư mục trên (4.680 tệp) |
| `res.json`, `table.txt` | Bảng tổng hợp theo cấu hình và loại lỗi (Bảng 4.4, Hình 4.1) |
| `khong_loi_giai.txt` | Bảng 4.10: TL-full, LG, CB khi không có lời giải mẫu, kèm kiểm định McNemar |
| `ch4.txt` | Các chỉ số còn lại của Chương 4: độ phủ, chi phí theo mục tiêu, độ trễ, định vị, theo nhóm |
| `KetLuan_SoSanh.md` | Bảng so sánh và đoạn kết luận viết từ `res.json` |
| `h4_sosanh.png` | Hình 4.1 |
| `ana/` | Script tạo các tệp trên, và script đã dùng để chạy (`check.sh`, `prep.py`, `run.sh`) |

Mỗi thư mục trong `ketqua/` có `runs.csv` (một dòng một lượt) và `harness.json` (lệnh, commit, mô hình). Trong JSON từng
lượt, trường `result.generation.stats.answer` của CB (nguyên văn câu trả lời chatbot) đã được xóa vì có đoạn chép lại
đề; các cột `cb_*` trong `runs.csv` giữ phần đã chấm từ câu trả lời đó. Đề (`problem.md`) không có trong kho mã công khai.

## Tạo lại bảng và hình

```bash
cd experiments/report_v2
tar -xJf runs_json.tar.xz -C ketqua      # ana/ketluan.py và ana/khong_loi_giai.py cần JSON từng lượt
python3 ana/table.py > table.txt       # ghi res.json
python3 ana/ch4.py > ch4.txt
python3 ana/fig_ch4.py                 # ghi h4_sosanh.png
python3 ana/ketluan.py                 # ghi KetLuan_SoSanh.md
python3 ana/khong_loi_giai.py > khong_loi_giai.txt
```

Bốn lệnh trên cho đúng các tệp đang lưu. `ana/ch4.py` đọc thêm `source.yaml` trong `benchmarks_v2/` để chia theo nguồn
đề và độ khó.

## Chạy lại thực nghiệm

`ana/check.sh` kiểm từng bài bằng `scripts/bench_v2.py check --stress 2000`. `ana/run.sh` gọi `ana/prep.py` để dựng
thư mục chạy cho từng bản lỗi và bản đúng, rồi chạy các cấu hình như bảng trên; `run.sh free` chỉ chạy phần không gọi
LLM, `run.sh paid` chỉ chạy phần gọi DeepSeek (cần `DEEPSEEK_API_KEY`). Lượt đã có kết quả được bỏ qua. Toàn bộ phần
gọi DeepSeek tốn khoảng 9,5 triệu token cho TL-full và 13,3 triệu cho TL-full với oracle `auto`; câu trả lời của mô hình không
tất định nên chạy lại cho số gần, không trùng từng lượt.
