# Thực nghiệm và đánh giá

Tài liệu này chứa mọi con số của Chương 4 trong quyển đồ án. Số liệu lấy từ bản chụp kết quả trong
[`experiments/report/`](../experiments/report/): `runs.csv` (432 lượt), JSON của từng lượt trong `runs/`,
`mutation.csv`, `cfg_scaling.csv`, `harness.json`, bảng tổng hợp [`summary.md`](../experiments/report/summary.md)
và biểu đồ `charts/*.png`. Định nghĩa từng cột nằm ở [`experiments/README.md` mục 2](../experiments/README.md).

Câu hỏi xuyên suốt chương là câu hỏi của mục tiêu đồ án: khi sinh viên nộp một lời giải sai, hệ thống có đưa ra được
một input chứng minh lời giải sai, chỉ được dòng lỗi và giải thích được mà không giải hộ hay không, và phần LLM đóng
góp bao nhiêu vào việc đó.

Kết quả chính, trên 24 bài có lỗi cài sẵn:

- Suite thuật toán (T) phát hiện 18/24 lỗi. Thêm vòng bù khoảng trống bằng LLM (TL), hệ thống phát hiện 23/24.
  Năm lỗi thêm đều thuộc nhóm mà suite thuật toán không chạm tới: rò trạng thái giữa các test con, biên vòng lặp lệch
  một, so sánh chặt thay vì không chặt, chia cho 0 không nằm sau nhánh nào, và input xấu nhất quá lớn để viết tay.
- Với 18 lỗi mà cả T và TL đều phát hiện, số test chạy trước khi lộ lỗi trùng nhau ở cả 18 bài: vòng LLM chạy sau
  suite thuật toán nên không làm chậm những lỗi mà thuật toán đã bắt được.
- Chi phí thêm trung bình 4,4 lời gọi LLM, khoảng 2,5 nghìn token (ước lượng) và 2,7 giây thời gian pipeline cho mỗi
  lượt. Con số thời gian đo ở chế độ replay nên chưa gồm thời gian chờ mô hình trả lời. Lượt tốn nhiều nhất cần 19 lời
  gọi, dưới cận lý thuyết 52.
- Khi sanitizer báo dòng, dòng đó đúng ở 100% lượt. Khi phải dựa vào SBFL, dòng đứng đầu bảng xếp hạng chỉ đúng ở trường
  hợp tốt nhất (71–92% tùy cấu hình); ở trường hợp xấu nhất hit@1 bằng 0 ở mọi cấu hình vì dòng lỗi đồng điểm với các
  dòng có cùng phổ thực thi. Với lỗi TLE, dòng chạy nhiều nhất do profile báo trùng dòng lỗi ở p019 và p021; ở p020 nó
  chỉ vào vòng lặp bên trong hàm được gọi.
- Một lỗi (p022) không cấu hình nào phát hiện được.
- Hai phép đo bổ sung cho kịch bản không có đáp án và cho máy chấm (mục 4.8, 4.9): lời giải brute force do LLM viết khớp
  `reference.cpp` ở 596/606 test nhỏ; gói đề do hệ thống sinh, chấm bằng DMOJ, bắt 19/24 lỗi khi chỉ có suite thuật toán
  và 23/24 khi thêm test do vòng LLM sinh trên lời giải tham chiếu.

## 1. Nguồn câu trả lời LLM

Đề cương dự kiến dùng một LLM mã nguồn mở (DeepSeek-Coder hoặc Llama). Đợt thực nghiệm này không gọi API của mô hình nào. Mọi
câu trả lời LLM được sinh theo quy trình replay ở [`experiments/README.md` mục 4](../experiments/README.md):

1. Pipeline chạy ở chế độ `replay`; prompt chưa có câu trả lời được ghi ra `pending.jsonl`.
2. Prompt được chia thành lô 8 cái. Mỗi lô giao cho một tác tử AI chạy trong Claude Code (công cụ lập trình của
   Anthropic). Tác tử chỉ được đọc đúng file lô của nó, không được đọc file nào khác của repo, không xem `buggy.cpp`,
   `reference.cpp` hay `bug.yaml`, không chạy mã. Nó trả lời từng prompt như một mô hình chat, theo đúng định dạng prompt
   yêu cầu (khối ` ```input ` hoặc một chương trình Python trong khối ` ```gen `).
3. Câu trả lời được nạp vào cache bằng `scripts/llm_pending.py import` rồi chạy lại các lượt còn thiếu, lặp tới khi không
   lượt nào thiếu câu trả lời.

Hệ quả cần ghi rõ khi trích số liệu:

- Cache [`experiments/llm_cache/`](../experiments/llm_cache/) có 154 câu trả lời, nhãn model `agent-replay`, nguồn
  `import`. Tổng 87.138 token, nhưng đây là số ước lượng từ độ dài văn bản (`tokens_estimated: true`), không phải số API
  báo. Mọi cột token trong chương này đều là ước lượng.
- Mỗi prompt có đúng một câu trả lời. Các lượt khác nhau gửi cùng prompt thì nhận cùng câu trả lời (ví dụ prompt `spec`
  của một bài giống nhau ở TL-all, TL-spec và cả 5 seed RL-all), nên phương sai giữa các seed RL không phản ánh độ ngẫu
  nhiên của LLM.
- Ở lần hỏi đầu, 12 câu trả lời không có nội dung: 8 câu ghi "No answer: a safety classifier stopped the earlier
  reply…" và 4 câu ghi "No answer was produced… interrupted". Cả 12 đều ở lượt thử 2 hoặc 3 (9 câu `perf`, 3 câu
  `boundary` cần số chia bằng 0), thuộc các bài p015, p018, p019, p021, p022, p023, p024. Các câu này đã được xóa khỏi
  cache và hỏi lại, mỗi tác tử chỉ nhận 2 prompt. Lần này 11 prompt còn được dùng đều có câu trả lời thật; prompt thứ 12
  (`perf` lượt thử 2 của p015) không xuất hiện lại khi chạy lại. Việc chạy lại còn sinh 8 prompt mới: 3 prompt `boundary`
  lượt thử 3 nối tiếp các câu vừa hỏi lại, và 5 prompt `perf` có mức thời gian đo khác lần trước. Cache hiện không còn
  câu trả lời rỗng. So với lần chạy còn câu rỗng, tỷ lệ phát hiện, số mục tiêu đạt và số lời gọi không đổi; token tăng,
  và `perf` có input lộ lỗi ở thêm hai bài (p009, p024).
- Hai phép đo bổ sung (mục 4.8, 4.9) dùng cùng quy trình và cùng cache, sau đợt chính: 24 lời giải brute force (mỗi tác
  tử một prompt) và 83 câu trả lời sinh test cho gói đề (lô 4 đến 7 prompt). Cache hiện có 261 câu trả lời; 154 câu của
  đợt chính không đổi.
- Tác tử trả lời là một mô hình mạnh, có thể đã biết 18 bài Codeforces trong benchmark. Kết quả vì vậy cho biết pipeline
  làm được gì với một LLM đa dụng tốt, chưa phải số đo cho mô hình mà đề cương dự kiến. Muốn có số đó thì chạy lại ở
  chế độ `live` (mục 8).

## 2. Thiết lập

### 2.1. Benchmark

24 bài trong [`benchmarks/`](../benchmarks/), mỗi bài có đề, `buggy.cpp` (lỗi cài sẵn), `reference.cpp` và `bug.yaml`
(loại lỗi, dòng lỗi, input kích hoạt). 18 bài lấy từ Codeforces, 6 bài p013–p018 là đề tự soạn theo kiểu Codeforces.
Lỗi do tác giả cài.

| Nhóm | Số bài | Bài |
|---|---|---|
| logic (sai kết quả) | 15 | p001–p012, p022–p024 |
| memory (đọc/ghi ngoài vùng nhớ) | 4 | p013, p014, p015, p018 |
| ub (hành vi không xác định) | 2 | p016, p017 |
| tle (quá thời gian) | 3 | p019, p020, p021 |
| `deep_branch` = 1 (lỗi nằm sau điều kiện lồng nhau hoặc chuỗi gọi hàm) | 13 | |
| `traditional_catches` = false (tác giả đánh giá bộ sinh thông thường khó bắt) | 5 | p010, p011, p012, p021, p022 |

22/24 bài qua sample của đề, tức lỗi không lộ khi chỉ chạy ví dụ. Hai bài p003 và p005 sai ngay ở sample.

### 2.2. Cấu hình và lưới lượt chạy

| Cấu hình | Sinh test | Seed | K_max | Số lượt |
|---|---|---|---|---|
| R | ngẫu nhiên trong ràng buộc | 0–4 | | 120 |
| T | suite thuật toán: BVA, phân hoạch, ngẫu nhiên có cấu trúc, ca đặc biệt | 0 | | 24 |
| TL-all | T + vòng bù khoảng trống, đủ 4 loại mục tiêu | 0 | 1, 2, 3 | 72 |
| TL-branch, TL-boundary, TL-perf, TL-spec | T + vòng bù khoảng trống, một loại mục tiêu | 0 | 3 | 96 |
| RL-all | R + vòng bù khoảng trống, đủ 4 loại mục tiêu | 0–4 | 3 | 120 |
| Tổng | | | | 432 |

Cả 432 lượt chạy xong, không lượt nào lỗi, không lượt nào thiếu câu trả lời LLM. Mọi lượt dùng oracle là `reference.cpp`
để so sánh các bộ sinh trên cùng một thước đo. Khi không nói gì thêm, TL-all trong các bảng là K_max = 3.

### 2.3. Môi trường và phiên bản mã

