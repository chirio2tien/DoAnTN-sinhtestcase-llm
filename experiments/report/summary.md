# Kết quả thực nghiệm đối chứng

Nguồn: `experiments/results/full/runs.csv` · TL dùng K_max = 3 trong bảng chính

## Tổng quan dữ liệu

- 432 lượt trong runs.csv, 24 benchmark; 384 lượt dùng cho bảng chính.
- Loại khỏi bảng: lượt hỏng (`error`) và lượt TL/RL còn thiếu câu trả lời LLM (`llm_missing` > 0).

| Cấu hình | n lượt dùng | số seed | loại: lỗi | loại: thiếu LLM | oracle ≠ reference | thời gian pipeline (s/lượt) | tổng wall (s) |
|---|---|---|---|---|---|---|---|
| R (ngẫu nhiên) | 120 | 5 | 0 | 0 | 0 | 11.3 ± 0.4 (n=120, 5 seed) | 1366 |
| T (truyền thống) | 24 | 1 | 0 | 0 | 0 | 13.9 (n=24) | 336 |
| TL (truyền thống + LLM) [all] | 24 | 1 | 0 | 0 | 0 | 16.6 (n=24) | 403 |
| TL (truyền thống + LLM) [branch] | 24 | 1 | 0 | 0 | 0 | 14.3 (n=24) | 345 |
| TL (truyền thống + LLM) [boundary] | 24 | 1 | 0 | 0 | 0 | 14.4 (n=24) | 347 |
| TL (truyền thống + LLM) [perf] | 24 | 1 | 0 | 0 | 0 | 15.4 (n=24) | 373 |
| TL (truyền thống + LLM) [spec] | 24 | 1 | 0 | 0 | 0 | 14.7 (n=24) | 355 |
| RL (ngẫu nhiên + LLM) [all] | 120 | 5 | 0 | 0 | 0 | 14.3 ± 0.4 (n=120, 5 seed) | 1737 |

## Tỷ lệ phát hiện lỗi cài sẵn

`detected` = pipeline báo đúng loại lỗi của bug.yaml (logic → logic_mismatch, memory → memory_error, ub → undefined_behavior, tle → tle; memory còn tính undefined_behavior khi UBSan báo out-of-bounds-index). Giá trị %, kèm n lượt.

| Cấu hình | Tổng | logic | memory | ub | tle | deep_branch | traditional_catches = false |
|---|---|---|---|---|---|---|---|
| R (ngẫu nhiên) | 65.0 ± 8.1 (n=120, 5 seed) | 58.7 ± 8.7 (n=75, 5 seed) | 95.0 ± 11.2 (n=20, 5 seed) | 70.0 ± 27.4 (n=10, 5 seed) | 53.3 ± 18.3 (n=15, 5 seed) | 47.7 ± 8.4 (n=65, 5 seed) | 8.0 ± 11.0 (n=25, 5 seed) |
| T (truyền thống) | 75.0 (n=24) | 73.3 (n=15) | 100.0 (n=4) | 50.0 (n=2) | 66.7 (n=3) | 53.8 (n=13) | 0.0 (n=5) |
| TL (truyền thống + LLM) [all] | 95.8 (n=24) | 93.3 (n=15) | 100.0 (n=4) | 100.0 (n=2) | 100.0 (n=3) | 92.3 (n=13) | 80.0 (n=5) |
| TL (truyền thống + LLM) [branch] | 75.0 (n=24) | 73.3 (n=15) | 100.0 (n=4) | 50.0 (n=2) | 66.7 (n=3) | 53.8 (n=13) | 0.0 (n=5) |
| TL (truyền thống + LLM) [boundary] | 79.2 (n=24) | 73.3 (n=15) | 100.0 (n=4) | 100.0 (n=2) | 66.7 (n=3) | 61.5 (n=13) | 0.0 (n=5) |
| TL (truyền thống + LLM) [perf] | 83.3 (n=24) | 80.0 (n=15) | 100.0 (n=4) | 50.0 (n=2) | 100.0 (n=3) | 69.2 (n=13) | 40.0 (n=5) |
| TL (truyền thống + LLM) [spec] | 91.7 (n=24) | 93.3 (n=15) | 100.0 (n=4) | 100.0 (n=2) | 66.7 (n=3) | 84.6 (n=13) | 60.0 (n=5) |
| RL (ngẫu nhiên + LLM) [all] | 95.0 ± 1.9 (n=120, 5 seed) | 93.3 ± 0.0 (n=75, 5 seed) | 95.0 ± 11.2 (n=20, 5 seed) | 100.0 ± 0.0 (n=10, 5 seed) | 100.0 ± 0.0 (n=15, 5 seed) | 92.3 ± 0.0 (n=65, 5 seed) | 80.0 ± 0.0 (n=25, 5 seed) |

![Tỷ lệ phát hiện](charts/detection_rate.png)

