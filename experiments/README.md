# Thực nghiệm đối chứng

```bash
python scripts/run_experiments.py
```

Xuất `experiments/results/compare.csv` với các mode:
- random
- bva_special
- coverage_guided
- full

Chỉ số chính: bugs_triggered, oracle_verified. Bổ sung oracle accuracy bằng cách so brute với `reference.cpp` (harness riêng, pipeline không đọc reference).