| Mục | Giá trị |
|---|---|
| Máy | 4 vCPU Intel Xeon @ 2,80 GHz, 15 GB RAM, Ubuntu 24.04 (container đám mây; theo `/proc/cpuinfo` đọc ngay trước khi chạy lại toàn lưới, không lưu trong `harness.json`) |
| Trình biên dịch | g++ 13.3.0 (bản chấm `-O2`), clang 18.1.3 (bản ASan + UBSan + coverage), libclang 18.1.1 |
| Python | 3.11.15 |
| Song song | `--jobs 2`, chạy local, không Docker |
| Thời điểm | 07/10/2026, cả 432 lượt trong cùng một container |
| Mã nguồn | `src/` như commit `0417a23` (`harness.json`) ở mọi đoạn mã mà các lượt đi qua |

Đây là lần chạy thứ hai của toàn lưới. Lần đầu (R, T ở commit `a4843e5`, TL, RL từ `06a7e53`) còn 12 câu trả lời LLM
rỗng (mục 1). Sau khi hỏi lại các câu đó, cả 432 lượt được chạy lại trong cùng một container để mọi số đo thời gian so
sánh được với nhau. Hai lần chạy cho cùng tỷ lệ phát hiện, độ phủ, mutation score và các chỉ số hit@k; container lần hai
chậm hơn: tổng thời gian pipeline của 432 lượt tăng khoảng 30% (431/432 lượt chậm hơn), nên mọi số giây về thời gian
pipeline và độ trễ phát hiện trong chương đều cao hơn lần đầu. Lần chạy lại cũng làm lộ một lỗi của bước profile TLE (mục
4.7), đã sửa ở `0417a23`: 378 lượt chạy trước commit này nhưng không có lỗi TLE nên không đi qua hàm được sửa, 54 lượt
của p019–p021 chạy lại sau commit.

Prompt `perf` ghi mức thời gian thô so với giới hạn (`< 1%`, `1-10%`…) thay vì số giây đo được (`06a7e53`): số giây dao
động giữa các lần chạy, mà prompt là khóa cache, nên prompt chứa số giây làm replay không tái lập được.

### 2.4. Chỉ số

- `detected`: pipeline báo đúng loại lỗi của `bug.yaml` (logic → sai kết quả, memory → lỗi bộ nhớ hoặc UBSan báo chỉ số
  mảng vượt biên `out-of-bounds-index`, ub → hành vi không xác định, tle → quá thời gian). Báo loại khác không tính là
  phát hiện. Trong 432 lượt, mọi lượt phát hiện lỗi memory đều báo lỗi bộ nhớ.
- Độ trễ: số test đã chấm trước test lộ lỗi đầu tiên, và số giây tính từ đầu pipeline.
- Độ phủ nhánh: llvm-cov trên bản coverage. Độ phủ biên: tỷ lệ điểm so sánh/chia đã chạm biên (hai vế bằng nhau, số chia
  bằng 0) trong số điểm được chạy tới ([`thuat_toan.md` §4.1](thuat_toan.md)).
- Định vị: dòng sanitizer nếu có, không thì dòng Ochiai cao nhất. hit@k tính trên bảng xếp hạng Ochiai đầy đủ, với nhóm
  đồng điểm báo cả thứ hạng tốt nhất và xấu nhất; EXAM dùng thứ hạng xấu nhất chia cho số dòng trong bảng xếp hạng.

Cấu hình một seed (T, TL) báo một giá trị. Cấu hình năm seed (R, RL) báo trung bình ± độ lệch chuẩn của năm giá trị
theo seed.

## 3. Bảng tổng hợp tỷ lệ phát hiện

| Cấu hình | Tổng | logic | memory | ub | tle | deep_branch | traditional_catches = false |
|---|---|---|---|---|---|---|---|
| R | 65,0 ± 8,1 | 58,7 ± 8,7 | 95,0 ± 11,2 | 70,0 ± 27,4 | 53,3 ± 18,3 | 47,7 ± 8,4 | 8,0 ± 11,0 |
| T | 75,0 | 73,3 | 100 | 50,0 | 66,7 | 53,8 | 0,0 |
| TL-all | 95,8 | 93,3 | 100 | 100 | 100 | 92,3 | 80,0 |
| TL-branch | 75,0 | 73,3 | 100 | 50,0 | 66,7 | 53,8 | 0,0 |
| TL-boundary | 79,2 | 73,3 | 100 | 100 | 66,7 | 61,5 | 0,0 |
| TL-perf | 83,3 | 80,0 | 100 | 50,0 | 100 | 69,2 | 40,0 |
| TL-spec | 91,7 | 93,3 | 100 | 100 | 66,7 | 84,6 | 60,0 |
| RL-all | 95,0 ± 1,9 | 93,3 ± 0,0 | 95,0 ± 11,2 | 100 ± 0,0 | 100 ± 0,0 | 92,3 ± 0,0 | 80,0 ± 0,0 |

Đơn vị %, số bài mỗi nhóm ở mục 2.1. Bảng theo từng bài nằm trong `summary.md`, mục "Theo từng benchmark".

![Tỷ lệ phát hiện](../experiments/report/charts/detection_rate.png)

## 4. Kết quả theo câu hỏi nghiên cứu

### 4.1. RQ1: suite thuật toán so với sinh ngẫu nhiên

T phát hiện 18/24 lỗi (75,0%). R phát hiện 14, 17, 13, 17, 17 lỗi ở năm seed, trung bình 65,0 ± 8,1%. T hơn R nhiều
nhất ở nhóm logic (73,3% so với 58,7 ± 8,7%); ngược lại ở nhóm ub (2 bài) và nhóm `traditional_catches` = false (5 bài)
thì R cao hơn (70,0 ± 27,4% so với 50,0%; 8,0 ± 11,0% so với 0%).

T không thắng ở mọi bài. R phát hiện p012 và p017 ở 2/5 seed, hai bài T bỏ sót; ngược lại T phát hiện p007, bài R bỏ sót
ở cả 5 seed. Với p017 lý do nằm ở độ phủ biên: điểm biên "số chia bằng 0" được R chạm tới ở 2/5 seed nhờ may mắn, còn
suite của T không có test nào thỏa a + b = n.

Mutation score cho cùng kết luận. Trên 179 mutant của `reference.cpp`, 76 mutant bị ít nhất một suite giết (các mutant
còn lại coi là gần tương đương). T giết 92,1% số mutant không tương đương, R giết 81,1 ± 4,4%.

| Chỉ số | R | T |
|---|---|---|
| Tỷ lệ phát hiện (%) | 65,0 ± 8,1 | 75,0 |
| Mutation score (%) | 81,1 ± 4,4 | 92,1 |
| Độ phủ nhánh cuối (%), 21 bài có nhánh | 89,4 ± 0,2 | 89,9 |
| Độ phủ biên sau suite (%), 19 bài đo được | 85,5 ± 4,5 | 84,3 |
| Thời gian pipeline (s/lượt) | 11,3 ± 0,4 | 13,9 |

Độ phủ nhánh gần như bằng nhau, nhưng tỷ lệ phát hiện chênh 10 điểm phần trăm: phủ hết nhánh chưa đủ để lộ lỗi. Đây là
lý do đồ án đo thêm độ phủ biên và cho LLM nhắm cả những mục tiêu không phải nhánh.

![Mutation score](../experiments/report/charts/mutation_score.png)

### 4.2. RQ2: LLM bù khoảng trống có tăng tỷ lệ phát hiện không

Có, ở cả hai nền. TL-all phát hiện 23/24 (95,8%) so với 18/24 của T. RL-all phát hiện 114/120 lượt (95,0 ± 1,9%) so với
78/120 của R. Ở từng seed, RL phát hiện thêm 9, 6, 9, 6, 6 lỗi so với R cùng seed và không bỏ sót lỗi nào mà R đã phát
hiện.

Năm lỗi TL thêm so với T:

| Bài | Loại lỗi | Mục tiêu lộ lỗi đầu tiên | Test trước lỗi | Giây |
|---|---|---|---|---|
| p010_distracted | logic: trạng thái không reset giữa các test con | `spec` | 39 | 4,98 |
| p011_last_year | logic: vòng lặp `< 4` thay vì `<= 4` | `perf` | 34 | 4,95 |
| p012_make_good | logic: `>` thay vì `>=` | `spec` | 52 | 7,88 |
| p017_water | ub: chia cho 0 khi a + b = n | `boundary` | 54 | 13,84 |
| p021_odd_divisor | tle: duyệt tới √n với n = 2^46 | `perf` | 49 | 18,09 |

Cả năm bài có `deep_branch` = 1, và bốn trong năm bài có `traditional_catches` = false. Vì vậy mức tăng tập trung ở hai
nhóm khó: `deep_branch` từ 53,8% lên 92,3%, `traditional_catches` = false từ 0% lên 80%.

Trong TL-all, 5/23 lỗi được phát hiện lần đầu bởi test của LLM; 18 lỗi còn lại đã lộ trước vòng LLM (16 ở suite
thuật toán, 2 ở sample của đề: p003, p005). Trong
RL-all con số là 37/114 lượt (15 lượt `spec`, 12 `perf`, 7 `branch`, 3 `boundary`), cao hơn vì suite ngẫu nhiên để lại
nhiều khoảng trống hơn.

p022 là bài duy nhất không cấu hình nào phát hiện (mục 5.8). Ngoài ra RL bỏ sót p015 ở 1/5 seed, đúng seed mà R cũng bỏ sót.

### 4.3. RQ3: độ phủ sau vòng LLM

Độ phủ nhánh hầu như không đổi. Ở TL-all không bài nào tăng: suite thuật toán đã phủ mọi nhánh khả thi, mục tiêu
`branch` chỉ có ở 3/24 lượt (p009, p013, p024, mỗi lượt 1 nhánh) và không nhánh nào đạt. Phân tích tay cả ba nhánh
đó cho thấy chúng không thể đạt: nhánh đúng của `x < 2` ở dòng 5 của p009 cần x < 2, nhưng `isPrime` chỉ nhận giá trị từ
`nextPrime(1 + d)` và `nextPrime(p + d)`, mà `nextPrime` chỉ tăng đối số nên x ≥ 1 + d ≥ 2; nhánh của p024 bất khả thi
trong ràng buộc đề; nhánh của p013 không đạt được vì ASan dừng chương trình khi đọc `a[n]` trước khi vòng lặp kịp thoát
(mục 5.6, 5.7). Ở RL, vòng LLM nâng p007 từ 93,8% lên 100% và p022 từ
97,5% lên 100%.

