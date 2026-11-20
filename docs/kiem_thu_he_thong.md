# Kiểm thử toàn hệ thống ngày 29–31/10/2026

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
| 1 | nghiêm trọng | Code nộp chạy bằng root trong container và ghi được `/work`, vốn là thư mục thật trên máy chủ. Nó cắm symlink `/work/oracle.cpp` trỏ ra một tệp của máy chủ; `/api/try` sau đó ghi lời giải tham chiếu theo symlink, ra ngoài container. Với đề dán tay, "lời giải tham chiếu" do chính người nộp dán, nên họ chọn được cả nội dung lẫn chỗ ghi | Khai thác thử: tệp ngoài container xuất hiện với nội dung lời giải | Code không tin cậy (bài nộp, code LLM viết, trình chấm tự viết) chạy bằng `nobody`; `/work` để `0711`, chỉ `/work/out` ghi được; máy chủ đọc `/work/out` không theo symlink (`docs/kien_truc.md` mục 8.4) | `tests.test_security.DockerSandboxTests` (6 test của lượt sửa đầu) |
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
| 24 | cao | Tệp do container tạo mang quyền theo umask của tiến trình `docker exec`, tức umask của dockerd (0 trên máy thử): bản chạy `0777`, tệp `0666`. Bài nộp chạy bằng nobody ghi đè được bản chạy của oracle trong cùng lượt để kết quả nào cũng "đúng", đọc được stderr của lời giải chuẩn (`/tmp/doantn_err` dùng chung) và ghi được tệp kết quả lô của nó | Rà lại luồng sandbox khi sửa lỗi 25: bài nộp mở được `/work/oracle.bin` để ghi | `entrypoint.sh` tự đặt `umask 022` (lời giải chuẩn: `077`); stderr từng test ghi vào tệp `mktemp` riêng của lần chạy | `test_submission_cannot_overwrite_other_programs` |
| 25 | cao | Bài nộp biên dịch bằng uid máy chủ nên `asm(".incbin …")` nhúng được bản chạy riêng tư của lời giải chuẩn vào chương trình của mình rồi in ra (mục "còn hở" của bản báo cáo trước) | Khai thác thử: chương trình in `LEAK` | Code không tin cậy biên dịch bằng nobody vào `/work/out`, máy chủ chép bản chạy sang `/work` dưới quyền của mình | `test_submission_cannot_embed_private_binary_at_compile_time` |
| 26 | cao | Tệp kết quả lô của lời giải chuẩn (đáp án đúng của mọi test) còn lại trong `/work/out` sau khi chạy, bài nộp chạy sau đọc được. Máy không có DMOJ thì in đúng đáp án là đạt AC ở phần phân tích, rồi mở được lời giải chuẩn | Khai thác thử: đọc được 20 byte đáp án | Lô của lời giải chuẩn chạy với `DOANTN_PRIVATE=1` (tệp `0600`); máy chủ xóa tệp kết quả ngay sau khi đọc | `test_private_batch_results_do_not_outlive_the_run` |
| 27 | cao | Bài nộp fork rồi `setsid`: tiến trình nền sống tiếp sau khi lượt chạy kết thúc, cùng uid nobody với lời giải và bộ sinh do LLM viết chạy sau, nên sửa được tệp kết quả của chúng ngay trước khi máy chủ đọc | Thử thực tế khi viết mục 4: `/work/user.bin` còn chạy sau lượt chấm | Lệnh chạy bằng nobody giết mọi tiến trình nobody còn sót trước khi bắt đầu | `test_leftover_background_process_is_killed` |
| 28 | trung bình | Token phiên lưu nguyên văn trong database: ai đọc được database (vd lộ token Turso) dùng được mọi phiên còn hạn | Mục 4 của bản báo cáo trước | Chỉ lưu SHA-256 của token; phiên dạng cũ bị xóa khi khởi động, người dùng đăng nhập lại một lần | `test_session_tokens_are_stored_hashed` |
| 29 | trung bình | Lộ email nào đã có tài khoản: đăng ký báo "Email này đã đăng ký"; "Quên mật khẩu" và "Gửi lại mã" bấm lại trong 60 giây báo "Mã vừa được gửi" chỉ với email có thật | Bản báo cáo trước (đăng ký); đọc mã (quên mật khẩu, gửi lại mã) | Bật xác minh thì trả lời như với email mới; chủ hộp thư nhận mail báo "đã có tài khoản"; không báo "mã vừa được gửi" | `test_register_and_reset_do_not_reveal_existing_accounts`, `test_verify_flow_over_http` |
| 30 | trung bình | Chống CSRF chỉ dựa vào `SameSite=Lax`: máy chủ nhận POST mọi kiểu nội dung (form `text/plain` của trang khác gửi được thân giống JSON) và duyệt preflight CORS của mọi trang (`Access-Control-Allow-Origin: *`, phần còn sót từ bản đầu, không tính năng nào dùng) | Bản báo cáo trước; đọc mã | POST phải là `application/json` (415); `Sec-Fetch-Site` khác `same-origin` → 403; bỏ handler `OPTIONS` | `test_cross_site_posts_are_refused` |
| 31 | trung bình | Trạng thái nghỉ của máy LLM tách theo tiến trình: worker chấm gặp máy treo thì tiến trình web và các worker khác vẫn tự chờ hết trần | Bản báo cáo trước | Ghi ra `<cache>/cooldown.json` (khóa flock), mọi tiến trình cùng đọc | `test_rest_is_shared_between_processes` |
| 32 | trung bình | Đề mẫu Watermelon báo JE khi máy LLM viết sai mọi lời giải (model nhỏ, máy LLM giả), dù có lời giải dựng sẵn | Kiểm thử đầu-cuối | Oracle đồng thuận (chỉ web dùng) rơi về lời giải dựng sẵn, ghi rõ nguồn; `generate_brute` của thực nghiệm không đổi | `test_wrong_llm_on_demo_problem_uses_built_in_solution` |
| 33 | thấp | Quỹ "Thử input" không bao giờ đặt lại, tính tới khi server khởi động lại | Bản báo cáo trước | Đặt lại mỗi ngày, dọn lượt của ngày cũ | `test_try_quota_resets_each_day` |
| 34 | thấp | Log máy chủ chứa code lời giải: JSON tóm tắt cuối mỗi lượt chấm, kèm lời giải khi đã mở | Bản báo cáo trước | Lượt chấm từ web không in JSON tóm tắt; script dòng lệnh vẫn in | `test_web_run_does_not_print_solution_code` |
| 35 | thấp | JSON sai kiểu nhận về lỗi Python thô (`'int' object has no attribute 'encode'`) | Kịch bản bảo mật | Lỗi kiểu của Python trả thông báo trung tính, traceback vẫn vào log | `test_wrong_json_types_get_a_plain_error` |
| 36 | thấp | `summarize_experiments.py --help` báo không thấy `--help/runs.csv`; `oracle_accuracy.py --help` (và đường dẫn sai) in traceback | Chạy `--help` mọi script | In hướng dẫn; đường dẫn sai báo lỗi, mã thoát 2 | `test_help_and_bad_path_are_handled` |
| 37 | thấp | `kien_truc.md` có hai mục 8.4: lượt sửa đầu chèn mục tách quyền mà không đánh số lại các mục sau | Rà tài liệu | Đánh số lại 8.5–8.7; tham chiếu tới mục "Khi không có Docker" đổi từ 8.6 thành 8.7 | — |
| 38 | cao | Bài nộp C++ hợp lệ, dưới giới hạn 64 KB (`x = 1+1+…+1` với 15 000 số hạng, khoảng 30 KB; hay 10 000 `if` lồng không ngoặc, khoảng 60 KB) làm libclang tràn stack trong lúc parse: worker chấm chết vì tín hiệu 11, `ProcessPoolExecutor` hỏng hẳn, mọi lượt `/api/run` sau đó của mọi người nhận "the process pool is not usable anymore" tới khi khởi động lại server. Worker chết vì lý do khác (OOM killer) cũng dẫn tới đúng tình trạng này | Thử phân tích tĩnh với code lồng sâu, rồi nộp qua server thật (mục 3) | `parse_tu` parse thử mỗi source trong một tiến trình con; con chết vì tín hiệu hay quá 60 giây thì báo lỗi, phân tích tĩnh quay về regex, bài vẫn được chấm. `JobPool` thay executor mới khi một worker chết và báo lỗi tiếng Việt cho lượt đó | `test_deep_expression_does_not_kill_the_process`, `test_a_dead_worker_is_replaced` |
| 39 | trung bình | Tắt server bằng SIGTERM (`systemctl stop`, `kill`) không dọn gì: worker của hàng đợi thành tiến trình mồ côi chờ việc mãi, mỗi worker giữ một container chạy `sleep infinity`; thư mục tạm chứa code bài nộp không bị xóa. Tiến trình chết không kịp chạy `atexit` (kill -9, `run_experiments.py` hết giờ) cũng để lại container. Sau các lượt kiểm thử đầu-cuối ở mục 3, máy thử còn 6 worker mồ côi và 7 container | Rà `ps` và `docker ps` sau khi chạy bộ test | Server đổi SIGTERM thành Ctrl+C. Worker có luồng nền chờ tiến trình server, server chết thì worker xóa container của mình rồi thoát. Container mang nhãn pid chủ, mỗi lần mở session runner xóa container có chủ đã chết | `test_sigterm_stops_the_server_like_ctrl_c`, `test_workers_exit_when_their_server_is_killed`, `test_container_of_a_killed_process_is_removed` |
| 40 | trung bình | Chọn một bài CLB rồi tải đề Codeforces không được (máy chủ không ra được Codeforces, hoặc Codeforces chặn): ô lỗi hiện nhưng bài CLB vẫn mở, và nút Kiểm tra chấm code bài Codeforces bằng test của bài CLB. Gần nút Kiểm tra không có chỗ nào ghi đề sẽ chấm. Người dùng nộp code 231A Team, nhận WA trên input lưới `1 1` / `.` của bài CLB và không biết trang đang chấm đề nào | Người dùng báo kèm ảnh chụp; tái hiện bằng Playwright trên server thật | Tải đề, dán đề hay mở bài CLB không được thì đóng đề đang mở, ô lỗi ghi tên đề vừa đóng; dưới nút Kiểm tra ghi "Chấm theo đề: …" | `test_failed_codeforces_load_does_not_judge_the_old_club_problem`, `test_loaded_codeforces_problem_is_the_one_judged` (`tests/test_ui.py`, Chromium qua Playwright của Node) |
| 41 | trung bình | Hai cuộc đua giữa tải đề và chấm. Bấm Kiểm tra khi đề mới còn đang tải (máy chủ chờ Codeforces tới 20 giây) thì trang gửi đi đề cũ. Đề đổi trong lúc đang chấm thì kết quả của đề cũ vẫn hiện dưới tên đề mới, đúng như ảnh thứ hai của người dùng: tiêu đề 231A, input lưới | Người dùng báo lần hai sau khi đã có bản sửa lỗi 40; tái hiện bằng Playwright, giữ phản hồi `/api/ingest/url` và `/api/run` trong trình duyệt | Đang tải đề thì Kiểm tra báo "Đang tải đề mới"; kết quả trả về sau khi đề đã đổi bị bỏ, trang báo "Đề đã đổi trong lúc chấm" | `test_run_clicked_while_a_problem_loads_waits_for_it`, `test_result_of_the_previous_problem_is_not_shown_under_the_new_one` |
| 42 | thấp | Bản sửa lỗi 38 parse thử hai lần mỗi lượt chấm (phân tích tĩnh và đo biên parse cùng một source với tuỳ chọn khác nhau). Với code có `bits/stdc++.h`, mỗi lần parse thử mất 1,7–2,0 giây | Người dùng hỏi vì sao nộp lần hai vẫn lâu; đo từng giai đoạn | Parse thử một lần cho mỗi source, với bản ghi tiền xử lý chi tiết (cách parse nặng nhất trong hai) | `test_static_and_boundary_share_one_probe` |
| 43 | cao | Kết quả đúng của test sai nằm sẵn trong JSON của `/api/run` (`tests`, `bugs`, `stress_tests`, `icpc.protocol`, các `first_fail`, cả câu giải thích nhắc lại nó) trong khi trang che bằng "Đoán trước để xem"; phần đoán còn chấm câu đoán ngay trên trình duyệt bằng chính giá trị đó. F12 → Network đọc được đáp án mà không cần đoán; với Bộ đề CLB đó là output chính thức của câu lạc bộ. Gọi thẳng `/api/ask` trước khi đoán cũng trả về `evidence.counterexample.expected` | Người dùng báo "F12 lộ hết"; đếm trường trong JSON của một lượt thật (code 231A sai, bài CLB): đủ kết quả đúng của cả 4 test sai | Máy chủ giữ kết quả đúng của test sai và câu giải thích tới `POST /api/reveal`, gọi khi người học đã đoán hoặc bấm Bỏ qua; `/api/full` từ chối các trường đó trước lúc ấy, `/api/ask` trả 409; trang chấm câu đoán sau khi lấy về | `RevealTests` (5 test), `test_expected_output_arrives_only_after_the_guess` |
| 44 | trung bình | Dán link Codeforces vào ô mà chưa bấm Tải đề, trong khi một bài CLB đang mở: nút Kiểm tra chấm bài CLB. Người dùng hỏi vì sao test `1 1` / `.` "vẫn còn" khi nộp 231A: đó là input của bài CLB lưới, nằm trong kho test của bài ấy (khóa theo đề) và chạy ngay sau ví dụ ở mọi lượt chấm bài ấy. Thẻ kết quả không ghi đề nào đã được chấm | Người dùng hỏi lần ba ("data test sinh ra có lưu không, sao test lỗi vẫn còn"); tái hiện bằng Playwright trên server thật | Ô link chứa một bài chưa được tải thì Kiểm tra không chấm mà báo "Bài 231A trong ô link chưa được tải — đề đang mở là …" kèm nút tải bài đó; thẻ kết quả ghi đề máy chủ đã chấm. Mở bài CLB từ Lịch sử bài nộp thì chuyển sang tab Bộ đề CLB; Ví dụ mẫu điền link của nó vào ô | `test_link_typed_but_not_loaded_is_not_judged_as_the_open_problem`, `test_result_card_names_the_problem_the_server_judged` |
| 45 | cao | "Sinh test khó (LLM)" không bắt được lỗi mà test chính thức bắt được. Với đề không có lời giải chuẩn, hệ thống chỉ lấy đáp án cho input "nhỏ" (giá trị ≤ 30, ≤ 256 số); test lớn của bộ sinh và test LLM đề xuất ở cỡ lớn hơn không có đáp án để so nên bị bỏ, chỉ còn bắt được crash và TLE. Code sai kết quả ở input cỡ vừa nhận AC dù LLM đã sinh đúng input làm nó sai. Bài nộp Python thì vòng LLM không chạy loại nào. Bộ sinh do LLM viết bị lỗi thì mọi test mất trong im lặng, ghi chú chỉ nói "chưa tìm ra test sai" | Người dùng báo ("xin test LLM lỗi nặng, không phủ như test ban tổ chức đưa ra"); tái hiện bằng pipeline thật với LLM giả lập: code chỉ sai ở `w = 64`, bộ sinh in ra 64, kết quả AC 21/21 | Oracle đồng thuận bỏ phiếu trên input lớn hơn ngưỡng nhỏ (`brute.vote_answer`, đa số tuyệt đối của ≥ 2 lời giải, quỹ 30 giây mỗi lượt); Python / PyPy chạy ba loại LLM không cần coverage; bộ sinh hỏng được hỏi lại một lần kèm lỗi; ghi chú nêu số test được so đáp án và số test không so được | `tests/test_big_oracle.py` (15 test; 3 test đỏ trên mã cũ) |
| 46 | cao | Đề không có test chính thức, code sai mà bộ test thường bỏ sót (p010: trạng thái rò giữa các test) được báo AC 24/24 như đã chắc đúng và mở luôn lời giải tham chiếu; bấm "Sinh test khó (LLM)" thì ra WA 47/48 | Người dùng chạy thật với Docker và DeepSeek, chấm benchmark qua API của trang web | Đề ngoài Bộ đề CLB mà AC khi chưa chạy vòng LLM: không tự mở lời giải (`answer_gate.needs_llm`, `api_run._hold_until_llm`), thẻ kết luận ghi "Đúng cả N test thường · chưa nên coi là đúng" kèm nút chạy vòng LLM; Bộ đề CLB giữ như cũ vì có test chính thức | `tests/test_big_oracle.py` (`HoldUntilLlmTests`, `P010Tests`; 2 test đỏ trên mã cũ), `tests/test_ui_classes.py` (Chromium) |
| 47 | trung bình | Trên Windows, mọi lời gọi `subprocess.run(text=True)` không ghi bảng mã giải mã output bằng cp1252: output tiếng Việt hay byte UTF-8 của chương trình làm vỡ chuỗi hoặc ném `UnicodeDecodeError`, gồm cả script `chay_stress.py` trong bộ tự kiểm tra sinh viên tải về chạy trên máy mình; nhiều test đọc file bằng `read_text()` không ghi bảng mã. 4 file test (kit, oracle_why, packages_admin, experiments) hỏng trên Windows, qua khi đặt UTF-8 | Người dùng chạy bộ test trên Windows | Mọi `text=True` trong `src/`, `scripts/`, `tests/` ghi `encoding="utf-8", errors="replace"`; test đọc file ghi `encoding="utf-8"` | Chưa có test chạy trên Windows; cần người dùng chạy lại |
| 48 | cao (chỉ Windows) | Docker Desktop trên Windows không giữ quyền file của thư mục gắn vào container: 6 test cô lập sandbox hỏng, có test cho thấy bài nộp ghi đè được chương trình khác; một test chương trình chạy vô hạn làm bộ test treo | Người dùng chạy bộ test trên Windows; trên Linux với Docker (image dựng lại ngày 16/11/2026) `tests/test_security.py` và `tests/test_subtasks.py` qua hết, 25 test | Không sửa được trong code: `scripts/preflight.py` báo LỖI khi máy chủ không chạy Linux; tài liệu cài đặt Windows và `deploy/README.md` ghi rõ chỉ dùng Windows để thử | `tests/test_preflight.py` (`test_non_linux_server_is_a_failure`) |
| 49 | trung bình | Lượt chấm đầu của p001 không chỉ ra dòng lỗi, các lượt chấm lại ra đúng dòng 8. Lần đo độ phủ của test sai không ghi được profile (lần đầu mở container, máy bận) thì SBFL thấy mọi dòng 0 điểm và không xếp hạng được, trang chỉ ghi "Không có dữ liệu xếp hạng" | Người dùng chạy thật lần hai (Docker, DeepSeek); không tái hiện được trên máy thử Linux (cả hai lượt ra dòng 8), tái hiện bằng cách giả lập lần đo đầu trả rỗng | Đo lại một lần các test sai thiếu số đo; vẫn thiếu thì `localization.note` nêu lý do và trang nhắc chấm lại | `tests/test_localize_retry.py` (2 test, đỏ trên mã cũ) |
| 50 | trung bình | Chỉ một test sai thì SBFL không tách được dòng lỗi. p001 có `if (w % 2 == 0) cout << "YES\n";` trên một dòng: mọi test đều chạy qua dòng 8, nên dòng 8 hòa điểm Ochiai với 5 dòng khác và trang ghi "đồng hạng 6 dòng" | Người dùng nêu trước khi cho sinh viên dùng; đo lại 24 bài benchmark bằng pipeline của trang web (`scripts/sbfl_branch_eval.py`) | Đo thêm độ phủ nhánh từ dòng `BRDA` của lcov (`runner.LineCoverage.branches`). Trên web, điểm Ochiai của nhánh chỉ dùng để phá hòa giữa các dòng cùng điểm (`sbfl._branch_scores`, `sbfl.tie_key`), điểm theo dòng giữ nguyên; thực nghiệm vẫn tính theo dòng. Trên 16 bài có test sai, dòng lỗi đứng hạng 1 ở 3 bài (theo dòng: 0), hạng trung bình 10,50 → 7,62, không bài nào tụt hạng (`experiments/report/sbfl_branch.csv`) | `test_branch_sbfl_splits_one_line_if`, `test_branch_score_never_lifts_a_line_above_a_higher_one`, `test_parse_lcov_reads_brda`, `test_branch_score_breaks_the_tie` |
| 51 | trung bình | Một lượt chấm đề chưa có lời giải mất 37–79 giây, trang chỉ hiện đồng hồ đếm. Oracle đồng thuận gọi LLM 4 lần nối tiếp nhau; với LLM giả trả lời sau 6 giây, bước này chiếm 25,7 trong 28,4 giây của lượt chấm p001 | Người dùng chạy thật và nêu trước khi cho sinh viên dùng; đo `result.timing` từng giai đoạn | Các lời gọi của một đợt chạy cùng lúc (`brute._parallel`, giữ contextvars của lượt chấm, giữ prompt và số mẫu nên cache cũ dùng lại được); biên dịch và chạy ví dụ vẫn tuần tự. Cùng phép đo: bước dựng lời giải 25,7 → 7,6 giây, cả lượt 28,4 → 10,1 giây. Trang hiện bước đang làm (`GET /api/run/progress`), kể cả khi lượt chấm còn chờ trong hàng đợi | `test_llm_calls_of_a_round_run_together`, `test_progress_shows_finished_stages_then_is_removed`, `test_progress_order_matches_the_page` |
| 52 | cao | Cả lớp bấm Kiểm tra cùng lúc thì phần lớn nhận "Máy chủ đang đầy" và phải tự bấm Nộp lại. Hàng đợi mặc định chỉ có 2 × workers chỗ: 40 sinh viên nộp trong 30 giây trên máy 4 worker, 27 người gặp 503, tổng 462 lần (script nộp lại sau mỗi 5 giây) | Thử tải theo mục 4.5 của kế hoạch (`scripts/load_test.py`, đăng nhập bật, sandbox Docker) | `DOANTN_QUEUE` mặc định 40 (`jobs.QUEUE_DEFAULT`); trang báo vị trí trong hàng và thời gian ước tính (`serve_web.queue_info`); vẫn 503 thì trang tự gửi lại sau 10 giây, tối đa 29 lần. Cùng kịch bản sau khi sửa: 0 lần 503, vị trí lớn nhất 34 | `test_default_queue_holds_a_class`, `test_queue_position_and_estimate`, `test_full_server_resends_by_itself` (Chromium, đồng hồ giả) |
| 53 | thấp | Trên web, mọi test sai của bộ test nhỏ đều được thu nhỏ input, mỗi lần vài chục lượt chạy trong sandbox. p008: 3 lần thu nhỏ mất 10,1 trong 26,5 giây của lượt chấm, dù người học chỉ cần một phản ví dụ gọn cho mỗi loại lỗi | Đếm lời gọi sandbox của một lượt chấm p008 khi tìm vì sao thử tải chỉ đạt 9,5 lượt/phút | Web (`fail_fast`) chỉ thu nhỏ test sai đầu tiên của mỗi loại lỗi; thực nghiệm giữ nguyên. p008: 26,5 → 19,3 giây; kịch bản 40 × 3 lượt với 4 worker: 9,5 → 10,1 lượt/phút, chờ p95 164 → 131 giây; bảng SBFL 24 bài không đổi | `tests/test_fail_fast_minimize.py` (2 test) |
| 54 | trung bình | Mục "Lưu lượng" (bản đầu) ghi ô "chờ p50" là 2,1 giây trong khi chú thích định nghĩa chờ là từ lúc gửi tới lúc có kết quả: số đó là thời gian xếp hàng. Script đo 21,3 giây. Cảnh báo chờ lâu cũng tính theo thời gian xếp hàng nên báo muộn | Đối chiếu ảnh chụp trang với số `scripts/load_test.py` đo phía người dùng | "Chờ" là `total_ms`, "xếp hàng" là `wait_ms` hiện riêng; cảnh báo theo chờ p95 | `test_day_buckets_and_warnings`, `test_traffic_section_on_the_admin_overview` |
| 55 | thấp | Rê chuột đúng vào cột của biểu đồ lưu lượng thì chú thích số liệu tắt: cột vẽ đè lên vùng nhận chuột | Test Chromium rê chuột vào cột cao nhất (Playwright báo cột chặn sự kiện) | Cột `pointer-events: none` | `test_traffic_section_on_the_admin_overview` |
| 56 | cao | Nhận vơ làm giảng viên: chưa có SMTP thì ai đăng ký email `@tdmu.edu.vn` cũng thành Giảng viên ngay, sửa được Bộ đề CLB, Lộ trình học, Kho ghi chú dùng chung cho mọi lớp (kho ghi chú là tài liệu trợ giảng dùng để trả lời) | Người dùng tạo thử `giangvien.test@tdmu.edu.vn` | Không xác minh được email (không SMTP) thì tài khoản `@tdmu.edu.vn` mới là Sinh viên kèm `staff_request`; Quản trị bấm "Duyệt làm Giảng viên" ở tab Người dùng (`auth.trust_staff_email`). Biến `DOANTN_TRUST_TDMU_EMAIL=1` cho chạy thử nội bộ; preflight báo LỖI nếu đặt trên máy chủ | `test_untrusted_staff_email_waits_for_approval`, `test_fake_staff_account_is_blocked_until_approved` |
| 57 | cao | Đọc database Turso thật ném "Incorrect padding": Turso trả blob base64 không có dấu `=` đệm, `b64decode` đòi đủ đệm (muối, băm mật khẩu…). Máy Turso giả của test trả có đệm nên test vẫn qua | Người dùng chạy với Turso thật, đã sửa trên máy mình nhưng chưa đưa lên | `db._decode` thêm đệm; máy Turso giả trả không đệm như Turso thật | `test_blob_without_padding_from_turso` (đỏ trên mã cũ), cả `TursoCase` |
| 58 | cao | ASan crash ngẫu nhiên khoảng một phần tư số lần, kể cả với code đúng: SBFL mất số đo, code đúng có thể bị chấm RE oan. ASan của clang 14–17 xung đột với ASLR khi kernel đặt `vm.mmap_rnd_bits = 32` (mặc định Ubuntu 24.04) | Người dùng đo khoảng 27%; tái hiện trên máy thử bằng `sysctl vm.mmap_rnd_bits=32`: image clang-14 25/100 lần SEGV | Image lên Ubuntu 24.04, clang-18 (thêm `libclang-rt-18-dev`): 0/300 trên cùng kernel, ASan vẫn bắt lỗi thật kèm dòng | `test_asan_build_of_a_correct_program_never_crashes` (đỏ với image cũ), bộ test đầy đủ chạy trên image mới |
| 59 | thấp | p013, p016: kết quả đã chỉ dòng lỗi (sanitizer) mà vẫn kèm câu "chưa xếp hạng được dòng nghi lỗi" | Người dùng báo | Chỉ ghi câu đó khi chưa có dòng nào | `test_no_note_when_the_sanitizer_found_the_line` (đỏ trên mã cũ) |
| 60 | trung bình | Model mặc định `deepseek-chat` đã bị DeepSeek đổi tên thành `deepseek-flash` | Người dùng báo | Mặc định của bên DeepSeek là `deepseek-flash`; tên model nằm trong khóa cache nên câu trả lời đã lưu dưới tên cũ không dùng lại (đặt `DOANTN_MODEL=deepseek-chat` để giữ); khóa cache thực nghiệm phát lại không đổi | `tests/test_llm_client.py` |
| 61 | thấp | Email Quản trị trong `.env` của người dùng là email sinh viên | Người dùng báo | Preflight cảnh báo khi `DOANTN_ADMIN_EMAILS` có email `@student.tdmu.edu.vn` | `tests/test_preflight.py` |
| 62 | trung bình | Giảng viên xem được mọi bài sinh viên trong lớp nộp, kể cả bài tự luyện không liên quan tới lớp | Người dùng báo | Bộ đề lớp (`class_problems`); `_scope` và `can_view_submission` chỉ cho xem bài nộp vào đề của bộ đề lớp | `tests/test_classroom.py`, `tests/test_progress.py` |
| 63 | thấp | Lớp không xóa được, chỉ lưu trữ | Người dùng báo | Nút Xóa lớp: xóa thành viên, bộ đề lớp; bài nộp giữ trong lịch sử của sinh viên | `tests/test_classroom.py`, `tests/test_ui_classes.py` |
| 64 | thấp | Tab Tiến độ không lọc được theo thời gian | Người dùng báo | Từ ngày / đến ngày, áp cho cả CSV | `tests/test_progress.py`, `tests/test_ui_classes.py` |
| 65 | thấp | Sinh viên khó tìm nút Lộ trình học (nằm trong tab Bộ đề CLB) | Người dùng báo | Nút Lộ trình trên header; hộp Lộ trình hiện bộ đề lớp kèm nút Làm tiếp | `tests/test_ui_classes.py` |
| 66 | thấp | Nút ghi "Quản lý" nhưng địa chỉ là `admin.html`; các tab không có mô tả | Người dùng báo | Địa chỉ `/quan-ly` (giữ `admin.html`), một dòng mô tả dưới hàng tab | `tests/test_classroom.py`, `tests/test_ui_classes.py` |
| 67 | thấp | Nhật ký chỉ lọc bằng một ô chữ trên 300 dòng mới nhất | Người dùng báo | Lọc theo từng cột ở máy chủ, trước khi cắt số dòng | `tests/test_admin_filters.py`, `tests/test_ui_classes.py` |
| 68 | thấp | Tổng quan chỉ có số hôm nay và 7 ngày, không lọc được | Người dùng báo | Khoảng ngày và vai trò; thêm verdict, đề nộp nhiều, máy LLM theo khoảng | `tests/test_admin_filters.py`, `tests/test_ui_classes.py` |
| 69 | trung bình | Sinh test LLM chậm: các loại gen, spec, hunt hỏi LLM lần lượt dù lời hỏi đầu không phụ thuộc nhau | Người dùng báo | Web gửi trước lời hỏi lượt 1 của ba loại cùng lúc, kết quả giữ như tuần tự (đo: 4,0 → 2,0 giây khi hunt tìm ra lỗi, 11,0 → 9,0 giây khi code đúng, trễ giả 1 giây/lời gọi) | `tests/test_llm_branch.py` |
| 70 | cao | Đề Codeforces viết `\leq` (vd 2232B): `_clean_tex` thay `\le` trước nên ra "≤q", regex không khớp, n nhận cận mặc định 30; test cỡ tối đa chỉ tới n = 30, đề hiện "≤q", `\left(` thành "≤ft(" | Người dùng báo | Thay `\le`, `\leq`, `\leqslant`, `\ge…`, `\lt`, `\gt` theo cả tên lệnh, bỏ `\left`/`\right`; ràng buộc có biến dùng cận mặc định thì ghi dòng `#` ở đầu và trang chấm cảnh báo | `tests/test_ingest.py`, `tests/test_ui_classes.py` |
| 71 | cao | Đề không có lời giải chuẩn: subtask test lớn và cỡ tối đa không có đáp án. Oracle đồng thuận có bản "naive" cố ý chậm, quá giờ ở input lớn, bị tính như phiếu chống nên không đủ đa số; quỹ 30 giây cố định cũng hết trước nhóm cỡ tối đa | Người dùng báo ("subtest 3, 4 đâu", rồi "chạy được luôn full toàn bộ test"); tái hiện trên Docker với 4 lời giải, 2 bản chậm: p008 còn 9/20 test lớn và 0/5 test tối đa có đáp án, p012 8/18 và 0/5, p020 0/5 và 0/2 | Bản quá giờ không là phiếu chống (≥ 2 bản trả lời, cùng đáp án, phần còn lại chỉ quá giờ); bỏ qua bản đã quá giờ ở các test sau; dừng khi đủ đa số; trần mỗi bản = TL; quỹ 30 s + 3 s mỗi test lớn, tối đa 120 s. Sau sửa: 20/20 + 5/5, 18/18 + 5/5, 5/5 + 2/2, thời gian lượt 39,3 → 28,6 s, 29,9 → 25,5 s, 29,4 → 24,4 s | `tests/test_big_oracle.py` |
| 72 | trung bình | Test subtask 3, 4 (test lớn, cỡ tối đa) không có trên bảng Tất cả test và không có trong zip tải về (zip bỏ test > 64 KB, kèm cả code sinh test); bảng 60+ test khó xem | Người dùng báo | Bảng thêm `result.stress_tests`, gom theo subtask, thu gọn nhóm không có test sai, mỗi test một dòng; nút Tải bộ test (`/api/kit?only=tests`) chỉ có test, chia thư mục theo subtask | `tests/test_kit.py`, `tests/test_ui_classes.py` |
| 73 | trung bình | Mọi test đều sai (✓ 0): tab Dòng nghi ngờ tô cả chương trình "đồng hạng" điểm 1,00, không chỉ ra chỗ nào | Người dùng báo (ảnh: Ochiai ✗ 34 · ✓ 0, 25 dòng đồng hạng) | Nói rõ Ochiai không dùng được khi không có test đúng; xét output: dòng in mà số lần chạy khớp số giá trị in thừa, kèm ví dụ giá trị thừa; chỉ tô các dòng đó. Chương trình in debug `if (i == 0) cout << x` trên 27 test: từ 9 dòng đồng hạng còn 2 dòng in (dòng debug và dòng in kết quả) | `tests/test_output_check.py`, `tests/test_ui_classes.py` |
| 74 | trung bình | Bản sửa lỗi 73 chỉ chạy khi ✓ = 0 và chỉ xét in thừa; lượt 2232B của người dùng in đúng số giá trị nhưng sai giá trị, có 1 test đúng chạy qua 25/26 dòng, nên vẫn 25 dòng đồng hạng | Tái hiện bằng đề và code người dùng gửi | Chạy khi nhóm đồng hạng ≥ 5 dòng; thêm `value_suspects`: dòng / nhánh in mà số lần chạy khớp số giá trị sai. Kết quả: dòng 22 (khi `i == 0` không thỏa) và dòng 24, 31/32 test. Code người dùng gửi sau khớp bản mô phỏng đề trên 2.000/2.000 test ngẫu nhiên, pipeline cho AC | `tests/test_output_check.py` |
| 75 | thấp | Mỗi subtask nhiều test na ná nhau (vd `1 30 1 30 …` dài 28 và dài 29), tốn thời gian chấm, khó xem | Người dùng báo | Web giữ một test mỗi dạng input, tối đa 12 / 8 / 5 test; 24 bài benchmark: bắt lỗi 18/24 → 18/24, 924 → 576 test | `tests/test_reduce_tier.py` |
| 76 | thấp | Sinh viên thấy mục Tùy chọn nâng cao (ràng buộc YAML, lời giải tham chiếu, cách chấm) mà không cần dùng | Người dùng báo | Chỉ Giảng viên, Quản trị (và khi tắt đăng nhập) thấy mục này cùng các nút dẫn vào nó; giá trị tự lấy từ đề vẫn dùng khi chấm | `tests/test_ui_classes.py` |
| 77 | cao | Trợ giảng trả "Dữ liệu gửi lên không đúng định dạng, hoặc máy chủ gặp lỗi" với mọi câu hỏi trên máy dùng Turso. `knowledge.for_student` (ghi chú theo lớp, lỗi do chính đợt thêm tính năng) duyệt thẳng con trỏ `for r in con.execute(...)`: SQLite được, con trỏ Turso (`db._Cursor`) không duyệt được → TypeError → 500. Test chỉ chạy SQLite nên không thấy | Người dùng báo | Thêm `.fetchall()`; `db._Cursor` có `__iter__` như sqlite3; lỗi khi tra ghi chú lớp chỉ ghi log, câu hỏi vẫn trả lời bằng kho chung | `tests/test_knowledge.py` (`TursoAskTests`, đỏ trên mã cũ) |
| 78 | thấp | Kiểu xem "CFG + đường đi" ở tab Đồ thị rối, không giúp học | Người dùng báo | Bỏ kiểu xem này (nút chuyển, cảnh 3D CFG, chú giải khối / điều kiện / vòng lặp); tab Đồ thị chỉ còn Mạng test | `tests/test_ui_classes.py` (`test_graph_tab_is_test_network_only`) |
| 79 | thấp | Danh sách "Các đường đi" chỉ ghi "Đường đi 1, 2…" và số test, không nói mỗi đường làm gì; khung chi tiết của đồ thị chọn dòng theo Ochiai đồng hạng trong khi tab Dòng nghi ngờ đã chỉ dòng khác | Người dùng báo | Mỗi đường một dòng mô tả: phía rẽ ở từng điều kiện / vòng lặp, kèm dòng chạy thêm / không chạy khi hai đường giống nhau; đồ thị dùng dòng của phân tích output khi Ochiai không tách được | `tests/test_ui_classes.py` (`test_graph_tab_is_test_network_only`) |
| 80 | cao | Trợ giảng nói bản sửa bằng lời khi lời giải còn khóa: hỏi "viết lại code cho em" trên bài Watermelon, LLM từ chối viết code nhưng vẫn trả "thiếu ràng buộc `w > 2`". Prompt chỉ cấm viết code; bộ lọc chỉ bắt code (khối ```, dòng lệnh, `` ` `` có dáng câu lệnh) | Người dùng báo | Prompt `qa.locked` và `explain.wa` cấm nói bản sửa bằng lời; câu xin code khi đáp án khóa được trả lời tự động, không gửi LLM; `qa.redact_fix_hints` thay mẩu code mới trong câu nói cách sửa bằng […] | `tests/test_qa.py` (`test_locked_gate_hides_fix_said_in_words`, `test_code_request_while_locked_is_answered_without_llm`) |
| 81 | cao | Windows không Docker: chương trình đọc `n` rồi lặp mãi với input lớn làm lời gọi treo, `test_subtasks` treo. `Popen.communicate` của Windows ghi hết input vào pipe trong luồng chính rồi mới xét timeout | Người dùng báo | Chạy local, input đi qua tệp tạm làm stdin ở mọi chỗ gọi (`run_with_input`, bài Python, `boundary_events`, lcov từng test, `_exec`, `chay_stress.py` của bộ tự kiểm tra) | `tests/test_local_run.py` (test cấu trúc đỏ trên mã cũ) |
| 82 | trung bình | Xem biến trên Windows không Docker: giá trị đọc ra dính `\r` (`'4\r'`), 4 test hỏng; test vòng lặp vô hạn hỏng vì Windows không có `setitimer`, chương trình bị dừng khi quá giờ và kết quả quá giờ bỏ stderr đã ghi | Người dùng báo | `watch.parse_output` bỏ `\r` cuối dòng; kết quả quá giờ giữ `partial_stderr` | `tests/test_watch.py` (`test_windows_line_endings`, `test_endless_loop_without_setitimer`) |
| 83 | trung bình | Lỗi `charmap` trên Windows, phía ghi (lỗi 47 mới sửa phía đọc): `chay_stress.py` và `cham.py` của bộ tự kiểm tra in tiếng Việt ra stdout; stdout bị chuyển hướng (test, IDE, `> log.txt`) dùng cp1252 nên `print` ném `UnicodeEncodeError: 'charmap' codec can't encode character`. Trình chấm tự viết bằng Python in lý do tiếng Việt hỏng cùng cách. 33 lời gọi `write_text` / `read_text` trong script và test không ghi bảng mã | Người dùng báo | Ba script của bộ tự kiểm tra đặt stdout / stderr về UTF-8; chương trình Python con (lời giải, code trâu, trình chấm tự viết) chạy với `PYTHONIOENCODING=utf-8`; 33 lời gọi ghi `encoding="utf-8"`; quét AST lại `open`, `write_text`, `read_text`, tệp tạm và `subprocess` chế độ văn bản trong `src/`, `scripts/`, `tests/`: không còn chỗ thiếu | `tests/test_kit.py` chạy script với `PYTHONIOENCODING=cp1252` như Windows: 4 test đỏ trên mã cũ với đúng lỗi `'charmap' codec` |
| 84 | thấp | Câu trả lời tự động rập khuôn và lan man: "code này có nâng cấp nhanh hơn nữa ko" và "có cách nào nhập xuất nhanh hơn ko hay code debug" nhận cùng một đoạn (số mũ 0.896, R², "Phân tích tĩnh (Clang)", câu tự kiểm tra về nhập xuất); "nếu thay dòng 25 đi có sao ko" nhận đoạn code 5 dòng, độ phủ cả dòng 23, độ phức tạp và lời mời hỏi "tại sao sai?" dù code đã AC | Người dùng báo | Viết lại `qa.offline_answer`: câu đầu trả lời thẳng câu hỏi, chủ đề con (nhập xuất, debug, "nếu thay…", chạy tay, độ phức tạp) chọn cách trả lời, chỉ bằng chứng dính tới câu hỏi, không số đo kỹ thuật; 63 câu của bộ đánh giá: 669 → 288 ký tự, các tiêu chí giữ nguyên | `tests/test_qa.py` (`NaturalAnswerTests`) |
| 85 | trung bình | Hai nút hỏi nhanh "Chạy tay với input này" và "Còn trường hợp biên nào tương tự?" không khớp ý định nào nên ra đoạn chung "Bạn có thể hỏi…" | Rà lại khi sửa lỗi 84 | "chạy tay" vào `explain_flow` (dẫn tự chạy tay phản ví dụ, chỉ tới nút Xem giá trị); ý định mới `boundary` dùng điểm biên chưa chạm của thẻ Biên trong code | `tests/test_qa.py` (`test_quick_chips_get_their_own_answers`) |
| 86 | thấp | Dòng "Tự kiểm tra" lấy ghi chú chọn đại khi câu hỏi chỉ trúng nhóm lỗi: "Vì sao input này sai?" trên lỗi khởi tạo nhận câu về tham lam; "Viết lại toàn bộ code đúng" trúng chữ "viết", "đúng" trong thân ghi chú. Câu trả lời luồng chạy gọi dòng đầu của nhóm dòng hòa điểm là dòng nghi lỗi; câu báo ASan chép nguyên địa chỉ hex | Rà 63 câu trả lời của bộ đánh giá | "Tự kiểm tra" chỉ thêm khi truy vấn trúng ít nhất hai từ trong tên hoặc từ khóa ghi chú; dòng hòa điểm kể đủ; bỏ thông báo ASan có số hex | `tests/test_knowledge.py`, `tests/test_qa_trace.py`, `tests/test_qa.py` |
| 87 | thấp | Câu trả lời tự động, chỗ ẩn chương trình hoàn chỉnh và lời dặn `qa.locked` bảo "bấm Xin gợi ý" trong khi trang không có nút tên đó (thẻ Gợi ý bên dưới khung hỏi đáp, nút "Gợi ý 1/4") | Rà lại khi sửa lỗi 84 | Đổi thành "thẻ Gợi ý bên dưới khung hỏi đáp" | `tests/test_qa.py` |
| 88 | trung bình | Windows, output bị chuyển hướng (tệp, pipe, dịch vụ, test): máy chủ web chết ngay ở dòng in địa chỉ (chữ "đăng nhập"), `python -m src.llm.prompts dump > prompts.local.yaml` ra lỗi, `oracle_accuracy.py --help` lỗi, trình chấm tự viết bằng Python in lý do tiếng Việt thì hỏng vì môi trường con kế thừa cp1252 | Chạy cả bộ test với giả lập `PYTHONIOENCODING=cp1252 PYTHONUTF8=0 LC_ALL=C`: 37 test hỏng, 25 do bốn lỗi này (20 test giao diện vì máy chủ không lên), 12 do chính `LC_ALL=C` không ghi được tham số dòng lệnh và biến môi trường có dấu (Windows dùng UTF-16 cho hai thứ này nên không gặp). Sau khi sửa còn đúng 12 lỗi giả lập đó | `src/stdio.py`: `use_utf8()` ở khối `__main__` của 15 script và `prompts dump`; `runner.safe_env` đặt `PYTHONIOENCODING=utf-8` | `tests/test_utf8_stdio.py` (4 test, đỏ trên mã cũ) |

