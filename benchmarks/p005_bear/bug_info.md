# Bug info (harness)

- **Type:** logic / off-by-one (strict vs non-strict)
- **Trigger:** `a==b` (vd. `1 1`) → buggy `0`, đúng `1`
- **Sample:** `4 7` vẫn pass; `4 9` LỘ lỗi (sau 2 năm a = b = 36 → buggy dừng, in `2`, đúng `3`)