### Theo từng benchmark

Ô = số lượt phát hiện / số lượt.

| Benchmark | loại | deep_branch | traditional_catches | R | T | TL-all | TL-branch | TL-boundary | TL-perf | TL-spec | RL-all |
|---|---|---|---|---|---|---|---|---|---|---|---|
| p001_example | logic | 0 | 1 | 1/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p002_elephant | logic | 0 | 1 | 5/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p003_domino | logic | 0 | 1 | 5/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p004_bananas | logic | 0 | 1 | 4/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p005_bear | logic | 0 | 1 | 5/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p006_taxi | logic | 1 | 1 | 4/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p007_odd_selection | logic | 1 | 1 | 0/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p008_advantage | logic | 1 | 1 | 5/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p009_different_divisors | logic | 1 | 1 | 5/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p010_distracted | logic | 1 | 0 | 0/5 | 0/1 | 1/1 | 0/1 | 0/1 | 0/1 | 1/1 | 5/5 |
| p011_last_year | logic | 1 | 0 | 0/5 | 0/1 | 1/1 | 0/1 | 0/1 | 1/1 | 1/1 | 5/5 |
| p012_make_good | logic | 1 | 0 | 2/5 | 0/1 | 1/1 | 0/1 | 0/1 | 0/1 | 1/1 | 5/5 |
| p013_firstdrop | memory | 1 | — | 5/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p014_maxfreq | memory | 0 | — | 5/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p015_capitalize | memory | 0 | — | 4/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 4/5 |
| p016_area | ub | 0 | — | 5/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p017_water | ub | 1 | — | 2/5 | 0/1 | 1/1 | 0/1 | 1/1 | 0/1 | 1/1 | 5/5 |
| p018_stackreduce | memory | 0 | — | 5/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p019_tprimes | tle | 0 | 1 | 5/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p020_distinct_split | tle | 0 | 1 | 3/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p021_odd_divisor | tle | 1 | 0 | 0/5 | 0/1 | 1/1 | 0/1 | 0/1 | 1/1 | 0/1 | 5/5 |
| p022_alphabetical | logic | 1 | 0 | 0/5 | 0/1 | 0/1 | 0/1 | 0/1 | 0/1 | 0/1 | 0/5 |
| p023_increasing | logic | 1 | 1 | 5/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |
| p024_xxxxx | logic | 1 | 1 | 3/5 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 5/5 |

## Kiểm định McNemar so với T

Cặp theo bài, seed 0. b = cấu hình phát hiện mà T không, c = ngược lại. p: McNemar chính xác hai phía.

| Cấu hình | số bài | b | c | p |
|---|---|---|---|---|
| R (ngẫu nhiên) | 24 | 0 | 4 | 0.1250 |
| TL (truyền thống + LLM) [all] | 24 | 5 | 0 | 0.0625 |
| TL (truyền thống + LLM) [branch] | 24 | 0 | 0 | 1.0000 |
| TL (truyền thống + LLM) [boundary] | 24 | 1 | 0 | 1.0000 |
| TL (truyền thống + LLM) [perf] | 24 | 2 | 0 | 0.5000 |
| TL (truyền thống + LLM) [spec] | 24 | 4 | 0 | 0.1250 |
| RL (ngẫu nhiên + LLM) [all] | 24 | 5 | 0 | 0.0625 |

## Độ phủ nhánh (llvm-cov)

`branch_cov_final` = % phía nhánh đã chạy của chương trình lỗi sau suite nhỏ + vòng sau suite (LLM bù khoảng trống với TL/RL, vòng guided ngẫu nhiên với R/T). TL/RL kèm độ phủ trước vòng LLM.