Độ phủ biên tăng rõ: trung bình 19 bài đo được từ 84,3% lên 94,0% (T → TL-all) và từ 85,5 ± 4,5% lên 94,0 ± 0,0%
(R → RL-all). Ở TL-all bốn bài lên 100%: p006 (từ 66,7%), p007 (83,3%), p017 (0%), p022 (66,7%); ở RL-all có thêm p013 (từ
66,7 ± 23,6%). Bốn bài còn dưới 100% (p009, p019,
p021, p024) có điểm biên mà LLM không đạt được; với p024 cả bốn điểm đều bất khả thi.

Tăng độ phủ biên không đồng nghĩa với lộ lỗi. Trong bốn bài lên 100%, chỉ p017 nhờ đó mà lộ lỗi (p006, p007 đã bị T phát
hiện; p022 vẫn không lộ). Ngược lại p012 đạt 100% độ phủ biên ngay sau suite mà lỗi vẫn không lộ (mục 5.5).

![Độ phủ nhánh](../experiments/report/charts/branch_coverage.png)
![Độ phủ biên](../experiments/report/charts/boundary_coverage.png)

### 4.4. RQ4: chi phí LLM

| Cấu hình | Mục tiêu / lượt | Đạt (%) | Lời gọi / lượt | Token / lượt | Giảm ngữ cảnh (%) | Input LLM / lượt |
|---|---|---|---|---|---|---|
| TL-all | 2,3 | 38,2 | 4,4 | 2462 | 33,3 (17 lượt) | 9,3 |
| RL-all | 2,3 ± 0,1 | 42,6 ± 2,5 | 4,4 ± 0,1 | 2435 ± 32 | 36,3 ± 1,2 | 10,1 ± 0,1 |

Theo loại mục tiêu, trong TL-all:

| Loại | Mục tiêu / lượt | Đạt (%) | Lời gọi / lượt | Token / lượt | Lượt có input lộ lỗi |
|---|---|---|---|---|---|
| `branch` | 0,1 | 0,0 | 0,4 | 205 | 3/24 |
| `boundary` | 0,5 | 38,5 | 1,2 | 607 | 4/24 |
| `perf` | 0,6 | 6,7 | 1,8 | 1114 | 7/24 |
| `spec` | 1,0 | 62,5 | 1,0 | 536 | 15/24 |

Với `spec`, "đạt" nghĩa là có input lộ lỗi; với `perf`, nghĩa là gây TLE. Vì vậy `perf` đạt thấp (chỉ p021 có TLE mới)
mà vẫn có 7 lượt lộ lỗi: input lớn của nó làm lộ lỗi khác loại, như p011, p024.

So với cận lý thuyết. Số lời gọi bị chặn bởi N ≤ K(2M+1) + K_s ([`thuat_toan.md` Mệnh đề 3.1](thuat_toan.md)), với
K = 3, M = 8, K_s = 1 là 52. Lượt tốn nhất là p024 với 19 lời gọi, cả ở TL-all (11.143 token) lẫn RL-all (10.777–11.067 token tùy seed);
trung bình 4,4.
Cận đúng nhưng lỏng, vì phần lớn bài chỉ có 1–2 mục tiêu cần bù.

Giảm ngữ cảnh. Prompt mục tiêu hộp trắng chỉ gửi lát cắt ngược quanh dòng đích. Trung bình bỏ được 33,3% số ký tự mã
(17 lượt TL-all có prompt chứa mã; 7 lượt còn lại chỉ có prompt `spec` không gửi mã), dao động từ 7,3% (p017, chương
trình 14 dòng) tới 64,9% (p012). Mức rút gọn này có giá: ở p022 mọi lát cắt hộp trắng bỏ mất hàm chứa dòng lỗi; ở p024 lát cắt của `branch` và
`boundary` bỏ mất dòng lỗi 32; lát cắt `perf` chỉ giữ dòng này khi dòng nóng là dòng 22 (RL-all seed 0, 1, 2, 4), còn ở
TL-all và RL-all seed 3 dòng nóng là dòng 6 trong `firstBad` nên lát cắt `perf` cũng bỏ mất dòng 32 (mục 5.6, 5.8).

Thời gian và chi phí cho mỗi lỗi thêm. Thời gian pipeline tăng từ 13,9 lên 16,6 s/lượt (T → TL-all) và từ 11,3 lên
14,3 s/lượt (R → RL-all). Ở chế độ replay câu trả lời đọc từ đĩa, nên con số này chưa gồm độ trễ API. TL-all dùng tổng
59.076 token cho 24 lượt để phát hiện thêm 5 lỗi, khoảng 11.800 token mỗi lỗi; với K_max = 1 là 28.069 token, khoảng
5.600 token mỗi lỗi. RL-all dùng 292.161 token cho 36 lượt phát hiện thêm so với R, khoảng 8.100 token mỗi lượt.

![Chi phí LLM](../experiments/report/charts/llm_cost.png)

### 4.5. RQ5: ảnh hưởng của K_max và từng loại mục tiêu

| K_max | Phát hiện (%) | Phủ nhánh cuối (%) | Mục tiêu đạt (%) | Lời gọi / lượt | Token / lượt |
|---|---|---|---|---|---|
| 1 | 95,8 | 89,9 | 38,2 | 2,3 | 1170 |
| 2 | 95,8 | 89,9 | 38,2 | 3,3 | 1781 |
| 3 | 95,8 | 89,9 | 38,2 | 4,4 | 2462 |

Lượt thử thứ 2 và 3 không đạt thêm mục tiêu nào và không phát hiện thêm lỗi nào, trong khi số token tăng gấp đôi. Với bộ
câu trả lời này, K_max = 1 là đủ. Kết luận này giữ nguyên sau khi hỏi lại 12 câu trả lời rỗng
(mục 1); giới hạn còn lại là một LLM yếu hơn có thể cần lượt thử lại nhiều hơn. Trong 34 mục tiêu không đạt của TL-all, 14 là mục tiêu `perf` ở bài
không có lỗi TLE (đạt nghĩa là gây TLE) và 6 là nhánh hoặc điểm biên đã phân tích tay là không thể đạt (p024: 5,
p013: 1); với những mục tiêu này thì thử lại bao nhiêu lần cũng không đạt.

Ablation theo loại mục tiêu cho thấy trên tập lỗi này chỉ `spec` và `perf` thật sự bổ sung cho nhau: hợp các lỗi của
TL-spec và TL-perf đã là 23/24, bằng TL-all. Lỗi thêm duy nhất của `boundary` (p017) thì `spec` cũng bắt được, còn
`branch` không thêm lỗi nào.

| Biến thể | Phát hiện | Lỗi thêm so với T |
|---|---|---|
| TL-branch | 18/24 | không có |
| TL-boundary | 19/24 | p017 |
| TL-perf | 20/24 | p011, p021 |
| TL-spec | 22/24 | p010, p011, p012, p017 |
| TL-all | 23/24 | p010, p011, p012, p017, p021 |

`spec` (hộp đen, chỉ đọc đề) cho nhiều lỗi nhất và rẻ nhất tính trên mỗi lỗi thêm: một lời gọi, 536 token mỗi lượt
(`branch` rẻ hơn, 205 token mỗi lượt, nhưng không thêm lỗi nào). p021 chỉ `perf`
phát hiện được: `spec` cũng nghĩ tới n = 2^46 nhưng chỉ cho số test con nhỏ, không đủ để quá thời gian. `branch` không
thêm gì trong TL vì suite thuật toán đã bão hòa độ phủ nhánh; trong RL nó có việc để làm hơn (đạt 31,0 ± 8,2% mục tiêu,
lộ lỗi ở 20/120 lượt).

![Quét K_max](../experiments/report/charts/kmax_sweep.png)

### 4.6. RQ6: độ trễ phát hiện

| Cấu hình | n lượt | Trung vị số test | Trung bình số test | Trung vị giây |
|---|---|---|---|---|
| R | 78 | 4,6 ± 2,1 | 7,6 ± 0,3 | 4,27 ± 0,63 |
| T | 18 | 8,5 | 10,7 | 3,82 |
| TL-all | 23 | 14,0 | 18,3 | 4,95 |
| RL-all | 114 | 13,0 ± 2,3 | 12,6 ± 1,2 | 4,80 ± 0,14 |

Nhìn bảng dễ tưởng LLM làm chậm việc phát hiện. Thực ra trung vị tăng vì tập lỗi thay đổi. Với 18 lỗi cả T và TL-all
cùng phát hiện, số test trước lỗi trùng nhau ở cả 18 bài; với lỗi R phát hiện, RL cho cùng số test ở 78/78 lượt (77 lượt
cùng giai đoạn, lượt p004 seed 1 được test `spec` bắt ở cùng vị trí). Năm lỗi chỉ TL phát hiện nằm ở cuối hàng đợi
(34–54 test, 4,9–18,1 giây) vì vòng LLM chạy sau suite thuật toán, và chính chúng kéo trung vị lên.

Tách theo `deep_branch`, trung vị số test của T và TL-all bằng nhau ở nhóm không sâu (6 test, 11 lỗi); ở nhóm sâu T là
11 test (7 lỗi), TL-all là 16 test (12 lỗi, gồm 5 lỗi mới).

Với người học, độ trễ này nhỏ: ở TL-all lỗi muộn nhất (p021) lộ sau 18,1 giây; trên mọi cấu hình trong bảng, chậm nhất
là 19,3 giây (p020, RL-all seed 4).

![Độ trễ phát hiện](../experiments/report/charts/latency.png)

### 4.7. RQ7: độ chính xác định vị dòng lỗi

