# Kiểm thử toàn hệ thống ngày 29/10/2026

Đợt kiểm thử này chạy lại mọi tính năng của web và pipeline trên một máy chủ thật, lần lượt theo vai sinh viên, giảng
viên, quản trị và người cố tình phá. Câu hỏi đặt ra cho từng tính năng: nó có làm đúng việc tài liệu hứa không, có làm
hỏng việc học của sinh viên không, và có để lộ lời giải hay dữ liệu trên máy chủ không. Lỗi nào tìm ra cũng được viết
test tái hiện, chạy cho thấy test đỏ trên mã cũ, sửa, rồi chạy cho thấy test xanh.

## 1. Môi trường và cách làm

- Máy: container Linux 4 CPU, 15 GB RAM, Python 3.11, Docker 29.6.2, `dmoj-cli`. Image `doantn-sandbox` (Ubuntu 22.04,
  g++ 11.4, clang 14). Cấu hình mặc định của web: ASan/UBSan bật, sandbox Docker, 2 worker chấm, đăng nhập bằng email
  TDMU có xác minh qua mail.
- Mạng của máy chặn `api.deepseek.com`. Phần LLM vì vậy chạy qua một máy chủ LLM giả kiểu OpenAI trên 127.0.0.1, trả
  lời theo kịch bản đặt trước: bình thường, lỗi 500, sai key 401, trả HTML thay JSON, treo. Mail mã xác minh đi qua một
  hộp thư SMTP giả trên 127.0.0.1. Đợt này không có câu trả lời nào của một mô hình thật. Máy chủ web dùng cho kiểm thử
  đầu-cuối đặt proxy trỏ vào một cổng đóng, nên mọi lời gọi ra Internet (MyMemory, Codeforces) thất bại ngay trên máy.
- Bộ test tự động: `python -m unittest discover -s tests` với `DOANTN_ASAN=1` và Docker bật.
- Kiểm thử đầu-cuối: Playwright (Chromium) điều khiển trang web trên `scripts/serve_web.py`, cộng các kịch bản HTTP cho
  phần bảo mật và LLM. Các kịch bản này không nằm trong repo; số liệu ở mục 3 chép từ đầu ra của chúng.

## 2. Lỗi tìm ra và đã sửa

Mức độ: nghiêm trọng là người ngoài chiếm được tài khoản, máy chủ hoặc lời giải chuẩn, hoặc hệ thống không chạy
được khi triển khai đúng hướng dẫn; cao là lộ lời giải hay treo tài nguyên dùng chung; trung bình là sai chức
năng với một nhóm người dùng thật; thấp là thông báo, giao diện.