| Benchmark | R (ngẫu nhiên) | T (truyền thống) | TL (truyền thống + LLM) [all] | TL (truyền thống + LLM) [branch] | TL (truyền thống + LLM) [boundary] | TL (truyền thống + LLM) [perf] | TL (truyền thống + LLM) [spec] | RL (ngẫu nhiên + LLM) [all] |
|---|---|---|---|---|---|---|---|---|
| p001_example | 100.0 ± 0.0 (n=5) | 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p002_elephant | — (n=5) | — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=5) |
| p003_domino | — (n=5) | — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=5) |
| p004_bananas | — (n=5) | — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=5) |
| p005_bear | 100.0 ± 0.0 (n=5) | 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p006_taxi | 100.0 ± 0.0 (n=5) | 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p007_odd_selection | 93.8 ± 0.0 (n=5) | 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 93.8 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p008_advantage | 100.0 ± 0.0 (n=5) | 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p009_different_divisors | 90.0 ± 0.0 (n=5) | 90.0 (n=1) | 90.0 → 90.0 (n=1) | 90.0 → 90.0 (n=1) | 90.0 → 90.0 (n=1) | 90.0 → 90.0 (n=1) | 90.0 → 90.0 (n=1) | 90.0 ± 0.0 → 90.0 ± 0.0 (n=5) |
| p010_distracted | 100.0 ± 0.0 (n=5) | 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p011_last_year | 100.0 ± 0.0 (n=5) | 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p012_make_good | 100.0 ± 0.0 (n=5) | 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p013_firstdrop | 75.0 ± 0.0 (n=5) | 75.0 (n=1) | 75.0 → 75.0 (n=1) | 75.0 → 75.0 (n=1) | 75.0 → 75.0 (n=1) | 75.0 → 75.0 (n=1) | 75.0 → 75.0 (n=1) | 75.0 ± 0.0 → 75.0 ± 0.0 (n=5) |
| p014_maxfreq | 87.5 ± 0.0 (n=5) | 87.5 (n=1) | 87.5 → 87.5 (n=1) | 87.5 → 87.5 (n=1) | 87.5 → 87.5 (n=1) | 87.5 → 87.5 (n=1) | 87.5 → 87.5 (n=1) | 87.5 ± 0.0 → 87.5 ± 0.0 (n=5) |
| p015_capitalize | 50.0 ± 0.0 (n=5) | 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 ± 0.0 → 50.0 ± 0.0 (n=5) |
| p016_area | 50.0 ± 0.0 (n=5) | 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 ± 0.0 → 50.0 ± 0.0 (n=5) |
| p017_water | 50.0 ± 0.0 (n=5) | 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 → 50.0 (n=1) | 50.0 ± 0.0 → 50.0 ± 0.0 (n=5) |
| p018_stackreduce | 90.0 ± 0.0 (n=5) | 90.0 (n=1) | 90.0 → 90.0 (n=1) | 90.0 → 90.0 (n=1) | 90.0 → 90.0 (n=1) | 90.0 → 90.0 (n=1) | 90.0 → 90.0 (n=1) | 90.0 ± 0.0 → 90.0 ± 0.0 (n=5) |
| p019_tprimes | 100.0 ± 0.0 (n=5) | 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p020_distinct_split | 100.0 ± 0.0 (n=5) | 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p021_odd_divisor | 100.0 ± 0.0 (n=5) | 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p022_alphabetical | 97.5 ± 3.4 (n=5) | 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 97.5 ± 3.4 → 100.0 ± 0.0 (n=5) |
| p023_increasing | 100.0 ± 0.0 (n=5) | 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p024_xxxxx | 94.4 ± 0.0 (n=5) | 94.4 (n=1) | 94.4 → 94.4 (n=1) | 94.4 → 94.4 (n=1) | 94.4 → 94.4 (n=1) | 94.4 → 94.4 (n=1) | 94.4 → 94.4 (n=1) | 94.4 ± 0.0 → 94.4 ± 0.0 (n=5) |
| **Trung bình các benchmark** | 89.4 ± 0.2 (n=105, 5 seed) | 89.9 (n=21) | 89.9 (n=21) | 89.9 (n=21) | 89.9 (n=21) | 89.9 (n=21) | 89.9 (n=21) | 89.9 ± 0.0 (n=105, 5 seed) |

![Độ phủ nhánh](charts/branch_coverage.png)

## Độ phủ biên

Điểm biên = phép so sánh giữa hai toán hạng số học (biên: hai vế bằng nhau) và phép chia/lấy dư nguyên (biên: số chia = 0) trong chương trình lỗi, đo bằng bản cài lời gọi đo (src/static_analysis/boundary.py). Độ phủ biên = điểm đã chạm biên / điểm được chạy tới. Ô = sau suite thuật toán → cuối (sau vòng LLM với TL/RL, vòng guided với R/T); `—` = không đo được.