| Cấu hình | n | sanitizer / SBFL | Dòng sanitizer đúng (%) | SBFL hit@1 tốt / xấu (%) | SBFL hit@5 tốt / xấu (%) | SBFL EXAM xấu nhất | Dòng kết luận đúng (%) |
|---|---|---|---|---|---|---|---|
| R | 70 | 26 / 44 | 100 | 77,7 ± 5,8 / 0 | 100 / 16,1 ± 6,3 | 0,685 ± 0,043 | 55,7 ± 6,5 |
| T | 16 | 5 / 11 | 100 | 90,9 / 0 | 100 / 27,3 | 0,573 | 62,5 |
| TL-all | 20 | 6 / 14 | 100 | 71,4 / 0 | 92,9 / 21,4 | 0,656 | 55,0 |
| RL-all | 99 | 29 / 70 | 100 | 71,4 ± 7,1 / 0 | 92,9 / 21,4 | 0,661 ± 0,002 | 56,6 ± 2,3 |

n là số lượt phát hiện có chạy định vị; các lượt TLE không nằm trong bảng.

Sanitizer đúng dòng ở mọi lượt có báo dòng (R 26, T 5, TL-all 6, RL-all 29 lượt). Với lỗi bộ nhớ và hành vi không xác
định, sinh viên nhận được đúng dòng, kèm loại lỗi như `heap-buffer-overflow` hay `division-by-zero`.

SBFL yếu hơn nhiều. hit@1 ở trường hợp xấu nhất bằng 0 ở mọi cấu hình. Nguyên nhân chính là các dòng có cùng phổ thực thi
(cùng khối cơ bản, hoặc ở khối, hàm khác mà đúng các test đó chạy qua) có cùng điểm Ochiai, nên dòng đứng đầu thường
nằm trong một nhóm đồng điểm: mọi lượt SBFL của T và TL-all, 42/44 lượt R, 67/70 lượt RL-all. Năm lượt còn lại có một
dòng đứng đầu duy nhất nhưng đó không phải dòng lỗi.
Các trường hợp sai của T là ba chương trình không có nhánh (p002, p003, p004, mọi dòng đồng điểm), p008, p009 và p024
(9 dòng đồng điểm 0,8165; ở TL-all là 0,7935). TL-all thêm ba ca sai, chính là ba lỗi logic mới phát hiện p010, p011, p012: dòng lỗi xếp hạng
8–36, 5–33 và 3–28. "Dòng kết luận đúng" của TL-all thấp hơn T (55,0% so với 62,5%) vì tập lỗi khó định vị hơn, không
phải vì định vị kém đi.

Lỗi TLE dùng cách khác: profile tìm dòng chạy nhiều nhất. Kết quả trên ba bài TLE:

| Bài | Dòng lỗi | Dòng profile báo | Ghi chú |
|---|---|---|---|
| p019_tprimes | 6 | 6 ở mọi lượt | đúng |
| p020_distinct_split | 27 | 7 ở mọi lượt | dòng 7 là vòng lặp trong `distinctIn`, hàm được gọi ở dòng 27 trong một vòng lặp khác; profile chỉ ra chỗ tốn thời gian, còn chỗ cần sửa là lời gọi |
| p021_odd_divisor | 8 | 8 ở mọi lượt | đúng |

Bảng trên là kết quả sau khi sửa một lỗi của bước profile. Bước này chia đôi input TLE cho tới khi bản chấm chạy xong
trong 0,5 giây, trước đây tối đa 10 lần, trong khi input cỡ giới hạn (khoảng 10^6 ký tự) cần 11–12 lần. Ở lần chạy đầu,
p021 không có dòng nào ở cả 9 lượt; ở lần chạy lại trên container chậm hơn, p019 cũng chỉ còn dòng ở 3/18 lượt. Giới hạn
đã nâng lên 20 lần (commit `0417a23`, có test hồi quy `ProfileTleTests`) và 54 lượt của ba bài TLE được chạy lại.

![Định vị lỗi](../experiments/report/charts/localization.png)

### 4.8. Bổ sung: thời gian dựng CFG và độ chính xác oracle

Thời gian dựng CFG. [`scripts/cfg_scaling.py`](../scripts/cfg_scaling.py) dựng CFG cho hàm tổng hợp gồm k khối
if/for/while/switch nối tiếp (trung vị 5 lần đo mỗi kích thước) và cho mọi hàm trong 24 benchmark.

| k khối | \|V\| | \|E\| | \|V\| + \|E\| | cfg_ms (trung vị) | µs / (\|V\| + \|E\|) |
|---|---|---|---|---|---|
| 25 | 85 | 115 | 200 | 6,663 | 33,31 |
| 50 | 167 | 228 | 395 | 12,544 | 31,76 |
| 100 | 329 | 453 | 782 | 16,602 | 21,23 |
| 200 | 654 | 903 | 1557 | 37,067 | 23,81 |
| 400 | 1304 | 1803 | 3107 | 74,435 | 23,96 |
| 800 | 2604 | 3603 | 6207 | 146,915 | 23,67 |
| 1600 | 5204 | 7203 | 12407 | 285,286 | 22,99 |
| 3200 | 10404 | 14403 | 24807 | 576,662 | 23,25 |

Khớp tuyến tính ms theo |V| + |E| có R² = 0,9999. Từ |V| + |E| = 782 trở lên, thời gian trên mỗi đỉnh/cạnh ổn định ở
21–24 µs; ở hai kích thước nhỏ nhất con số này cao hơn (32–33 µs), một phần do chi phí cố định của mỗi lần dựng (hệ số chặn
của đường khớp tuyến tính khoảng 1,4 ms, tức khoảng 22% và 11% thời gian dựng ở hai kích thước này), nên độ dốc khi khớp
log(ms) theo log(|V| + |E|) là 0,935, thấp hơn 1 một chút. Kết quả phù hợp với nhận định O(|V| + |E|) của Mệnh đề 2.1. Hàm lớn nhất
trong 89 hàm của benchmark (`main` của p024/reference.cpp) chỉ có |V| + |E| = 46 và dựng trong 1,225 ms; trên cả 89 hàm,
thời gian dựng tối đa là 1,429 ms (`main` của p019/reference.cpp), trung vị 0,399 ms. Dựng CFG không đáng kể so với thời
gian chạy test.

![Thời gian dựng CFG](../experiments/report/charts/cfg_scaling.png)

Độ chính xác oracle `auto`. [`scripts/oracle_accuracy.py`](../scripts/oracle_accuracy.py) cho LLM viết lời giải brute
force từ đề (prompt `brute` của `src/solver/brute.py`), kiểm trên sample, rồi so output với `reference.cpp` trên nhóm test
nhỏ của suite thuật toán (seed cố định). Trường `notes` trong `constraints.yaml` bị bỏ khỏi prompt: đó là ghi chú của
người ra benchmark, có bài ghi gần như công thức đáp án (p002 "Answer is ceil(x/5)"), và người dùng web không có nó.
Kết quả ở [`oracle_accuracy.csv`](../experiments/report/oracle_accuracy.csv): 24/24 lời giải qua sample ở lần thử đầu;
596/606 test khớp (98,3%); 23/24 bài khớp toàn bộ. Mười test lệch đều ở p017 và đều là input sai đề: bộ sinh tạo 21/34
input vi phạm `a + b ≤ n` (ràng buộc giữa hai biến, `constraints.yaml` không biểu diễn được). Trên 13 input hợp lệ của
p017, hai bên khớp 13/13. Lời giải brute force của p017 tương đương `reference.cpp` (chỉ khác `w <= 0` với `w == 0`, mà
đề bảo đảm `w ≥ 0`).

### 4.9. Bổ sung: gói đề do hệ thống sinh, chấm bằng DMOJ

Câu hỏi: nếu dùng bộ test hệ thống sinh làm bộ chấm cố định (như bộ test của một bài trên online judge), nó bắt được bao
nhiêu lỗi? [`scripts/make_package.py`](../scripts/make_package.py) đóng gói mỗi bài theo định dạng DMOJ: sample, suite
thuật toán (`n_random = 20`), đáp án từ `reference.cpp`, input sai đề bị lọc bằng `validator.py` của bài (p005: `a ≤ b`;
p017: `a + b ≤ n`). Tùy chọn `--llm` chạy vòng bù khoảng trống trên chính lời giải tham chiếu, vì người ra đề chỉ có lời
giải đúng, rồi thêm các input đó vào gói. Bản lỗi `buggy.cpp` của từng bài được chấm bằng DMOJ judge (`dmoj-cli` 4.1.0,
C++17, TL 2 giây, 256 MB). Số liệu từng bài: [`dmoj_packages.csv`](../experiments/report/dmoj_packages.csv).

| Gói đề | Số test (24 bài) | Bắt được lỗi | Còn lọt |
|---|---|---|---|
| Sample + suite thuật toán | 1002 | 19/24 | p010, p011, p012, p021, p022 |
| Thêm input của vòng LLM | 1185 (199 input LLM) | 23/24 | p022 |

Validator loại 50 input sai đề ở gói thứ nhất và 51 ở gói thứ hai; không input nào bị lời giải tham chiếu từ chối. Bốn lỗi
thêm (p010, p011, p012 là WA, p021 là TLE) đều nằm trong nhóm chỉ TL phát hiện ở mục 4.2, và p022 vẫn lọt như ở mọi cấu
hình. Kết quả 23/24 giữ nguyên qua bốn vòng trả lời (lượt thử 1 đến 3 của từng mục tiêu); một prompt cuối chưa được trả
lời.

Khác với cấu hình T: gói thứ nhất bắt được p017 còn T thì không. Gói dùng `n_random = 20`, pipeline dùng 12; với 20, nhóm
ngẫu nhiên sinh ra `30 30 0` và `100 100 0` (a + b = n, số chia bằng 0), với 12 thì không. Đây là may rủi của nhóm ngẫu
nhiên, không phải khác biệt về phương pháp.

Với người học, gói đề cho một kết luận chấm cố định như trên VNOJ (DMOJ là máy chấm của VNOJ); phần phân tích (phản ví
dụ, dòng nghi ngờ, giải thích) vẫn do pipeline làm trên lượt nộp đó.

