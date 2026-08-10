# Bug info (harness)

- **Type:** logic (missing max(0, …))
- **Trigger:** khi `n >= need` (ví dụ `k=1 n=100 w=1`) → buggy in số âm
- **Sample:** sample `3 17 4` vẫn pass vì cần mượn 13