| # | Mức | Lỗi | Phát hiện | Sửa | Test hồi quy |
|---|---|---|---|---|---|
| 1 | nghiêm trọng | Code nộp chạy bằng root trong container và ghi được `/work`, vốn là thư mục thật trên máy chủ. Nó cắm symlink `/work/oracle.cpp` trỏ ra một tệp của máy chủ; `/api/try` sau đó ghi lời giải tham chiếu theo symlink, ra ngoài container. Với đề dán tay, "lời giải tham chiếu" do chính người nộp dán, nên họ chọn được cả nội dung lẫn chỗ ghi | Khai thác thử: tệp ngoài container xuất hiện với nội dung lời giải | Code không tin cậy (bài nộp, code LLM viết, trình chấm tự viết) chạy bằng `nobody`; `/work` để `0711`, chỉ `/work/out` ghi được; máy chủ đọc `/work/out` không theo symlink (`docs/kien_truc.md` mục 8.4) | `tests.test_security.DockerSandboxTests` (6 test) |
| 2 | nghiêm trọng | Code nộp đọc được `/work/reference.cpp`, tức lời giải chuẩn của gói Bộ đề CLB, và in ra; trang kết quả hiện nguyên văn ở mục "Bạn in ra" | Khai thác thử trên đề "Đoạn con có tổng lớn nhất" | Lời giải chuẩn ghi `0600` ngay từ lúc tạo, biên dịch với `umask 077`, xóa nguồn sau khi biên dịch, bản chạy `0700` chạy bằng uid máy chủ | `test_private_reference_unreadable_but_runs` |
| 3 | nghiêm trọng | Server chạy bằng user thường (đúng như hướng dẫn cài đặt trên Linux) thì root trong container, đã bị bỏ mọi capability, không vào được thư mục làm việc `0700` của user đó: mọi lượt biên dịch lỗi `Permission denied`. Bộ test vẫn xanh vì máy thử chạy bằng root | Chạy container với thư mục của uid 1000 | Container chạy bằng uid:gid của tiến trình server | `test_server_running_as_normal_user` |
| 4 | nghiêm trọng | Chiếm tài khoản: email chưa xác minh thì ai cũng đăng ký đè được (đổi mật khẩu, mã mới vẫn tới hộp thư của chủ). Chủ nhập mã mới nhất là xác minh luôn tài khoản đang mang mật khẩu của người kia, và người kia đăng nhập được. Với email giảng viên đầu tiên, đó là tài khoản Quản trị | Khai thác thử: người lạ đăng nhập vào `thay.a@tdmu.edu.vn`, vai trò Quản trị, tên đổi thành tên người lạ | Bước nhập mã kiểm cả mật khẩu của lần đăng ký gần nhất; sai thì báo "Mật khẩu không khớp lần đăng ký gần nhất… hãy đăng ký lại" | `VerifyTests.test_re_registering_cannot_hijack_the_owners_verification`, `test_verify_flow_over_http` |
| 5 | cao | Đề trong Bộ đề CLB: sinh viên chưa AC bấm "Xem lời giải…" là nhận nguyên lời giải chuẩn của CLB; kit tải về cũng chứa nó (`trau.cpp`) | Kiểm thử đầu-cuối | Lời giải chuẩn chỉ mở khi lượt đó đã AC (theo DMOJ); trước đó nút thành "Mở khóa hỏi đáp…", kit có khung tự viết; "Thử input" vẫn dùng lời giải chuẩn trên máy chủ | `HintTests.test_club_package_solution_opens_only_after_ac` |
| 6 | cao | Lời gọi LLM không có trần thời gian: thư viện `openai` mặc định chờ 600 giây và thử lại 2 lần, nên một máy LLM treo giữ một worker chấm tới khoảng 30 phút mỗi lời gọi. Máy LLM vừa lỗi "nghỉ 60 giây" nhưng vẫn bị gọi nếu là máy duy nhất | Đọc mã, đo bằng máy LLM giả treo. Sau bản sửa đầu (một trần chung 120 giây), kiểm thử đầu-cuối đo được câu hỏi đầu tiên sau khi máy treo vẫn chờ 240,7 giây: trạng thái nghỉ tính riêng từng tiến trình, hỏi đáp chạy ở tiến trình web | Trần 120 giây mỗi lời gọi, hỏi đáp 25 giây (2 lần × 25 giây còn dưới mức chờ 60 giây mặc định của nginx), Ollama chạy trên máy local giữ 600 giây; thử lại 1 lần; mọi máy đang nghỉ thì lượt gọi dùng ngay nhánh không LLM | `HangTests` (2 test), `test_local_ollama_without_key` |
| 7 | trung bình | Mọi giới hạn lượt tính theo IP. Máy chủ đặt ngoài mạng trường thì cả phòng máy ra Internet qua một IP: 20 lượt nộp đầu tiên của cả lớp chặn mọi người còn lại trong 10 phút, 10 lần gõ sai mật khẩu của bất kỳ ai khóa đăng nhập cả phòng | Đọc mã, test | Theo email của phiên; đăng nhập theo IP + email | `test_rate_limits_are_per_account_not_per_ip` |
| 8 | trung bình | Quỹ 20 lần "Thử input" mỗi bài tính chung cho mọi người dùng | Đọc mã, test | Theo từng người | `test_try_quota_is_per_user` |
| 9 | trung bình | Dịch đề: máy LLM lỗi (500, sai key, trả HTML) thì trang báo lỗi thô tiếng Anh (`Error code: 500 - {...}`) thay vì chuyển sang MyMemory như tài liệu viết | Máy LLM giả | Bắt mọi lỗi của lời gọi LLM khi dịch | `test_api_error_falls_back_to_mymemory` |
| 10 | trung bình | Đề kiểu Themis (ví dụ ghi `TONG.INP` / `TONG.OUT`, xếp dọc hoặc bảng hai cột dán từ Word) không đọc được ví dụ nào, trong khi đây là dạng đề HSG, CLB hay dùng nhất. Đề viết mục mô tả "Input: …" thì phần mô tả bị đọc thành một ví dụ giả | Thử 7 dạng đề | Đọc thêm hai dạng Themis; dạng `Input:` chỉ đọc sau tiêu đề Ví dụ. Đề có sẵn trong repo đọc ra y như trước (số liệu ở lỗi 22) | `test_themis_file_names_vertical_and_two_column_table`, `test_description_with_colon_headings_is_not_a_sample` |
| 11 | trung bình | Gợi ý dẫn sai dòng: bài sai biên của bộ mẫu lỗi ở dòng 8 (`best = 0`), SBFL xếp 13 dòng đồng hạng và gợi ý 2 nói rõ "không tách được một dòng", nhưng gợi ý 4 lại bảo "chạy tay dòng 9" (điều kiện vòng lặp) | Kiểm thử đầu-cuối | Nhóm đồng hạng: gợi ý 4 bảo chạy tay cả đoạn (dòng 6–15) theo thứ tự trong code | `test_tied_group_question_does_not_single_out_a_line` |
| 12 | thấp | Lý do input sai ràng buộc ở "Thử input" bằng tiếng Anh (`Extra input tokens`, `Expected integer`…) | Kiểm thử đầu-cuối | Dịch 25 thông báo của validator | `TryTests.test_invalid_input_rejected` |
| 13 | thấp | `/api/admin/activity?limit=-1` trả cả bảng nhật ký (SQLite coi `LIMIT -1` là không giới hạn); `limit=abc` gây lỗi 500 | Test | Kẹp trong 1..500, giá trị lạ dùng 100 | `test_activity_limit_is_clamped` |
| 14 | thấp | `GET /features/` liệt kê tệp trong thư mục `ui/` | Kịch bản bảo mật | Trả 404 cho thư mục | `test_no_directory_listing` |
| 15 | thấp | Nhập link không phải Codeforces, hay máy chủ mất mạng, mà tiêu đề lỗi vẫn ghi "Codeforces chặn tải tự động" | Kiểm thử đầu-cuối | Tiêu đề theo nguyên nhân | kịch bản đầu-cuối |
| 16 | thấp | Thêm đề không có ví dụ đọc được: thông báo nhắc "để kiểm lời giải tham chiếu" dù người dùng không dán lời giải | Kiểm thử đầu-cuối | Thông báo nói rõ dạng ví dụ được nhận | — |
| 17 | trung bình | Thêm đề vào Bộ đề CLB bị từ chối "Không tách được ví dụ khỏi đề" khi đề dán ghi ví dụ dưới dòng "Ví dụ" hay "Sample 1" rồi "Input:" / "Output:". `problem.md` của gói giữ nguyên mục ví dụ cũ trong phần đề rồi thêm mục ví dụ chuẩn, đọc lại ra 2 ví dụ | Kịch bản XSS (bước thêm đề) | Cắt mục ví dụ khỏi phần đề theo mọi dạng mà bộ đọc đề nhận, rồi mới ghi mục ví dụ chuẩn | `test_package_problem_md_round_trip_keeps_samples` |
| 18 | thấp | `make_package.py --llm` chạy pipeline trên lời giải tham chiếu chỉ để lấy input của vòng LLM, nhưng lần chạy đó vẫn gọi LLM viết trình chấm (3 lời gọi) và nhận xét code (1 lời gọi) rồi bỏ kết quả. Ở chế độ replay, 4 trong 6 prompt chờ trả lời là thừa | Chạy lệnh trong tài liệu | Lần chạy đó chỉ cho phép mục đích `llm_branch`; replay còn 2 prompt | `test_llm_option_spends_calls_only_on_tests` |
| 19 | thấp | Dịch đề khi máy LLM lỗi và máy chủ không ra được Internet: dưới dòng "Không dịch được đề sang tiếng Việt." trang hiện nguyên `<urlopen error [Errno 111] Connection refused>` | Đọc mã khi sửa kịch bản đầu-cuối (lượt trước, phép dịch ở các chế độ lỗi trúng cache nên không đi qua nhánh này) | Báo "Máy LLM lỗi hoặc chưa bật, và máy chủ không kết nối được MyMemory…" | `test_no_network_gives_a_readable_error` |
| 20 | thấp | `kiem_tra_llm.py --help` không in hướng dẫn mà chạy ngay 20–30 lời gọi LLM thật (script tự đặt chế độ live). Lần này mạng chặn DeepSeek nên lời gọi thất bại, không tốn token | Chạy `--help` lần lượt mọi script | `--help` in hướng dẫn rồi thoát | `test_llm_check_script_help_makes_no_call` |
| 21 | cao | Lỗi trong chính bản sửa lỗi 1–2, tìm ra khi tự rà lại diff: `compile_program` coi tệp nguồn không có quyền đọc cho người khác là lời giải chuẩn riêng tư. Máy chủ chạy với umask 027 hay 077 (đặt `UMask=` khi gia cố dịch vụ systemd) thì `user.cpp` của bài nộp cũng là `0640` / `0600`: bài nộp được biên dịch `0700` và chạy bằng uid máy chủ, ghi được `/work`, tức mở lại lỗi 1 | Rà diff, test với umask 077: chương trình in `getuid()` ra `0` thay vì `65534` | Cờ `private` truyền tường minh từ hai chỗ ghi lời giải chuẩn, không suy từ bit quyền | `test_strict_server_umask_still_runs_submission_as_nobody` |
| 22 | trung bình | Lỗi trong bản sửa lỗi 10, tìm ra khi rà diff: đề HSG dán từ Word hay mở đầu bằng bảng Tên bài / File dữ liệu / File kết quả, mỗi ô một dòng. Đề không có dòng "Ví dụ" (hoặc ghi "Ví dụ mẫu") thì cặp dòng `CHIA.INP`, `CHIA.OUT` của bảng này thành một ví dụ: input rỗng, output là cả phần đề, nên bài đúng cũng sai ví dụ 1; `problem.md` của gói còn mất phần đề | Rà diff, thử bảng đầu đề | Dòng tên tệp input mà ngay sau là dòng tên tệp output được coi là tiêu đề bảng; nhận thêm tiêu đề "Ví dụ mẫu". 50 đề có trong repo (26 tệp đề dán, 24 thư mục benchmark) đọc ra y như bản trước | `test_themis_header_table_is_not_a_sample` |
| 23 | cao | Mỗi mã xác minh hay mã đặt lại mật khẩu chỉ được nhập sai 5 lần, nhưng với SQLite (backend mặc định) giới hạn này không chạy: `_use_code` tăng số lần sai rồi ném lỗi trong cùng transaction, còn `db.connect` chỉ commit khi khối `with` kết thúc bình thường, nên lần tăng bị bỏ. Lần sai nào cũng báo "còn 4 lần thử", sau 5 lần sai mã đúng vẫn dùng được; dò mã 6 số chỉ còn bị giới hạn lượt theo IP + email chặn, ai đổi được nhiều IP thì dò tiếp trong 15 phút mã còn hạn. Turso tự commit từng câu nên không bị, hai backend chạy khác nhau | Kịch bản giới hạn lượt (dò mã) | Commit lần tăng trước khi ném lỗi | `test_five_wrong_codes_kill_the_code` |