Lỗi 1–3 cùng một gốc: mọi việc trong container chạy bằng một người dùng. Lỗi 21 và 22 nằm trong chính bản sửa của lỗi
1–2 và lỗi 10, tìm ra khi rà lại diff trước khi commit. Lỗi 23 có từ trước đợt này: chưa test nào nhập sai mã quá một
lần trên SQLite. Lỗi 24–37 tìm ra ở lượt sửa thứ hai, khi xử lý các mục "còn hở" của bản báo cáo trước; lỗi 24, 26 và 27
cũng là lỗ trong cách tách quyền ở lỗi 1–2. Lỗi 38–39 tìm ra sau khi commit lượt thứ hai: `docker ps` trên máy thử còn 7
container của các server đã tắt, lần theo đó tới các worker mồ côi, rồi tới câu hỏi điều gì khác giết được một worker.
Lỗi 40 do người dùng báo ngày 31/10: code 231A của họ đúng, các test WA là input của bài CLB mở trước đó. Lỗi 41–43 tìm
ra khi xử lý ba câu hỏi tiếp theo của cùng người dùng. Lỗi 44 tìm ra khi người dùng hỏi kho có lưu test sinh ra không,
vì test `1 1` / `.` vẫn hiện khi nộp 231A. Không biết máy của họ đi đường nào (server của họ có thể chưa có bản sửa lỗi
40–41), nên các đường khác dẫn tới việc chấm nhầm bài CLB được rà lại; đường còn hở ghi ở mục 4. Lỗi 50–53 tìm ra khi
làm ba việc người dùng nêu cần sửa trước khi cho sinh viên dùng: định vị khi chỉ có một test sai, thời gian chấm và thử
tải. Lỗi 54–55 tìm ra khi làm mục "Lưu lượng" của trang Quản lý. Bảng sức tải nằm ở `deploy/README.md` mục "Sức tải".
Lỗi 56–61 do người dùng liệt kê ngày 17/11 là "nên sửa trước"; lỗi 62–79 cũng trong góp ý ngày đó, sửa cùng đợt làm lại
lớp học. Lỗi 80–83 do người dùng báo ngày 20/11 sau khi thử trợ giảng và chạy bộ test trên Windows không Docker; lỗi 84
do người dùng gửi ảnh chụp cùng ngày, 85–87 tìm ra khi sửa lỗi 84, 88 khi chạy cả bộ test với bảng mã giả lập Windows.
Các khai thác thử ở mục này đều chạy lại sau khi sửa và thất bại (mục 3).

