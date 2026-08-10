# Benchmarks

Mỗi bài phục vụ **sản phẩm** và **thực nghiệm** khác nhau:

## File bắt buộc (pipeline sản phẩm được đọc)

| File | Vai trò |
|---|---|
| `problem.md` | Đề bài + sample tests (như trên Codeforces) |
| `buggy.cpp` / `buggy.py` | Submission sai cần kiểm thử |
| `constraints.yaml` | Ràng buộc input (có thể trích từ đề) |
| `bug_info.md` | “Đáp án chấm điểm” cho lớp explainer (dòng lỗi, loại lỗi) |

## File chỉ dùng trong harness thực nghiệm (pipeline KHÔNG được nhìn)

| File | Vai trò |
|---|---|
| `reference.cpp` | Bản đúng — chỉ để đo **oracle accuracy** (brute-force tự sinh có thật sự đúng không) |

## Vì sao không đưa reference vào sản phẩm

Nếu người dùng đã có đáp án chuẩn thì họ không cần hệ thống này.
Oracle của sản phẩm = brute-force do `src/solver` sinh từ đề, đã verify bằng sample.