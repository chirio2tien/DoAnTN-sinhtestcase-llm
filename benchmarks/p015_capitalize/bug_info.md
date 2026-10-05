# Bug info (harness)

- **Loại:** memory / stack-buffer-overflow (ghi ngoài buffer)
- **Dòng:** `strcpy(buf, s.c_str())` với `char buf[11]`; từ dài 11 cần 12 byte (kèm '\0')
- **Test tối thiểu:** `abcdefghijk` (11 ký tự) → strcpy ghi 12 byte vào buffer 11 byte
- **Sample còn pass không:** còn — sample dài ≤ 5
- **Nguyên nhân:** buffer phải cỡ max_len+1; hoặc dùng std::string trực tiếp
