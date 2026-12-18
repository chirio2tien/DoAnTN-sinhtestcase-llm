# Mở rộng benchmark v2 lên 100 bài

Hướng dẫn cho phiên Claude Code chạy trên máy cá nhân, là nơi đọc được đề trên VNOI. Mười bài hiện có là tập
phát triển: các cải tiến của vòng LLM (mục tiêu `gen`, `hunt`, TL-full) đã được chỉnh khi nhìn kết quả trên chúng.
Chín mươi bài thêm vào là tập kiểm, chưa ai nhìn khi thiết kế; số liệu so sánh trong báo cáo lấy từ tập này.

Tập phát triển (không thêm bản lỗi, không sửa): `icpc24_k`, `icpc25_d`, `icpc25_f`, `icpc26_k`, `olp24_kc1`,
`olp24_kc2`, `olp25_kc3`, `olp26_ct1`, `olp26_kc1`, `olp26_kc2`.

Cấu trúc một bài, trường bắt buộc và bảng phân loại lỗi: xem [README.md](README.md).

## Chọn đề

| Nguồn | Số bài |
|---|---|
| Olympic Tin học Sinh viên 2024, 2025, 2026 (các khối Không chuyên, Chuyên tin, Siêu cúp) | 55 |
| ICPC Việt Nam (vòng quốc gia và vòng khu vực châu Á tổ chức tại Việt Nam) 2024–2026 | 35 |

Thiếu đề ở một nguồn thì bù bằng nguồn kia, rồi bằng đề Việt Nam trên Codeforces Gym; ghi `url` đúng nơi lấy đề.

Bỏ qua bài thuộc các loại sau, vì pipeline chấm bằng so khớp output với oracle:

- có nhiều output đúng (in một cách xây dựng bất kỳ, một đường đi bất kỳ);
- in số thực;
- tương tác, hoặc input không có giới hạn rõ;
- không viết được `brute.py` chạy kịp trên input nhỏ.

Rải độ khó: khoảng 30 bài dễ, 40 bài trung bình, 20 bài khó (ghi trường `difficulty`). Không lấy hai bài gần như cùng
một đề.

## Bản lỗi

Mỗi bài 3 bản lỗi, tổng 270. Tỉ lệ loại lỗi giữ gần tập phát triển (17 logic, 7 tle, 3 memory, 3 ub trên 30):

| `type` | Số bản lỗi |
|---|---|
| logic | khoảng 160 |
| tle | khoảng 55 |
| memory | khoảng 27 |
| ub | khoảng 27 |

Quy tắc cho từng bản lỗi:

- Chỉ một lỗi. `check` từ chối bản lỗi lộ thêm loại lỗi khác ngoài `type` đã ghi.
- Ưu tiên `samples_pass: true`: bản lỗi qua mọi ví dụ của đề, giống lỗi sinh viên nộp thật. Bản lỗi sai ngay ví dụ
  thì cấu hình nào cũng bắt, không phân biệt được các cách sinh test.
- Lấy từ bài nộp sai thật trên Codeforces khi có (`origin: codeforces_submission`, kèm `submission_url`); còn lại viết
  tay theo bảng phân loại lỗi.
- Ba bản lỗi của một bài khác `category` khi được.
- Bản lỗi tle phải chạy đúng output trên input nhỏ, chỉ chậm trên input lớn.

## Đặt tên

- Mã bài: `olp<yy>_<khối><số>` (khối `kc` Không chuyên, `ct` Chuyên tin, `sc` Siêu cúp), `icpc<yy>_<chữ cái>`;
  vòng khu vực thêm hậu tố `r`, ví dụ `icpc25r_c`. Mã gym: `gym<id>_<chữ cái>`.
- Mã bản lỗi: `b1_<mô tả ngắn>`, `b2_…`, `b3_…`, chữ thường, gạch dưới.

## Mỗi đợt

Làm theo đợt 10–20 bài:

```bash
git pull origin myfb/gracious-ride-kcbm35
python scripts/bench_v2.py check --stress 2000 <pid> ...   # chỉ các bài mới của đợt
git add benchmarks_v2/<pid> ...                            # problem.md bị .gitignore chặn, không ép thêm
git commit -m "benchmark v2: thêm <n> bài (<nguồn>)"
git push origin myfb/gracious-ride-kcbm35
# đề nguyên văn gửi riêng, không qua git:
zip benchmarks_v2_problem_md_dot<k>.zip benchmarks_v2/<pid>/problem.md ...
```

Chỉ đẩy bài qua hết `check`. Bài không qua sau hai lần sửa thì bỏ, chọn bài khác cùng nguồn.

Phía phiên đám mây, sau mỗi đợt: kéo nhánh, giải nén `problem.md`, chạy lại `check` với `--stress 2000`, rồi mới đưa
bài vào lượt chạy so sánh.
