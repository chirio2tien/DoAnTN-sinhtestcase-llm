# Bug info (harness)

- **Loại:** ub / signed-integer-overflow
- **Dòng:** `long long s = a * b;` — `a*b` tính trong kiểu int rồi mới gán vào long long
- **Test tối thiểu:** `100000 100000` → tích 1e10 vượt INT_MAX (~2.1e9)
- **Sample còn pass không:** còn — tích các sample nhỏ, không tràn
- **Nguyên nhân:** phải ép một toán hạng sang long long trước khi nhân, vd `(long long)a * b`
