# Bug info (harness)

- **Loại:** logic — nhánh lồng hiếm (`cnt[2]` lẻ **và** sau khi ghép với nhóm 3 còn đúng 1 nhóm 1)
- **Dòng:** 30–31 — `if (ones >= 2) { ones -= 2; }` trong `minTaxis`; đúng phải là `ones = max(0, ones - 2)`
- **Test tối thiểu:** `2` / `2 1` → buggy `2`, đúng `1`
- **Sample còn pass không:** có — cả 2 sample đều pass (sample không có ca nhóm 2 lẻ + 1 nhóm 1 dư)
- **Nguyên nhân:** xe chở nhóm 2 dư còn 2 chỗ; khi chỉ còn 1 nhóm 1, code không cho nhóm này lên xe đó nên `carsForOnes(1)` mở thêm một xe.
- **Bộ sinh truyền thống:** có bắt — special case `2\n1 2` (dãy tăng dần n=2).