| Benchmark | R (ngẫu nhiên) | T (truyền thống) | TL (truyền thống + LLM) [all] | TL (truyền thống + LLM) [branch] | TL (truyền thống + LLM) [boundary] | TL (truyền thống + LLM) [perf] | TL (truyền thống + LLM) [spec] | RL (ngẫu nhiên + LLM) [all] |
|---|---|---|---|---|---|---|---|---|
| p001_example | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p002_elephant | — → — (n=5) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=5) |
| p003_domino | — → — (n=5) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=5) |
| p004_bananas | — → — (n=5) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=5) |
| p005_bear | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p006_taxi | 86.7 ± 18.2 → 86.7 ± 18.2 (n=5) | 66.7 → 66.7 (n=1) | 66.7 → 100.0 (n=1) | 66.7 → 66.7 (n=1) | 66.7 → 100.0 (n=1) | 66.7 → 66.7 (n=1) | 66.7 → 100.0 (n=1) | 86.7 ± 18.2 → 100.0 ± 0.0 (n=5) |
| p007_odd_selection | 80.0 ± 0.0 → 80.0 ± 0.0 (n=5) | 83.3 → 83.3 (n=1) | 83.3 → 100.0 (n=1) | 83.3 → 83.3 (n=1) | 83.3 → 100.0 (n=1) | 83.3 → 83.3 (n=1) | 83.3 → 100.0 (n=1) | 80.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p008_advantage | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p009_different_divisors | 75.0 ± 0.0 → 75.0 ± 0.0 (n=5) | 75.0 → 75.0 (n=1) | 75.0 → 75.0 (n=1) | 75.0 → 75.0 (n=1) | 75.0 → 75.0 (n=1) | 75.0 → 75.0 (n=1) | 75.0 → 75.0 (n=1) | 75.0 ± 0.0 → 75.0 ± 0.0 (n=5) |
| p010_distracted | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p011_last_year | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p012_make_good | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p013_firstdrop | 66.7 ± 23.6 → 66.7 ± 23.6 (n=5) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 66.7 ± 23.6 → 100.0 ± 0.0 (n=5) |
| p014_maxfreq | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p015_capitalize | — → — (n=5) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=5) |
| p016_area | — → — (n=5) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=1) | — → — (n=5) |
| p017_water | 40.0 ± 54.8 → 40.0 ± 54.8 (n=5) | 0.0 → 0.0 (n=1) | 0.0 → 100.0 (n=1) | 0.0 → 0.0 (n=1) | 0.0 → 100.0 (n=1) | 0.0 → 0.0 (n=1) | 0.0 → 100.0 (n=1) | 40.0 ± 54.8 → 100.0 ± 0.0 (n=5) |
| p018_stackreduce | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p019_tprimes | 83.3 ± 0.0 → 83.3 ± 0.0 (n=5) | 83.3 → 83.3 (n=1) | 83.3 → 83.3 (n=1) | 83.3 → 83.3 (n=1) | 83.3 → 83.3 (n=1) | 83.3 → 83.3 (n=1) | 83.3 → 83.3 (n=1) | 83.3 ± 0.0 → 83.3 ± 0.0 (n=5) |
| p020_distinct_split | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p021_odd_divisor | 71.4 ± 0.0 → 71.4 ± 0.0 (n=5) | 71.4 → 71.4 (n=1) | 71.4 → 71.4 (n=1) | 71.4 → 71.4 (n=1) | 71.4 → 71.4 (n=1) | 71.4 → 71.4 (n=1) | 71.4 → 71.4 (n=1) | 71.4 ± 0.0 → 71.4 ± 0.0 (n=5) |
| p022_alphabetical | 66.7 ± 0.0 → 66.7 ± 0.0 (n=5) | 66.7 → 66.7 (n=1) | 66.7 → 100.0 (n=1) | 66.7 → 66.7 (n=1) | 66.7 → 100.0 (n=1) | 66.7 → 66.7 (n=1) | 66.7 → 66.7 (n=1) | 66.7 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p023_increasing | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) | 100.0 ± 0.0 → 100.0 ± 0.0 (n=5) |
| p024_xxxxx | 55.6 ± 0.0 → 55.6 ± 0.0 (n=5) | 55.6 → 55.6 (n=1) | 55.6 → 55.6 (n=1) | 55.6 → 55.6 (n=1) | 55.6 → 55.6 (n=1) | 55.6 → 55.6 (n=1) | 55.6 → 55.6 (n=1) | 55.6 ± 0.0 → 55.6 ± 0.0 (n=5) |
| **Trung bình các benchmark** | 85.5 ± 4.5 (n=95, 5 seed) → 85.5 ± 4.5 (n=95, 5 seed) | 84.3 (n=19) → 84.3 (n=19) | 84.3 (n=19) → 94.0 (n=19) | 84.3 (n=19) → 84.3 (n=19) | 84.3 (n=19) → 94.0 (n=19) | 84.3 (n=19) → 84.3 (n=19) | 84.3 (n=19) → 92.2 (n=19) | 85.5 ± 4.5 (n=95, 5 seed) → 94.0 ± 0.0 (n=95, 5 seed) |

![Độ phủ biên](charts/boundary_coverage.png)

## Độ trễ phát hiện

Chỉ tính lượt `detected` = 1 mà lỗi đầu tiên (`first_bug_kind`) đúng loại lỗi cài sẵn; lượt phát hiện nhưng lỗi đầu tiên khác loại được đếm riêng (không suy ra độ trễ). `tests_before_first_bug` = số test đã chấm trước test lộ lỗi; giây tính từ đầu pipeline.