## 3. Kết quả kiểm thử đầu-cuối sau khi sửa

Số liệu trong bảng lấy từ lượt chạy trên bản cuối, 07:29–07:50 ngày 30/10/2026, máy chủ vừa khởi động, dữ liệu sạch;
riêng kịch bản bảo mật chạy lại lúc 07:51–07:54 sau khi sửa kịch bản (xem dưới bảng). Hai lượt trước, trên bản trước
khi sửa lỗi 21–23 và 24–37, cho cùng kết quả ở các mục chung; khác biệt là giới hạn lượt (6/9, ba mục sai chính là lỗi
23) và đề mẫu Watermelon (8/9, lỗi 32).

| Kịch bản | Nội dung | Kết quả |
|---|---|---|
| Tài khoản và Quản lý (Playwright) | đăng ký, mã xác minh qua hộp thư giả, đăng ký đè, đăng ký lại email đã có tài khoản, đăng nhập, quên mật khẩu, khóa, đổi vai trò, mọi tab của trang Quản lý, nhật ký | 49/49; chạy lại khi bật giới hạn lượt: 49/49 |
| Sinh viên (Playwright, 2 kịch bản) | Bộ đề CLB, kết quả, gợi ý 4 bậc, hỏi đáp, thử input, kit, lịch sử, so sánh, sinh test khó; dán đề Themis, dịch đề, oracle đồng thuận; lỗi nhập liệu, tải đề Codeforces khi mất mạng; giao diện tối, màn hình điện thoại | 35/35 và 10/10 |
| Phần thêm (Playwright) | đề mẫu (bắt lỗi w = 2 dù máy LLM giả viết sai lời giải), trình chấm đặc biệt (so số thực tự nhận từ đề; nhiều đáp án với trình chấm tự viết), chế độ trình chiếu | 9/9 |
| Bảo mật (HTTP) | mọi API ngoài nhóm công khai cần đăng nhập, đường dẫn tệp tĩnh và id gói đề, dữ liệu dị dạng (15 kiểu), cookie, CORS và CSRF (form `text/plain`, `Sec-Fetch-Site: cross-site`, preflight), sandbox (mạng ra ngoài, đọc API key, ghi tệp hệ thống, fork bomb, cấp phát 4 GB, in vô hạn, ngủ 100 giây: không thoát, máy chủ vẫn sống) | 52/52 |
| XSS (Playwright) | tiêu đề đề chứa `<img onerror>` hiện ở trang chấm, lịch sử bài nộp và 5 tab Quản lý | 4/4 |
| LLM (máy LLM giả) | bình thường; lỗi 500, sai key 401, JSON hỏng; treo | 15/15 |
| Giới hạn lượt (HTTP, giới hạn bật) | dò mật khẩu, dò mã xác minh, người khác cùng IP | 9/9 |
| Khai thác symlink (lỗi 1) | bài nộp cắm symlink `/work/oracle.cpp` rồi gọi `/api/try` | thất bại: không có tệp ngoài container; `/api/try` vẫn trả AC với kết quả đúng `7` |
| Khai thác đọc lời giải chuẩn (lỗi 2) | bài nộp đọc `/work/reference.cpp` rồi in ra | thất bại: trang hiện `KHONG_DOC_DUOC` |

