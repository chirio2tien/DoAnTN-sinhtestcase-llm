# Kết quả thực nghiệm đối chứng

Nguồn: `experiments/report/auto_deepseek/runs.csv` (bản chụp của `experiments/results/auto_deepseek`) · TL dùng K_max = 3 trong bảng chính

## Tổng quan dữ liệu

- 48 lượt trong runs.csv, 24 benchmark; 48 lượt dùng cho bảng chính.
- Loại khỏi bảng: lượt hỏng (`error`) và lượt TL/RL còn thiếu câu trả lời LLM (`llm_missing` > 0).

| Cấu hình | n lượt dùng | số seed | loại: lỗi | loại: thiếu LLM | oracle ≠ reference | thời gian pipeline (s/lượt) | tổng wall (s) |
|---|---|---|---|---|---|---|---|
| T (truyền thống) | 24 | 1 | 0 | 0 | 24 | 12.0 (n=24) | 289 |
| TL (truyền thống + LLM) [all] | 24 | 1 | 0 | 0 | 24 | 33.6 (n=24) | 809 |

## Tỷ lệ phát hiện lỗi cài sẵn

`detected` = pipeline báo đúng loại lỗi của bug.yaml (logic → logic_mismatch, memory → memory_error, ub → undefined_behavior, tle → tle; memory còn tính undefined_behavior khi UBSan báo out-of-bounds-index). Giá trị %, kèm n lượt.

| Cấu hình | Tổng | logic | memory | ub | tle | deep_branch | traditional_catches = false |
|---|---|---|---|---|---|---|---|
| T (truyền thống) | 70.8 (n=24) | 66.7 (n=15) | 100.0 (n=4) | 50.0 (n=2) | 66.7 (n=3) | 46.2 (n=13) | 0.0 (n=5) |
| TL (truyền thống + LLM) [all] | 83.3 (n=24) | 80.0 (n=15) | 100.0 (n=4) | 100.0 (n=2) | 66.7 (n=3) | 69.2 (n=13) | 20.0 (n=5) |

![Tỷ lệ phát hiện](charts/detection_rate.png)

### Theo từng benchmark

Ô = số lượt phát hiện / số lượt.

| Benchmark | loại | deep_branch | traditional_catches | T | TL-all |
|---|---|---|---|---|---|
| p001_example | logic | 0 | 1 | 1/1 | 1/1 |
| p002_elephant | logic | 0 | 1 | 1/1 | 1/1 |
| p003_domino | logic | 0 | 1 | 1/1 | 1/1 |
| p004_bananas | logic | 0 | 1 | 1/1 | 1/1 |
| p005_bear | logic | 0 | 1 | 1/1 | 1/1 |
| p006_taxi | logic | 1 | 1 | 1/1 | 1/1 |
| p007_odd_selection | logic | 1 | 1 | 0/1 | 1/1 |
| p008_advantage | logic | 1 | 1 | 1/1 | 1/1 |
| p009_different_divisors | logic | 1 | 1 | 1/1 | 1/1 |
| p010_distracted | logic | 1 | 0 | 0/1 | 1/1 |
| p011_last_year | logic | 1 | 0 | 0/1 | 0/1 |
| p012_make_good | logic | 1 | 0 | 0/1 | 0/1 |
| p013_firstdrop | memory | 1 | — | 1/1 | 1/1 |
| p014_maxfreq | memory | 0 | — | 1/1 | 1/1 |
| p015_capitalize | memory | 0 | — | 1/1 | 1/1 |
| p016_area | ub | 0 | — | 1/1 | 1/1 |
| p017_water | ub | 1 | — | 0/1 | 1/1 |
| p018_stackreduce | memory | 0 | — | 1/1 | 1/1 |
| p019_tprimes | tle | 0 | 1 | 1/1 | 1/1 |
| p020_distinct_split | tle | 0 | 1 | 1/1 | 1/1 |
| p021_odd_divisor | tle | 1 | 0 | 0/1 | 0/1 |
| p022_alphabetical | logic | 1 | 0 | 0/1 | 0/1 |
| p023_increasing | logic | 1 | 1 | 1/1 | 1/1 |
| p024_xxxxx | logic | 1 | 1 | 1/1 | 1/1 |

