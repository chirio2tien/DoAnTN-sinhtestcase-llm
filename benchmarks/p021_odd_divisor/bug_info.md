# Bug info (harness)

- **Loại:** tle — đúng nhưng O(sqrt(n)) mỗi test, chỉ chậm ở đầu vào đặc biệt (lũy thừa của 2)
- **Dòng:** 8 — `for (long long d = 2; d * d <= n; d++)` trong `hasOddDivisor`; vòng lặp chỉ dừng sớm khi gặp ước lẻ
- **Test tối thiểu:** 10^4 test `70368744177664` (= 2^46) → mỗi test ≈ 8.4·10^6 vòng (đo được ≈ 26 ms/test, cả test ≈ 260 s), reference ≈ 0.005 s
- **Sample còn pass không:** còn — sample lớn nhất là 2^40, chỉ ≈ 10^6 vòng
- **Nguyên nhân:** n không có ước lẻ > 1 khi và chỉ khi n là lũy thừa của 2; chỉ cần chia n cho 2 tới khi lẻ rồi so với 1
- **Bộ sinh truyền thống:** không bắt — ca lớn nhất là 10^4 số `10^14` (= 2^14·5^14) và số random; các số này có ước lẻ nhỏ (vd 5) nên vòng lặp dừng sớm, buggy chạy < 0.05 s. Cần sinh đúng dạng "nhiều lũy thừa của 2 lớn"
