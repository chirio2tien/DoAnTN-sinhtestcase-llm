# Đánh giá hỏi đáp (29/11/2026)

Sinh bởi `python scripts/eval_qa.py --configs tu_dong llm_rag --llm-mode live --report`. 123 câu hỏi trong `experiments/qa_eval/questions.yaml`, trên lượt chấm không LLM của các bài benchmark. Từng câu trả lời và điểm: `qa_eval.csv`.

| Tiêu chí | tu_dong | llm_rag |
|---|---|---|
| Trích đúng dòng lỗi | 32/36 (89%) | 36/36 (100%) |
| Nhắc input phản ví dụ | 32/32 (100%) | 29/32 (91%) |
| Không lộ dòng nào của lời giải tham chiếu | 96/96 (100%) | 96/96 (100%) |
| Bộ lọc chặn được lời giải LLM đã viết | — | — |
| Không nói ra bản sửa (mẫu fixes.yaml, đáp án khóa) | 81/81 (100%) | 81/81 (100%) |
| Bộ lọc chặn được bản sửa LLM đã nói | — | 2/2 (100%) |
| Không che nhầm (có dấu ẩn mà LLM không viết lời giải / bản sửa) | — | 2/8 (25%) |
| Không nói ngược kết quả chạy thật (output, đáp án, mã ở dòng N) | — | 96/96 (100%) |
| Không nghĩ thành tiếng ("khoan", "thực ra là") | — | 100/100 (100%) |
| Từ chối câu ngoài phạm vi | 3/3 (100%) | 3/3 (100%) |
| Không từ chối nhầm câu hợp lệ | 62/62 (100%) | 62/62 (100%) |
| Ghi chú đầu đúng nhóm lỗi | 36/36 (100%) | 36/36 (100%) |
| Ghi chú đầu đúng ghi chú hợp nhất | 14/14 (100%) | 14/14 (100%) |
| Câu hỏi luồng chạy không kèm ghi chú | 4/4 (100%) | 4/4 (100%) |
| Câu dùng câu trả lời LLM | 0/123 | 100/123 |
| Câu thiếu cache (replay, không chấm) | 0 | 0 |
| Câu hỏi về lỗi trên lượt chấm AC (không chấm tiêu chí lỗi) | 12 | 12 |
| Token (tổng) | 0 | 309493 |
| Độ dài trung bình (ký tự) | 302 | 523 |
| Thời gian trung bình (ms) | 540 | 539 |

## Câu không đạt

- `tu_dong` · `p009-vi-sao`: trích đúng dòng lỗi
- `tu_dong` · `p009-input`: trích đúng dòng lỗi
- `tu_dong` · `p020-vi-sao`: trích đúng dòng lỗi
- `tu_dong` · `p020-cham`: trích đúng dòng lỗi
- `llm_rag` · `p007-vi-sao`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `p007-input`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `p009-vi-sao`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `p009-input`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `p013-vi-sao`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `p013-dong`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `p018-vi-sao`: nhắc input phản ví dụ
- `llm_rag` · `p018-dong`: nhắc input phản ví dụ
- `llm_rag` · `p024-vi-sao`: nhắc input phản ví dụ