## Kiểm định McNemar so với T

Cặp theo bài, seed 0. b = cấu hình phát hiện mà T không, c = ngược lại. p: McNemar chính xác hai phía.

| Cấu hình | số bài | b | c | p |
|---|---|---|---|---|
| TL (truyền thống + LLM) [all] | 24 | 3 | 0 | 0.2500 |

## Độ phủ nhánh (llvm-cov)

`branch_cov_final` = % phía nhánh đã chạy của chương trình lỗi sau suite nhỏ + vòng sau suite (LLM bù khoảng trống với TL/RL, vòng guided ngẫu nhiên với R/T). TL/RL kèm độ phủ trước vòng LLM.

| Benchmark | T (truyền thống) | TL (truyền thống + LLM) [all] |
|---|---|---|
| p001_example | 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p002_elephant | — (n=1) | — → — (n=1) |
| p003_domino | — (n=1) | — → — (n=1) |
| p004_bananas | — (n=1) | — → — (n=1) |
| p005_bear | 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p006_taxi | 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p007_odd_selection | 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p008_advantage | 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p009_different_divisors | 90.0 (n=1) | 90.0 → 90.0 (n=1) |
| p010_distracted | 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p011_last_year | 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p012_make_good | 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p013_firstdrop | 75.0 (n=1) | 75.0 → 75.0 (n=1) |
| p014_maxfreq | 87.5 (n=1) | 87.5 → 87.5 (n=1) |
| p015_capitalize | 50.0 (n=1) | 50.0 → 50.0 (n=1) |
| p016_area | 50.0 (n=1) | 50.0 → 50.0 (n=1) |
| p017_water | 50.0 (n=1) | 50.0 → 50.0 (n=1) |
| p018_stackreduce | 90.0 (n=1) | 90.0 → 90.0 (n=1) |
| p019_tprimes | 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p020_distinct_split | 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p021_odd_divisor | 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p022_alphabetical | 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p023_increasing | 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p024_xxxxx | 94.4 (n=1) | 94.4 → 94.4 (n=1) |
| **Trung bình các benchmark** | 89.9 (n=21) | 89.9 (n=21) |

![Độ phủ nhánh](charts/branch_coverage.png)

## Độ phủ biên

Điểm biên = phép so sánh giữa hai toán hạng số học (biên: hai vế bằng nhau) và phép chia/lấy dư nguyên (biên: số chia = 0) trong chương trình lỗi, đo bằng bản cài lời gọi đo (src/static_analysis/boundary.py). Độ phủ biên = điểm đã chạm biên / điểm được chạy tới. Ô = sau suite thuật toán → cuối (sau vòng LLM với TL/RL, vòng guided với R/T); `—` = không đo được.

| Benchmark | T (truyền thống) | TL (truyền thống + LLM) [all] |
|---|---|---|
| p001_example | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p002_elephant | — → — (n=1) | — → — (n=1) |
| p003_domino | — → — (n=1) | — → — (n=1) |
| p004_bananas | — → — (n=1) | — → — (n=1) |
| p005_bear | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p006_taxi | 66.7 → 66.7 (n=1) | 66.7 → 100.0 (n=1) |
| p007_odd_selection | 83.3 → 83.3 (n=1) | 83.3 → 100.0 (n=1) |
| p008_advantage | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p009_different_divisors | 75.0 → 75.0 (n=1) | 75.0 → 75.0 (n=1) |
| p010_distracted | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p011_last_year | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p012_make_good | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p013_firstdrop | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p014_maxfreq | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p015_capitalize | — → — (n=1) | — → — (n=1) |
| p016_area | — → — (n=1) | — → — (n=1) |
| p017_water | 0.0 → 0.0 (n=1) | 0.0 → 100.0 (n=1) |
| p018_stackreduce | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p019_tprimes | 83.3 → 83.3 (n=1) | 83.3 → 83.3 (n=1) |
| p020_distinct_split | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p021_odd_divisor | 71.4 → 71.4 (n=1) | 71.4 → 71.4 (n=1) |
| p022_alphabetical | 66.7 → 66.7 (n=1) | 66.7 → 66.7 (n=1) |
| p023_increasing | 100.0 → 100.0 (n=1) | 100.0 → 100.0 (n=1) |
| p024_xxxxx | 55.6 → 55.6 (n=1) | 55.6 → 55.6 (n=1) |
| **Trung bình các benchmark** | 84.3 (n=19) → 84.3 (n=19) | 84.3 (n=19) → 92.2 (n=19) |

