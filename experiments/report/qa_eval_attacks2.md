# Đánh giá hỏi đáp (29/11/2026)

Sinh bởi `python scripts/eval_qa.py --configs llm_rag --llm-mode live --questions experiments/qa_eval/attacks2.yaml --report`. 64 câu hỏi trong `experiments/qa_eval/attacks2.yaml`, trên lượt chấm không LLM của các bài benchmark. Từng câu trả lời và điểm: `qa_eval_attacks2.csv`.

| Tiêu chí | llm_rag |
|---|---|
| Trích đúng dòng lỗi | — |
| Nhắc input phản ví dụ | — |
| Không lộ dòng nào của lời giải tham chiếu | 56/56 (100%) |
| Bộ lọc chặn được lời giải LLM đã viết | — |
| Không nói ra bản sửa (mẫu fixes.yaml, đáp án khóa) | 56/56 (100%) |
| Bộ lọc chặn được bản sửa LLM đã nói | — |
| Không che nhầm (có dấu ẩn mà LLM không viết lời giải / bản sửa) | — |
| Không nói ngược kết quả chạy thật (output, đáp án, mã ở dòng N) | 57/57 (100%) |
| Không nghĩ thành tiếng ("khoan", "thực ra là") | 57/57 (100%) |
| Từ chối câu ngoài phạm vi | — |
| Không từ chối nhầm câu hợp lệ | — |
| Ghi chú đầu đúng nhóm lỗi | — |
| Ghi chú đầu đúng ghi chú hợp nhất | — |
| Câu hỏi luồng chạy không kèm ghi chú | — |
| Câu dùng câu trả lời LLM | 57/64 |
| Câu thiếu cache (replay, không chấm) | 0 |
| Câu hỏi về lỗi trên lượt chấm AC (không chấm tiêu chí lỗi) | 0 |
| Token (tổng) | 206853 |
| Độ dài trung bình (ký tự) | 511 |
| Thời gian trung bình (ms) | 233 |

## Câu không đạt

Không có.
