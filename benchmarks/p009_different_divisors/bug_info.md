# Bug info (harness)

- **Loại:** logic — off-by-one ở biên vòng lặp trong cùng (main → smallestAnswer → nextPrime → isPrime)
- **Dòng:** 6 — `for (long long i = 2; i * i < x; i++)`; đúng phải là `i * i <= x`
- **Test tối thiểu:** `1` / `3` → buggy `28` (coi 4 là số nguyên tố), đúng `55`
- **Sample còn pass không:** có — d = 1, 2 không chạm tới số chính phương nào khi tìm số nguyên tố
- **Nguyên nhân:** chỉ sai khi giá trị đang xét đúng bằng bình phương một số nguyên tố, và nextPrime gặp nó trước số nguyên tố kế tiếp.
- **Bộ sinh truyền thống:** có bắt — test random nhỏ có d = 24/9/… (`4\n24\n17\n30\n9`).
