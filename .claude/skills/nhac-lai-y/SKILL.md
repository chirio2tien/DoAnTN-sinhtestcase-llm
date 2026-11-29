---
name: nhac-lai-y
description: Nhắc lại ý người dùng trước khi làm. Dùng MỖI KHI nhận một yêu cầu mới của người dùng trong repo này (sửa
  code, thêm tính năng, chạy thử, viết tài liệu, quay video…), trước lời gọi công cụ đầu tiên làm thay đổi gì đó. Viết
  lại bằng lời của mình người dùng muốn gì, phạm vi tới đâu, xong thì trông thế nào, rồi DỪNG chờ người dùng xác nhận;
  chỉ bắt tay làm sau khi người dùng đồng ý.
---

# Nhắc lại ý người dùng trước khi làm

Người dùng yêu cầu ngày 22/11/2026: "giải thích lại ý tôi theo cách bạn hiểu trước khi làm 1 yêu cầu của tôi". Lý do:
yêu cầu thường ngắn, gõ nhanh, không dấu hoặc lẫn chữ ("ấn vào lịch sử coi lại toàn bộ luôn kể cả chat llm đởi phải
chạy lại"), nên dễ hiểu lệch. Nhắc lại trước giúp người dùng sửa ngay khi còn rẻ, thay vì sau một giờ làm sai hướng.

## Khi nào dùng

- Mỗi yêu cầu mới, kể cả yêu cầu gửi chen giữa lúc đang làm việc khác.
- Không cần với câu trả lời ngắn cho một câu hỏi đóng ("đúng", "tiếp tục", "commit đi"), với phản hồi của hook, hay khi
  người dùng chỉ đồng ý với điều vừa nói.

## Viết gì

Một đoạn ngắn, mở đầu bằng "Tôi hiểu yêu cầu như sau:" (hoặc tương đương), gồm:

1. **Muốn gì**: kết quả người dùng muốn thấy, nói bằng từ của dự án (trang chấm, Lịch sử, trợ giảng, lượt chấm…),
   không chép lại câu của họ.
2. **Phạm vi**: làm tới đâu, không đụng vào đâu. Nếu yêu cầu có thể hiểu rộng hay hẹp, nói rõ mình chọn cách nào.
3. **Xong khi**: cách kiểm chứng (test nào, chạy thử gì, ảnh chụp, số liệu) để người dùng biết lúc nào là xong.
4. **Giả định**: những gì mình tự quyết vì yêu cầu không nói, mỗi điều một câu.

Giữ ngắn: 2–6 câu cho việc thường, một danh sách ngắn cho việc nhiều phần. Không lặp lại cả kế hoạch chi tiết.

## Luôn dừng chờ xác nhận

Người dùng chốt ngày 29/11/2026: sau đoạn nhắc lại thì **dừng lượt, chờ người dùng xác nhận**, với mọi yêu cầu, kể cả
khi chỉ có một cách hiểu và việc quay lại được. Bản đầu của skill cho phép "làm tiếp ngay" trong trường hợp đó; một yêu
cầu về animation đã bị làm luôn khi người dùng chưa đồng ý, và người dùng phải ngắt giữa chừng.

- Trước khi người dùng xác nhận: chỉ được đọc để hiểu (xem code, tài liệu, chạy lệnh chỉ đọc). Không tạo, sửa, xóa file,
  không commit, không gọi dịch vụ tính tiền.
- Kết thúc đoạn nhắc lại bằng câu hỏi rõ: đúng ý chưa, và các điểm cần người dùng chọn (mỗi điểm kèm phương án).
- Người dùng xác nhận ("đúng", "làm đi", "làm 1 trước rồi 2"…) thì làm đúng phạm vi đã nhắc lại; muốn làm rộng hơn thì
  nhắc lại phần thêm và chờ xác nhận lần nữa.
- Người dùng sửa ý thì nhắc lại bản đã sửa, chờ xác nhận lại.
- Hook (vd yêu cầu commit file chưa theo dõi) không phải là xác nhận của người dùng. Bản nháp chưa được đồng ý thì không
  commit; cất ra ngoài repo nếu cần giữ cây làm việc sạch.

## Ví dụ

Yêu cầu: "ấn vào lịch sử coi lại toàn bộ luôn kể cả chat llm đởi phải chạy lại"

> Tôi hiểu yêu cầu như sau: bấm một bài trong hộp thoại Lịch sử thì mở lại được cả lượt chấm cũ (đề, kết quả, cuộc hỏi
> đáp với trợ giảng) mà không phải bấm Kiểm tra chấm lại. Phạm vi: hộp thoại Lịch sử bài nộp, mọi loại đề (kho đề,
> Codeforces, dán tay); không đổi dòng thời gian các lần nộp trong tab Lịch sử của kết quả. Xong khi: khởi động lại
> máy chủ, mở lại từ Lịch sử, trang không gửi lần chấm nào mà vẫn đủ đề, kết quả và các câu hỏi đáp. Giả định: lượt chấm
> quá 7 ngày thì không dựng lại được, chỉ hiện code và hội thoại kèm lời nhắc.
> Đúng ý bạn chưa? Nếu đúng thì tôi bắt đầu.

Yêu cầu: "xóa dữ liệu cũ trên máy chủ đi"

> Tôi hiểu là xóa các file báo cáo `experiments/results/doantn_live_*` còn sót trên máy chủ đang chạy. Việc này không
> quay lại được và chạm máy chủ thật, nên tôi hỏi trước: xóa trên máy chủ nào, và có giữ lại file nào không?
