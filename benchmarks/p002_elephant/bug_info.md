# Bug info (harness)

- **Type:** logic / off-by-one (missing ceiling)
- **Trigger:** `x=1` … `x=4` → buggy prints `0`, correct is `1`
- **Sample still passes:** sample `5` and `10` are multiples of 5, so `x / 5` happens to be correct