| Cấu hình | n | loại (lỗi đầu khác loại) | trung vị số test | trung bình số test | trung vị giây |
|---|---|---|---|---|---|
| R (ngẫu nhiên) | 78 | 0 | 4.6 ± 2.1 | 7.6 ± 0.3 | 4.27 ± 0.63 |
| T (truyền thống) | 18 | 0 | 8.5 | 10.7 | 3.82 |
| TL (truyền thống + LLM) [all] | 23 | 0 | 14.0 | 18.3 | 4.95 |
| TL (truyền thống + LLM) [branch] | 18 | 0 | 8.5 | 10.7 | 3.99 |
| TL (truyền thống + LLM) [boundary] | 19 | 0 | 11.0 | 12.9 | 4.54 |
| TL (truyền thống + LLM) [perf] | 20 | 0 | 11.0 | 13.0 | 4.43 |
| TL (truyền thống + LLM) [spec] | 22 | 0 | 12.5 | 16.7 | 4.69 |
| RL (ngẫu nhiên + LLM) [all] | 114 | 0 | 13.0 ± 2.3 | 12.6 ± 1.2 | 4.80 ± 0.14 |

![Độ trễ phát hiện](charts/latency.png)

## Chi phí LLM (bù khoảng trống)

Chỉ lời gọi mục đích `llm_branch` (vòng bù khoảng trống, mọi loại mục tiêu; worker chặn mọi mục đích khác). `context_reduction` = 1 − Σ ký tự ngữ cảnh gửi / Σ ký tự toàn bộ mã.

| Cấu hình | n | loại: thiếu replay | mục tiêu / lượt | mục tiêu đạt (%) | lời gọi / lượt | token / lượt | giảm ngữ cảnh (%) | input LLM / lượt |
|---|---|---|---|---|---|---|---|---|
| TL (truyền thống + LLM) [all] | 24 | 0 | 2.3 (n=24) | 38.2 (n=24) | 4.4 (n=24) | 2462 (n=24) | 33.3 (n=17) | 9.3 (n=24) |
| TL (truyền thống + LLM) [branch] | 24 | 0 | 0.1 (n=24) | 0.0 (n=24) | 0.4 (n=24) | 205 (n=24) | 34.4 (n=3) | 0.8 (n=24) |
| TL (truyền thống + LLM) [boundary] | 24 | 0 | 0.5 (n=24) | 38.5 (n=24) | 1.2 (n=24) | 607 (n=24) | 32.4 (n=8) | 3.2 (n=24) |
| TL (truyền thống + LLM) [perf] | 24 | 0 | 0.6 (n=24) | 6.7 (n=24) | 1.8 (n=24) | 1105 (n=24) | 36.4 (n=15) | 1.5 (n=24) |
| TL (truyền thống + LLM) [spec] | 24 | 0 | 1.0 (n=24) | 62.5 (n=24) | 1.0 (n=24) | 536 (n=24) | — | 3.9 (n=24) |
| RL (ngẫu nhiên + LLM) [all] | 120 | 0 | 2.3 ± 0.1 (n=120, 5 seed) | 42.6 ± 2.5 (n=120, 5 seed) | 4.4 ± 0.1 (n=120, 5 seed) | 2435 ± 32 (n=120, 5 seed) | 36.3 ± 1.2 (n=85, 5 seed) | 10.1 ± 0.1 (n=120, 5 seed) |

### TL-all theo benchmark

| Benchmark | mục tiêu | đạt | lời gọi | token | giảm ngữ cảnh | phủ nhánh % |
|---|---|---|---|---|---|---|
| p001_example | 1 | 0 | 1 | 409 | — | 100.0 → 100.0 |
| p002_elephant | 1 | 0 | 1 | 389 | — | — → — |
| p003_domino | 1 | 1 | 1 | 421 | — | — → — |
| p004_bananas | 1 | 1 | 1 | 445 | — | — → — |
| p005_bear | 2 | 0 | 4 | 1635 | 0.144 | 100.0 → 100.0 |
| p006_taxi | 3 | 2 | 5 | 2448 | 0.537 | 100.0 → 100.0 |
| p007_odd_selection | 3 | 2 | 5 | 3100 | 0.44 | 100.0 → 100.0 |
| p008_advantage | 2 | 1 | 4 | 2851 | 0.423 | 100.0 → 100.0 |
| p009_different_divisors | 4 | 1 | 10 | 5953 | 0.275 | 90.0 → 90.0 |
| p010_distracted | 2 | 1 | 4 | 2692 | 0.457 | 100.0 → 100.0 |
| p011_last_year | 2 | 1 | 4 | 2603 | 0.466 | 100.0 → 100.0 |
| p012_make_good | 2 | 1 | 4 | 2322 | 0.649 | 100.0 → 100.0 |
| p013_firstdrop | 3 | 1 | 7 | 3907 | 0.192 | 75.0 → 75.0 |
| p014_maxfreq | 2 | 1 | 4 | 2003 | 0.107 | 87.5 → 87.5 |
| p015_capitalize | 1 | 0 | 1 | 374 | — | 50.0 → 50.0 |
| p016_area | 1 | 1 | 1 | 385 | — | 50.0 → 50.0 |
| p017_water | 2 | 2 | 2 | 739 | 0.073 | 50.0 → 50.0 |
| p018_stackreduce | 2 | 0 | 4 | 2236 | 0.094 | 90.0 → 90.0 |
| p019_tprimes | 2 | 0 | 4 | 2051 | 0.246 | 100.0 → 100.0 |
| p020_distinct_split | 1 | 0 | 1 | 688 | — | 100.0 → 100.0 |
| p021_odd_divisor | 4 | 1 | 8 | 4160 | 0.275 | 100.0 → 100.0 |
| p022_alphabetical | 4 | 2 | 6 | 3633 | 0.638 | 100.0 → 100.0 |
| p023_increasing | 2 | 1 | 4 | 2489 | 0.122 | 100.0 → 100.0 |
| p024_xxxxx | 7 | 1 | 19 | 11143 | 0.528 | 94.4 → 94.4 |