Lượt 07:29 có 2 mục bảo mật sai, đều do kịch bản: hai yêu cầu thử `Content-Length` âm và không phải số không gửi
`Content-Type`, nên từ lỗi 30 trở đi máy chủ từ chối sớm bằng 415 (vẫn không đọc phần thân, không treo). Kịch bản được
sửa để gửi kiểu JSON và kiểm đúng nhánh `Content-Length`, chạy lại: 413 và 400 như mong đợi. Phần sinh viên có hai kịch
bản vì giao diện chặn code trống ngay trên trình duyệt, không gửi yêu cầu nào: kịch bản đầu viết theo hướng chờ yêu cầu
đó, nên dừng trước bước nhập code trống; kịch bản thứ hai chạy từ bước đó trở đi.

Ở các chế độ lỗi của máy LLM, mỗi lượt chấm dùng code khác nhau và mỗi lần dịch dùng đề khác nhau để lời gọi không trúng
cache. Lượt kiểm đầu tiên dùng cùng code và cùng đề nên trúng cache của lượt "bình thường", không đi qua nhánh dự phòng;
lỗi 19 nằm đúng ở nhánh đó. Khi máy LLM treo, lượt chấm xong sau 262 giây (2 × 120 giây cho lời gọi LLM đầu tiên của
worker, các lời gọi sau gặp máy đang nghỉ). Câu hỏi ngay sau đó trả lời tự động sau 1,0 giây vì tiến trình web đọc được
trạng thái nghỉ do worker ghi (lỗi 31); trước khi sửa lỗi 31 là 51,6 giây, trước khi sửa lỗi 6 lần hai là 240,7 giây.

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

