# So sánh các cách sinh test trên tập kiểm 90 bài

Tập kiểm gồm 90 bài Olympic Tin học Sinh viên 2024–2026 và ICPC Việt Nam, mỗi bài 3 bản lỗi viết tay (270 bản lỗi) và 1 bản code đúng (90 bản). Hệ thống chưa được chỉnh trên các bài này. Mỗi cấu hình chạy 1 lượt cho mỗi bản; R là trung bình 5 seed. Khoảng tin cậy 95% tính theo Wilson.

| Mã | Cách sinh test | Phát hiện | KTC 95% | logic | bộ nhớ | UB | quá thời gian | báo sai oan code đúng | token/lượt | giây/lượt |
|---|---|---|---|---|---|---|---|---|---|---|
| H | Test của người ra đề | 262/270 (97,0%) | 94,3–98,5% | 151/155 | 29/29 | 27/27 | 55/59 | – | 0 | 12 |
| TL-full | Hệ thống (suite + vòng LLM) | 228/270 (84,4%) | 79,6–88,3% | 134/155 | 27/29 | 27/27 | 40/59 | – | 35.244 | 72 |
| TL-full (oracle tự sinh) | Hệ thống, không có lời giải mẫu | 174/270 (64,4%) | 58,6–69,9% | 83/155 | 27/29 | 26/27 | 38/59 | 4/90 | 36.940 | 112 |
| LG | LLM viết chương trình sinh test | 205/270 (75,9%) | 70,5–80,6% | 119/155 | 27/29 | 25/27 | 34/59 | – | 2.356 | 14 |
| T | Suite thuật toán, không LLM | 71/270 (26,3%) | 21,4–31,9% | 38/155 | 13/29 | 9/27 | 11/59 | – | 0 | 12 |
| L0 | LLM đưa thẳng input | 146/270 (54,1%) | 48,1–59,9% | 105/155 | 17/29 | 12/27 | 12/59 | – | 3.374 | 12 |
| CB | Dán đề và code vào chatbot | 91/270 (33,7%) | 28,3–39,5% | 65/155 | 14/29 | 8/27 | 4/59 | 0/90 | 4.320 | 18 |
| R | Ngẫu nhiên trong ràng buộc | 293/1350 (21,7%) | 19,6–24,0% | 167/775 | 57/145 | 39/135 | 30/295 | – | 0 | 10 |
| ST | Stress 200 input nhỏ | 41/270 (15,2%) | 11,4–20,0% | 30/155 | 8/29 | 2/27 | 1/59 | – | 0 | 16 |
| FZ | libFuzzer 60 giây | 21/270 (7,8%) | 5,1–11,6% | 12/155 | 8/29 | 0/27 | 1/59 | – | 0 | 73 |

## Kết luận

Trên đề có một output đúng duy nhất, hệ thống (TL-full) chạy tự động từ đề và code, phát hiện 228/270 lỗi (84,4%, KTC 95% 79,6–88,3%). Mức này thấp hơn test của người ra đề (97,0%). Trong các cách sinh test tự động còn lại, cao nhất là LG (LLM viết chương trình sinh test) với 75,9%, thấp hơn TL-full 8,5 điểm phần trăm.

So sánh từng cặp trên cùng 270 bản lỗi (kiểm định McNemar chính xác, hai phía): LG: 24 lỗi chỉ TL-full bắt, 1 lỗi chỉ LG bắt (p < 0,001); L0: 83 lỗi chỉ TL-full bắt, 1 lỗi chỉ L0 bắt (p < 0,001); CB: 137 lỗi chỉ TL-full bắt, 0 lỗi chỉ CB bắt (p < 0,001); T: 157 lỗi chỉ TL-full bắt, 0 lỗi chỉ T bắt (p < 0,001).

Phần đóng góp của vòng LLM thấy rõ khi so với T, tức cùng hệ thống nhưng tắt LLM: T phát hiện 71/270 (26,3%). Trong 228 lỗi TL-full phát hiện, 211 lỗi có ít nhất một input do mục tiêu gen, spec hoặc hunt sinh ra làm lộ lỗi. Các đề Olympic và ICPC có input dạng cây, đồ thị, chuỗi có điều kiện mà suite thuật toán khó tạo đúng.

Khi không có lời giải mẫu, tức người dùng chỉ đưa đề và code, hệ thống dùng lời giải vét cạn do LLM viết làm oracle và phát hiện 174/270 lỗi (64,4%); trên 90 bản code đúng, hệ thống báo sai oan 4 lần.

Ở 64/270 lượt lời giải vét cạn do LLM viết không qua bước tự kiểm với ví dụ của đề; khi đó hệ thống báo không chấm được thay vì đưa kết luận.

Chatbot (CB) nói "code sai" với 265/270 bản lỗi và cả 83/90 bản code đúng. Có 176 lần chatbot nói sai nhưng input nó đưa ra không làm code sai khi chạy thật, và 119/360 câu trả lời đưa luôn code sửa.

Chi phí: mỗi lượt TL-full dùng khoảng 35 nghìn token và 72 giây. Theo đơn giá thực tế của tài khoản DeepSeek ở đợt thử (1,73 USD cho khoảng 4,5 triệu token), 270 lượt tốn khoảng 3,7 USD, tức 1,4 xu Mỹ mỗi lượt và 1,6 xu cho mỗi lỗi phát hiện được.

Loại lỗi còn yếu nhất là quá thời gian: TL-full phát hiện 40/59.

Lượt lỗi: 1 lượt ST quá giờ 600 giây (icpc24mt_c, bản lỗi b3), tính là không phát hiện. Trong lúc chạy FZ trên bài icpc24mt_j, một tiến trình Python (nhiều khả năng là validator gặp input fuzz có n rất lớn) bị hệ điều hành dừng vì dùng 13,7 GB RAM; lượt đó vẫn ghi kết quả. Theo yêu cầu, hai lượt này không chạy lại.