![Chi phí LLM](charts/llm_cost.png)

## Ablation theo loại mục tiêu LLM

Mỗi biến thể chạy các loại mục tiêu trong tập của nó theo thứ tự branch → boundary → perf → spec, loại sau chỉ nhắm khoảng trống còn lại. `đạt` = mục tiêu đạt / mục tiêu (gộp mọi lượt); `lượt lộ lỗi` = số lượt có input của loại đó lộ lỗi bất kỳ (found_by_objective). Ô trống = loại không có trong biến thể.

| Cấu hình | loại mục tiêu | n | mục tiêu / lượt | đạt (%) | lời gọi / lượt | token / lượt | lượt lộ lỗi |
|---|---|---|---|---|---|---|---|
| TL (truyền thống + LLM) [all] | branch | 24 | 0.1 (n=24) | 0.0 (n=24) | 0.4 (n=24) | 205 (n=24) | 3/24 |
| TL (truyền thống + LLM) [all] | boundary | 24 | 0.5 (n=24) | 38.5 (n=24) | 1.2 (n=24) | 607 (n=24) | 4/24 |
| TL (truyền thống + LLM) [all] | perf | 24 | 0.6 (n=24) | 6.7 (n=24) | 1.8 (n=24) | 1114 (n=24) | 7/24 |
| TL (truyền thống + LLM) [all] | spec | 24 | 1.0 (n=24) | 62.5 (n=24) | 1.0 (n=24) | 536 (n=24) | 15/24 |
| TL (truyền thống + LLM) [branch] | branch | 24 | 0.1 (n=24) | 0.0 (n=24) | 0.4 (n=24) | 205 (n=24) | 3/24 |
| TL (truyền thống + LLM) [boundary] | boundary | 24 | 0.5 (n=24) | 38.5 (n=24) | 1.2 (n=24) | 607 (n=24) | 4/24 |
| TL (truyền thống + LLM) [perf] | perf | 24 | 0.6 (n=24) | 6.7 (n=24) | 1.8 (n=24) | 1105 (n=24) | 7/24 |
| TL (truyền thống + LLM) [spec] | spec | 24 | 1.0 (n=24) | 62.5 (n=24) | 1.0 (n=24) | 536 (n=24) | 15/24 |
| RL (ngẫu nhiên + LLM) [all] | branch | 120 | 0.2 ± 0.0 (n=120, 5 seed) | 31.0 ± 8.2 (n=120, 5 seed) | 0.4 ± 0.0 (n=120, 5 seed) | 230 ± 10 (n=120, 5 seed) | 20/120 |
| RL (ngẫu nhiên + LLM) [all] | boundary | 120 | 0.5 ± 0.0 (n=120, 5 seed) | 26.8 ± 6.7 (n=120, 5 seed) | 1.1 ± 0.0 (n=120, 5 seed) | 570 ± 16 (n=120, 5 seed) | 13/120 |
| RL (ngẫu nhiên + LLM) [all] | perf | 120 | 0.6 ± 0.0 (n=120, 5 seed) | 9.0 ± 3.2 (n=120, 5 seed) | 1.8 ± 0.0 (n=120, 5 seed) | 1098 ± 19 (n=120, 5 seed) | 37/120 |
| RL (ngẫu nhiên + LLM) [all] | spec | 120 | 1.0 ± 0.0 (n=120, 5 seed) | 73.3 ± 2.3 (n=120, 5 seed) | 1.0 ± 0.0 (n=120, 5 seed) | 536 ± 0 (n=120, 5 seed) | 88/120 |

### Loại mục tiêu có input lộ lỗi, theo benchmark