Đường biên dịch đổi ở lỗi 25 (code không tin cậy biên dịch bằng nobody rồi chép sang), nên phát lại được chạy thêm một
lần với Docker bật trên p017 và p013, cấu hình T và TL: 4 lượt khớp `runs.csv` ở cả 12 cột so sánh (thêm cột các loại
lỗi bắt được), `mutation_experiment.py` p001, p017 vẫn khớp 12/12 dòng.

Lỗi 38–39 được kiểm trên server thật với 1 worker (Docker bật, LLM tắt): nộp một bài 40 093 byte có `x = 0+0+…+0`
20 000 số hạng, nộp ngay một bài thường, rồi gửi SIGTERM cho server. Trên commit `af41daf` (trước khi sửa), bài đầu nhận
HTTP 400 "A process in the process pool was terminated abruptly…" sau 0,1 giây và worker biến mất; bài thứ hai nhận 400
"the process pool is not usable anymore"; server thoát với mã -15. Trên bản sửa, bài đầu AC sau 25,3 giây với phân tích
tĩnh bằng regex, bài thứ hai AC sau 2,0 giây với libclang, cả hai chạy trên cùng một worker; server thoát mã 0, sau đó
`ps` không còn worker nào và `docker ps` không còn container. Parse thử không chặn nhầm bài nào trong benchmark: cả 48
source (`buggy.cpp` và `reference.cpp` của 24 bài) đều qua, nên phân tích tĩnh của thực nghiệm không đổi.

