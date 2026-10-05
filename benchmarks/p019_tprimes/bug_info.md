# Bug info (harness)

- **Loại:** tle — đúng nhưng quá chậm: đếm ước bằng thử chia tới sqrt(x) cho từng số, O(n·sqrt(x))
- **Dòng:** 6 — `for (long long d = 1; d * d <= x; d++)` trong `countDivisors`; ở giới hạn n = 10^5, x ≈ 10^12 cần ≈ 10^11 phép chia
- **Test tối thiểu:** 20000 số `999966000289` (= 999983², 999983 nguyên tố) → mỗi số ≈ 10^6 vòng (đo được ≈ 3 ms/số, cả test ≈ 60 s), reference xong trong ≈ 0.02 s
- **Sample còn pass không:** còn — sample chỉ có 4, 5, 6
- **Nguyên nhân:** chỉ cần biết x có là bình phương của số nguyên tố: sàng nguyên tố tới 10^6 một lần, lấy căn nguyên r của x rồi kiểm tra r*r == x và r nguyên tố
- **Bộ sinh truyền thống:** có bắt — ca biên n = 10^5 dạng `1 10^12 1 10^12 …` (≈ 800 KB) và các ca random lớn đều vượt 2 giây; ca toàn 10^12 với n = 10^5 (≈ 1.4 MB) bị loại vì vượt 1 MB