| Benchmark | loại lỗi cài | TL (truyền thống + LLM) [all] | TL (truyền thống + LLM) [branch] | TL (truyền thống + LLM) [boundary] | TL (truyền thống + LLM) [perf] | TL (truyền thống + LLM) [spec] | RL (ngẫu nhiên + LLM) [all] |
|---|---|---|---|---|---|---|---|
| p001_example | logic | — | — | — | — | — | spec |
| p002_elephant | logic | — | — | — | — | — | spec |
| p003_domino | logic | spec | — | — | — | spec | spec |
| p004_bananas | logic | spec | — | — | — | spec | spec |
| p005_bear | logic | — | — | — | — | — | spec |
| p006_taxi | logic | spec | — | — | — | spec | spec |
| p007_odd_selection | logic | boundary, spec | — | boundary | — | spec | branch, spec |
| p008_advantage | logic | spec | — | — | — | spec | spec |
| p009_different_divisors | logic | branch, boundary, perf, spec | branch | boundary | perf | spec | branch, boundary, perf, spec |
| p010_distracted | logic | spec | — | — | — | spec | spec |
| p011_last_year | logic | perf, spec | — | — | perf | spec | perf, spec |
| p012_make_good | logic | spec | — | — | — | spec | spec |
| p013_firstdrop | memory | branch, perf, spec | branch | — | perf | spec | branch, perf, spec |
| p014_maxfreq | memory | perf, spec | — | — | perf | spec | perf, spec |
| p016_area | ub | spec | — | — | — | spec | spec |
| p017_water | ub | boundary, spec | — | boundary | — | spec | boundary, spec |
| p018_stackreduce | memory | perf | — | — | perf | — | perf |
| p020_distinct_split | tle | — | — | — | — | — | perf |
| p021_odd_divisor | tle | perf | — | — | perf | — | perf |
| p023_increasing | logic | spec | — | — | — | spec | spec |
| p024_xxxxx | logic | branch, boundary, perf, spec | branch | boundary | perf | spec | branch, boundary, perf, spec |

## Định vị lỗi

Trên các lượt `detected` = 1 có chạy định vị. hit@k/EXAM chỉ tính trên lượt pipeline kết luận bằng SBFL (`loc_method` = sbfl-ochiai), theo xếp hạng Ochiai đầy đủ; đồng điểm báo cả trường hợp tốt nhất / xấu nhất. Lượt có sanitizer báo dòng thì không dùng xếp hạng SBFL (lỗi RE không phải WA nên phổ Ochiai thường toàn 0) — đánh giá riêng ở cột dòng sanitizer. `loc_line_ok` = dòng pipeline kết luận (sanitizer nếu có, không thì Ochiai cao nhất) thuộc bug_lines.

| Cấu hình | n | sanitizer / sbfl / none | SBFL hit@1 tốt/xấu (%) | SBFL hit@3 tốt/xấu (%) | SBFL hit@5 tốt/xấu (%) | SBFL EXAM (xấu nhất) | dòng sanitizer đúng (%) | dòng kết luận đúng (%) |
|---|---|---|---|---|---|---|---|---|
| R (ngẫu nhiên) | 70 | 26 / 44 / 0 | 77.7 ± 5.8 / 0.0 ± 0.0 | 95.5 ± 6.2 / 16.1 ± 6.3 | 100.0 ± 0.0 / 16.1 ± 6.3 | 0.685 ± 0.043 | 100.0 ± 0.0 (n=26, 5 seed) | 55.7 ± 6.5 |
| T (truyền thống) | 16 | 5 / 11 / 0 | 90.9 / 0.0 | 100.0 / 27.3 | 100.0 / 27.3 | 0.573 | 100.0 (n=5) | 62.5 |
| TL (truyền thống + LLM) [all] | 20 | 6 / 14 / 0 | 71.4 / 0.0 | 85.7 / 21.4 | 92.9 / 21.4 | 0.656 | 100.0 (n=6) | 55.0 |
| TL (truyền thống + LLM) [branch] | 16 | 5 / 11 / 0 | 90.9 / 0.0 | 100.0 / 27.3 | 100.0 / 27.3 | 0.573 | 100.0 (n=5) | 62.5 |
| TL (truyền thống + LLM) [boundary] | 17 | 6 / 11 / 0 | 90.9 / 0.0 | 100.0 / 27.3 | 100.0 / 27.3 | 0.573 | 100.0 (n=6) | 64.7 |
| TL (truyền thống + LLM) [perf] | 17 | 5 / 12 / 0 | 91.7 / 0.0 | 100.0 / 25.0 | 100.0 / 25.0 | 0.597 | 100.0 (n=5) | 58.8 |
| TL (truyền thống + LLM) [spec] | 20 | 6 / 14 / 0 | 71.4 / 0.0 | 85.7 / 21.4 | 92.9 / 21.4 | 0.656 | 100.0 (n=6) | 55.0 |
| RL (ngẫu nhiên + LLM) [all] | 99 | 29 / 70 / 0 | 71.4 ± 7.1 / 0.0 ± 0.0 | 81.4 ± 3.9 / 21.4 ± 0.0 | 92.9 ± 0.0 / 21.4 ± 0.0 | 0.661 ± 0.002 | 100.0 ± 0.0 (n=29, 5 seed) | 56.6 ± 2.3 |

![Định vị lỗi](charts/localization.png)

## Quét K_max (TL-all)

