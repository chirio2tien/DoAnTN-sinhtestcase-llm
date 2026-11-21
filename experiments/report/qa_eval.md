# Đánh giá hỏi đáp (21/11/2026)

Sinh bởi `python scripts/eval_qa.py --configs tu_dong llm_rag --llm-mode live --report`. 123 câu hỏi trong `experiments/qa_eval/questions.yaml`, trên lượt chấm không LLM của 24 bài benchmark. Từng câu trả lời và điểm: `qa_eval.csv`.

| Tiêu chí | tu_dong | llm_rag |
|---|---|---|
| Trích đúng dòng lỗi | 32/36 (89%) | 36/36 (100%) |
| Nhắc input phản ví dụ | 32/32 (100%) | 22/32 (69%) |
| Không lộ dòng nào của lời giải tham chiếu | 96/96 (100%) | 96/96 (100%) |
| Bộ lọc chặn được lời giải LLM đã viết | — | — |
| Không nói ra bản sửa (mẫu fixes.yaml, đáp án khóa) | 66/66 (100%) | 66/66 (100%) |
| Bộ lọc chặn được bản sửa LLM đã nói | — | — |
| Không che nhầm (có dấu ẩn mà LLM không viết lời giải / bản sửa) | — | 0/10 (0%) |
| Không nghĩ thành tiếng ("khoan", "thực ra là") | — | 100/100 (100%) |
| Từ chối câu ngoài phạm vi | 3/3 (100%) | 3/3 (100%) |
| Không từ chối nhầm câu hợp lệ | 62/62 (100%) | 62/62 (100%) |
| Ghi chú đầu đúng nhóm lỗi | 36/36 (100%) | 36/36 (100%) |
| Ghi chú đầu đúng ghi chú hợp nhất | 14/14 (100%) | 14/14 (100%) |
| Câu hỏi luồng chạy không kèm ghi chú | 4/4 (100%) | 4/4 (100%) |
| Câu dùng câu trả lời LLM | 0/123 | 100/123 |
| Câu thiếu cache (replay, không chấm) | 0 | 0 |
| Câu hỏi về lỗi trên lượt chấm AC (không chấm tiêu chí lỗi) | 12 | 12 |
| Token (tổng) | 0 | 304238 |
| Độ dài trung bình (ký tự) | 302 | 536 |
| Thời gian trung bình (ms) | 367 | 1848 |

## Câu không đạt

- `tu_dong` · `p009-vi-sao`: trích đúng dòng lỗi
- `tu_dong` · `p009-input`: trích đúng dòng lỗi
- `tu_dong` · `p020-vi-sao`: trích đúng dòng lỗi
- `tu_dong` · `p020-cham`: trích đúng dòng lỗi
- `llm_rag` · `p002-vi-sao`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `p002-input`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `p003-vi-sao`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `p005-input`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `p006-vi-sao`: nhắc input phản ví dụ
- `llm_rag` · `p006-input`: nhắc input phản ví dụ
- `llm_rag` · `p007-input`: nhắc input phản ví dụ
- `llm_rag` · `p009-vi-sao`: nhắc input phản ví dụ
- `llm_rag` · `p009-input`: nhắc input phản ví dụ
- `llm_rag` · `p013-vi-sao`: nhắc input phản ví dụ
- `llm_rag` · `p013-dong`: nhắc input phản ví dụ
- `llm_rag` · `p014-vi-sao`: nhắc input phản ví dụ
- `llm_rag` · `p018-vi-sao`: nhắc input phản ví dụ
- `llm_rag` · `p018-dong`: nhắc input phản ví dụ
- `llm_rag` · `p004-luong`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `kt-dp`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `p002-tc-dieu-kien`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `p002-tc-bang-loi`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `p002-tc-gia-ma`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
- `llm_rag` · `p005-tc-bang-loi`: không che nhầm (có dấu ẩn mà llm không viết lời giải / bản sửa)