Lỗi 1–3 cùng một gốc: mọi việc trong container chạy bằng một người dùng. Lỗi 21 và 22 nằm trong chính bản sửa của lỗi
1–2 và lỗi 10, tìm ra khi rà lại diff trước khi commit. Lỗi 23 có từ trước đợt này: chưa test nào nhập sai mã quá một
lần trên SQLite. Ba khai thác thử ở mục này đều chạy lại sau khi sửa và thất bại (mục 3).

## 3. Kết quả kiểm thử đầu-cuối sau khi sửa

Lượt chạy cuối bắt đầu lúc 20:56 ngày 29/10/2026 trên máy chủ vừa khởi động, dữ liệu sạch. Lỗi 21–23 được sửa sau khi
lượt này bắt đầu. Kịch bản giới hạn lượt chạy lại trên máy chủ khởi động lại với bản đã sửa lỗi 23. Lỗi 21 và 22 không
đổi hành vi trong cấu hình của lượt này (máy chủ umask 022, các đề Themis không có bảng đầu đề) và có test riêng.

| Kịch bản | Nội dung | Kết quả |
|---|---|---|
| Tài khoản và Quản lý (Playwright) | đăng ký, mã xác minh qua hộp thư giả, đăng ký đè, đăng nhập, quên mật khẩu, khóa, đổi vai trò, mọi tab của trang Quản lý, nhật ký | 46/46; chạy lại khi bật giới hạn lượt: 46/46 |
| Sinh viên (Playwright, 2 kịch bản) | Bộ đề CLB, kết quả, gợi ý 4 bậc, hỏi đáp, thử input, kit, lịch sử, so sánh, sinh test khó; dán đề Themis, dịch đề, oracle đồng thuận; lỗi nhập liệu, tải đề Codeforces khi mất mạng; giao diện tối, màn hình điện thoại | 35/35 và 10/10 |
| Phần thêm (Playwright) | đề mẫu, trình chấm đặc biệt (so số thực tự nhận từ đề; nhiều đáp án với trình chấm tự viết), chế độ trình chiếu | 8/9 |
| Bảo mật (HTTP) | mọi API ngoài nhóm công khai cần đăng nhập, đường dẫn tệp tĩnh và id gói đề, dữ liệu dị dạng (15 kiểu), cookie và CORS, sandbox (mạng ra ngoài, đọc API key, ghi tệp hệ thống, fork bomb, cấp phát 4 GB, in vô hạn, ngủ 100 giây: không thoát, máy chủ vẫn sống) | 50/50 |
| XSS (Playwright) | tiêu đề đề chứa `<img onerror>` hiện ở trang chấm, lịch sử bài nộp và 5 tab Quản lý | 4/4 |
| LLM (máy LLM giả) | bình thường; lỗi 500, sai key 401, JSON hỏng; treo | 15/15 |
| Giới hạn lượt (HTTP, giới hạn bật) | dò mật khẩu, dò mã xác minh, người khác cùng IP | 6/9 trước khi sửa lỗi 23, 9/9 sau khi sửa |
| Khai thác symlink (lỗi 1) | bài nộp cắm symlink `/work/oracle.cpp` rồi gọi `/api/try` | thất bại: không có tệp ngoài container; `/api/try` vẫn trả AC với kết quả đúng `7` |
| Khai thác đọc lời giải chuẩn (lỗi 2) | bài nộp đọc `/work/reference.cpp` rồi in ra | thất bại: trang hiện `KHONG_DOC_DUOC` |