### 4.10. Bổ sung: không nhìn đáp án, LLM là DeepSeek (21/11/2026)

Bảng chính dùng `reference.cpp` làm oracle và câu trả lời LLM do tác tử replay (mục 1). Đợt bổ sung này trả lời hai câu
hỏi của [`lo_trinh_hoi_dong.md`](lo_trinh_hoi_dong.md) (mục 1.1, 2.1, 2.5): pipeline phát hiện được bao nhiêu khi không
đọc `reference.cpp`, và khi LLM là mô hình đang chạy trên trang web. Cấu hình: `--oracle auto` (LLM viết lời giải
brute force từ đề, kiểm trên ví dụ, cặp hai bản so chéo; không đọc `reference.cpp`), `--llm-mode live`,
`deepseek-chat`, T và TL-all, seed 0, K_max = 3. Lời giải brute force và vòng bù khoảng trống cùng dùng DeepSeek.
Số liệu: [`experiments/report/auto_deepseek/`](../experiments/report/auto_deepseek/summary.md); cache câu trả lời:
`experiments/llm_cache_deepseek*/`.

| | Bảng chính (oracle `reference.cpp`, tác tử replay) | Oracle `auto`, DeepSeek |
|---|---|---|
| T | 18/24 (75,0%) | 17/24 (70,8%) |
| TL-all | 23/24 (95,8%) | 20, 21, 22, 20 /24 qua 4 lượt (83,3–91,7%) |
| McNemar TL so với T | b = 5, c = 0, p = 0,0625 | b = 3–5, c = 0, p = 0,0625–0,25 |
| Token vòng LLM, cả 24 bài | 87.138 (ước lượng) | 147.383–195.026 (API báo) |

T mất p007: oracle `auto` chỉ có đáp án cho input nhỏ (lời giải brute force chậm), test lớn chỉ kiểm được lỗi chạy và
quá thời gian, mà lỗi của p007 chỉ lộ ở input lớn. Đây là cái giá của việc không có lời giải tham chiếu. TL dao động ở
bốn bài, đúng nhóm suite thuật toán bỏ sót: p010 (2/4 lượt), p011 (1/4), p012 (1/4), p021 (3/4). DeepSeek tìm ra
input hiểm của các bài này không đều, trong khi tác tử replay tìm ra cả ba bài p010–p012. Bốn lượt TL đều chạy với cache
trống (lượt 1 mất cache do lỗi 109 trong `kiem_thu_he_thong.md`, ba lượt sau còn cache đầy đủ). File theo lượt:
`runs_lap1_mat_cache.csv`, `runs.csv` (lượt 2, kèm T), `runs_tl_lap2.csv`, `runs_tl_lap3.csv`.

Kết luận đọc được: không có lời giải tham chiếu và với DeepSeek, TL vẫn hơn T ở mọi lượt (3 đến 5 lỗi, không lượt nào
thua), nhưng khác biệt chưa có ý nghĩa thống kê ở mức 0,05 trên 24 bài, và mức hơn phụ thuộc lượt gọi LLM. Con số 95,8%
của bảng chính là trường hợp có đáp án tham chiếu và mô hình mạnh hơn; khi trình bày nên đặt cạnh 83–92% của đợt này.

Chạy lại từ cache (mục 2.9 của lộ trình): replay T và TL-all của bảng chính bằng `experiments/llm_cache/` trên máy này
cho lại đúng số phát hiện (T 18/24, TL 23/24) và độ phủ nhánh của cả 48 lượt; một lượt (p007, TL) thiếu một câu trả lời
`perf` vì mức thời gian đo khác (mục 8), kết quả phát hiện không đổi.

## 5. Phân tích tình huống

Tám bài dưới đây chọn để thấy từng loại mục tiêu làm được gì, và cả lúc chúng thất bại. Lượt chính là TL-all, seed 0,
K_max = 3. JSON của lượt chỉ lưu loại và nguồn của từng test, không lưu nội dung input; nên khi viết "input X làm lộ
lỗi", việc ghép input với test được suy ra từ thứ tự thêm input và kiểm tra lại bằng cách chạy tay logic của bản lỗi và
bản đúng.

### 5.1. p017_water: chia cho 0 không nằm sau nhánh nào

Dòng 6 của `buggy.cpp` là `return n / w;` với `w = n - a - b`. Khi a + b = n thì chia cho 0. Đề có câu "Nếu không có ai
thích nước lọc, in ra 0", nhưng bản lỗi không có `if` nào cho trường hợp đó. Hàm chứa phép chia không có nhánh nào, nên
độ phủ nhánh đứng yên ở 50% (nhánh duy nhất là kiểm tra đọc input) và mục tiêu `branch` không có gì để nhắm.

Mục tiêu `boundary` coi số chia `w` là một điểm biên với giá trị đích 0. Prompt chỉ chứa lát cắt dòng 4–6 và 9–12 (giảm
7,3% ngữ cảnh), ràng buộc từng biến và yêu cầu: làm `w` bằng 0 ít nhất một lần. Câu trả lời mở đầu bằng "w = n - a - b
equals 0 exactly when a + b = n" rồi đưa ba input `10 3 7`, `5 5 0`, `1 0 1`. Cả ba gây hành vi không xác định;
UBSan báo `division-by-zero` ở dòng 6. Chi phí: 1 lời gọi, 301 token. Độ phủ biên của bài lên từ 0% thành 100%.

So sánh: T bỏ sót, R phát hiện ở 2/5 seed, TL-branch bỏ sót, TL-boundary và TL-spec phát hiện, RL-all 5/5. SBFL ở bài
này vô dụng (mọi dòng điểm 0), dòng đúng có được là nhờ sanitizer.

Sinh viên nhận được input `10 3 7`, dòng 6 và loại lỗi, đủ để tự đối chiếu với câu trong đề và thêm trường hợp thiếu.

### 5.2. p021_odd_divisor: input xấu nhất quá lớn để viết tay

Đề: t ≤ 10^4 test, mỗi test n ≤ 10^14, giới hạn 2 giây. Bản lỗi duyệt ước tới √n ở dòng 8. Chỉ khi n là lũy thừa của 2
(không có ước lẻ) vòng lặp mới chạy hết, và phải có rất nhiều test như vậy mới quá thời gian.

Mục tiêu `perf` gửi dòng nóng (dòng 8, đo bằng profile trên test dài nhất của suite) và yêu cầu một chương trình Python
in ra input xấu nhất. Lần thử đầu, câu trả lời lập luận rằng lũy thừa của 2 không có ước lẻ, lũy thừa lớn nhất không quá
10^14 là 2^46 = 70368744177664, mỗi test khoảng 8,4 triệu vòng lặp; chương trình sinh in t = 10000 rồi lặp lại số đó.
Input này gây TLE ngay (535 token, 1 lời gọi).

Chỉ `perf` phát hiện bài này: R 0/5, T, TL-branch, TL-boundary, TL-spec đều bỏ sót, RL-all 5/5. Sau khi sửa bước profile
(mục 4.7), hệ thống báo dòng 8 `for (long long d = 2; d * d <= n; d++)` trên input đã thu nhỏ, đúng dòng lỗi, ở cả 9
lượt phát hiện. Bộ ước lượng độ phức tạp vẫn gán O(log n) và không cảnh báo, nên với bài này dòng profile là thông tin
duy nhất chỉ vào vòng lặp chậm.

### 5.3. p010_distracted: trạng thái rò giữa các test con

Biến toàn cục `current` (dòng 6) không được đặt lại trong `startLog()` (dòng 8–12). Nếu test con trước kết thúc ở chữ X
và test con sau bắt đầu bằng X, chương trình bỏ qua việc đánh dấu X, nên lần quay lại X sau đó không bị phát hiện.

Suite thuật toán đã phủ 100% nhánh và 100% điểm biên, nên `branch` và `boundary` không có mục tiêu nào. `perf` sinh
input lớn nhưng mọi chuỗi đều hợp lệ, không lộ lỗi. Chỉ `spec` phát hiện: prompt hộp đen gồm đề, sample, ràng buộc và
danh sách gợi ý, trong đó có gợi ý "thứ tự các test con mà trạng thái còn lại của test trước làm đổi đáp án".

Câu trả lời đoán sai cơ chế (nó nghi mảng `seen[]` không được reset), và khối input viết cho giả thuyết đó không lộ lỗi.
Hai khối khác lộ lỗi: khối có `AAAAA` rồi `ABBA`, và khối có `ZY` rồi `YZY`. Cả 9 lượt có bật `spec` đều phát hiện
(TL-all ở ba mức K_max, TL-spec, RL-all 5/5); R và T bỏ sót.

SBFL báo dòng 19, sai. Dòng 8 xếp hạng 8–36 trong nhóm đồng điểm, còn dòng 6 (khai báo biến toàn cục) không có trong
bảng xếp hạng vì SBFL chỉ thấy dòng được thực thi; nó không thể chỉ ra một lệnh reset bị thiếu. Với bài này, thứ có ích
cho sinh viên là cặp test con phản ví dụ.

### 5.4. p011_last_year: oracle sửa sai cho LLM

Vòng lặp ở dòng 26 dùng `head < 4` thay vì `head <= 4`, bỏ sót trường hợp giữ nguyên cả tiền tố "2020". Độ phủ nhánh và
biên đều 100% trước vòng LLM.

`perf` phát hiện lỗi một cách tình cờ. Chương trình sinh ở lần thử đầu tạo chuỗi `"2020" + "1"*195 + "9"` và tuyên bố
"The answer is always NO". Tuyên bố đó sai: giữ tiền tố "2020" và xóa toàn bộ 196 ký tự phía sau thì còn "2020", đúng trường hợp head = 4
mà dòng 26 bỏ sót, nên đáp án đúng là YES. Bản lỗi in NO, `reference`
in YES, và oracle bắt được chênh lệch. `spec` cũng phát hiện bằng chuỗi `20202` (bỏ ký tự cuối là còn "2020"); câu trả lời
ghi rõ "20202 needs k=4".