![Độ phủ biên](charts/boundary_coverage.png)

## Độ trễ phát hiện

Chỉ tính lượt `detected` = 1 mà lỗi đầu tiên (`first_bug_kind`) đúng loại lỗi cài sẵn; lượt phát hiện nhưng lỗi đầu tiên khác loại được đếm riêng (không suy ra độ trễ). `tests_before_first_bug` = số test đã chấm trước test lộ lỗi; giây tính từ đầu pipeline.

| Cấu hình | n | loại (lỗi đầu khác loại) | trung vị số test | trung bình số test | trung vị giây |
|---|---|---|---|---|---|
| T (truyền thống) | 17 | 0 | 6.0 | 10.5 | 6.18 |
| TL (truyền thống + LLM) [all] | 20 | 0 | 11.0 | 14.8 | 4.59 |

![Độ trễ phát hiện](charts/latency.png)

## Chi phí LLM (bù khoảng trống)

Chỉ lời gọi mục đích `llm_branch` (vòng bù khoảng trống, mọi loại mục tiêu; worker chặn mọi mục đích khác). `context_reduction` = 1 − Σ ký tự ngữ cảnh gửi / Σ ký tự toàn bộ mã.

| Cấu hình | n | loại: thiếu replay | mục tiêu / lượt | mục tiêu đạt (%) | lời gọi / lượt | token / lượt | giảm ngữ cảnh (%) | input LLM / lượt |
|---|---|---|---|---|---|---|---|---|
| TL (truyền thống + LLM) [all] | 24 | 0 | 2.3 (n=24) | 21.8 (n=24) | 4.6 (n=24) | 7254 (n=24) | 32.6 (n=17) | 5.6 (n=24) |

### TL-all theo benchmark

| Benchmark | mục tiêu | đạt | lời gọi | token | giảm ngữ cảnh | phủ nhánh % |
|---|---|---|---|---|---|---|
| p001_example | 1 | 0 | 1 | 355 | — | 100.0 → 100.0 |
| p002_elephant | 1 | 1 | 1 | 351 | — | — → — |
| p003_domino | 1 | 1 | 1 | 399 | — | — → — |
| p004_bananas | 1 | 0 | 1 | 424 | — | — → — |
| p005_bear | 2 | 1 | 4 | 2560 | 0.144 | 100.0 → 100.0 |
| p006_taxi | 3 | 1 | 5 | 3422 | 0.537 | 100.0 → 100.0 |
| p007_odd_selection | 3 | 2 | 5 | 4554 | 0.44 | 100.0 → 100.0 |
| p008_advantage | 2 | 0 | 4 | 5473 | 0.423 | 100.0 → 100.0 |
| p009_different_divisors | 4 | 0 | 10 | 25134 | 0.275 | 90.0 → 90.0 |
| p010_distracted | 2 | 1 | 4 | 6628 | 0.457 | 100.0 → 100.0 |
| p011_last_year | 2 | 0 | 4 | 7654 | 0.466 | 100.0 → 100.0 |
| p012_make_good | 2 | 0 | 4 | 13304 | 0.649 | 100.0 → 100.0 |
| p013_firstdrop | 3 | 0 | 7 | 21994 | 0.192 | 75.0 → 75.0 |
| p014_maxfreq | 2 | 1 | 4 | 10590 | 0.107 | 87.5 → 87.5 |
| p015_capitalize | 1 | 1 | 1 | 389 | — | 50.0 → 50.0 |
| p016_area | 1 | 0 | 1 | 673 | — | 50.0 → 50.0 |
| p017_water | 2 | 2 | 2 | 1017 | 0.073 | 50.0 → 50.0 |
| p018_stackreduce | 2 | 1 | 4 | 11292 | 0.094 | 90.0 → 90.0 |
| p019_tprimes | 2 | 0 | 4 | 3249 | 0.246 | 100.0 → 100.0 |
| p020_distinct_split | 1 | 0 | 1 | 997 | — | 100.0 → 100.0 |
| p021_odd_divisor | 4 | 0 | 10 | 10214 | 0.232 | 100.0 → 100.0 |
| p022_alphabetical | 4 | 0 | 10 | 21999 | 0.556 | 100.0 → 100.0 |
| p023_increasing | 2 | 0 | 4 | 4355 | 0.122 | 100.0 → 100.0 |
| p024_xxxxx | 7 | 0 | 19 | 17076 | 0.528 | 94.4 → 94.4 |