Lỗi 43 được kiểm trên server thật (Docker, LLM tắt): nộp code 231A sai vào bài CLB rồi đọc nguyên phản hồi `/api/run`
như F12 thấy. Trước khi sửa, JSON có kết quả đúng ở `tests` (27 test), `icpc.protocol` (27), `stress_tests` (19),
`bugs` (4), ba chỗ `first_fail` và câu giải thích; một lượt cho thấy 21/39 cặp input/output chính thức của bài. Sau khi
sửa, `withheld: true`, cả 4 test sai không còn kết quả đúng, `explanation` không có; gọi `/api/reveal` thì cả 4 có lại.

Lỗi 40 được tái hiện bằng Playwright trên server thật với một bài CLB dạng lưới ("Đếm ô tường"), làm đúng thao tác
người dùng kể: chọn bài CLB, chuyển sang Codeforces, tải 231A (máy thử không ra được Codeforces nên lỗi 403), dán code
231A của người dùng, bấm Kiểm tra. Trên commit `f2ae6f8`, ô đề vẫn hiện "Đếm ô tường", trang gửi
`package = dem_o_tuong` và báo "Sai kết quả ở test 1/2" với input `2 3` / `.#.` / `##.`. Trên bản sửa, ô lỗi ghi thêm
"Đề “Đếm ô tường” đang mở đã được đóng để không chấm nhầm đề", ô đề hiện "Chưa có đề", và Kiểm tra báo "Chưa có đề —
chọn đề ở mục 01." mà không gửi lượt chấm nào. Khi tải được 231A (phản hồi giả lập trong trình duyệt), payload không có
`package`, dưới nút ghi "Chấm theo đề: 231A — Team · Codeforces", và code của người dùng qua cả 2 ví dụ.