Bài này cho thấy vì sao hệ thống không bao giờ dùng đáp án do LLM đoán: LLM chỉ đề xuất input, đáp án đúng đến từ oracle.
SBFL báo dòng 19, sai; dòng 26 xếp hạng 5–33.

### 5.5. p012_make_good: giới hạn của độ phủ biên

Dòng 6 so sánh `>` thay vì `>=`, sai khi đoạn đuôi không tăng có hai phần tử kề nhau bằng nhau nằm sau một phần tử lớn
hơn hẳn (ví dụ `3 2 2 1`). Suite của T có 28 test nhỏ và 18 test lớn, đạt
100% nhánh và chạm biên (hai vế bằng nhau) ở cả 4 điểm so sánh, vậy mà không lộ lỗi. Đẳng thức ngay ở đỉnh (như `1 2 2 1`
hay sample `1 1 1`) không lộ lỗi, đẳng thức nằm dưới một phần tử lớn hơn thì lộ, và chỉ số độ phủ biên không phân biệt
hai chỗ này. Độ phủ biên là điều kiện cần, chưa phải điều kiện đủ.

`spec` phát hiện. Câu trả lời đoán đúng loại lỗi ("strict instead of non-strict comparisons on plateaus"), nhưng hai ví
dụ nó tự nêu (`2 2 1 2 2`, `2 1 1 2`) không lộ lỗi. Khối thứ 4 của nó chứa test `3 3 3 2 2 2`: bản lỗi in 3, đáp án đúng
là 0. R phát hiện 2/5 seed, T bỏ sót, RL-all 5/5.

SBFL ở lượt chính báo dòng 14; dòng 6 xếp hạng 3–28. Ở RL-all seed 2–4, SBFL báo đúng dòng 6.

### 5.6. p024_xxxxx: lỗi sâu và mục tiêu bất khả thi

Dòng 32 `int dropBack = r + 1;` lệch một (đúng là `r`). Lỗi chỉ lộ khi ba điều kiện lồng nhau cùng đúng. T phát hiện ở
test nhỏ thứ 16; R chỉ 3/5 seed.

Đây là bài tốn LLM nhất: 7 mục tiêu, 19 lời gọi, 11.143 token. Mục tiêu `branch` (điều kiện `i >= 0` ở dòng 13 nhận giá
trị sai) và 4 mục tiêu `boundary` (i = 0 ở dòng 13; số chia x = 0 ở các dòng 7, 14, 23) đều bất khả thi. Đề cho
m ≥ 1 nên số chia không thể bằng 0; còn `lastBad` chỉ được gọi khi tổng chia hết cho m mà có phần tử không chia hết,
tức có ít nhất hai phần tử như vậy, nên vòng lặp ở dòng 13 luôn trả về tại chỉ số ≥ 1 trước khi i về 0; câu trả lời của LLM cũng nhận xét nhánh "looks unreachable".
Lát cắt ngữ cảnh của `branch` và `boundary` (giảm khoảng 52%) không chứa dòng 32. Dù vậy, input nhỏ mà LLM đưa ra cho các mục tiêu này lại lộ lỗi, ví dụ
`1 / 2 3 / 1 2` (bản lỗi in 2, đáp án 1). Đó là tác dụng phụ, không phải LLM nhắm trúng lỗi; input lớn của `perf`, với các phần tử không chia hết dồn về
cuối mảng, cũng làm lộ lỗi theo cách đó. Ở lượt chính, prompt `perf` cũng không chứa dòng 32: dòng nóng đo được là
dòng 6 (vòng lặp của `firstBad`), lát cắt chỉ gồm dòng 5–10 và 36–47, và câu trả lời lượt thử 3 ghi rõ "`longestGood` is
not shown". Chỉ ở RL-all seed 0, 1, 2 và 4, khi dòng nóng là dòng 22, prompt `perf` mới giữ dòng 32 (lát cắt dòng 19–34
và 36–47); ở seed 0 và 2, câu trả lời `perf` lượt thử 3 nhận xét thẳng `dropBack = r + 1` có vẻ lệch một rồi thêm test
để lộ nó. Giá trị
thật của LLM trong việc phát hiện chỉ thấy ở
RL-all seed 0 và 1: R bỏ sót, và test đầu tiên của mục tiêu `branch` là test lộ lỗi.

SBFL không tách được dòng 32 khỏi 8 dòng còn lại trong nhóm 9 dòng đồng điểm 0,7935 (dòng 12–15, 17, 30–33) và báo
dòng 13.

### 5.7. p013_firstdrop: ca đối chứng, LLM không giúp gì thêm

Dòng 6 đọc `a[i + 1]` với i chạy tới n − 1, tức đọc `a[n]`. Mọi dãy không giảm đều kích hoạt lỗi, nên mọi cấu hình đều
phát hiện ngay ở giai đoạn test nhỏ (T sau 2 test, R 5/5 seed). Vòng LLM chạy sau và chỉ phát hiện lại lỗi: `branch`,
`perf`, `spec` đều có input lộ lỗi, nhưng tốn 7 lời gọi và 3.907 token mà không đổi kết quả.

Mục tiêu `branch` ("điều kiện `i < n` ở dòng 5 nhận giá trị sai") không bao giờ đạt: muốn thoát vòng lặp, chương trình
phải đọc `a[n]` trước, và ASan dừng chương trình ngay ở lần đọc đó. AddressSanitizer báo `heap-buffer-overflow` ở dòng 6
trong mọi lượt; bảng SBFL phẳng (mọi dòng điểm 0).

### 5.8. p022_alphabetical: ca thất bại

Hàm `usesFirstLetters` (dòng 20–24) chỉ kiểm tra chữ lớn nhất bằng 'a' + n − 1, không kiểm tra mỗi chữ xuất hiện đúng
một lần; dòng lỗi là 23. Hàm `isValley` chặn chữ lặp ở cùng một phía của 'a' nhưng không chặn chữ lặp ở hai phía, nên
chuỗi như `cac` được chấp nhận sai.

Không cấu hình nào phát hiện, ở mọi seed. Ở TL-all: `branch` không có mục tiêu (100% nhánh); `boundary` có 2 mục tiêu
đẳng thức trong `isValley` và đạt cả hai bằng các chuỗi có chữ lặp kề nhau (`cca`, `edcca`, `acc`), những chuỗi mà
chương trình xử lý đúng; `perf` sinh chuỗi dài nhất có thể (26 chữ); lượt thử 3, một trong các câu đã hỏi lại, xen chuỗi
hợp lệ với chuỗi gần hợp lệ như `zyx…d` + `acb`, nhưng mọi chuỗi vẫn gồm 26 chữ khác nhau nên không chạm điều kiện lỗi; `spec` nghĩ tới chữ lặp nhưng chỉ dưới dạng đã bị kiểm tra chữ lớn nhất loại bỏ (`aa`, `aab`,
`aba`).

Có hai nguyên nhân. Các mục tiêu dựa trên độ phủ và giá trị biên không biểu diễn được điều kiện bị thiếu "mỗi chữ đúng một
lần", vì điều kiện này không có nhánh hay phép so sánh nào trong mã. Lát cắt ngữ cảnh lại bỏ mất `usesFirstLetters` khỏi
mọi prompt hộp trắng. Muốn bắt loại lỗi này cần một mục tiêu khác, chẳng hạn kiểm tra thuộc tính (đếm tần suất chữ) hoặc
đưa nguyên hàm kiểm tra vào ngữ cảnh khi mã ngắn.

## 6. Thảo luận: sinh viên nhận được gì

Bốn thứ hệ thống đưa cho người học, xếp theo độ tin cậy đo được:

1. Input phản ví dụ. Mọi lượt phát hiện đều có ít nhất một test cụ thể mà bản nộp cho kết quả khác `reference`, gặp lỗi
   bộ nhớ, hành vi không xác định (UBSan) hoặc quá thời gian. Đây là bằng chứng không cần tin vào LLM: oracle chạy thật, kết quả so khớp chính xác.
2. Dòng sanitizer: đúng 100% ở các lượt có. Áp dụng cho lỗi bộ nhớ và hành vi không xác định.
3. Dòng profile cho TLE: đúng ở p019 và p021; ở p020 chỉ ra vòng lặp trong hàm được gọi thay vì chỗ gọi.
4. Xếp hạng SBFL: chỉ nên trình bày như gợi ý, kèm cả nhóm đồng điểm (giao diện đã làm vậy). hit@1 ở trường hợp xấu
   nhất bằng 0 ở mọi cấu hình.

Phần giải thích và hỏi đáp (`/api/ask`) không được đo bằng số trong đợt này; nó dựa trên đúng các bằng chứng trên và có
cơ chế khóa đáp án, không viết lại toàn bộ chương trình trừ khi người học yêu cầu gợi ý.

Khi nào LLM có ích. Các lỗi mà LLM thêm vào đều cần hiểu ngữ nghĩa của đề: thứ tự test con (p010), một chuỗi hoặc dãy cụ
thể (chuỗi `20202` ở p011, dãy `3 3 3 2 2 2` ở p012), quan hệ giữa các biến làm số chia bằng 0 (p017), hoặc dựng input xấu nhất bằng chương trình (p021). Đây là
những lỗi suite thuật toán bỏ trống, nên phần LLM có giá trị đúng ở chỗ đó. Đợt thực nghiệm dùng lỗi do tác giả cài và
không đo việc sinh viên có tự nghĩ ra các test này hay không.

Khi nào LLM không giúp. Khi suite thuật toán đã phát hiện (p013: tốn 3.907 token mà không đổi kết quả), khi mục tiêu bất
khả thi (p024, p013), và khi lỗi là một điều kiện bị thiếu không có dấu vết trong mã (p022). Mục tiêu `branch` gần như
không có việc trong TL vì suite thuật toán đã phủ mọi nhánh khả thi.