Mục sai duy nhất là đề mẫu Watermelon: máy LLM giả viết sai lời giải brute nên lượt chấm báo JE (mục 4). Phần sinh viên
có hai kịch bản vì giao diện chặn code trống ngay trên trình duyệt: kịch bản đầu chờ một yêu cầu không bao giờ được gửi,
hết 10 phút thì dừng ở bước đó, kịch bản thứ hai chạy từ bước đó trở đi.

Ở các chế độ lỗi của máy LLM, mỗi lượt chấm dùng code khác nhau và mỗi lần dịch dùng đề khác nhau để lời gọi không trúng
cache. Lượt kiểm trước dùng cùng code và cùng đề nên trúng cache của lượt "bình thường", không đi qua nhánh dự phòng;
lỗi 19 nằm đúng ở nhánh đó. Khi máy LLM treo, lượt chấm xong sau 262 giây (2 × 120 giây cho lời gọi LLM đầu tiên của
worker, các lời gọi sau gặp máy đang nghỉ), câu hỏi đầu tiên trả lời tự động sau 51,5 giây (trước khi sửa lần hai:
240,7 giây), câu kế tiếp sau 0,0 giây.

Script dòng lệnh: 23 lệnh, chép đúng cách gọi trong `huong_dan_su_dung.md` và README, chạy với môi trường đã gỡ key LLM
thật, đầu ra trỏ vào thư mục tạm.

