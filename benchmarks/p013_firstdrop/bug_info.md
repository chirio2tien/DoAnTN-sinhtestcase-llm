# Bug info (harness)

- **Loại:** memory / heap-buffer-overflow (đọc ngoài mảng)
- **Dòng:** vòng lặp trong `firstDrop` chạy `i` tới `n-1`, đọc `a[i+1]` = `a[n]` khi `i = n-1`
- **Test tối thiểu:** `3` / `1 2 3` (dãy không giảm) → đọc `a[3]` ngoài vector kích thước 3
- **Sample còn pass không:** còn — cả hai sample có điểm tụt sớm nên vòng lặp thoát trước khi chạm biên
- **Nguyên nhân:** điều kiện lặp phải là `i + 1 < n`; chỉ lộ khi dãy không có điểm tụt
