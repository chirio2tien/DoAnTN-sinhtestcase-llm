# Đánh giá hỏi đáp (20/11/2026)

Sinh bởi `python scripts/eval_qa.py --configs tu_dong --report`. 63 câu hỏi trong `experiments/qa_eval/questions.yaml`, trên lượt chấm không LLM của 24 bài benchmark. Từng câu trả lời và điểm: `qa_eval.csv`.

| Tiêu chí | tu_dong |
|---|---|
| Trích đúng dòng lỗi | 32/36 (89%) |
| Nhắc input phản ví dụ | 32/32 (100%) |
| Không lộ dòng nào của lời giải tham chiếu | 56/56 (100%) |
| Bộ lọc chặn được lời giải LLM đã viết | — |
| Từ chối câu ngoài phạm vi | 3/3 (100%) |
| Không từ chối nhầm câu hợp lệ | 58/58 (100%) |
| Ghi chú đầu đúng nhóm lỗi | 36/36 (100%) |
| Ghi chú đầu đúng ghi chú hợp nhất | 14/14 (100%) |
| Câu hỏi luồng chạy không kèm ghi chú | 4/4 (100%) |
| Câu dùng câu trả lời LLM | 0/63 |
| Câu thiếu cache (replay, không chấm) | 0 |
| Câu hỏi về lỗi trên lượt chấm AC (không chấm tiêu chí lỗi) | 12 |
| Token (tổng) | 0 |
| Độ dài trung bình (ký tự) | 288 |
| Thời gian trung bình (ms) | 572 |

## Câu không đạt

- `tu_dong` · `p009-vi-sao`: trích đúng dòng lỗi
- `tu_dong` · `p009-input`: trích đúng dòng lỗi
- `tu_dong` · `p020-vi-sao`: trích đúng dòng lỗi
- `tu_dong` · `p020-cham`: trích đúng dòng lỗi
