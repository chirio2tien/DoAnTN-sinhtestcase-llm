# Đáp án chấm (KHÔNG đưa vào prompt LLM)

- **Dòng lỗi:** 12 (`for (int i = 0; i < n - 1; i++)`)
- **Loại lỗi:** logic — off-by-one
- **Nguyên nhân:** vòng lặp dừng ở `n-1` nên bỏ sót phần tử cuối `a[n-1]`
- **Testcase kích hoạt tối thiểu:** `n=1, a=[5]` → buggy in `0`, reference in `5`
  (mọi test có `a[n-1] != 0` đều kích hoạt)