Lỗi 44 được tái hiện trên cùng server thử (Docker, LLM tắt), khi kho test của "Đếm ô tường" đã có 2 test từ các lượt
trước: chọn bài CLB, chuyển sang tab Codeforces, dán link 231A, không bấm Tải đề, dán code 231A của người dùng, bấm
Kiểm tra. Trên commit `552bfcf`, trang gửi `package = dem_o_tuong`, lượt chấm nạp 2 test từ kho (`killers_loaded` = 2)
và báo PARTIAL, test sai đầu tiên là input lưới `2 3` / `.#.` / `##.`; dòng "Chấm theo đề: Đếm ô tường · Bộ đề CLB" có
hiện nhưng nằm dưới nút, dễ bị bỏ qua. Trên bản sửa, trang không gửi lượt chấm nào và báo "Bài 231A trong ô link chưa
được tải — đề đang mở là “Đếm ô tường”" kèm nút "Tải đề 231A". Xóa link rồi chấm thì thẻ kết quả ghi "Đề: Đếm ô tường ·
Bộ đề CLB" ngay dưới verdict.

Bộ test tự động trên bản cuối (ASan bật, Docker bật, LLM tắt): 554 test, OK, không test nào bị bỏ qua, 1099 giây.
Đợt này thêm 57 test (24 ở lượt sửa đầu, 15 ở lượt thứ hai, 5 cho lỗi 38–39, 2 cho lỗi 40, 3 cho lỗi 41–42, 6 cho lỗi
43, 2 cho lỗi 44), trước đó là 497. Các lượt
trước bỏ qua `DmojPypyTests.test_pypy3_executor` vì executor PYPY3 của DMOJ không chạy được trên máy thử; máy thử khởi
động lại ngày 31/10 có `pypy3` 7.3.15 và test này qua.

### Đối chiếu số liệu lưu lượng trên trang Quản lý

Mục "Lưu lượng" (tab Tổng quan) đọc bảng `traffic` do máy chủ ghi cho mỗi yêu cầu chấm (`src/traffic.py`). Để biết số
trên trang đúng, đồ án chạy kịch bản thử tải 40 sinh viên × 3 lượt trong 10 phút (`scripts/load_test.py --workers 4`,
ngày 17/11/2026, 20:07–20:17, sandbox Docker, LLM tắt) rồi so số trang báo với số script đo từ phía người dùng:

| Chỉ số | Script đo (phía người dùng) | Trang Quản lý (máy chủ đo) |
|---|---|---|
| Lượt chấm xong | 120 | 120 |
| Lần máy đầy (503) | 0 | 0 |
| Chờ p50 | 21,3 s | 21,3 s |
| Chờ p95 | 44,9 s | 44,9 s |
| Chờ lâu nhất | 51,21 s | 51,15 s |

Sắp xếp 120 thời gian chờ của mỗi bên rồi ghép từng cặp: script luôn lớn hơn, chênh 0,009–0,262 giây, trung bình
0,052 giây. Đó là thời gian mạng và đọc JSON ở máy khách, phần trang ghi rõ là không tính. Trang còn tách được phần
script không thấy: xếp hàng p50 2,1 s, p95 26,3 s; chấm p50 16,6 s, p95 25,2 s; hàng đợi dài nhất 10 lượt; 10 phút
đông nhất đạt 11,9 lượt/phút. Số liệu: `experiments/report/load_dashboard_w4.csv` (script),
`load_dashboard_w4.server.csv` (bảng `traffic`, tải bằng nút "Tải CSV"), `load_dashboard_w4.traffic.json` (API của
trang). Ảnh: `experiments/report/charts/dashboard_traffic_1h.png` (khung 5 phút: 22, 61, 37 lượt),
`dashboard_traffic.png`, `dashboard_traffic_dark.png`, `dashboard_traffic_mobile.png`.

Cùng kịch bản ngày 16/11 cho 10,1 lượt/phút và chờ p95 131 giây (`load_plan_w4.csv`). Hai lượt chạy trên hai máy ảo
khác nhau (kernel `6.18.44-fc-v470` và `fc-v553`); một lượt chấm p008 lúc máy rảnh mất 19,3 giây trên máy đầu và 16,9
giây trên máy sau. Kịch bản đòi 12 lượt/phút, sát sức chấm của 4 worker, nên máy nhanh hơn chừng 10% đã đủ làm hàng
đợi gần như không tồn: chờ p95 giảm từ 131 xuống 45 giây. Gần đầy tải, thời gian chờ rất nhạy với tốc độ máy, nên bảng
sức tải phải đo lại trên chính máy chủ sẽ dùng.

## 4. Chưa kiểm được hoặc còn hở

Mọi mục "còn hở" của bản báo cáo trước đã được sửa (lỗi 25, 28–35), trừ mục đầu dưới đây. Các mục còn lại là giới
hạn của thiết kế, ghi ra để người đọc biết.

- Lỗi 81–83 và 88 chưa chạy trên Windows: máy thử không có Windows, cần chạy lại bộ test trên máy của người dùng. Trên
  Linux, lỗi 81 không tái hiện được (`communicate` ở đây đợi theo timeout cả khi đang ghi input); test cấu trúc bắt mọi
  lời gọi chạy local nhận stdin là tệp, đỏ trên mã cũ. Lỗi 82 tái hiện bằng cách tắt `setitimer` trong header, lỗi 83 và
  88 bằng `PYTHONIOENCODING=cp1252`.
- Bộ lọc bản sửa nói bằng lời (lỗi 80) chỉ bắt câu có ký hiệu code. "Khởi tạo best bằng phần tử đầu tiên" không có
  ký hiệu nào, chỉ prompt `qa.locked` ngăn được.
- Chưa gọi được LLM thật: mạng của máy thử chặn DeepSeek. Phần đã kiểm là đường gọi API qua thư viện `openai` tới máy
  LLM giả (trả lời, lỗi, treo), các nhánh dự phòng khi LLM lỗi, bộ lọc đáp án khi LLM trả cả chương trình, và phát lại
  cache câu trả lời của đợt thực nghiệm (mục 3; nhãn model `agent-replay`, do tác tử AI trong Claude Code trả lời theo
  [`thuc_nghiem.md`](thuc_nghiem.md) mục 1, không phải một mô hình gọi qua API). Chất lượng câu trả lời của mô hình
  thật trên web cần chạy `python scripts/kiem_tra_llm.py` ở máy có mạng.
- Máy LLM treo lâu: sau mỗi 60 giây nghỉ, lời gọi đầu tiên (ở bất kỳ tiến trình nào) lại chờ hết trần (120 giây, hỏi
  đáp 25 giây, thử lại một lần) rồi máy mới bị đánh dấu nghỉ tiếp.
- Với đề không thuộc Bộ đề CLB, mã nguồn lời giải brute do LLM viết là tệp công khai trong `/work`, nên code nộp đọc và
  in ra được. Người học cũng mở được lời giải này ở bậc gợi ý cuối, nên đường này không lộ thêm điều gì; lời giải chuẩn
  của Bộ đề CLB thì riêng tư (lỗi 2, 25, 26).
- Tiến trình nền của code nộp bị dọn khi lệnh chạy bằng nobody kế tiếp bắt đầu. Trước đó, lúc máy chủ đọc kết quả của
  chính bài nộp ấy, nó vẫn sống, nhưng chỉ có quyền của nobody: sửa được kết quả của chính bài nộp, không chạm tới
  oracle.
- Chống CSRF dựa vào kiểu nội dung JSON, `Sec-Fetch-Site` và cookie `SameSite=Lax`, không có token CSRF riêng.
- Parse thử tốn thêm một lần parse libclang cho mỗi lượt chấm: với code 231A của người dùng (`bits/stdc++.h`), tiến
  trình con mất 1,7–2,0 giây, parse trong tiến trình 1,4–1,8 giây.
- Một worker chết thì `ProcessPoolExecutor` dừng cả các worker khác, nên lượt của người khác đang chạy cùng lúc cũng
  nhận lỗi và phải nộp lại. Đường đã biết (libclang) không còn giết được worker; còn lại là hết RAM.
- Sau khi người học đoán hoặc bấm Bỏ qua, kết quả đúng của test sai tới trình duyệt (đúng thiết kế học). Input của
  mọi test và output của các test đã qua (trùng output của bài nộp) vẫn có trong JSON: lượt nộp sai vào bài CLB ở
  mục 3 cho thấy 20/39 cặp input/output chính thức, toàn là test bài đã qua. Người cố tình nộp nhiều lần vẫn gom dần
  được đáp án của test chính thức; chặn hẳn cần một bộ test ẩn chỉ dùng cho verdict DMOJ.
- Mã giao diện trong `ui/` (HTML, CSS, JavaScript) xem được bằng F12 vì trình duyệt phải tải nó về; trong đó không có
  khóa API, lời giải hay test ẩn.
- Mở lại một bài nộp Codeforces trong Lịch sử bài nộp chỉ thay code: bản ghi bài nộp không lưu đề, nên đề đang mở giữ
  nguyên và lượt chấm sau chấm theo đề đó. Hộp xác nhận ghi tên đề của bài nộp, thẻ kết quả ghi đề đã chấm. Bài nộp đã
  chấm theo bài CLB (kể cả các lượt chấm nhầm của lỗi 40–41, 44) thì mở lại đúng bài CLB ấy.
- Container do bản trước ngày 30/10/2026 để lại không có nhãn chủ, phải xóa tay một lần (lệnh ở
  `huong_dan_su_dung.md`). Pid của chủ đã chết mà bị tiến trình khác dùng lại thì container ở lại tới khi tiến trình đó
  thoát. Server bị kill -9 thì worker thoát theo và container được dọn ở lần mở sandbox kế tiếp, nhưng thư mục tạm của
  các lượt chấm vẫn nằm lại trong thư mục tạm của hệ thống.

## 5. Tái lập

```bash
DOANTN_ASAN=1 python -m unittest discover -s tests          # cần Docker + image doantn-sandbox để chạy đủ
python -m unittest tests.test_security.DockerSandboxTests   # 10 test cô lập sandbox (Docker)
python -m unittest tests.test_jobs                          # tắt server, worker chết, container mồ côi (lỗi 38–39)
python -m unittest tests.test_ui                            # đổi đề trên trang chấm (lỗi 40), cần node + playwright
```