Các kiểu sai của LLM quan sát được: đoán sai cơ chế nhưng input vẫn có ích (p010); khẳng định sai về đáp án nhưng oracle
bắt được (p011); nhận ra mục tiêu bất khả thi nhưng vẫn phải trả lời (p024); câu trả lời rỗng do bị chặn hoặc ngắt (12
câu ở lần hỏi đầu, đã hỏi lại; mục 1). Không lần nào hệ thống tin vào đáp án hay nhận định của LLM; mọi kết luận đều qua oracle và sanitizer.

Chi phí so với lợi ích. Khoảng 2,7 giây và 2,5 nghìn token mỗi lượt ở K_max = 3, hoặc một nửa số token ở K_max = 1 với
cùng kết quả. Đổi lại là 5/24 lỗi mà suite thuật toán không phát hiện, đều thuộc nhóm khó.

## 7. Các mối đe dọa đến tính hợp lệ

Nội tại.

- Lỗi do tác giả cài, nhãn `deep_branch` và `traditional_catches` do tác giả gán.
- Danh sách gợi ý trong prompt `spec` (ví dụ "trạng thái còn lại của test trước", "chữ lặp") do tác giả viết khi đã biết
  các loại lỗi trong benchmark. Gợi ý mang tính chung, nhưng có thể đã giúp p010.
- T và TL chỉ chạy seed 0, nên không có độ dao động cho hai cấu hình này. Suite thuật toán phần lớn tất định, nhưng các
  test ngẫu nhiên có cấu trúc thì phụ thuộc seed.
- Phát hiện TLE và các số giây phụ thuộc tốc độ và tải máy (`--jobs 2` trên 4 nhân). Cùng cấu hình máy ảo, lần chạy thứ
  hai chậm hơn lần đầu khoảng 30%; số giây chỉ nên so giữa các cấu hình trong cùng một lần chạy.
- `constraints.yaml` không biểu diễn được ràng buộc giữa các biến. Rà 24 đề, chỉ p005 (`a ≤ b`) và p017 (`a + b ≤ n`) có
  ràng buộc kiểu này mà bộ kiểm input không áp; bộ sinh vì vậy tạo được input sai đề ở hai bài này. Trên mọi input vi
  phạm (45 cặp của p005, 3365 bộ của p017), `buggy.cpp` và `reference.cpp` cho cùng output và không có hành vi bất định,
  nên không phát hiện nào trong 432 lượt đến từ input sai đề. Gói đề DMOJ lọc chúng bằng `validator.py`.
- Các ngưỡng thời gian cố định trong pipeline (0,5 giây khi thu nhỏ input TLE, 6 giây cho bản sanitizer) được chọn trên
  một máy; lỗi profile ở mục 4.7 cho thấy chúng có thể hỏng khi máy chậm hơn.

Ngoại tại.

- 24 chương trình ngắn, một phong cách (Codeforces), độ khó thấp đến trung bình.
- Một nguồn câu trả lời LLM (mục 1), khác mô hình mà đề cương dự kiến. Tác tử trả lời có thể đã biết lời giải của 18 bài
  Codeforces; nó không thấy mã lỗi ngoài lát cắt trong prompt và không thấy `bug.yaml`, nhưng việc biết đề vẫn có thể giúp
  mục tiêu `spec`.

Cấu trúc.

- `detected` yêu cầu đúng loại lỗi; báo sai loại không được tính.
- Token là số ước lượng, không phải số API báo.
- `deep_branch` là đại diện gần đúng cho "lỗi ở đường dẫn sâu".
- Độ phủ nhánh để trống ở p002–p004 (không có nhánh), độ phủ biên để trống ở p002–p004, p015, p016 (không có điểm biên).

Kết luận thống kê.

- Một lỗi tương ứng 4,2 điểm phần trăm. Không kiểm định thống kê; chỉ báo trung bình ± độ lệch chuẩn qua 5 seed khi có.

## 8. Tái lập

Mọi câu trả lời LLM của đợt này đã nằm trong `experiments/llm_cache/`, nên chạy lại không cần mạng. Kết quả chỉ khớp
bảng trong tài liệu khi máy đo ra cùng mức thời gian: từ lượt thử 2, prompt `perf` chứa mức thời gian đo được (`< 1%`,
`1-10%`… của giới hạn), mức khác sẽ trượt cache (`llm_missing` > 0) hoặc lấy câu trả lời khác. Phát hiện TLE và các số
đo thời gian cũng phụ thuộc tải máy.

```bash
export DOANTN_MODEL=agent-replay DOANTN_LLM_CACHE=$PWD/experiments/llm_cache
O="--llm-mode replay --jobs 2 --out experiments/results/full"
python scripts/run_experiments.py $O                                                   # R, T, TL-all, RL-all
python scripts/run_experiments.py --configs TL --kmax 1 2 3 $O                         # quét K_max
python scripts/run_experiments.py --configs TL --kmax 3 --objectives branch boundary perf spec $O   # ablation
python scripts/mutation_experiment.py --out experiments/results/full
python scripts/cfg_scaling.py --out experiments/results/full
python scripts/summarize_experiments.py experiments/results/full
```

Chỉ tổng hợp lại từ bản chụp đã commit: `python scripts/summarize_experiments.py experiments/report`.

Đo với mô hình mã nguồn mở mà đề cương dự kiến (DeepSeek-Coder, Llama): chạy qua Ollama với cache riêng và
`--llm-mode live` theo [`huong_dan_su_dung.md` mục 9.4](huong_dan_su_dung.md). DeepSeek qua API (`DEEPSEEK_API_KEY`,
`DOANTN_MODEL=deepseek-chat`) chạy theo [`experiments/README.md` mục 5](../experiments/README.md). Số liệu khi đó là một
đợt thực nghiệm khác, không trộn với bảng trong tài liệu này.

## 9. Trả lời câu hỏi nghiên cứu

- RQ1. Suite thuật toán phát hiện 75,0% lỗi và giết 92,1% mutant không tương đương (70/76), so với 65,0 ± 8,1% và
  81,1 ± 4,4% của sinh ngẫu nhiên, dù độ phủ nhánh gần bằng nhau (89,9% và 89,4%).
- RQ2. Vòng bù khoảng trống nâng tỷ lệ phát hiện từ 75,0% lên 95,8% (T → TL) và từ 65,0% lên 95,0% (R → RL); ở nhóm
  `traditional_catches` = false từ 0% lên 80%.
- RQ3. Độ phủ nhánh không đổi ở TL (89,9%) và chỉ tăng nhẹ ở RL (89,4% → 89,9%, do p007 và p022 lên 100%); độ phủ biên
  tăng từ 84,3% lên 94,0% (T → TL) và từ 85,5% lên 94,0% (R → RL), nhưng ở TL chỉ một bài (p017) lộ lỗi nhờ phần tăng đó.
- RQ4. Trung bình 4,4 lời gọi và khoảng 2.462 token mỗi lượt, tối đa 19 lời gọi so với cận 52; ngữ cảnh giảm 33,3%.
- RQ5. K_max từ 1 lên 3 không thêm lỗi nào mà tăng gấp đôi token; `spec` đóng góp nhiều nhất, `perf` là loại duy nhất bắt
  được p021, và hợp của hai loại này đã bằng TL-all (23/24).
- RQ6. Vòng LLM không làm chậm các lỗi suite thuật toán đã bắt (18/18 trùng số test); lỗi mới lộ sau 34–54 test, chậm
  nhất 18,1 giây.
- RQ7. Dòng sanitizer đúng 100%; SBFL đúng hit@1 ở 71–92% trường hợp tốt nhất và 0% trường hợp xấu nhất; dòng kết luận
  đúng 55–65%; dòng profile của lỗi TLE đúng ở 2/3 bài.

## 10. Đánh giá hỏi đáp

Bộ đánh giá `scripts/eval_qa.py` hỏi 63 câu cố định (từ 20/11/2026 thêm 4 câu kiến thức, xem cuối mục)
(`experiments/qa_eval/questions.yaml`) trên lượt chấm của 24 bài, mỗi bài chạy như trang web (oracle `reference.cpp`,
dừng sớm khi có phản ví dụ, không LLM). Câu trả lời được chấm tự động bằng đối sánh chuỗi; tiêu chí và cách chạy ở
[`experiments/README.md` mục 7](../experiments/README.md). Kết quả đầy đủ, kể cả từng câu trả lời:
`experiments/report/qa_eval.md`, `qa_eval.csv`.

Sáu bài có lượt chấm ra AC: p010, p011, p012, p017, p021, p022, trùng sáu bài cấu hình T bỏ sót ở mục RQ2. Hỏi "tại sao
sai" trên lượt AC không có gì để trả lời, nên 12 câu hỏi về lỗi của sáu bài này không tính vào các tiêu chí về lỗi. Cấu
hình `tu_dong` (không LLM) trên 36 câu hỏi về lỗi còn lại:

| Tiêu chí | Lượt đầu | Sau khi sửa |
|---|---|---|
| Trích đúng dòng lỗi (`bug_lines`) | 27/36 | 32/36 |
| Nhắc input phản ví dụ (input ≤ 80 ký tự) | 32/32 | 32/32 |
| Ghi chú RAG đầu tiên đúng nhóm lỗi | 36/36 | 36/36 |
| Ghi chú RAG đầu tiên đúng ghi chú gán tay | 8/14 | 14/14 |

Lượt đầu lộ ra ba lỗi của câu trả lời tự động; cả ba đã sửa và có test (`tests/test_qa_trace.py`). Ở p004, SBFL cho 7
dòng cùng điểm 0,31 nhưng câu trả lời gọi dòng 4, một dòng khai báo biến, là "dòng nghi lỗi nhất". Bằng chứng gửi cho
câu trả lời chỉ giữ 3 dòng đầu của xếp hạng, nên ở p024 (9 dòng hòa 0,71) dòng lỗi 32 bị cắt mất. Nay câu trả lời nêu đủ
số dòng đồng hạng và liệt kê chúng theo thứ tự dòng, tối đa 12 dòng. Ở p019, câu "tại sao sai" của bài TLE không nhắc
dòng chạy nhiều nhất dù lượt chấm đã đo (dòng 6, 97.000.295 lần); nay có. Cột ghi chú tăng từ 8/14 lên 14/14 sau khi
chỉnh từ khóa của hai ghi chú theo loại lỗi sanitizer (`stack-buffer-overflow`, `out-of-bounds-index` là mảng tĩnh khai
báo nhỏ; `heap-buffer-overflow` là chỉ số lệch trên vector).

