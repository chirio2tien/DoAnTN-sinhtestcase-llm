# Benchmark

Mỗi bài là một thư mục `pNNN_ten_bai/` gồm:

| File | Nội dung |
|---|---|
| `problem.md` | Tóm tắt đề bài, nguồn (link Codeforces...), rating |
| `buggy.cpp` | Lời giải CÓ LỖI cần hệ thống phát hiện |
| `reference.cpp` | Bản cài đặt tham chiếu đúng (brute-force được, chỉ cần đúng) |
| `constraints.yaml` | Ràng buộc input: số lượng, miền giá trị, format |
| `bug_info.md` | Đáp án chấm: dòng lỗi, loại lỗi, nguyên nhân — dùng chấm Gate 5 |

Kế hoạch: 20–30 bài Codeforces rating 800–1800 + 2–3 bài ~2500 làm case study.
`bug_info.md` không bao giờ được đưa vào prompt của LLM — nó chỉ dùng để chấm điểm.