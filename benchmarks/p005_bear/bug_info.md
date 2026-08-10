# Bug info (harness)

- **Type:** logic / off-by-one (strict vs non-strict)
- **Trigger:** `a==b` (vd. `1 1`) → buggy `0`, đúng `1`
- **Sample:** `4 7` và `4 9` vẫn pass