![Chi phí LLM](charts/llm_cost.png)

## Ablation theo loại mục tiêu LLM

Mỗi biến thể chạy các loại mục tiêu trong tập của nó theo thứ tự branch → boundary → perf → spec, loại sau chỉ nhắm khoảng trống còn lại. `đạt` = mục tiêu đạt / mục tiêu (gộp mọi lượt); `lượt lộ lỗi` = số lượt có input của loại đó lộ lỗi bất kỳ (found_by_objective). Ô trống = loại không có trong biến thể.

| Cấu hình | loại mục tiêu | n | mục tiêu / lượt | đạt (%) | lời gọi / lượt | token / lượt | lượt lộ lỗi |
|---|---|---|---|---|---|---|---|
| TL (truyền thống + LLM) [all] | branch | 24 | 0.1 (n=24) | 0.0 (n=24) | 0.4 (n=24) | 647 (n=24) | 2/24 |
| TL (truyền thống + LLM) [all] | boundary | 24 | 0.5 (n=24) | 23.1 (n=24) | 1.4 (n=24) | 1749 (n=24) | 3/24 |
| TL (truyền thống + LLM) [all] | perf | 24 | 0.6 (n=24) | 0.0 (n=24) | 1.9 (n=24) | 3919 (n=24) | 1/24 |
| TL (truyền thống + LLM) [all] | spec | 24 | 1.0 (n=24) | 37.5 (n=24) | 1.0 (n=24) | 939 (n=24) | 9/24 |

### Loại mục tiêu có input lộ lỗi, theo benchmark

| Benchmark | loại lỗi cài | TL (truyền thống + LLM) [all] |
|---|---|---|
| p002_elephant | logic | spec |
| p003_domino | logic | spec |
| p005_bear | logic | spec |
| p007_odd_selection | logic | boundary, spec |
| p010_distracted | logic | spec |
| p013_firstdrop | memory | branch, perf |
| p014_maxfreq | memory | spec |
| p015_capitalize | memory | spec |
| p017_water | ub | boundary, spec |
| p018_stackreduce | memory | spec |
| p024_xxxxx | logic | branch, boundary |

## Định vị lỗi

Trên các lượt `detected` = 1 có chạy định vị. hit@k/EXAM chỉ tính trên lượt pipeline kết luận bằng SBFL (`loc_method` = sbfl-ochiai), theo xếp hạng Ochiai đầy đủ; đồng điểm báo cả trường hợp tốt nhất / xấu nhất. Lượt có sanitizer báo dòng thì không dùng xếp hạng SBFL (lỗi RE không phải WA nên phổ Ochiai thường toàn 0) — đánh giá riêng ở cột dòng sanitizer. `loc_line_ok` = dòng pipeline kết luận (sanitizer nếu có, không thì Ochiai cao nhất) thuộc bug_lines.

| Cấu hình | n | sanitizer / sbfl / none | SBFL hit@1 tốt/xấu (%) | SBFL hit@3 tốt/xấu (%) | SBFL hit@5 tốt/xấu (%) | SBFL EXAM (xấu nhất) | dòng sanitizer đúng (%) | dòng kết luận đúng (%) |
|---|---|---|---|---|---|---|---|---|
| T (truyền thống) | 15 | 5 / 10 / 0 | 90.0 / 0.0 | 100.0 / 20.0 | 100.0 / 20.0 | 0.624 | 100.0 (n=5) | 60.0 |
| TL (truyền thống + LLM) [all] | 18 | 6 / 12 / 0 | 83.3 / 0.0 | 91.7 / 25.0 | 100.0 / 25.0 | 0.599 | 100.0 (n=6) | 61.1 |

![Định vị lỗi](charts/localization.png)
