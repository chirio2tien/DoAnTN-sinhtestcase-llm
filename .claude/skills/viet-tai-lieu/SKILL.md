---
name: viet-tai-lieu
description: Quy tắc viết tài liệu Markdown của đồ án (docs/*.md, README.md, experiments/README.md, các chương
  báo cáo). Dùng MỖI KHI viết mới hoặc sửa văn xuôi trong file .md của repo này. Mục tiêu là văn bản tiếng Việt
  cụ thể, kiểm chứng được, không mang các dấu hiệu văn bản máy sinh mà bài Wikipedia "Artificial intelligence
  content detection" và hướng dẫn "Wikipedia:Signs of AI writing" mô tả.
---

# Viết tài liệu đồ án

Nguồn: [Artificial intelligence content detection](https://en.wikipedia.org/wiki/Artificial_intelligence_content_detection)
và trang hướng dẫn biên tập [Wikipedia:Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing).

## Vì sao không viết để "qua mặt" bộ phát hiện

Bộ phát hiện văn bản AI dựa vào độ khó đoán của từ (perplexity), độ dao động nhịp câu (burstiness), bộ phân loại
học từ dữ liệu và watermark. Chúng không đáng tin: OpenAI đã rút bộ phân loại của mình năm 2023 vì độ chính xác
thấp, và nghiên cứu đã chỉ ra tỷ lệ báo nhầm cao với bài của người viết không phải bản ngữ. Vì vậy skill này
không nhắm tới điểm số của một công cụ nào. Nó nhắm tới thứ mà người chấm thật sự đọc: câu nào cũng có nội dung,
số nào cũng truy được nguồn, và chỉ đồ án này mới viết ra được những câu đó.

Hai ràng buộc trung thực luôn giữ:

- Không bịa số liệu, trích dẫn, tên bài báo hay đường link. Chưa kiểm chứng được thì ghi "chưa đo" hoặc bỏ đi.
- Không dùng skill này để giấu việc có dùng công cụ AI. Việc khai báo làm theo quy định của trường, khoa và yêu cầu
  của GVHD. Chương thực nghiệm phải ghi rõ nguồn câu trả lời LLM (xem `experiments/README.md` mục 6).

## Dấu hiệu cần tránh

Mỗi dòng: dấu hiệu, ví dụ tiếng Việt hay gặp, cách sửa.

| Dấu hiệu | Ví dụ | Sửa |
|---|---|---|
| Phô trương, thổi phồng | "đóng vai trò then chốt", "mang tính đột phá", "minh chứng rõ nét cho", "trong bối cảnh công nghệ không ngừng phát triển" | Nói cái gì xảy ra, kèm số: "TL bắt thêm 5 lỗi mà T bỏ sót" |
| Câu đệm vô nghĩa | "Điều quan trọng cần lưu ý là", "Cần nhấn mạnh rằng", "Có thể thấy rằng" | Xóa, đưa thẳng ý vào câu |
| Song song phủ định | "không chỉ … mà còn …", "Đây không đơn thuần là X, mà là Y" | Viết một câu khẳng định cho ý chính |
| Bộ ba ép buộc | "nhanh chóng, chính xác và hiệu quả" | Giữ đúng số ý có bằng chứng, thường là một |
| Đuôi phân tích hời hợt | "…, góp phần nâng cao chất lượng kiểm thử", "…, giúp người dùng dễ dàng…" | Bỏ đuôi, hoặc thay bằng hệ quả đo được |
| Quy kết mơ hồ | "nhiều nghiên cứu cho thấy", "các chuyên gia đánh giá" | Trích nguồn cụ thể có trong tài liệu tham khảo, không có thì bỏ |
| Kết đoạn tóm tắt lặp lại | "Tóm lại, …", "Nhìn chung, …", "Như vậy có thể thấy …" ở cuối mọi mục | Chỉ tóm tắt ở cuối chương, bằng câu có số liệu |
| Từ nối đầu câu dày đặc | "Hơn nữa", "Ngoài ra", "Bên cạnh đó", "Đáng chú ý là" liên tiếp | Để quan hệ giữa các câu tự rõ; dùng từ nối khi thật sự cần |
| Đổi tên cùng một thứ | "bộ sinh truyền thống" / "phương pháp cổ điển" / "cách tiếp cận thuật toán" cho cùng T | Một thuật ngữ cố định cho mỗi khái niệm (bảng thuật ngữ bên dưới) |
| Khẳng định quá dữ liệu | "chứng minh", "luôn luôn", "hoàn toàn vượt trội" với n = 24 | "trên 24 bài", "trong lượt này", kèm khoảng dao động nếu có |
| Lời thoại trợ lý | "Dưới đây là…", "Hy vọng tài liệu này hữu ích", "Chắc chắn rồi" | Xóa |
| Định dạng kiểu chatbot | in đậm tràn lan; gạch đầu dòng nào cũng "**Tiêu đề:** nội dung"; emoji; tiêu đề Viết Hoa Mọi Chữ; dấu gạch dài (—) chen giữa câu liên tục | In đậm tối đa vài cụm/mục; văn xuôi cho lập luận; dấu phẩy, dấu chấm hoặc ngoặc thay cho gạch dài |
| Nhịp đều đặn | mọi câu dài như nhau, mọi đoạn đúng 3 câu, mọi mục có cùng khung | Câu ngắn xen câu dài; đoạn dài ngắn theo nội dung |

## Cách viết

1. **Mỗi khẳng định có chỗ dựa.** Số liệu lấy từ `experiments/report/summary.md`, `runs.csv`, JSON từng lượt;
   mô tả mã trỏ tới `file:dòng`. Câu không trỏ được về đâu thì xem lại có cần không.
2. **Cụ thể hơn chung chung.** Gọi tên bài (p017), input (`10 3 7`), dòng lỗi (dòng 6), số lời gọi (1 lời gọi,
   301 token). Một ví dụ thật thay được cả đoạn giải thích chung.
3. **Nói cả điều không làm được.** Ca thất bại, mục chưa đo, giới hạn của chỉ số. Người chấm tin phần mạnh hơn khi
   thấy phần yếu được nêu thẳng.
4. **Bám mục tiêu đồ án.** Phần đánh giá luôn quy về câu hỏi: sinh viên nhận được gì (input phản ví dụ, dòng lỗi,
   giải thích, hỏi đáp không lộ lời giải).
5. **Đúng dạng cho đúng nội dung.** Lập luận: văn xuôi. So sánh số: bảng. Danh sách: chỉ khi các ý thật sự song
   song và rời nhau. Không đặt bảng cho dữ liệu chỉ có hai ô.
6. **Văn phong.** Ngôi khách quan ("đồ án", "hệ thống", "kết quả cho thấy"); câu chủ động; thuật ngữ tiếng Anh
   giữ nguyên khi là tên riêng của kỹ thuật (SBFL, Ochiai, sanitizer), viết kèm nghĩa tiếng Việt ở lần đầu.

### Bảng thuật ngữ cố định

| Dùng | Không đổi sang |
|---|---|
| R, T, TL, RL (tên cấu hình) | "phương pháp A/B", "cách cổ điển" |
| lượt (một lần chạy pipeline cho một bài, một cấu hình, một seed) | "lần thử", "phiên", "run" |
| mục tiêu `branch` / `boundary` / `perf` / `spec` | "nhiệm vụ", "kịch bản" |
| suite thuật toán (test sinh không dùng LLM) | "bộ test gốc", "test truyền thống" lẫn lộn |
| vòng bù khoảng trống (vòng LLM) | "giai đoạn AI", "bước thông minh" |
| phát hiện (`detected` = 1, đúng loại lỗi) | "bắt được", "tìm ra" khi nói về chỉ số |

## Quy trình

1. Viết nháp theo mục "Cách viết".
2. Rà dấu hiệu bằng lệnh dưới đây, sửa từng chỗ trúng (không phải chỗ nào trúng cũng sai, nhưng phải có lý do giữ):

   ```bash
   F=docs/ten_file.md
   P='đóng vai trò (then chốt|quan trọng)|mang tính (đột phá|cách mạng)|minh chứng|không ngừng|điều quan trọng'
   P="$P|cần nhấn mạnh|có thể thấy rằng|không chỉ .* mà còn|tóm lại|nhìn chung|hơn nữa|bên cạnh đó|đáng chú ý"
   P="$P|góp phần|vô cùng|hoàn toàn|luôn luôn|dưới đây là|hy vọng"
   LC_ALL=C.UTF-8 grep -n -i -E "$P" "$F"
   grep -o "—" "$F" | wc -l     # gạch dài: nhiều hơn vài chỗ mỗi mục thì thay bằng dấu câu thường
   grep -o "\*\*" "$F" | wc -l  # in đậm: mỗi cặp ** là một chỗ nhấn, giữ ít
   ```
3. Đối chiếu mọi con số với nguồn (bảng, CSV). Với tài liệu nhiều số, cho một agent độc lập kiểm lại từng số.
4. Đọc lại một lượt theo nhịp: câu nào đọc lên giống câu mẫu ở bảng "Dấu hiệu" thì viết lại.

## Ví dụ

Trước:

> Hệ thống đóng vai trò then chốt trong việc nâng cao chất lượng kiểm thử, không chỉ giúp phát hiện lỗi nhanh
> chóng, chính xác và hiệu quả mà còn góp phần hỗ trợ sinh viên trong bối cảnh AI không ngừng phát triển.

Sau:

> Trên 24 bài, TL phát hiện 23 lỗi, T phát hiện 18. Năm lỗi chênh lệch đều cần một input mà suite thuật toán
> không tạo ra, ví dụ p017 cần a + b = n để số chia bằng 0. Với mỗi lỗi, sinh viên nhận input đó và dòng lỗi
> mà sanitizer báo, không nhận lời giải.