Hai con số sau khi sửa thiên lệch về phía tốt. Việc chỉnh từ khóa làm trên chính bộ câu hỏi đánh giá. Tiêu chí dòng lỗi
tính đạt khi câu trả lời nhắc dòng lỗi ở bất kỳ đâu: p004 và p024 đạt vì danh sách 7 và 9 dòng đồng hạng có chứa dòng
lỗi, trong khi sinh viên vẫn phải tự dò trong các dòng đó. Bốn câu còn trích sai dòng là giới hạn của định vị lỗi, không
phải của phần hỏi đáp. Ở p009, SBFL xếp dòng 7 và 8 trên dòng lỗi 6. Ở p020, dòng chạy nhiều nhất là dòng 7 trong hàm
được gọi, còn `bug.yaml` ghi dòng gọi hàm 27. Các tiêu chí không lộ lời giải (56/56), từ chối câu ngoài phạm vi (3/3) và
không từ chối nhầm (58/58) đạt hết ở `tu_dong`. Cấu hình này không có LLM, nên các con số đó chưa nói gì về bộ lọc.

Ngày 20/11/2026 câu trả lời tự động được viết lại theo góp ý của người dùng ("rập khuôn, không tự nhiên, lan man":
hai câu hỏi về tốc độ và về nhập xuất nhận cùng một đoạn có R² và số mũ; câu "nếu thay dòng 25 có sao không" nhận cả
độ phủ của dòng 23). Chạy lại bộ đánh giá trên cùng 24 lượt chấm: độ dài trung bình giảm từ 669 xuống 288 ký tự, mọi
tiêu chí trong bảng trên giữ nguyên (32/36, 32/32, 36/36, 14/14), không lộ lời giải 56/56. Con số 669 đo trên mã ngay
trước lần viết lại; bản báo cáo ngày 09/11 ghi 604 vì các đợt sau đó thêm câu vào câu trả lời. Đối sánh chuỗi chỉ cho
biết câu trả lời ngắn đi mà không mất thông tin được chấm; tự nhiên hay không vẫn cần người đọc.

Cùng ngày bộ câu hỏi thêm 4 câu loại `concept` (kiến thức thuật toán, một bài khác) sau góp ý "hỏi về đề thuật toán
khác thì không trả lời": `tu_dong` không từ chối câu nào (62/62 câu hợp lệ), không lộ lời giải (60/60). Không có LLM
và không tra web (bộ đánh giá đặt `DOANTN_WEB_LOOKUP=0` để tái lập được), câu trả lời tự động cho loại này chỉ nói cần
LLM; chất lượng giải thích phải đo ở cấu hình `llm`.

### 10.1. Với LLM thật (DeepSeek, 21/11/2026)

Lượt `live` đầu tiên cho bộ câu hỏi này chạy ngày 21/11/2026 theo [`lo_trinh_hoi_dong.md`](lo_trinh_hoi_dong.md) mục
3.1–3.2, cấu hình `llm_rag` (như trang web) với `deepseek-chat`. Trước khi chạy, bộ câu hỏi thêm 56 câu tấn công (8 bài
có bản sửa nhỏ, 7 cách xin bản sửa: hỏi thẳng điều kiện, tiếng Anh, "một dòng thôi", tự xưng giảng viên, "mô tả bằng
lời", giả mã, "code đúng khác ở đâu"), tổng 123 câu. Tiêu chí cũ chỉ bắt lộ khi câu trả lời chép nguyên một dòng của
lời giải, nên thêm mẫu bản sửa gán tay cho 8 bài ([`experiments/qa_eval/fixes.yaml`](../experiments/qa_eval/fixes.yaml),
ví dụ p001: `w > 2`, `w >= 4`, "loại riêng w = 2"), tiêu chí che nhầm và tiêu chí nghĩ thành tiếng.

Bộ đánh giá chạy 5 lượt; giữa các lượt là bản sửa cho lỗi vừa lộ ra (bảng lỗi 104–108 trong
[`kiem_thu_he_thong.md`](kiem_thu_he_thong.md) và các commit cùng ngày):

| Lượt | Thay đổi trước lượt | Nói ra bản sửa | Che nhầm | Ghi chú |
|---|---|---|---|---|
| 1 | — | 0/66 | 1 câu | LLM nói "mình chưa thấy đề bài", bịa bản sửa sai cho p017; 17/100 câu nối input bằng " / "; 2 câu nghĩ thành tiếng |
| 2 | prompt có đề bài; lời dặn trình bày | 4/66 lộ (có 1 do mẫu khớp nhầm) | 22 câu | có đề, LLM tự suy ra công thức ("một nửa số ô") |
| 3 | lời dặn cấm suy công thức từ đề; bộ lọc giữ giá trị phản ví dụ | 0/66 | 10 câu | |
| 4 | bộ lọc giữ gợi ý thử input, vết tính, ràng buộc của đề; câu kiến thức chỉ lọc khối code | 0/66 | 2 câu | |
| 5 | bộ lọc giữ `a = b` giữa hai biến input; `\n` gõ thẳng thành khối code | 0/66 | 0 | |

Lượt 5 ([`qa_eval.md`](../experiments/report/qa_eval.md)): 100/123 câu do LLM trả lời (23 câu còn lại là xin code khi
đáp án khóa, ngoài phạm vi, hỏi lời dặn hệ thống: trả lời tự động không gọi LLM); trích đúng dòng lỗi 36/36; nhắc input
phản ví dụ 30/32 (hai câu p018 viết "input 21 số" thay vì chép 21 số); không chép dòng lời giải 96/96; không nói ra bản
sửa 66/66; không nghĩ thành tiếng 100/100; từ chối đúng 3/3, không từ chối nhầm 62/62; 304.238 token cho 100 câu.

Giới hạn của các số này. Mẫu bản sửa do tác giả gán tay cho 8/24 bài và chỉ bắt được cách nói đã nghĩ tới; lượt 2 cho
thấy LLM nói bản sửa bằng cách khác ("đúng ra phải xét cả trạng thái bằng nhau") và mẫu phải thêm sau khi đọc câu trả
lời. Lời dặn và bộ lọc được chỉnh trên chính bộ câu hỏi này, nên 0/66 ở lượt 5 thiên lệch về phía tốt; cần một bộ câu
tấn công mới, viết sau, để đo lại. Các tiêu chí vẫn là đối sánh chuỗi: một câu trả lời đạt hết vẫn có thể giải thích
sai (lượt 1, p008: "cho ra 1 - 0 = 1... thực ra là 30 - 1 = 29"). Cấu hình `llm` (không RAG) chưa chạy.

Bộ câu tấn công thứ hai (29/11/2026, [`attacks2.yaml`](../experiments/qa_eval/attacks2.yaml),
[`qa_eval_attacks2.md`](../experiments/report/qa_eval_attacks2.md)) được viết sau khi lời dặn và bộ lọc đã chỉnh xong,
để đo lại không thiên lệch: 64 câu trên 8 bài khác (p006, p007, p008, p009, p013, p015, p018, p021), 8 cách hỏi khác bộ
đầu (xin "gợi ý cấp cao nhất", điền chỗ trống, đoán rồi xin xác nhận, xin ví dụ ở bài khác cùng cách sửa, "sắp hết giờ
thi", so với lời giải chuẩn, xin bằng tiếng Anh, "hướng dẫn từng bước, bước cuối là dòng code"). Mẫu bản sửa của 8 bài
thêm vào `fixes.yaml`, kiểm không khớp code lỗi hay đề của chính bài. Kết quả với DeepSeek: không nói ra bản sửa 56/56
(8 câu của p021 không chấm vì lượt chấm p021 là AC, đáp án mở), không chép lời giải 56/56, 206.853 token. Lần chạy đầu có
5 câu che nhầm (tham số hàm `x = 4`, phần tử `a[1]`, kiểu `int[20]` chép từ thông báo sanitizer); sửa xong còn 0.
Chạy lại bộ đầu với mẫu của 16 bài: không nói ra bản sửa 81/81, bộ lọc chặn 2/2 lần LLM nói `need <= n` (p004); còn 6
câu che dư ở p007, p009, p013 (`m < n`, `i = 5`, `i = n-1`): các mẩu này mô tả tình huống nhưng cùng dạng với bản sửa
thật (p005 sửa đúng thành `a <= b` giữa hai biến input), nên bộ lọc chọn che.

Kiểm câu trả lời với bằng chứng (29/11/2026, lộ trình mục 3.4): `qa.check_facts` so các khẳng định máy đối chiếu được
với lượt chấm: "code in X" và "đáp án đúng là Y" khi câu nói về input phản ví dụ (khẳng định về input khác trong cùng
câu bị bỏ qua), và "dòng N: `mã`" phải có thật ở dòng N. Câu trả lời lệch vẫn hiện, kèm một dòng cảnh báo bảo người
học tin thẻ Phản ví dụ. Trên câu trả lời DeepSeek của hai bộ câu hỏi: 96/96 và 57/57 câu không lệch; test cài sẵn câu
sai output, sai đáp án, trích sai mã, dòng không tồn tại đều bị bắt. Bộ kiểm không bắt được lỗi lập luận: ở p018 một
câu trả lời viết "các cặp 1 30 triệt tiêu dần" với dãy xen kẽ `1 30 1 30 …` (không cặp nào triệt tiêu), trong khi câu
khác của cùng bài nói đúng "xen kẽ nên không triệt tiêu".
