# Bug info (harness)

- **Loại:** memory / stack-buffer-overflow (ghi ngoài mảng cục bộ)
- **Dòng:** `st[top] = a[i];` với `int st[20]`; khi đẩy quá 20 phần tử thì ghi `st[20]` trở đi
- **Test tối thiểu:** 21 giá trị đôi một khác nhau (vd 1..21) → đều bị đẩy vào, `top` đạt 20 rồi ghi `st[20]`
- **Sample còn pass không:** còn — các sample có độ sâu ngăn xếp ≤ 2
- **Nguyên nhân:** ngăn xếp thủ công cố định 20 phần tử trong khi dãy dài tới 40