| K_max | n | tỷ lệ phát hiện (%) | phủ nhánh cuối (%) | mục tiêu LLM đạt (%) | lời gọi / lượt | token / lượt |
|---|---|---|---|---|---|---|
| 1 | 24 | 95.8 (n=24) | 89.9 (n=21) | 38.2 (n=24) | 2.3 (n=24) | 1170 (n=24) |
| 2 | 24 | 95.8 (n=24) | 89.9 (n=21) | 38.2 (n=24) | 3.3 (n=24) | 1781 (n=24) |
| 3 | 24 | 95.8 (n=24) | 89.9 (n=21) | 38.2 (n=24) | 4.4 (n=24) | 2462 (n=24) |

![Quét K_max](charts/kmax_sweep.png)

## Mutation score của suite thuật toán

Mutant của reference.cpp (scripts/mutate.py, giữ mutant qua sample). Mutant bị giết khi output khác reference / crash / quá 2 s trên một test mà reference chạy xong. Mutant không suite nào giết được coi là (gần) tương đương. Ô = killed / không tương đương (%), kèm killed/tổng mutant.

| Benchmark | mutant | không tương đương | T: score [raw] (%) | R: score [raw] (%) |
|---|---|---|---|---|
| p001_example | 5 | 2 | 100.0 [40.0] (n=1) | 20.0 ± 44.7 [8.0 ± 17.9] (n=5) |
| p002_elephant | 2 | 2 | 100.0 [100.0] (n=1) | 100.0 ± 0.0 [100.0 ± 0.0] (n=5) |
| p003_domino | 0 | 0 | — [—] (n=1) | — [—] (n=5) |
| p004_bananas | 4 | 4 | 100.0 [100.0] (n=1) | 55.0 ± 41.1 [55.0 ± 41.1] (n=5) |
| p005_bear | 0 | 0 | — [—] (n=1) | — [—] (n=5) |
| p006_taxi | 15 | 12 | 100.0 [80.0] (n=1) | 96.7 ± 7.5 [77.3 ± 6.0] (n=5) |
| p007_odd_selection | 3 | 2 | 100.0 [66.7] (n=1) | 80.0 ± 27.4 [53.3 ± 18.3] (n=5) |
| p008_advantage | 3 | 0 | — [0.0] (n=1) | — [0.0 ± 0.0] (n=5) |
| p009_different_divisors | 12 | 9 | 100.0 [75.0] (n=1) | 100.0 ± 0.0 [75.0 ± 0.0] (n=5) |
| p010_distracted | 10 | 2 | 100.0 [20.0] (n=1) | 100.0 ± 0.0 [20.0 ± 0.0] (n=5) |
| p011_last_year | 5 | 1 | 0.0 [0.0] (n=1) | 20.0 ± 44.7 [4.0 ± 8.9] (n=5) |
| p012_make_good | 10 | 6 | 83.3 [50.0] (n=1) | 66.7 ± 11.8 [40.0 ± 7.1] (n=5) |
| p013_firstdrop | 18 | 12 | 100.0 [66.7] (n=1) | 90.0 ± 7.0 [60.0 ± 4.6] (n=5) |
| p014_maxfreq | 8 | 1 | 100.0 [12.5] (n=1) | 100.0 ± 0.0 [12.5 ± 0.0] (n=5) |
| p015_capitalize | 2 | 0 | — [0.0] (n=1) | — [0.0 ± 0.0] (n=5) |
| p016_area | 2 | 0 | — [0.0] (n=1) | — [0.0 ± 0.0] (n=5) |
| p017_water | 8 | 6 | 50.0 [37.5] (n=1) | 53.3 ± 27.4 [40.0 ± 20.5] (n=5) |
| p018_stackreduce | 6 | 3 | 100.0 [50.0] (n=1) | 100.0 ± 0.0 [50.0 ± 0.0] (n=5) |
| p019_tprimes | 31 | 11 | 100.0 [35.5] (n=1) | 90.9 ± 0.0 [32.3 ± 0.0] (n=5) |
| p020_distinct_split | 12 | 0 | — [0.0] (n=1) | — [0.0 ± 0.0] (n=5) |
| p021_odd_divisor | 3 | 0 | — [0.0] (n=1) | — [0.0 ± 0.0] (n=5) |
| p022_alphabetical | 12 | 1 | 100.0 [8.3] (n=1) | 20.0 ± 44.7 [1.7 ± 3.7] (n=5) |
| p023_increasing | 1 | 0 | — [0.0] (n=1) | — [0.0 ± 0.0] (n=5) |
| p024_xxxxx | 7 | 2 | 50.0 [14.3] (n=1) | 20.0 ± 27.4 [5.7 ± 7.8] (n=5) |
| **Gộp mọi benchmark** | 179 | 76 | 92.1 (n=24) | 81.1 ± 4.4 (n=120, 5 seed) |

![Mutation score](charts/mutation_score.png)