| Lệnh | Kết quả |
|---|---|
| `run_one.py`: 5 cách gọi (LLM tắt, `--hint`, `DOANTN_ORACLE=reference`, `DOANTN_LLM_OBJECTIVES`, máy LLM giả) | mã thoát 0; p001 PARTIAL 15/16, p013 RE (lỗi bộ nhớ), p005 PARTIAL 19/23 |
| `dump_cfg.py`: tóm tắt, `--json`, `--dot --function main` | đúng định dạng |
| `make_package.py`: p001, p017 `--n-random 30`, p005 `--llm` ở chế độ replay | 21, 27 và 15 test. p017 bỏ 54 input không qua validator và cảnh báo 1 nhánh của lời giải tham chiếu chưa chạy đủ hai phía |
| `judge_dmoj.py`: bài sai, lời giải tham chiếu, lời giải Python `--tl 1` | WA (20/21, test sai đầu tiên là test 4); AC 21/21; AC 21/21 |
| `oracle_accuracy.py p001` | 13/13 |
| `llm_pending.py list`, `export`, `import` | đúng; dòng thiếu hoặc sai `tokens` bị từ chối với mã thoát 1 |
| `kiem_tra_llm.py` với máy LLM giả | 7/7 (chỉ kiểm đường gọi, không kiểm chất lượng mô hình) |
| `run_experiments.py` replay p017, cấu hình T và TL | khớp `experiments/report/runs.csv` ở cả 11 cột so sánh (TL: phát hiện UB ở test 54, 6 input từ vòng LLM, 2 lời gọi, 0 thiếu cache) |
| `mutation_experiment.py` p001, p017 | 12/12 dòng khớp `experiments/report/mutation.csv` |
| `summarize_experiments.py`, `docker_status.py` | chạy được |

