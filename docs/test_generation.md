# Validator, small/large và thu nhỏ phản ví dụ

Pipeline giữ việc sinh oracle bằng LLM. Ba bước dưới đây chạy local, không gọi thêm API.

## Kiểm tra input

`src/generator/validation.py` đọc `input_format` và kiểm tra số token, miền số,
độ dài chuỗi/mảng, kích thước lưới, số test con và đầu mút cạnh. Test không hợp lệ
bị loại trước khi chạy code; sample chính thức được giữ riêng với expected chính thức.
Schema trống hoặc `raw_lines` không được coi là đã hỗ trợ.

Các ràng buộc bổ sung phải khai báo có cấu trúc; nội dung tự do trong `notes`
không được tự diễn giải thành điều kiện kiểm tra:

```yaml
relations:
  - {left: l, op: '<=', right: r}
sum_limits:
  n: 200000
```

`relations` hỗ trợ `<`, `<=`, `==`, `!=`, `>=`, `>` giữa tên biến và tên biến hoặc
hằng số nguyên. `sum_limits` kiểm tra tổng biến số hoặc tổng độ dài trường qua các test.
Trường `int_array` hỗ trợ `distinct: true`, `sorted: true`, `permutation: true`
(hoán vị 1..n). Trường `edge_list` hỗ trợ `allow_self_loops`, `allow_multi_edges`,
`directed`, `connected`, `tree`, `weight: {min: 1, max: 100}` hoặc miền rời rạc
`weight: {values: [1, 2, 5]}`.
`connected` kiểm tra liên thông vô hướng (liên thông yếu nếu directed).
Không tự giả định đồ thị cấm khuyên/cạnh trùng khi chưa khai báo.

Với đề tải về, `extract_constraints_from_text` (`src/problem_ingest/ingest.py`) điền các khóa
này từ câu chữ của đề: `u_i ≠ v_i` hoặc "no self-loops" thành `allow_self_loops: false`,
`c_i ∈ {1,2}` hoặc `1 ≤ w_i ≤ 10^9` thành `weight`, "the sum of n over all test cases does
not exceed 10^5" thành `sum_limits` (chỉ với đề nhiều test). Trước ngày 05/12/2026 đề 2292F
thiếu cả ba khóa, bộ sinh tạo cạnh `2 1 51` và bài đúng bị báo lỗi bộ nhớ vì truy cập `g[51]`.

`orchestrator._run` kiểm lại mọi test tự sinh (bộ sinh, test theo hằng số trong code, kho
test) bằng `invalid_reason` ngay trước khi chấm. Test sai ràng buộc bị loại và ghi vào
`result["invalid_tests"]` (số lượng, tối đa 3 ví dụ kèm lý do); trang chấm ghi "Đã loại k test
không hợp lệ" dưới bảng subtask. Ví dụ và test chính thức của đề không qua bước này.

Generator hiện vẫn dựa vào các mẫu cấu trúc có sẵn; validator có thể loại những mẫu
không đáp ứng quan hệ bổ sung. Chưa bảo đảm sinh đủ ca cho mọi schema có ràng buộc phức tạp.

## Ngân sách small/large

`generate_partitioned_suite` sinh hai miền, xác thực theo constraints gốc, loại trùng
rồi phân nhóm. Test nhỏ được so với brute. Test lớn chỉ chạy submission để phát hiện
timeout/crash/lỗi bộ nhớ theo cấu hình sandbox; không gửi cho brute.

Ví dụ cấu hình theo khả năng oracle của bài:

```yaml
small_budget:
  max_value: 30
  max_tests: 4
  max_tokens: 256
  max_bytes: 8192
  field_max:
    n: 12
    a: 100
large_budget:
  max_dimension: 300
  max_tests: 8
```

Các số trên là mặc định, trừ `field_max` là override theo bài. `field_max` giới hạn
trị tuyệt đối số, độ dài và trị tuyệt đối phần tử số của trường đó khi phân nhóm.
Ngân sách này là giới hạn bảo thủ, không chứng minh brute chạy đủ nhanh: oracle mũ
có thể cần `n` nhỏ hơn; luôn kiểm tra trạng thái kết thúc oracle trước khi dùng output.

Nhóm large mặc định giới hạn n/m ở 300 để tránh cấp phát khổng lồ ngay trong generator;
chuỗi độc lập giới hạn 100000 ký tự, input lớn hơn 1 MB bị loại sau sinh.
Tăng `max_dimension` khi cần stress sát giới hạn đề và có đủ bộ nhớ, đặc biệt với lưới.
Nếu min của bài vượt ngân sách, bỏ miền sinh đó, không hạ min làm sai đề.

Kết quả JSON có `generation` (số ca ban đầu small/large và số bị loại) và `stress_tests`.
`runtime_ok_unchecked` nghĩa là chạy xong nhưng chưa kiểm chứng đáp án, không phải AC.
Các ca stress thành công không đưa vào mẫu số pass rate kiểm tra đáp án. Lỗi runtime
ở stress vẫn được đưa vào báo cáo bug và chặn mở đáp án. Sample lớn dùng expected
chính thức và không chạy lại brute. Vòng coverage cũng phải qua validator và giới hạn small.

## Thu nhỏ

`minimize_input(..., constraints=..., failure_predicate=...)` xóa test con, phần tử,
ký tự, hàng/cột, cạnh hoặc đỉnh; cập nhật trường đếm tương ứng và đánh số lại đỉnh.
Mỗi ứng viên được xác thực trước khi chạy, chỉ nhận nếu còn cùng loại lỗi. Pipeline
dùng bộ phân loại có special checker, bỏ ứng viên khi oracle thất bại.

Không có schema hoặc input ban đầu không hợp lệ: giữ nguyên. Ngân sách mặc định
60 lần kiểm tra phản ví dụ (mỗi lần có thể chạy cả user và brute), cộng giới hạn
1200 ứng viên; không cam kết tìm phản ví dụ nhỏ nhất toàn cục.

## Kiểm thử

```sh
python -m unittest discover -s tests -v
```

Cần PyYAML từ requirements.txt để import pipeline. Kiểm thử tích hợp dùng sandbox
và oracle giả lập xác định, không gọi LLM hoặc Docker; chúng kiểm tra routing tuần tự,
batch, coverage, xử lý oracle timeout và lỗi runtime trên large.