Phát lại phải đặt `DOANTN_LLM_CACHE` bằng đường dẫn tuyệt đối như tài liệu đã ghi: worker thực nghiệm chạy trong thư mục
tạm, đường dẫn tương đối trỏ sang một cache rỗng và lượt TL báo thiếu 2 câu trả lời.

Bộ test tự động trên bản cuối (ASan bật, Docker bật, LLM tắt): 521 test, OK, 665 giây. Đợt này thêm 24 test, trước đó
là 497. Một test bị bỏ qua: `DmojPypyTests.test_pypy3_executor`, vì executor PYPY3 của DMOJ không chạy được trên máy
thử.

## 4. Chưa kiểm được hoặc còn hở

- Chưa gọi được LLM thật: mạng của máy thử chặn DeepSeek. Phần đã kiểm là đường gọi API qua thư viện `openai` tới máy
  LLM giả (trả lời, lỗi, treo), các nhánh dự phòng khi LLM lỗi, bộ lọc đáp án khi LLM trả cả chương trình, và phát lại
  cache câu trả lời của đợt thực nghiệm (mục 3; nhãn model `agent-replay`, do tác tử AI trong Claude Code trả lời theo
  [`thuc_nghiem.md`](thuc_nghiem.md) mục 1, không phải một mô hình gọi qua API). Chất lượng câu trả lời của mô hình
  thật trên web cần chạy `python scripts/kiem_tra_llm.py` ở máy có mạng.
- Lúc biên dịch, trình biên dịch chạy bằng uid máy chủ, nên một bài nộp viết `asm(".incbin …")` vẫn nhúng được bản chạy
  `0700` của lời giải chuẩn vào chương trình của mình. Muốn kín đường này phải biên dịch bài nộp bằng `nobody`, chưa
  làm. Verdict chính thức của Bộ đề CLB do DMOJ chấm riêng, không thấy `/work`, nên không bị ảnh hưởng.
- Lời giải dựng sẵn của đề mẫu Watermelon chỉ dùng khi không có LLM. Máy LLM giả trả lời sai bài nên lượt chấm đề mẫu
  báo JE kèm lý do, không ra WA; với mô hình thật, lời giải brute cho đề này qua được ví dụ.
- Phiên đăng nhập lưu dạng rõ trong database: ai đọc được database (vd lộ token Turso) là dùng được mọi phiên còn hạn
  7 ngày. Nên lưu bản băm của token.
- Trang đăng ký cho biết một email đã có tài khoản ("Email này đã đăng ký"), trong khi đăng nhập cố ý không cho biết.
- Quỹ "Thử input" tính trong một tiến trình server và không đặt lại theo ngày: server chạy nhiều tuần thì người đã
  dùng hết 20 lần cho một bài phải chờ server khởi động lại.
- Trạng thái "nghỉ" của máy LLM nằm trong bộ nhớ từng tiến trình. Sau khi máy LLM treo, lời gọi đầu tiên của mỗi worker
  chấm vẫn chờ tới 2 × 120 giây. Dịch đề giữ trần 120 giây vì đề dài cần thời gian sinh, nên lượt dịch đầu tiên ở tiến
  trình web chờ tới 240 giây rồi mới chuyển sang MyMemory.
- Nhật ký của server in toàn bộ JSON kết quả, gồm cả code lời giải tham chiếu. Chỉ người quản trị máy chủ đọc được tệp
  nhật ký, nhưng nên tắt khi chạy công khai.
- Gửi JSON sai kiểu (vd `code` là số) thì máy chủ trả 400 kèm thông báo lỗi Python thô (`'int' object has no attribute
  'encode'`). Giao diện luôn gửi chuỗi nên người dùng không gặp; chỉ lộ chi tiết khi gọi API trực tiếp.
- Chống CSRF dựa vào cookie `SameSite=Lax`, không có token riêng. Trình duyệt hiện nay không gửi cookie Lax trong yêu
  cầu POST từ trang khác nên chưa khai thác được; trình duyệt cũ không áp dụng Lax thì còn rủi ro.

## 5. Tái lập

```bash
DOANTN_ASAN=1 python -m unittest discover -s tests          # cần Docker + image doantn-sandbox để chạy đủ
python -m unittest tests.test_security.DockerSandboxTests   # sáu test cô lập sandbox (Docker)
```
