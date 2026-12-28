# Cơ sở lý thuyết và thuật toán

*Tài liệu nguồn cho chương "Cơ sở lý thuyết và thuật toán" của quyển báo cáo đồ án tốt nghiệp
"Xây dựng Hệ thống Sinh Testcase Biên và Phát hiện Lỗi Logic bằng Mô hình Ngôn ngữ Lớn"
(ĐH Thủ Dầu Một, Viện Công nghệ số).*

Mỗi thuật toán được trình bày theo cùng một khung: **(a) trực giác**, **(b) định nghĩa và giả mã**,
**(c) độ phức tạp**, **(d) lựa chọn thiết kế — vì sao làm như vậy**, **(e) giới hạn**. Mọi tên hàm,
hằng số, biến môi trường và giá trị mặc định khớp với mã nguồn tại commit `06a7e53` (so với `a4843e5`, `src/` chỉ đổi
hai chỗ trong vòng LLM: bỏ `perf` khi chương trình không có vòng lặp/đệ quy, và prompt `perf` báo mức thời gian thay vì
số giây); đường dẫn tính từ thư mục gốc repo. Số liệu thực nghiệm nằm ở `docs/thuc_nghiem.md`; chỗ nào trong tài liệu
này cần đối chiếu số liệu thì ghi kết quả chính kèm mục tương ứng của tài liệu đó.

## Mục lục

- [0. Bài toán, ký hiệu và kiến trúc thuật toán](#0-bài-toán-ký-hiệu-và-kiến-trúc-thuật-toán)
- [1. Sinh testcase bằng thuật toán](#1-sinh-testcase-bằng-thuật-toán)
- [2. Phân tích tĩnh](#2-phân-tích-tĩnh)
- [3. Vòng lặp LLM bù khoảng trống](#3-vòng-lặp-llm-bù-khoảng-trống)
- [4. Độ phủ biên](#4-độ-phủ-biên)
- [5. Phát hiện lỗi hai lớp](#5-phát-hiện-lỗi-hai-lớp)
- [6. Định vị lỗi](#6-định-vị-lỗi)
- [7. Ước lượng độ phức tạp thực nghiệm](#7-ước-lượng-độ-phức-tạp-thực-nghiệm)
- [8. Kiểm thử đột biến trong thực nghiệm](#8-kiểm-thử-đột-biến-trong-thực-nghiệm)
- [9. Tổng hợp độ phức tạp](#9-tổng-hợp-độ-phức-tạp)
- [10. Các chỗ chờ số liệu thực nghiệm](#10-các-chỗ-chờ-số-liệu-thực-nghiệm)
- [Phụ lục A. Tham số mặc định](#phụ-lục-a-tham-số-mặc-định)
- [Tài liệu tham khảo](#tài-liệu-tham-khảo)

---

## 0. Bài toán, ký hiệu và kiến trúc thuật toán

### 0.1 Phát biểu bài toán

**Đầu vào:** (i) mã nguồn C++ $P$ của người dùng (bài nộp); (ii) đề bài kiểu Codeforces gồm phát
biểu, các sample (input + output chính thức) và đặc tả input $S$ (`constraints.yaml`). Hệ thống
**không** yêu cầu đáp án.

**Đầu ra:** verdict kiểu ICPC (CE/RE/TLE/WA/JE/PARTIAL/AC); danh sách lỗi, mỗi lỗi gồm loại lỗi,
dòng nghi lỗi kèm nguồn kết luận (sanitizer, SBFL hay profile) và testcase tái hiện (đã thu nhỏ khi
có thể); độ phủ nhánh; độ phủ biên; độ phức tạp thời gian ước lượng bằng thực nghiệm.

Ba khó khăn cốt lõi quyết định thiết kế thuật toán:

1. **Bài toán oracle.** Không có đáp án thì không biết output nào đúng. Hệ thống giải bằng hai lớp:
   lỗi bộ nhớ/hành vi không xác định được sanitizer phát hiện *không cần oracle*; lỗi logic được xác
   nhận bằng so sánh vi sai với một oracle nội bộ (bản cài đặt tham chiếu, hoặc brute-force đã kiểm
   chứng trên sample) — §5.
2. **Không gian input khổng lồ.** Lấy mẫu đều gần như không bao giờ chạm biên (với miền
   $[1, 10^9]$, xác suất chọn đúng một đầu mút là $10^{-9}$). Cần chọn input có xác suất lộ lỗi cao:
   biên, cấu trúc suy biến, trường hợp xấu nhất — §1.
3. **LLM mạnh nhưng đắt và không tin cậy tuyệt đối.** LLM suy luận được "giá trị nào làm điều kiện
   này đúng", điều mà sinh ngẫu nhiên không làm được; nhưng mỗi lời gọi tốn thời gian, token, không
   tất định và có thể sinh input sai định dạng. Vì vậy LLM chỉ được dùng cho **khoảng trống đo được**
   mà thuật toán để lại, với ngân sách chặn trên, và mọi input của LLM phải qua validator — §3.

### 0.2 Ký hiệu

| Ký hiệu | Ý nghĩa |
|---|---|
| $P$ | Chương trình người dùng (bài nộp C++) |
| $S$ | Đặc tả input (schema trong `constraints.yaml`) |
| $x$ | Một input (chuỗi stdin); $V_S(x)$ = "x hợp lệ theo $S$" |
| $T$ | Tập test; $T_k$ = tập test sau vòng thứ $k$ |
| $O$ | Oracle (bản tham chiếu hoặc brute-force) |
| $B$ | Tập *phía nhánh* (true/false của mỗi branch region llvm-cov) trong bản build coverage |
| $\Pi$ | Tập điểm biên (§4) |
| $K$ | $K_{max}$: số lượt hỏi LLM tối đa cho một mục tiêu (`DOANTN_KMAX`, mặc định 3) |
| $M$ | Số mục tiêu tối đa mỗi loại (`max_targets`, mặc định 8) |
| $K_s$ | Số lượt cho mục tiêu spec (`DOANTN_SPEC_K`, mặc định 1) |
| $TL$ | Giới hạn thời gian của bản contest: 2 s (`CONTEST_TL_S`) |
| $\lvert V\rvert, \lvert E\rvert$ | Số đỉnh, số cạnh của đồ thị luồng điều khiển (CFG) |

### 0.3 Kiến trúc thuật toán

```mermaid
flowchart TD
  A["Mã nguồn P + đề bài (sample, đặc tả S)"] --> B["Phân tích tĩnh: AST, CFG, hằng số, đồ thị gọi hàm (§2)"]
  B --> C["Sinh test thuật toán: BVA, special, adversarial, random (§1)"]
  C --> D{"Validator V_S (§1.5)"}
  D -- "hợp lệ" --> E["Phân nhóm small / large (§1.6)"]
  E --> F["Chạy 2 bản build trong sandbox Docker (§5.1)"]
  F --> G["Phân loại: sanitizer + so sánh vi sai với oracle (§5)"]
  G --> H["Đo độ phủ nhánh (llvm-cov) + độ phủ biên (§4)"]
  H --> I["LLM bù khoảng trống: branch → boundary → perf → spec (§3)"]
  I -- "input mới, đã qua validator" --> F
  G --> J["Thu nhỏ phản ví dụ (§1.7)"]
  J --> K["Định vị: sanitizer / SBFL / profile TLE (§6)"]
  K --> L["Báo cáo JSON + Markdown: dòng lỗi + testcase tái hiện"]
  H --> M2["Độ phức tạp thực nghiệm (§7)"]
```

Thứ tự trên không tùy tiện: thuật toán tất định và rẻ chạy trước; độ phủ được đo **sau** khi chạy
toàn bộ suite thuật toán (nhỏ lẫn lớn) để LLM chỉ nhận đúng phần mà thuật toán chưa đạt; mọi input,
bất kể nguồn gốc, đi qua cùng một validator và cùng một đường chấm. Điều phối nằm ở
`src/orchestrator.py` (`run_pipeline` → `_run`).

### 0.4 Ánh xạ đề cương ↔ mục ↔ mã nguồn

| Nội dung đề cương | Mục | Mã nguồn chính |
|---|---|---|
| Mục tiêu 1: vòng lặp sinh testcase giá trị biên bằng LLM, phản hồi khép kín theo độ phủ nhánh, rút gọn ngữ cảnh, giới hạn $K_{max}$ vòng / mục tiêu | §3, §4 | `src/generator/llm_branch.py`, `src/static_analysis/boundary.py` |
| Mục tiêu 2: lỗi vượt biên/bộ nhớ bằng AddressSanitizer trong Docker; lỗi logic bằng đối chứng với bản tham chiếu; báo cáo dòng lỗi + testcase tái hiện | §5, §6, §1.7 | `src/sandbox/runner.py`, `docker/`, `src/oracle/`, `src/localize/`, `src/report/reporter.py` |
| 4.1 Phân tích tĩnh → AST + CFG, $O(\lvert V\rvert+\lvert E\rvert)$ | §2.1–§2.4 | `src/static_analysis/clang_ast.py` |
| 4.1 Loại mã khỏi ngữ cảnh; vòng lặp $O(T_{exec}\cdot N_{iter})$ | §3.4, §3.8 | `src/generator/llm_branch.py` |
| 5.1 Đồ thị gọi hàm, lát cắt chương trình | §2.5, §2.6 | `clang_ast.py`, `llm_branch._slice_context` |
| 5.1 Đối chứng testcase truyền thống vs LLM | §1, §3, §8 | `scripts/run_experiments.py`, `scripts/mutation_experiment.py` |
| 6 "Định lý hội tụ của hàm mục tiêu" trong kiểm thử hướng độ phủ | §3.9 | `llm_branch._loop`, `boundary.Tracker` |

---

## 1. Sinh testcase bằng thuật toán

Mã nguồn: `src/generator/generator.py`, `src/generator/validation.py`, `src/generator/suites.py`,
`src/oracle/differential.py` (thu nhỏ).

**Trực giác chung.** Phần lớn lỗi của lời giải lập trình thi đấu tập trung ở vài "vùng nguy hiểm" đã
biết: biên của miền giá trị (lỗi lệch một — *off-by-one*), cấu trúc suy biến (một phần tử, mọi phần
tử bằng nhau, đồ thị dạng đường thẳng), và kích thước tối đa (tràn số, quá thời gian, đệ quy quá
sâu). Các bộ sinh dưới đây nhắm thẳng vào những vùng đó với chi phí thấp và **kết quả tất định**
(cùng đặc tả + cùng seed → cùng bộ test), nên chúng chạy trước và sinh phần lớn test.

### 1.1 Mô hình đặc tả input

Đặc tả $S$ là một danh sách trường `input_format` theo đúng thứ tự đọc, cộng các ràng buộc bổ sung:

| Thành phần | Ý nghĩa |
|---|---|
| `int` / `integer` | `min`, `max`; `role: test_count` đánh dấu số test con $t$ |
| `int_array` | `length_from` (mặc định `n`), `min`, `max`, cờ `distinct`, `sorted`, `permutation` |
| `string`, `char` | `charset` (`lower`, `upper`, `alpha`, `digits`, `binary`, `grid` = `.#`, `printable`), `min_len`, `max_len`, `length_from` |
| `char_grid` | `rows_from`, `cols_from`, `charset` |
| `edge_list` | `count_from`, `arity` 2 hoặc 3, `directed`, `allow_self_loops`, `allow_multi_edges`, `connected`, `tree`, `weight: {min, max}` |
| `relations` | Quan hệ `<`, `<=`, `==`, `!=`, `>=`, `>` giữa hai biến hoặc biến và hằng |
| `sum_limits` | Chặn tổng một biến (hoặc tổng độ dài trường) qua mọi test con |
| `small_budget`, `large_budget` | Ngân sách sinh/phân nhóm (§1.6) |

Ví dụ (benchmark `p012_make_good`):

```yaml
input_format:
  - {name: t, type: int, role: test_count, min: 1, max: 20000}
  - {name: n, type: int, min: 1, max: 200000}
  - {name: a, type: int_array, length_from: n, min: 1, max: 200000}
sum_limits:
  n: 200000
```

Hàm `_structure(S)` phân loại đặc tả vào một trong 17 *cấu trúc* (`single_int`,
`multi_int_one_line`, `multi_test_scalar`, `single_array`, `multi_test_array`, `nm_array`,
`multi_test_nm_array`, `single_string`, `multi_test_string`, `n_string`, `multi_test_n_string`,
`single_char`, `multi_test_char`, `grid_chars`, `multi_test_grid`, `edges`, `multi_test_edges`);
mỗi bộ sinh rẽ nhánh theo cấu trúc này. Cấu trúc `raw_lines` (không mô tả được) không được hỗ trợ.

**Vì sao dùng đặc tả khai báo.** (1) Bộ sinh, validator, bộ thu nhỏ và bộ ước lượng độ phức tạp
dùng *cùng một nguồn sự thật*, nên không thể lệch nhau; (2) ràng buộc dạng cấu trúc được kiểm tra tất
định, không phải diễn giải văn bản tự do (trường `notes` không bao giờ được tự động chuyển thành
điều kiện); (3) input do LLM đề xuất được kiểm tra bằng chính đặc tả đó.

### 1.2 Sinh ngẫu nhiên theo ràng buộc

**Trực giác.** Sinh ngẫu nhiên trong miền khai báo cho độ đa dạng, nhưng lấy mẫu đều gần như không
chạm biên. Bộ sinh vì vậy *lệch có chủ đích* về các đầu mút và có ba "mẫu hình" cho dữ liệu tập hợp.

```text
THUẬT TOÁN 1 — SinhNgẫuNhiên(S, θ)                         generator.random_case
Vào : đặc tả S; θ = (seed, pattern ∈ {uniform, edge, equal}, size_bias ∈ [0, 1])
Ra  : một chuỗi stdin x
1  rng ← Random(seed)                                ▹ tất định theo seed
2  hàm Chọn(v):                                      ▹ v là trường nguyên, miền [lo, hi]
3      nếu pattern = edge hoặc rng.random() < 0.4·size_bias:
4          trả về lo hoặc hi (mỗi giá trị xác suất 1/2)
5      trả về rng.randint(lo, hi)
6  nếu bài nhiều test: t ← rng.randint(max(1, t_min), min(t_max, 8))
7  với mỗi test con: n ← Chọn(n)
8      sinh mảng / chuỗi / lưới / danh sách cạnh kích thước n theo pattern:
         uniform : mỗi phần tử độc lập, đều trong miền
         edge    : xen kẽ min/max (mảng), ký tự đầu/cuối bảng chữ (chuỗi), bàn cờ (lưới)
         equal   : mọi phần tử bằng nhau
9  ghép các dòng đúng thứ tự đọc của cấu trúc; trả về x
```

**Phân tích xác suất chạm biên.** Với `pattern = uniform`, đặt $q = 0{,}4\cdot\text{size\_bias}$:

$$\Pr[\text{Chọn}(v) = lo] = \frac{q}{2} + \frac{1-q}{hi-lo+1}.$$

Với miền $[1, 10^9]$, lấy mẫu đều cho xác suất $\approx 10^{-9}$; với `size_bias = 0.4` (giá trị
`generate_suite` dùng) thì $q = 0{,}16$ và xác suất mỗi đầu mút $\ge 0{,}08$. Đây là lý do cần độ lệch.

**Trong suite.** `generate_suite` sinh `n_random` test ngẫu nhiên với seed $42 + 13i$, pattern xoay
vòng `uniform → edge → equal`, `size_bias = 0.4`; `generate_partitioned_suite` gọi với
`n_random = 12` cho mỗi miền (nhỏ và lớn).

**Ràng buộc liên trường và ràng buộc cấu trúc** (`relations`, `sum_limits`, `distinct`,
`permutation`, `tree`, `connected`…) không được *xây dựng* trực tiếp mà được *lọc* bởi validator
(§1.5) — lấy mẫu từ chối
(rejection sampling). Ưu điểm: đơn giản, không bao giờ sinh input sai. Nhược điểm: ràng buộc càng
chặt thì tỷ lệ bị loại càng cao (đếm ở `result["generation"]["rejected"]`).

**Độ phức tạp.** $O(\lvert x\rvert)$ cho mỗi test: mỗi token sinh trong $O(1)$.

**Mốc so sánh R** (`DOANTN_GEN_MODE=random`, `orchestrator._random_partition`): chỉ dùng
`random_case`, 12 test miền nhỏ + 6 test miền lớn, `pattern = uniform`, `size_bias = 0.5`, seed
$1000\cdot\text{seed} + i$ (cộng 500 cho miền lớn); vẫn qua validator và phân nhóm như suite chính.

**Phản hồi độ phủ không dùng LLM** (`next_params`). Đây là vòng "coverage-guided" dùng khi không bật
LLM (cấu hình T, và cả R). Phản hồi gồm tỷ lệ độ phủ và một *ước lượng thô* số nhánh chưa phủ $u$
(trước khi đo llvm-cov: $u = \max(0, 5 - \text{số test đạt})$ — lúc sinh 3 test đầu chưa test nào
được chạy nên thực tế $u = 5$ và tỷ lệ là 0; trong vòng guided: $u = 0$ nếu độ phủ $\ge 70\%$, ngược lại
$u = 3$). Mỗi vòng đổi seed thành $\text{seed} + 17 + u$; nếu độ phủ chưa biết, $< 70\%$ hoặc $u > 0$
thì tăng `size_bias` thêm 0,15 (tối đa 1) và xoay pattern `edge/equal/uniform`, ngược lại giảm 0,05
(tối thiểu 0,2) và dùng `uniform`. Pipeline thêm 3 test như vậy vào suite nhỏ trước khi chạy, và
— khi đo được llvm-cov mà không bật LLM — chạy tối đa 5 vòng, mỗi vòng một test, dừng khi độ phủ
$\ge 90\%$ hoặc không tăng. **Giới hạn** của vòng này là động lực trực tiếp cho §3: nó chỉ xáo trộn
tham số mù quáng, không biết *nhánh nào* còn thiếu và *điều kiện gì* cần thỏa. (3 test thêm trước khi
chạy có ở mọi cấu hình, kể cả TL/RL; chỉ vòng tối đa 5 lượt sau khi đo llvm-cov bị vòng LLM thay thế.)

### 1.3 Phân tích giá trị biên (BVA)

**Trực giác.** Lỗi lệch một xảy ra tại đầu mút miền giá trị và tại các *ngưỡng* mà lập trình viên
viết trong mã (ví dụ `if (w % 2 == 0)`, `a[N]`). Lấy giá trị ngay tại, ngay trước và ngay sau mỗi
ngưỡng sẽ kiểm tra cả hai phía của ranh giới — cùng tinh thần với điểm ON/OFF của *domain testing*
(White & Cohen, 1980), và là kỹ thuật kinh điển trong Myers (1979).

**Định nghĩa.** Cho trường nguyên $v$ với miền $[lo, hi]$ và tập hằng số $\mathcal{K}$ trích từ mã
nguồn (§2.2), tập ứng viên biên của $v$ là

$$C(v) = \Big(\{lo,\ lo+1,\ 2,\ hi-1,\ hi\}\ \cup \bigcup_{c\in\mathcal{K}}\{c-1,\ c,\ c+1\}\Big)\cap[lo, hi].$$

$\mathcal{K}$ = hợp của (i) mọi số nguyên literal trong mã thuộc $[0, 10^9]$ (regex,
`analyzer.extract_constants_from_source`) và (ii) hằng số do Clang trích: kích thước mảng, vế hằng
của phép so sánh, số chia hằng, nhãn `case`, literal trong điều kiện — các biểu thức này được gập hằng
qua biến `const` và macro số nguyên (§2.2) (`clang_ast._Analyzer`).

**Nhiều biến trên một dòng** (`multi_int_one_line`) — biến đổi từng biến một, các biến khác giữ ở
giá trị danh nghĩa:

```text
THUẬT TOÁN 2 — BVA nhiều biến                          generator.boundary_cases (nhánh cuối)
1  với mỗi biến v_i: C_i ← sắp xếp(C(v_i)); mid_i ← C_i[⌊|C_i|/2⌋]
2  cases ← [ (C_1[0], …, C_k[0]),  (C_1[-1], …, C_k[-1]),  (mid_1, …, mid_k) ]
3  với mỗi i, với mỗi u ∈ C_i:  cases.append( (mid_1, …, u, …, mid_k) )   ▹ u ở vị trí i
4  trả về cases đã bỏ trùng (giữ thứ tự)
```

Số test $\le 3 + \sum_i \lvert C_i\rvert$ — tuyến tính theo số biến, thay vì $\prod_i \lvert C_i\rvert$
nếu tổ hợp đầy đủ. Lưu ý: giá trị danh nghĩa là *trung vị của tập ứng viên*, không phải trung điểm
miền.

**Các cấu trúc khác:** mảng — mỗi $n \in C(n)$ cho một test với phần tử xen kẽ min/max; chuỗi — độ
dài nhỏ nhất (mọi ký tự giống nhau) và lớn nhất (xen kẽ ký tự đầu/cuối bảng chữ); `n_string` — bốn
giá trị đầu của $C(n)$; `nm_array` — ba giá trị đầu của $C(n)$ với `m = m.min`; nhiều test vô hướng
— mỗi giá trị của $C(\cdot)$ thành một test riêng cộng một test gộp ba giá trị đầu; lưới/đồ thị —
kích thước nhỏ nhất.

**Ví dụ minh họa** (`benchmarks/p001_example`, Watermelon: $w\in[1, 100]$, lỗi tại dòng 8
`if (w % 2 == 0)` thiếu điều kiện `w > 2`). Phần trích bằng regex quét toàn văn bản (kể cả chú thích;
`buggy.cpp` hiện không còn chú thích nào) nên thu được các số $0, 2$ (từ `w % 2 == 0` và `return 0`);
Clang thu $0$ (vế hằng của `==`) và $2$ (số chia hằng). Vậy
$\mathcal{K} = \{0, 2\}$ và theo công thức trên $C(w) = \{1, 2, 3, 99, 100\}$ (suy ra bằng cách đọc
mã, xem `boundary_cases` và `_bounds`); test $w = 2$ làm chương trình in `YES` trong khi đáp án là
`NO`. Cả hai nguồn ứng viên đều chạm lỗi: hằng $2$ trong điều kiện ($c = 2$) và ứng viên cố định $2$.

**Vì sao có ứng viên cố định 2.** $2$ là giá trị nhỏ nhất làm nhiều cấu trúc trở nên "không tầm
thường" (cặp phần tử, tính chẵn lẻ, hai đỉnh). **Vì sao $c \pm 1$.** Một ngưỡng $c$ trong mã chia
miền thành hai phía; $c$ và $c\pm1$ là các điểm gần ranh giới nhất trên mỗi phía (với số nguyên).

**Độ phức tạp.** $O(\lvert\mathcal{K}\rvert)$ ứng viên mỗi biến; $O(3 + \sum_i\lvert C_i\rvert)$ test,
mỗi test $O(\lvert x\rvert)$.

**Giới hạn.** (1) $\mathcal{K}$ là tập *toàn cục*, không gắn với biến: Clang có tính gợi ý theo
từng biến (`bva_hints`, ví dụ `{"x": [-1, 0, 1]}` khi gặp `x > 0`) nhưng bộ sinh hiện chưa dùng —
hằng của biến này có thể được thử cho biến khác. (2) Không tổ hợp biên của nhiều biến (trừ các ca
adversarial §1.4). (3) Ở miền lớn, biến kích thước bị chặn bởi ngân sách (mặc định $n, m \le 300$,
§1.6), nên "hi" của đề thật (ví dụ $2\cdot10^5$) không nhất thiết được chạm; mục tiêu `perf` của LLM
(§3) và bộ ước lượng độ phức tạp (§7) bù phần này.

### 1.4 Ca đặc biệt và ca đối kháng

**Trực giác.** Một số dạng input phá vỡ *giả định ngầm* của lời giải hoặc *độ phức tạp* của thuật
toán bất kể giá trị cụ thể: mảng một phần tử, mọi phần tử bằng nhau, mảng đã sắp xếp (quicksort chọn
pivot cố định suy biến), đồ thị đường thẳng (đệ quy DFS sâu), tổng các giá trị lớn nhất (tràn
`int`). `special_cases` sinh các dạng *nhỏ* (oracle kiểm được); `adversarial_cases` sinh các dạng ở
*kích thước lớn nhất của miền đang sinh*.

| Cấu trúc | Ca đặc biệt (`special_cases`) | Ca đối kháng (`adversarial_cases`) | Lỗi nhắm tới |
|---|---|---|---|
| Mảng | $n\in\{1, 2, \min(5, hi)\}$, $hi = \min(n_{max}, 8)$; 4 mẫu: toàn min, tăng, giảm, xen kẽ min/max | $n = n_{max}$: tăng dần, giảm dần, toàn giá trị max | Suy biến; quicksort pivot cố định; tràn số khi cộng dồn |
| Chuỗi | $n\in\{1, 2, \min(5, n_{max})\}$: toàn một ký tự, xen kẽ (thêm ngẫu nhiên với `n_string`) | Độ dài max: lặp một ký tự; palindrome | KMP/Z-function/hash xấu nhất; giả định không đối xứng |
| Ký tự | Ký tự đầu, cuối, giữa bảng chữ | — | Biên bảng chữ |
| Lưới | $1\times1$, $2\times3$, $3\times3$ dạng bàn cờ | Kích thước max: toàn một ký tự; bàn cờ | Giả định "có ít nhất 2 loại ô"; flood-fill nhiều thành phần nhất |
| Đồ thị | $(n, m)\in\{(2,1), (3,2), (4,3)\}$ ngẫu nhiên | Đường thẳng $1\!-\!2\!-\!\dots\!-\!n$; hình sao; đồ thị dày gần $m_{max}$ | Đệ quy sâu; bậc lệch; xấu nhất theo số cạnh |
| Nhiều test vô hướng | Một test gồm $[lo, hi, lo+1, \max(lo, \lfloor hi/2\rfloor)]$ | $t = t_{max}$, mọi giá trị max | Rò trạng thái giữa các test; chi phí theo $t$ |
| Số nguyên | Toàn min; toàn max; (biến 1 min, biến 2 max, còn lại trung vị) | Mọi biến bằng max | Tràn số; tổ hợp biên |

**Độ phức tạp.** Số ca là hằng số theo cấu trúc; chi phí tuyến tính theo kích thước input. Riêng đồ
thị dày: tối đa $4m$ lần thử chọn cặp đỉnh ngẫu nhiên phân biệt.

**Vì sao.** Đây là các lớp lỗi điển hình của lập trình thi đấu; chi phí chỉ vài test cố định mỗi
bài; seed cố định (7, 99) nên tái lập được.

**Giới hạn.** Các họ ca được chọn theo kinh nghiệm, không đầy đủ và không đặc thù theo bài; "xấu
nhất" chỉ đúng với một số thuật toán (mảng tăng dần là xấu với quicksort pivot đầu, không xấu với
mergesort); ở miền lớn, "max" là max *đã bị chặn bởi ngân sách*.

### 1.5 Validator

**Định nghĩa.** $V_S(x) = \text{true}$ khi và chỉ khi $x$ đọc được theo đúng thứ tự trường của $S$,
thỏa mọi ràng buộc khai báo, và không thừa token.

```text
THUẬT TOÁN 3 — KiểmTraHợpLệ(x, S)                      validation.parse_input / validate_input
1  tokens ← tách x theo khoảng trắng
2  nếu S nhiều test: t ← đọc số nguyên; kiểm tra t trong miền của trường test_count
3  lặp t lần (hoặc 1 lần):  block ← {}
4      với mỗi trường f theo thứ tự:
5          int        : đọc số nguyên v; kiểm tra min ≤ v ≤ max
6          string/char: đọc token s; mọi ký tự ∈ bảng chữ; min_len ≤ |s| ≤ max_len (char: |s| = 1);
                        nếu có length_from (hoặc cấu trúc n_string): |s| = block[length_from]
7          int_array  : đọc block[length_from] số; từng số trong miền; distinct / sorted / permutation
8          char_grid  : đọc block[rows_from] hàng, mỗi hàng đúng block[cols_from] ký tự hợp lệ
9          edge_list  : đọc block[count_from] cạnh (2 hoặc 3 số); đầu mút ∈ [1, n];
                        khuyên / cạnh trùng theo cờ; union-find để phát hiện chu trình và kiểm tra
                        liên thông (tree ⇒ m = n − 1, không chu trình, liên thông); trọng số trong miền
10         block[f.name] ← giá trị
11     kiểm tra mọi quan hệ trong relations trên block
12 nếu còn token: TỪ CHỐI
13 với mỗi (name, limit) ∈ sum_limits: kiểm tra Σ_block giá trị (hoặc độ dài) ≤ limit
14 CHẤP NHẬN                  ▹ mọi ngoại lệ ở các bước trên ⇒ TỪ CHỐI
```

**Độ phức tạp.** $O(N_{tok} + L_{str})$ cho phần quét ($N_{tok}$ token, $L_{str}$ tổng độ dài chuỗi),
cộng phần union-find. Cài đặt dùng nén nửa đường (path halving) nhưng không hợp theo hạng, nên cận
trường hợp xấu là $O(m\log n)$ cho $m$ cạnh; trong thực tế gần tuyến tính.

**Vai trò: cổng duy nhất.** Validator được gọi cho *mọi* nguồn input: suite thuật toán
(`generate_partitioned_suite`), mốc R, vòng guided, input LLM (`llm_branch._loop`, `fill_perf`), ứng
viên thu nhỏ (`minimize_input`, `_profile_tle`) và input theo kích thước (`complexity.make_sized_input`).
Chỉ sample chính thức được miễn.

**Vì sao chặt và "từ chối thay vì sửa".** Đề bài chỉ định nghĩa hành vi đúng trên input hợp lệ. Một
input vi phạm đặc tả có thể làm chương trình đúng "sai" — tức báo lỗi oan (dương tính giả). Tính đúng
đắn của mọi kết luận "chương trình có lỗi" vì vậy dựa trên tiền điều kiện $V_S(x)$. Sửa input tự động
có thể âm thầm biến input LLM thành một input khác ý định; từ chối thì minh bạch hơn.

**Giới hạn.** Chỉ kiểm tra ràng buộc *được khai báo*; ràng buộc chỉ có trong văn bản đề (ví dụ "đảm
bảo có nghiệm") không được kiểm; không hỗ trợ số thực; đặc tả `raw_lines` hoặc rỗng làm mọi input sinh
ra bị loại.

### 1.6 Phân nhóm small / large

**Trực giác.** Oracle brute-force thường có độ phức tạp mũ hoặc đa thức bậc cao, chỉ chạy kịp trên
input nhỏ; nhưng nhiều lỗi (TLE, tràn stack, tràn bộ nhớ) chỉ lộ trên input lớn. Hai mục tiêu này
xung đột, nên suite được tách thành hai miền với hai vai trò.

```text
THUẬT TOÁN 4 — SuitePhânNhóm(S, hằng)                  suites.generate_partitioned_suite
(hằng = tập hằng số 𝒦 của §1.3)
1  small, large, seen ← [], [], ∅
2  với chế_độ ∈ {nhỏ, lớn}:
3      S' ← ChặnMiền(S, chế_độ)               ▹ _bounded_constraints; None nếu min của đề > cap
4      nếu S' = None: bỏ qua miền này           ▹ không hạ min (sẽ làm sai đề)
5      với x ∈ BVA(S', hằng) ∪ Special(S') ∪ Adversarial(S', hằng) ∪ Random(S', n_random = 12):
6          nếu strip(x) ∈ seen: tiếp;  seen ← seen ∪ {strip(x)}
7          nếu ¬V_S(x) (theo đặc tả GỐC) hoặc |x| > 1 MB: rejected += 1; tiếp
8          nếu Nhỏ(x): small.append(x)  ngược lại: large.append(x)
```

| Ngân sách | Mặc định | Ý nghĩa |
|---|---|---|
| `small_budget.max_value` | 30 | Trị tuyệt đối số, độ dài, phần tử (ghi đè theo trường bằng `field_max`) |
| `small_budget.max_tests` | 4 | Số test con tối đa của input nhỏ |
| `small_budget.max_tokens` / `max_bytes` | 256 / 8192 | Kích thước input nhỏ |
| `large_budget.max_dimension` | 300 | Chặn các trường tên `n`, `m` khi sinh miền lớn (tránh cấp phát khổng lồ ngay trong bộ sinh) |
| `large_budget.max_tests` | 8 | Số test con miền lớn |
| Chuỗi miền lớn | 100000 ký tự | Độ dài chuỗi tối đa khi sinh |
| Kích thước input | 1 MB | Input lớn hơn bị loại sau khi sinh |

`Nhỏ(x)` là `is_small_input`: đúng khi mọi giới hạn trong `small_budget` được thỏa. Định tuyến:
input nhỏ được so với oracle; input lớn chỉ chạy để phát hiện crash/TLE/sanitizer (trạng thái
`runtime_ok_unchecked` — chạy xong nhưng *không* tính là AC), trừ khi oracle là bản tham chiếu (đủ
nhanh) thì input lớn cũng được so sánh (§5.3).

**Độ phức tạp.** Tổng chi phí sinh $O(\sum_x\lvert x\rvert)$ cộng một lần validator cho mỗi test.

**Giới hạn.** Ngân sách nhỏ là giới hạn *bảo thủ*, không phải chứng minh oracle chạy kịp; oracle
quá giờ thì test đó không có Expected (xử lý ở §5.3). Chặn miền lớn ở 300 nghĩa là suite thuật toán
không stress sát giới hạn thật của đề — có thể tăng `max_dimension` nếu đủ bộ nhớ.

### 1.7 Thu nhỏ phản ví dụ

**Trực giác.** Phản ví dụ đầu tiên tìm được thường lớn và nhiễu. Phản ví dụ nhỏ hơn (i) dễ hiểu với
người sửa lỗi, (ii) thực thi ít dòng hơn nên phổ SBFL sắc nét hơn (§6), (iii) là "testcase tái hiện"
gọn trong báo cáo. Ý tưởng kế thừa *delta debugging* (Zeller & Hildebrandt, 2002): lặp lại việc bỏ
bớt một phần input, giữ thay đổi nếu lỗi vẫn còn.

**Lân cận $N(x)$** (`validation.shrink_candidates`), theo thứ tự sinh (bước 1 trước; các bước 2–5 được
lặp theo từng test con, trong mỗi test con theo từng trường của đặc tả):

1. Bỏ test con (bài nhiều test): bỏ từng khối $\lfloor t/2\rfloor$ test liên tiếp, rồi từng test một.
2. Đồ thị: bỏ một đỉnh $v$ (thử từ $n$ xuống 1) cùng mọi cạnh kề, đánh số lại các đỉnh $> v$, cập
   nhật $n$, $m$.
3. Lưới: bỏ một cột (và hàng tương ứng nếu số hàng và số cột cùng một biến), cập nhật kích thước.
4. Mảng / chuỗi / danh sách cạnh / hàng lưới: bỏ đoạn liên tiếp độ dài $\lfloor len/2\rfloor$, rồi độ
   dài 1; cập nhật trường đếm (`length_from`, `count_from`, `rows_from`).
5. Giá trị số (phần tử mảng; số nguyên đơn không phải biến kích thước): thay bằng $0, 1, -1$, `min`
   hoặc $\pm\lfloor\lvert v\rvert/2\rfloor$ (giữ dấu) — chỉ khi $\lvert\text{mới}\rvert < \lvert\text{cũ}\rvert$.

```text
THUẬT TOÁN 5 — ThuNhỏ(x₀, S, Fails)                    differential.minimize_input
Tham số: max_calls = 60 (số lần gọi Fails); max_attempts = 20·max_calls = 1200 (số ứng viên)
Fails(y) = V_S(y) ∧ "chạy y tái hiện ĐÚNG loại lỗi ban đầu"
1  nếu S = None hoặc ¬V_S(x₀) hoặc ¬Fails(x₀): trả về x₀        ▹ không đoán ngữ nghĩa token
2  cur ← x₀;  seen ← {x₀}
3  lặp khi calls < max_calls và attempts < max_attempts:
4      accepted ← sai
5      với mỗi y ∈ N(cur) theo thứ tự:
6          attempts += 1; nếu vượt ngân sách: thoát
7          nếu y ∈ seen: tiếp;  seen ← seen ∪ {y}
8          nếu Fails(y): cur ← y; accepted ← đúng; thoát vòng for     ▹ cải thiện đầu tiên
9      nếu ¬accepted: thoát                   ▹ không ứng viên nào còn tái hiện lỗi
10 trả về cur
```

Trong pipeline, `Fails` là `orchestrator._minimize.same_failure`: chạy bài nộp (đường chấm §5),
lấy Expected từ oracle (oracle lỗi/quá giờ ⇒ ứng viên bị loại), phân loại (có checker nếu có) và so
với loại lỗi gốc. Chỉ áp dụng cho các loại `logic_mismatch`, `runtime_error`, `memory_error`,
`undefined_behavior`, `tle`. Sau khi thu nhỏ, input thu được được chạy lại; nếu loại lỗi khác loại
gốc (lỗi chập chờn) thì **giữ phản ví dụ gốc** — một lần thu nhỏ không ổn định không được phép xóa
bằng chứng.

**Mệnh đề 1.1 (dừng và cực tiểu cục bộ).** Đặt $a(x)$ = số token số nguyên + tổng số ký tự của các
token chuỗi/lưới, $s(x) = \sum \lvert\text{giá trị nguyên}\rvert$, và $\mu(x) = (a(x), s(x))$ với thứ
tự từ điển. (i) Mọi bước được chấp nhận làm $\mu$ giảm ngặt; do $(\mathbb{N}\times\mathbb{N},
<_{lex})$ là thứ tự tốt, Thuật toán 5 luôn dừng kể cả khi không có ngân sách. (ii) Nếu thuật toán
dừng ở dòng 9 (không do hết ngân sách) và `Fails` tất định, thì không có $y \in N(\text{cur})$ hợp lệ
nào tái hiện lỗi — `cur` là cực tiểu cục bộ theo lân cận $N$.

*Chứng minh (phác thảo).* (i) Bước 1, 3, 4 và bước 2 có cạnh kề bỏ bớt token hoặc ký tự nên $a$ giảm
ngặt; bước 2 khi đỉnh không có cạnh kề giữ nguyên $a$ nhưng $n$ giảm 1 và các đầu mút được đánh số
lại giảm, nên $s$ giảm ngặt; bước 5 giữ $a$ và giảm ngặt $s$. (ii) Mọi $y \in N(\text{cur})$ hoặc chưa
gặp (được thử ở dòng 8 và không tái hiện), hoặc đã nằm trong `seen`: nếu $y$ từng được chấp nhận thì
$\mu(\text{cur}) <_{lex} \mu(y)$, mâu thuẫn với $\mu(y) <_{lex} \mu(\text{cur})$; vậy $y$ từng bị
validator loại hoặc từng được thử và không tái hiện. $\square$

**Độ phức tạp.** Tối đa 60 lần gọi `Fails` (mỗi lần: bản contest $\le 2$ s + bản sanitizer
$\le 6$ s + oracle $\le 2$ s theo các timeout) và tối đa 1200 ứng viên (mỗi ứng viên: sao chép +
render + validator, $O(\lvert x\rvert)$): $O(60\cdot T_{exec} + 1200\cdot\lvert x\rvert)$.

**Vì sao không dùng nguyên ddmin.** ddmin chia input thành các đoạn và thử bỏ phần bù với độ mịn
tăng dần, đảm bảo 1-tối thiểu ở cuối nhưng cần tới $O(n^2)$ lần thử trong trường hợp xấu. Áp ddmin
lên ký tự thô của stdin sẽ sinh hầu hết input *không hợp lệ* (trường đếm lệch với dữ liệu), lãng phí
lần chạy và có thể "thu nhỏ" ra input sai đề. Thuật toán ở đây *biết cấu trúc* (test con, phần tử,
đỉnh, cột — tinh thần của Hierarchical Delta Debugging, Misherghi & Su, 2006), cập nhật trường đếm cho
nhất quán, thu nhỏ giá trị theo kiểu shrinking của QuickCheck (Claessen & Hughes, 2000), và kiểm tra
hợp lệ *trước* khi chạy.

**Giới hạn.** Chỉ đạt cực tiểu cục bộ theo $N$, không phải phản ví dụ nhỏ nhất toàn cục; thứ tự lân
cận cố định ảnh hưởng kết quả; ngân sách có thể dừng sớm; cần đặc tả hợp lệ (không có đặc tả thì giữ
nguyên input); giả định lỗi tái hiện tất định. Lỗi crash/TLE phát hiện trực tiếp trên suite (không qua
oracle) được ghi nguyên input; TLE có thủ tục thu nhỏ riêng để đo profile (§6.6).

---

## 2. Phân tích tĩnh

Mã nguồn: `src/static_analysis/clang_ast.py`, `src/static_analysis/analyzer.py`.

### 2.1 Phân tích cú pháp và giới hạn vào file người dùng

Mã nộp được parse một lần bằng libclang (`clang.cindex`) với `-x c++ -std=c++17` (cộng
`-resource-dir` của clang cục bộ để có header nội tại); kết quả được cache theo nội dung nguồn
(`_parse`, dùng chung cho `analyze_source` và `backward_slice`). Lỗi *fatal* (thiếu header…) ⇒
`RuntimeError` ⇒ `analyzer.analyze_file` quay về chế độ regex (§2.7); tối đa 5 lỗi không fatal được
ghi lại (AST khi đó có thể thiếu phần).

**Chỉ duyệt cursor thuộc file nộp.** Ở mức trên cùng, chỉ con có `location.file` là file chính được
duyệt (`_in_main`); bên trong, mọi cây con nằm trong header bị cắt (`_foreign` — ví dụ biểu thức
tham số mặc định của hàm STL được libclang gắn làm con). **Vì sao:** một file
`#include <bits/stdc++.h>` kéo theo hàng trăm nghìn nút AST của thư viện chuẩn (theo ghi chú trong mã,
`clang -ast-dump=json` cho file như vậy dài khoảng 740 MB), trong khi mọi thông tin cần thiết đều nằm
trong vài chục dòng của người dùng. Thời gian parse (`parse_ms`, chủ yếu là header) và thời gian dựng
CFG (`cfg_ms`) được đo **riêng** để phần dựng CFG có thể đối chiếu với $\lvert V\rvert + \lvert E\rvert$.

### 2.2 Một lượt duyệt AST

`_Analyzer.visit` duyệt AST file nộp đúng một lần và thu:

| Thông tin | Cách trích |
|---|---|
| Hàm (`functions`) | `FUNCTION_DECL`, `CXX_METHOD`, `FUNCTION_TEMPLATE`, constructor/destructor/conversion có thân; lambda là hàm riêng, tên = biến được gán (kể cả qua `std::function`) hoặc `lambda@<dòng>` |
| Điểm rẽ nhánh (`branches`) | `if`, `for`, `while`, `do`, `switch`, `?:`, mỗi `case`/`default`, mỗi `&&`, `\|\|`; `for(;;)` không có điều kiện ⇒ không phải nhánh |
| Hằng số (`constants`) | Kích thước mảng (Clang đã tính, kể cả `const int N = 2e5 + 5; int a[N];`), vế hằng của so sánh, số chia hằng, nhãn `case`, literal trong điều kiện |
| Gợi ý BVA (`bva_hints`) | So sánh `x op c` với `x` là biến ⇒ $\{c-1, c, c+1\}$ cho `x` |
| Đồ thị gọi hàm (`call_graph`) | §2.5 |
| Độ sâu lặp (`loop_depth`) | Số vòng lặp lồng tối đa trong mỗi hàm |
| Dòng đọc input (`input_lines`) | `scanf`, `getline`, `getchar`, `getchar_unlocked`, `operator>>` trên `istream` |
| CFG mỗi hàm (`cfg`) | §2.3 |

**Vị trí neo nhánh khớp llvm-cov.** Mỗi nhánh mang `(line, col)` là đầu biểu thức điều kiện; với
`&&`/`||` là toán hạng phải; với `case` là từ khóa `case`. Quy ước này trùng vị trí *branch region*
của llvm-cov (được kiểm chứng bằng `tests/test_static_analysis.py::test_branch_positions_match_llvm_cov_regions`),
nên khi llvm-cov báo một phía nhánh chưa chạy tại `(line, col)`, hệ thống tra ra được *văn bản điều
kiện* để đưa vào prompt (§3.4).

**Gập hằng.** `_Analyzer.eval` tính giá trị nguyên của biểu thức hằng: literal (kể cả dạng `1e9`,
`2e5` khi là số nguyên), macro số nguyên (`#define N 100005`), biến `const` khởi tạo bằng hằng, ép
kiểu, toán tử một ngôi `- + ~` và hai ngôi `+ - * / % << >>` (chia cắt về 0 như C++; dịch bit chỉ khi
$0 \le b < 64$), độ sâu đệ quy $\le 20$.

**Độ phức tạp.** Mỗi nút AST của file nộp được thăm một lần với công việc hằng số, trừ gập hằng (độ
sâu chặn 20) và đọc văn bản nút (tỷ lệ độ dài đoạn mã) ⇒ gần tuyến tính theo kích thước AST của
file nộp, không tính thời gian parse của libclang.

### 2.3 Dựng CFG có cấu trúc trong một lượt

**Định nghĩa.** CFG của hàm $f$ là đồ thị có hướng $G_f = (V, E)$, với $V$ gồm nút `entry`, `exit`,
nút `block` (khối cơ bản: dãy câu lệnh đơn liên tiếp chỉ có một lối vào — Aho và cs., 2006), nút
`cond` (`if`, `switch`) và nút `loop` (đầu vòng `for`/`while`/range-for; điều kiện của `do-while`).
Nhãn cạnh: `T`/`F`, rỗng (tuần tự), `back` (về đầu vòng lặp), `case X`/`default` (từ `switch`).

**Trực giác: "frontier".** Vì AST của C++ đã có cấu trúc (mỗi `if`, `for`… là một cây con), CFG dựng
được bằng *một* lượt đệ quy, không cần tìm khối cơ bản trên mã tuyến tính rồi nối nhảy. Ý tưởng then
chốt là **frontier**: danh sách các *cạnh treo* $(u, \text{nhãn})$ đang chờ nút đích. Mỗi câu lệnh nhận
frontier vào và trả frontier ra; câu lệnh sau sẽ là đích của frontier đó.

```text
THUẬT TOÁN 6 — Stmt(c, F) → F'                        clang_ast._Cfg.stmt
(Nối(F, d) = tạo cạnh (u → d, nhãn) cho mỗi (u, nhãn) ∈ F; nhãn rỗng tới đầu vòng ⇒ "back")
  { s1; …; sk }       : F ← Stmt(s1, F); …; F ← Stmt(sk, F); trả về F
  câu lệnh đơn s      : nếu F = [(u, "")] và u là block: nới u tới hết s (GỘP KHỐI); trả về F
                        ngược lại: b ← block mới; Nối(F, b); trả về [(b, "")]
  if (c) S1 [else S2] : n ← nút cond; Nối(F, n)
                        trả về Stmt(S1, [(n,T)]) ++ (có else ? Stmt(S2, [(n,F)]) : [(n,F)])
  for/while/range-for : [for có init: F ← Stmt(init, F)]; h ← nút loop; Nối(F, h)
                        cont ← (for có inc) ? block(inc) : h;  đẩy cont, đẩy danh sách break mới
                        Nối(Stmt(thân, [(h,T)]), cont);  nếu có inc: Nối([(cont,"")], h)
                        trả về (có điều kiện ? [(h,F)] : []) ++ breaks.pop()
  do S while (c)      : d ← block "do"; Nối(F, d); w ← nút loop(c)
                        Nối(Stmt(S, [(d,"")]), w); Nối([(w,T)], d); trả về [(w,F)] ++ breaks.pop()
  switch (c) S        : s ← nút cond; đẩy (s, chưa có default)
                        out ← Stmt(S, []);  trả về out ++ breaks.pop() ++ (không default ? [(s,default)] : [])
  case X / default    : n ← block nhãn; Nối(F, n) (rơi xuống); thêm cạnh s → n nhãn "case X"; trả về Stmt(con, [(n,"")])
  break               : breaks.top ← breaks.top ++ F; trả về []
  continue            : Nối(F, conts.top); trả về []
  return              : b ← Stmt-đơn(return, F); Nối(b, exit); trả về []
  goto L              : ghi (F, L) để nối SAU lượt duyệt (tới nút nhãn L, không có thì tới exit); trả về []
  L: S                : n ← block nhãn; Nối(F, n); ghi labels[L] = n; trả về Stmt(S, [(n,"")])
  câu lệnh rỗng       : trả về F
Khởi tạo: entry, exit; Nối(Stmt(thân f, [(entry, "")]), exit); nối các goto.
```

Quy tắc **gộp khối** (dòng thứ hai) là điều biến đồ thị mức câu lệnh thành đồ thị *khối cơ bản*: một
câu lệnh đơn chỉ được nhập vào khối đứng trước khi frontier của nó gồm đúng một cạnh treo không nhãn
xuất phát từ khối đó (tức chỉ có thể tới câu lệnh này bằng cách đi tiếp từ khối trước). Mọi điểm có
thể là đích nhảy (nhãn `goto`, `case`, khối `do`, đầu vòng lặp, khối tăng của `for`) đều được tạo
thành nút mới ngay tại *đầu* của nó, nên việc gộp không bao giờ đặt một đích nhảy vào giữa khối.

**Ví dụ.** Chương trình (fixture `SINGLE_IF` trong `tests/test_static_analysis.py`):

```cpp
#include <cstdio>               // 1
int main() {                    // 2
    int x;                      // 3
    scanf("%d", &x);            // 4
    if (x > 0) printf("pos\n"); // 5
    return 0;                   // 6
}                               // 7
```

```mermaid
flowchart TD
  n0(["entry L2: main"]) --> n2["block L3-4: int x; scanf"]
  n2 --> n3{"cond L5: if (x > 0)"}
  n3 -- T --> n4["block L5: printf"]
  n3 -- F --> n5["block L6: return 0;"]
  n4 --> n5
  n5 --> n1(["exit L7"])
```

Dòng 3 tạo khối mới (frontier đến từ `entry`, không phải block); dòng 4 được gộp vào khối đó; `if`
tạo nút `cond`; thân `printf` nhận frontier có nhãn `T` nên tạo khối mới; `return` nhận frontier hai
phần tử nên tạo khối mới rồi nối tới `exit`. Kết quả $\lvert V\rvert = 6$, $\lvert E\rvert = 6$,
$M = 2$ — đúng như kiểm thử đơn vị `test_single_if_cyclomatic_two`.

**Mệnh đề 2.1 (độ phức tạp tuyến tính).** Gọi $S_f$ là số nút câu lệnh trong AST thân hàm $f$ và
$\lvert E\rvert$ là số cạnh của CFG trả về. Thuật toán 6 thực hiện $O(S_f + \lvert E\rvert)$ thao tác cơ
sở (không kể chi phí đọc văn bản làm nhãn, tỷ lệ với độ dài mã). Vì mỗi câu lệnh sinh tối đa hai đỉnh
trong đồ thị mức câu lệnh và đồ thị khối cơ bản trả về có ít đỉnh hơn, đây chính là
$O(\lvert V\rvert + \lvert E\rvert)$ như đề cương nêu.

*Chứng minh (phác thảo).*
1. *Mỗi câu lệnh được thăm đúng một lần:* khối `{…}` duyệt mỗi con một lần; câu lệnh điều khiển gọi
   `Stmt` trên mỗi thân đúng một lần; `case` và nhãn gọi trên câu lệnh con một lần. Không có quay
   lui hay lặp tới điểm bất động.
2. *Mỗi lần thăm tạo $O(1)$ đỉnh:* nhiều nhất hai (đầu vòng `for` + khối tăng; khối `do` + nút điều
   kiện), mỗi đỉnh $O(1)$.
3. *Mỗi cạnh được tạo đúng một lần:* cạnh chỉ sinh ra trong `Nối` (mỗi phần tử frontier → một cạnh)
   và trong `case` (một cạnh từ `switch`). Mỗi phần tử frontier được tạo một lần và tiêu thụ đúng một
   lần — nối ngay, hoặc cất vào danh sách `break`/`goto` rồi nối sau. Kiểm tra "đích là đầu vòng lặp"
   dùng tập băm, $O(1)$. Vậy tổng chi phí các lần `Nối` là $O(\lvert E\rvert)$.
4. *Hậu xử lý `goto`:* $O(\text{số goto}) \subseteq O(\lvert E\rvert)$. $\square$

*Ghi chú cài đặt (trung thực).* Frontier là `list` Python; phép nối `out + …` tại `if`/vòng lặp sao
chép các phần tử. Một phần tử có thể bị sao chép một lần ở mỗi tầng `if` lồng nhau mà nó "đi xuyên
qua" trước khi được nối, nên cận chặt của *cài đặt* là $O(S_f + d\cdot\lvert E\rvert)$ với $d$ là độ sâu
lồng tối đa; thay `list` bằng danh sách liên kết (nối $O(1)$) cho đúng $O(S_f + \lvert E\rvert)$. Với mã
thi đấu, $d$ nhỏ. Đối chiếu thực nghiệm `cfg_ms` theo $\lvert V\rvert + \lvert E\rvert$
(đo bằng `scripts/cfg_scaling.py`): trên hàm tổng hợp tới $\lvert V\rvert + \lvert E\rvert = 24\,807$, khớp
tuyến tính có $R^2 = 0{,}9999$, khoảng 21–24 µs cho mỗi đỉnh/cạnh từ $\lvert V\rvert + \lvert E\rvert = 782$ trở lên (độ dốc
log-log 0,935 do chi phí cố định ở kích thước nhỏ); hàm lớn nhất trong benchmark có $\lvert V\rvert + \lvert E\rvert = 46$
và dựng trong 1,225 ms, mọi hàm benchmark dựng trong tối đa 1,429 ms ([`thuc_nghiem.md`](thuc_nghiem.md) §4.8).

**Giới hạn.** CFG ở mức câu lệnh: `&&`, `||`, `?:` có trong danh sách `branches` nhưng không tách
thành nút CFG; `try/catch/throw` coi như câu lệnh thường; không gập điều kiện hằng (`while (true)` vẫn
có cạnh `F`); trong CFG của hàm cha, lambda chỉ là một biểu thức (CFG của lambda dựng riêng); vòng
`for` sinh từ macro được nhận dạng phần init/cond/inc bằng heuristic theo token (`for_parts`).

### 2.4 Độ phức tạp vòng McCabe

Với mỗi hàm (một thành phần liên thông), độ phức tạp vòng (McCabe, 1976) là

$$M = \lvert E\rvert - \lvert V\rvert + 2.$$

$M$ là số đường đi độc lập tuyến tính (số đường cơ sở) của CFG. Với chương trình có cấu trúc chỉ gồm
quyết định nhị phân, $M = \pi + 1$ với $\pi$ là số nút quyết định; một `switch` có $k$ cạnh ra đóng góp
$k-1$. Ví dụ từ kiểm thử đơn vị: hàm `sign` có `if … else if …` ⇒ $M = 3$; hàm `f` trong fixture
`LOOPS` (5 quyết định nhị phân + `switch` 4 nhánh) ⇒ $M = 5 + 3 + 1 = 9$.

**Quan hệ với CFG của chính Clang.** Vì `&&`, `||`, `?:` không tách nút, với mọi hàm

```text
M_ta = M_Clang − (số phép && + số phép || + số phép ?:)
```

— được kiểm chứng tự động bằng
`test_decisions_and_cyclomatic_match_clang_cfg` (so với `debug.DumpCFG` của Clang). Nói cách khác, $M$
ở đây đo số quyết định *mức câu lệnh*.

**Sử dụng.** Báo cáo theo hàm ($\lvert V\rvert$, $\lvert E\rvert$, $M$, độ sâu lặp, `cfg_ms`), chatbot hỏi
đáp (`src/explainer/qa.py`), và hình CFG (xuất Graphviz bằng `to_dot`; UI tô màu theo độ phủ).

### 2.5 Đồ thị gọi hàm

**Định nghĩa.** $G_{call} = (F, E_{call})$ với $F$ là tập hàm/lambda của file nộp; $(f, g) \in
E_{call}$ khi thân $f$ chứa một lời gọi mà đích (thuộc tính `referenced` của libclang) là hàm $g$
khai báo trong file nộp (bỏ qua toán tử), hoặc lời gọi qua biến giữ một lambda đã đặt tên $g$
(`dfs(v, u)` với `function<…> dfs = [&](…){…}`). Đệ quy tạo khuyên ($dfs \to dfs$). Đồ thị được dựng
trong cùng lượt duyệt §2.2, $O(1)$ cho mỗi lời gọi (trừ việc phân giải `operator()` duyệt cây con của
lời gọi).

**Sử dụng.** Chatbot hỏi đáp (lời gọi của từng hàm) và báo cáo. Phần *liên thủ tục* của lát cắt
(§2.6) cần **số dòng** của từng vị trí gọi — thứ `call_graph` không lưu — nên tìm vị trí gọi bằng
tên hàm trên mã nguồn (regex), tương đương cạnh của đồ thị gọi hàm nhưng kèm dòng.

**Giới hạn.** Không phân giải con trỏ hàm và gọi ảo; các hàm nạp chồng cùng tên bị gộp theo tên;
lambda truyền cho thư viện (ví dụ comparator của `sort`) là nút `lambda@<dòng>` không có cạnh vào (vì
được gọi từ STL).

### 2.6 Lát cắt ngược liên thủ tục

**Định nghĩa (Weiser, 1981/1984).** Với *tiêu chí cắt* $\langle \ell, V\rangle$ (dòng $\ell$, tập biến
$V$), lát cắt ngược tĩnh là tập câu lệnh có thể ảnh hưởng tới giá trị của $V$ tại $\ell$ — qua phụ
thuộc dữ liệu (định nghĩa → sử dụng) và phụ thuộc điều khiển (câu lệnh điều khiển quyết định $\ell$
có chạy hay không). Lát cắt liên thủ tục chính xác thường dùng đồ thị phụ thuộc hệ thống và phải giải
bài toán ngữ cảnh gọi (Horwitz, Reps & Binkley, 1990).

**Biến thể dùng ở đây** là một *xấp xỉ bảo thủ ở mức dòng*: mục đích là chọn ngữ cảnh cho LLM, không
phải sinh chương trình con chạy được.

```text
THUẬT TOÁN 7 — LátCắtNgược(P, ℓ)                       clang_ast.backward_slice
1  f ← hàm/lambda trong cùng chứa dòng ℓ (chỉ đi xuống nhánh AST chứa ℓ); không có ⇒ trả về ∅
2  Duyệt thân f MỘT lần (_Slicer.walk), thu:
     controls: (dòng header, phạm vi, là vòng lặp?, biến trong điều kiện, phạm vi các thân)
     defs    : (dòng, biến được định nghĩa, biến được dùng, các control bao quanh), gồm:
               khai báo biến; = và gán phức hợp; ++/--; for (x : a) định nghĩa x từ a;
               lời gọi đứng thành câu lệnh hoặc đọc input (cin >> x, scanf, v.push_back(x), sort(a…))
               — bảo thủ: định nghĩa MỌI biến nó chạm tới
     conds   : (dòng đầu, dòng cuối, biến) của mỗi điều kiện (case dùng biến của switch)
3  W ← biến của các điều kiện phủ dòng ℓ; nếu rỗng: mọi biến xuất hiện trên dòng ℓ
4  L ← {dòng đầu của f, ℓ}
5  với mỗi control có một thân chứa ℓ: L ← L ∪ {header}; W ← W ∪ biến(header)   ▹ phụ thuộc điều khiển
6  seen, taken ← ∅, ∅
7  khi W ≠ ∅: v ← lấy ra; nếu v ∈ seen: tiếp; seen ← seen ∪ {v}
8      với mỗi def d định nghĩa v, d ∉ taken:
9          nếu dòng(d) ≤ ℓ  hoặc  d nằm trong một vòng lặp chứa ℓ:     ▹ định nghĩa quay lại qua cạnh back
10             taken ← taken ∪ {d}; L ← L ∪ {dòng(d)}; W ← W ∪ dùng(d)
11             với mỗi control bao quanh d: L ← L ∪ {header}; W ← W ∪ biến(header)
12 trả về sorted(L)
```

**Ví dụ** (fixture `SLICE`, tiêu chí: điều kiện `if (s % 2 == 1)` ở dòng 14):

```cpp
 3 int main() {
 4     int n, k;
 5     cin >> n >> k;
 6     int unused = 7;
 7     long long s = 0;
 8     for (int i = 0; i < n; i++) {
 9         int x;
10         cin >> x;
11         if (x > k) s += x;
12     }
13     cout << unused << "\n";
14     if (s % 2 == 1) cout << "odd";
```

$s$ được định nghĩa ở dòng 7 và 11; dòng 11 nằm trong `for` (dòng 8) và `if (x > k)` nên kéo theo
$i, n, x, k$; $x$ được định nghĩa ở 9, 10; $n, k$ ở 4, 5. Lát cắt là $\{3, 4, 5, 7, 8, 9, 10, 11, 14\}$
— dòng 6 và 13 (biến `unused`) bị loại. Đây đúng là kết quả mà `test_slice_after_loop` kiểm tra.

**Mở rộng liên thủ tục** (`llm_branch._slice_context`). Khi mục tiêu nằm trong hàm khác `main`, dữ
liệu tới điều kiện qua *tham số*; nếu chỉ cắt trong hàm, LLM không thấy input liên hệ thế nào với
biến trong điều kiện (ghi chú trong mã nêu ví dụ benchmark p009: `x ← from ← d`).

```text
THUẬT TOÁN 8 — NgữCảnhLátCắt(P, ℓ)                     llm_branch._slice_context
1  D ← LátCắtNgược(P, ℓ) ∪ {ℓ} ∪ DòngĐọcInput(P)        ▹ D = tập dòng giữ lại
2  pending ← [hàm chứa ℓ]; done ← ∅
3  khi pending ≠ ∅: f ← lấy ra; nếu f = main hoặc f ∈ done: tiếp; done ← done ∪ {f}
4      với mỗi dòng c có lời gọi f(…) (regex theo tên; bỏ chuỗi, chú thích //, dòng khai báo f):
5          D ← D ∪ LátCắtNgược(P, c) ∪ {c};  pending.append(hàm chứa c)
6  D ← D ∪ {dòng chữ ký của mọi hàm có ít nhất một dòng thuộc D}
7  in các dòng thuộc D kèm số dòng, đánh dấu dòng mục tiêu "// <-- TARGET: …";
   mỗi đoạn dòng liên tiếp bị bỏ thay bằng một dòng "// ... (k dòng lược bỏ)"
```

Lát cắt của dòng gọi trong hàm gọi chứa tham số thực và các điều kiện bao quanh lời gọi; lặp ngược theo
chuỗi gọi tới `main`. Cách nối này **không phân biệt ngữ cảnh gọi** (mọi vị trí gọi đều được gộp).

**Độ phức tạp.** Một lần cắt: duyệt thân hàm $O(n_f)$; mỗi biến vào worklist một lần, mỗi def được
lấy tối đa một lần và kéo theo các control bao quanh ($O(d)$, $d$ = độ sâu lồng) ⇒
$O(n_f + \lvert\text{defs}\rvert\cdot d)$, cộng phần quét danh sách control. Liên thủ tục: mỗi hàm xử lý
một lần, mỗi hàm quét regex toàn bộ $L$ dòng mã và cắt một lần cho mỗi vị trí gọi ⇒
$O(F\cdot L + C\cdot(n + \lvert\text{defs}\rvert\cdot d))$ với $F$ hàm, $C$ vị trí gọi; AST được cache
nên không parse lại.

**Vì sao chấp nhận xấp xỉ thay vì lát cắt chính xác.** (1) *Bất đối xứng chi phí:* thừa vài dòng chỉ
tốn thêm token, còn thiếu một dòng liên quan có thể làm LLM suy luận sai về đường đi của dữ liệu —
nên xấp xỉ *trên* (bảo thủ) là đúng hướng. (2) *Bền vững:* không cần phân tích định nghĩa-với-tới
(reaching definitions) hay phân tích bí danh, chạy được cả khi AST thiếu phần do lỗi biên dịch không
fatal. (3) *Rẻ:* gần tuyến tính.

**Giới hạn** (đều làm lát cắt *thừa* chứ không thiếu, trừ mục cuối): theo tên biến (không phân biệt
biến che khuất); không theo con trỏ/bí danh; không "giết" định nghĩa (mọi định nghĩa trước $\ell$ đều
được lấy, kể cả đã bị ghi đè); lời gọi đứng thành câu lệnh coi như gán mọi biến nó chạm; câu lệnh nhiều
dòng chỉ lấy dòng đầu; không phân biệt ngữ cảnh gọi; vị trí gọi tìm theo tên nên hàm nạp chồng bị gộp.
Mục có thể làm *thiếu*: khai báo biến toàn cục không được đưa vào (lát cắt trong hàm), và lời gọi sinh
từ macro không thấy được bằng regex trên mã nguồn.

### 2.7 Chế độ dự phòng khi không có libclang

`analyzer.analyze_file` luôn có kết quả: hằng số bằng regex và số đếm thô `if`/vòng lặp/`else`
(`rough_cfg_nodes`). Khi đó không có CFG, lát cắt hay nhận diện nhánh đọc input; ngữ cảnh LLM quay về
"hàm chứa mục tiêu + `main`" (theo phạm vi hàm của llvm-cov) hoặc cửa sổ $\pm 15$ dòng
(`llm_branch._function_context`). Bài nộp Python không qua libclang: CFG dựng từ module `ast`
(`py_cfg.py`, [`kien_truc.md`](kien_truc.md) mục 4.4) và không có vòng LLM nên không cần ngữ cảnh rút gọn.

---

## 3. Vòng lặp LLM bù khoảng trống

Mã nguồn: `src/generator/llm_branch.py` (`fill_gaps`, `_loop`, `fill_uncovered`, `fill_boundary`,
`fill_perf`, `fill_spec`), điều phối ở `src/orchestrator.py`; client LLM ở `src/llm/client.py`.

### 3.1 Nguyên lý: thuật toán trước, LLM chỉ cho khoảng trống đo được

Sau khi chạy suite thuật toán (nhỏ + lớn) và đo độ phủ, những gì còn thiếu là *đo được*: phía nhánh
nào chưa chạy, điểm biên nào chưa từng chạm, đã có test quá giờ hay chưa. LLM chỉ được hỏi cho các
khoảng trống đó. Lý do:

- **Chi phí và độ trễ:** mỗi lời gọi tốn token và thời gian mạng; thuật toán gần như miễn phí.
- **Tái lập:** thuật toán tất định; câu trả lời LLM được cache theo khóa băm (§3.10).
- **Độ tin cậy:** LLM có thể sinh input sai định dạng hoặc "ảo giác" — mọi input phải qua validator
  và chấm như mọi test khác.
- **Lợi thế so sánh:** điều LLM làm tốt mà sinh ngẫu nhiên không làm được là *đọc mã* để suy ra giá trị
  input làm một điều kiện cụ thể đúng/sai — một dạng "giải ràng buộc" bằng suy luận. Tư tưởng gọi
  LLM khi độ phủ chững lại có trong CodaMosa (Lemieux và cs., 2023); dùng thông tin dòng chưa phủ
  trong prompt có trong CoverUp (Pizzorno & Berger, 2024); sinh testcase chất lượng cao cho bài lập
  trình thi đấu bằng LLM ở quy mô bộ dữ liệu là chủ đề của CodeContests+ (2025). Khác biệt ở đây: mục
  tiêu là *một bài nộp cụ thể* đọc stdin theo đặc tả đề bài, ngữ cảnh là lát cắt (§2.6), LLM chỉ bù
  khoảng trống đo được sau thuật toán, và ngoài độ phủ nhánh còn ba loại mục tiêu khác.

Vòng LLM chạy khi: bài nộp là C++ và đo được coverage, LLM khả dụng cho mục đích `llm_branch`, và
`DOANTN_LLM_BRANCH` khác `0`. Khi bật, vòng này **thay thế** vòng guided không LLM (§1.2) — đây chính
là khác biệt giữa cấu hình T và TL trong thực nghiệm.

### 3.2 Bốn loại mục tiêu

Các loại chạy theo thứ tự cố định `OBJECTIVES = ("branch", "boundary", "perf", "spec")` (lọc theo
`DOANTN_LLM_OBJECTIVES`, mặc định cả bốn); loại sau chỉ nhắm phần còn trống sau loại trước.

| Loại | Khoảng trống (mục tiêu) | Ngữ cảnh prompt | Đạt khi | Mục tiêu tối đa × lượt |
|---|---|---|---|---|
| `branch` | Phía nhánh (true/false) có count = 0 theo llvm-cov, trừ nhánh đọc input | Lát cắt ngược của điều kiện (§2.6) + văn bản điều kiện | Đo lại llvm-cov: phía đó có count > 0 | $M \times K$ |
| `boundary` | Điểm biên đã được tính tới (`eval`) mà chưa từng chạm biên (`eq`/`zero`, §4) | Lát cắt ngược + biểu thức $L$, $R$ | Bản đo biên ghi sự kiện `eq` (so sánh) / `zero` (phép chia) | $M \times K$ |
| `perf` | Bài có biến kích thước, có vòng lặp hoặc đệ quy, mà suite chưa có TLE: dòng nóng nhất | Cả hàm chứa dòng nóng + `main`; mức thời gian (so với TL) của các lần trước | Bản contest quá TL (TLE) | $1 \times K$ |
| `spec` | Hộp đen, một mục tiêu / bài | Đề + đặc tả + sample, không có mã | Lộ lỗi bất kỳ đã xác nhận | $1 \times K_s$ |

**Vì sao thứ tự này.** `branch` có tín hiệu phản hồi rõ nhất và là tiền đề của `boundary` (một điểm
biên phải được *tới* trước khi có thể *chạm biên* — điểm chưa từng `eval` không phải mục tiêu biên mà
là việc của mục tiêu nhánh). `perf` đắt nhất (LLM viết chương trình sinh input lớn) và bị bỏ nếu đã có
TLE. `spec` không có tín hiệu độ phủ nên đặt cuối như lưới an toàn hộp đen, mặc định chỉ 1 lượt.

### 3.3 Chọn mục tiêu

- **branch** (`uncovered_targets`, `fill_uncovered`): mỗi phía có count = 0 của một nhánh llvm-cov là
  một mục tiêu `{line, col, side}`, theo thứ tự llvm-cov liệt kê. Loại các **nhánh đọc input**
  (`is_input_guard`: điều kiện chính là lệnh đọc, như `while (cin >> x)` hay `if (!(cin >> n))`) —
  phía "đọc thất bại/hết input" không bao giờ đạt được bằng input hợp lệ, nên hỏi LLM chỉ lãng phí $K$
  lượt (danh sách ghi ở `skipped_input_guards`; cần libclang để nhận diện). Cắt còn $M$ mục tiêu đầu,
  phần dư ghi ở `dropped_targets`.
- **boundary** (`fill_boundary`): `Tracker.targets()` = điểm có `eval` mà chưa đạt, theo thứ tự xuất
  hiện trong mã. Trước khi tính, tracker được nạp thêm input LLM của loại `branch`.
- **perf** (`fill_perf`): chỉ khi có biến kích thước (`complexity._size_field`) và chưa có TLE ở suite
  thuật toán. Dòng nóng (`orchestrator._hot_line`): đếm số lần chạy từng dòng (bản coverage, TL nới)
  trên test *dài nhất* của suite, lấy dòng nhiều nhất; không đo được thì lấy đầu vòng lặp đầu tiên của
  hàm có độ sâu lặp lớn nhất (Clang). Bị bỏ nếu input LLM của loại trước đã gây TLE.
- **spec** (`fill_spec`): một mục tiêu duy nhất.

Với `branch` và `boundary`: trước khi hỏi LLM cho một mục tiêu, nếu nó **đã đạt** nhờ input của mục
tiêu trước (ví dụ input phủ nhánh A tình cờ phủ luôn nhánh B), ghi "vòng 0" và **không** gọi LLM.

### 3.4 Ngữ cảnh rút gọn

Đề cương yêu cầu "loại mã đã kiểm thử khỏi ngữ cảnh". Cài đặt hiện thực yêu cầu này theo nghĩa **loại
phần mã không ảnh hưởng tới mục tiêu chưa đạt**: với `branch`/`boundary`, ngữ cảnh chỉ gồm lát cắt
ngược liên thủ tục của dòng mục tiêu, các dòng đọc input và chữ ký hàm (Thuật toán 8). Phần bị loại
thường là mã đã được suite thuật toán phủ (vì mục tiêu chính là phần còn trống), nhưng tiêu chí giữ
hay bỏ là *quan hệ phụ thuộc với mục tiêu*, không phải trạng thái phủ của từng dòng: một dòng đã phủ
vẫn được giữ nếu nằm trong lát cắt, vì cần nó để hiểu dữ liệu chảy tới điều kiện.

- `perf` dùng **cả hàm chứa dòng nóng + `main`**, không dùng lát cắt: điều kiện thoát sớm *trong thân*
  vòng lặp quyết định số vòng chạy nhưng không nằm trong lát cắt ngược của dòng nóng.
- `spec` không gửi mã.
- Không có libclang hoặc cắt lỗi ⇒ hàm chứa mục tiêu + `main`, hoặc cửa sổ $\pm15$ dòng.

**Độ đo mức rút gọn** (cùng định dạng đánh số dòng, trên các prompt *đã gửi*):

$$\rho = 1 - \frac{\sum_r \lvert\text{ngữ cảnh gửi}_r\rvert}{\sum_r \lvert\text{toàn bộ mã}_r\rvert}.$$

Thực nghiệm ([`thuc_nghiem.md`](thuc_nghiem.md) §4.4): $\rho$ trung bình 33,3% ở TL-all (17 lượt có prompt chứa mã) và 36,3 ± 1,2% ở RL-all;
theo biến thể một loại mục tiêu, `branch` 34,4% (3 lượt), `boundary` 32,4% (8 lượt), `perf` 36,4% (15 lượt), `spec`
không gửi mã. Theo bài, $\rho$ từ 7,3% (p017, 14 dòng) tới 64,9% (p012).

### 3.5 Kiểm tra hợp lệ và khử trùng

Mỗi câu trả lời được xử lý qua một chuỗi lọc cố định:

1. Tách các khối ```` ```input ```` (bỏ trùng trong cùng câu trả lời); `perf` còn nhận tối đa 2 khối
   ```` ```gen ```` — chương trình Python được chạy trong sandbox (Docker `run-py`: không mạng, timeout
   5 s, output $\le$ 4 MB; không có Docker: `python -I` với môi trường sạch trong thư mục tạm và
   `RLIMIT_FSIZE`) và stdout của nó là input ứng viên.
2. Cắt còn $I$ input đầu ($I = 3$ cho `branch`, `boundary`, `perf`; $I = 5$ cho `spec`).
3. `fresh`: chưa có trong danh sách đã thử của mục tiêu và **qua validator**.
4. `new`: `fresh` mà chưa có trong `seen` — tập stdin (đã strip) của các test đã chấm, khởi tạo bằng
   các test của suite nhỏ (kể cả sample) + input trong danh sách lỗi (phản ví dụ, test lớn gây lỗi; test
   lớn chạy ổn không có trong `seen`) và **dùng chung giữa các loại mục tiêu**. Input trùng không chạy lại
   (không tính `valid`, không vào `added_inputs`) nhưng vẫn vào danh sách "đã thử" để prompt sau
   biết.
5. Mỗi input mới được chạy và chấm bằng **cùng đường** với suite (`_try_llm_input` → `_run_user`:
   verdict theo bản contest kèm lớp sanitizer, so với oracle và checker — §5); giai đoạn được ghi là
   `llm_<loại>` để đo độ trễ phát hiện.

### 3.6 Thuật toán vòng lặp

```text
THUẬT TOÁN 9 — VòngBùKhoảngTrống(o, G_o, K)            llm_branch._loop
Vào : loại o; danh sách mục tiêu G_o (đã cắt ≤ M); K (spec: K_s); seen (dùng chung); I
1  với mỗi mục tiêu g ∈ G_o theo thứ tự:
2      nếu đã có lỗi API: dừng
3      nếu ĐãĐạt_o(g): ghi vòng 0; tiếp                     ▹ không gọi LLM
4      tried ← []
5      với k = 1..K:
6          prompt ← Prompt_o(ngữ cảnh rút gọn của g, g, đặc tả + ≤ 2 sample, tried[-6:], k)
7          reply ← LLM(prompt)          ▹ ngoại lệ (mạng, quota, 429…) ⇒ ghi error; DỪNG mọi thứ
8          C ← TáchInput(reply)[:I]
9          fresh ← [c ∈ C | c ∉ tried ∧ V_S(c)];   new ← [c ∈ fresh | strip(c) ∉ seen]
10         với c ∈ new: r_c ← Chạy&Chấm(c); seen ← seen ∪ {strip(c)}; added.append(c)
11         tried ← tried ++ fresh
12         nếu Đạt_o(g, {(c, r_c)}): covered += 1; thoát vòng k
13         nếu reply.missing (replay chưa có câu trả lời): thoát vòng k
14 trả về {targets, covered, added_inputs, rounds, llm_calls, tokens, context_reduction, error, found_bug}
```

Trong đó `Đạt_branch` đo lại llvm-cov; `Đạt_boundary` nạp input mới vào tracker rồi kiểm tra sự kiện;
`Đạt_perf` là có kết quả `tle`/quá giờ; `Đạt_spec` là có kết quả lỗi đã xác nhận (khác `ok`,
`no_expected`, `runtime_ok_unchecked`). Phản hồi khép kín nằm ở hai chỗ: (i) độ phủ được **đo lại sau
mỗi lượt** để quyết định dừng hay hỏi tiếp; (ii) prompt lượt $k+1$ chứa tối đa 6 input đã thử mà
*chưa* đạt mục tiêu (`perf`: tối đa 4 chương trình sinh gần nhất, kèm số ký tự output và mức thời gian chạy so với TL theo thang thô
< 1%, 1–10%, 10–50%, 50–100%; không ghi số giây để prompt, cũng là khóa cache replay, không đổi giữa các lần chạy;
hoặc thông báo lỗi), để LLM điều chỉnh.

`fill_gaps` gọi Thuật toán 9 cho từng loại theo thứ tự, áp quy tắc bỏ qua (thiếu bản đo biên ⇒ bỏ
`boundary`; không có dòng nóng, không có biến kích thước, đã có TLE, hoặc Clang xác nhận không có vòng lặp và đệ quy ⇒ bỏ
`perf`; lỗi API ở loại trước ⇒ bỏ mọi loại sau), và
cộng dồn kết quả. Ở `orchestrator`, mọi input LLM đã chấm được đưa vào suite và danh sách lỗi trong
khối `finally`, nên lỗi đã xác nhận không bao giờ bị mất kể cả khi vòng LLM dừng giữa chừng.

```mermaid
flowchart TD
  S0(["Bắt đầu loại mục tiêu o"]) --> G0["Tính khoảng trống, giữ tối đa M mục tiêu"]
  G0 --> NT{"Còn mục tiêu g?"}
  NT -- "không" --> E0(["Sang loại tiếp theo"])
  NT -- "có" --> A0{"g đã đạt nhờ input trước?"}
  A0 -- "có: vòng 0" --> NT
  A0 -- "không" --> P0["Prompt: ngữ cảnh rút gọn + mục tiêu + input đã thử (k = 1..K)"]
  P0 --> L0["Gọi LLM"]
  L0 -- "lỗi API" --> X0(["Dừng mọi loại sau, giữ input đã chấm"])
  L0 --> V0["Tách input, cắt ≤ I, validator, khử trùng"]
  V0 --> R0["Chạy và chấm (bản contest + sanitizer + oracle)"]
  R0 --> H0{"Đạt mục tiêu?"}
  H0 -- "có" --> NT
  H0 -- "không" --> KK{"k nhỏ hơn K và có câu trả lời?"}
  KK -- "có: k = k + 1" --> P0
  KK -- "không" --> NT
```

### 3.7 Cận trên số lời gọi LLM

**Mệnh đề 3.1.** Gọi $G_B$ là số phía nhánh chưa phủ (đã bỏ nhánh đọc input) và $G_\Pi$ là số điểm biên
chưa đạt tại thời điểm bắt đầu loại tương ứng. Số lời gọi LLM của vòng bù khoảng trống thỏa

$$N_{calls} \;\le\; K\cdot\min(G_B, M) \;+\; K\cdot\min(G_\Pi, M) \;+\; K\cdot[\text{perf chạy}] \;+\; K_s\cdot[\text{spec chạy}] \;\le\; K(2M+1) + K_s.$$

*Chứng minh.* Mỗi lời gọi xảy ra ở dòng 7 của Thuật toán 9, bên trong vòng $k = 1..K$ của đúng một mục
tiêu; mỗi mục tiêu tiêu tốn tối đa $K$ lời gọi (ít hơn nếu đạt sớm, đã đạt từ trước, hoặc replay thiếu
câu trả lời). Danh sách mục tiêu của mỗi loại được **cố định khi bắt đầu loại đó** và bị cắt còn tối đa
$M$; `perf` và `spec` có đúng một mục tiêu, `spec` dùng $K_s$ thay cho $K$. Cộng theo bốn loại. $\square$

Với mặc định $K = 3$, $M = 8$, $K_s = 1$: $N_{calls} \le 3\cdot17 + 1 = 52$ lời gọi cho một bài nộp.
Đây là cận lý thuyết suy từ cấu hình, không phải số đo. Thực tế trung bình 4,4 lời gọi mỗi lượt ở TL-all và RL-all,
lượt tốn nhất 19 lời gọi (p024) ([`thuc_nghiem.md`](thuc_nghiem.md) §4.4).

### 3.8 Độ phức tạp thời gian: $O(T_{exec}\cdot N_{iter})$

Gọi $N_{iter}$ là số *vòng* (lượt hỏi) của vòng bù khoảng trống, $N_{iter} = N_{calls}$ theo Mệnh đề
3.1. Chi phí một vòng gồm: một lời gọi LLM ($T_{LLM}$, phụ thuộc mạng; ở chế độ replay chỉ là đọc
cache), chạy tối đa $I \le 5$ input — mỗi input một lần bản contest ($\le TL = 2$ s), một lần bản
sanitizer ($\le$ `SAN_TIMEOUT_S` = 6 s) và một lần oracle (timeout mặc định 2 s) — cộng một lần đo lại
(`branch`: gộp profile llvm-cov; `boundary`: chạy bản đo biên trên input mới) và với `perf` tối đa hai
lần chạy chương trình sinh ($\le 5$ s mỗi lần). Đặt $T_{exec}$ là chặn trên của chi phí một vòng:

$$T_{exec} \le T_{LLM} + I\,(T_{contest} + T_{san} + T_{oracle}) + T_{measure},$$

thì tổng thời gian vòng lặp là $O(T_{exec}\cdot N_{iter})$, khớp với biểu thức trong đề cương. Vì
$N_{iter}$ bị chặn bởi hằng số cấu hình $K(2M+1) + K_s$ và mọi lần chạy đều có timeout, thời gian xấu
nhất của vòng LLM bị chặn bởi một hằng số đã biết trước khi chạy.

*Ghi chú trung thực về $T_{measure}$.* Mỗi lần chạy bản coverage ghi một file profile riêng; phép đo
nhánh gộp **mọi** profile tích lũy. Vì vậy $T_{measure}$ tăng tuyến tính theo số lần chạy $R$ đã tích
lũy (suite + input LLM), và nói chặt thì chi phí là $O(N_{iter}\cdot(T_{exec} + R\cdot t_{merge}))$. Với
quy mô đồ án ($R$ cỡ vài trăm), số hạng này nhỏ; có thể loại bỏ bằng cách gộp profile tăng dần.

### 3.9 Tính đơn điệu, sự dừng và "hội tụ" của hàm mục tiêu

Đề cương nhắc tới "định lý hội tụ của hàm mục tiêu" trong kiểm thử hướng độ phủ. Phần này phát biểu
chính xác điều *được* đảm bảo và điều *không* được đảm bảo.

**Hàm mục tiêu.** Với tập test $T$:

$$f_B(T) = \big\lvert\{b \in B : \exists t\in T,\ b \text{ được thực thi khi chạy } t\}\big\rvert,\qquad f_\Pi(T) = \lvert \mathrm{Hit}(T)\rvert,$$

trong đó $\mathrm{Hit}(T)$ là tập điểm biên đã chạm biên (§4.1). Tỷ lệ độ phủ nhánh hệ thống báo cáo là
$100\cdot f_B(T)/\lvert B\rvert$ (`sandbox.branch_coverage`: số phía có count > 0 chia $2\times$ số nhánh).

**Bổ đề 3.2 (đơn điệu).** Gọi $T_0 \subseteq T_1 \subseteq \dots$ là tập test sau mỗi vòng. Khi đó
$f_B(T_k)$ và $f_\Pi(T_k)$ là dãy không giảm.

*Chứng minh.* Test chỉ được *thêm*, không bao giờ bị bỏ. Độ phủ nhánh được tính trên hợp mọi profile đã
ghi (`*.profraw` tích lũy trong thư mục làm việc, không bị xóa trong lượt chạy), và tập sự kiện biên
của `boundary.Tracker` chỉ được hợp thêm. Hợp của tập lớn hơn là tập lớn hơn, nên lực lượng không
giảm. $\square$

**Mệnh đề 3.3 (bị chặn và ổn định).** $f_B(T_k) \le \lvert B\rvert$ và $f_\Pi(T_k) \le \lvert\Pi\rvert$
với $\lvert B\rvert, \lvert\Pi\rvert$ hữu hạn, cố định theo bản build. Một dãy số nguyên không giảm và bị
chặn trên chỉ tăng ngặt hữu hạn lần — nhiều nhất $\lvert B\rvert - f_B(T_0)$ lần với $f_B$ — rồi
**không đổi** từ một chỉ số nào đó. Đây là nghĩa chính xác của "hội tụ" ở đây: dãy giá trị hàm mục tiêu
*ổn định* (hội tụ theo nghĩa dãy đơn điệu bị chặn), **không** phải hội tụ tới giá trị tối ưu.

**Định lý 3.4 (sự dừng).** Vòng bù khoảng trống luôn dừng sau tối đa $K(2M+1) + K_s$ vòng, độc lập
với hành vi của LLM.

*Chứng minh.* Trực tiếp từ Mệnh đề 3.1: tập mục tiêu mỗi loại hữu hạn và cố định khi bắt đầu loại, mỗi
mục tiêu tối đa $K$ (hoặc $K_s$) vòng, số loại là 4. $\square$

Lưu ý quan hệ giữa hai kết quả: sự dừng được đảm bảo bởi **ngân sách**, không phải bởi tính hội tụ.
Tính đơn điệu bổ sung rằng ngân sách không bị "phí" theo nghĩa tiến bộ không bao giờ bị mất: mỗi mục
tiêu `branch` (hoặc `boundary`) đạt được là một phía nhánh (điểm biên) *khác nhau* chuyển từ chưa đạt
sang đạt, nên làm $f_B$ (hoặc $f_\Pi$) tăng ít nhất 1 vĩnh viễn; mục tiêu đạt nhờ input trước được bỏ
qua với chi phí 0 lời gọi. Do đó, qua loại `branch`,
$f_B(T_{end}) - f_B(T_{start}) \ge$ số mục tiêu `branch` đạt được. (Mục tiêu `perf` và `spec` không
gắn với $f_B$, $f_\Pi$; chúng chỉ chịu chặn ngân sách của Định lý 3.4.)

**Điều KHÔNG được đảm bảo.**

1. **Không đảm bảo đạt 100% độ phủ.** Bài toán xác định một nhánh có khả thi (tồn tại input đi qua)
   hay không là *không quyết định được* trong trường hợp tổng quát (quy về bài toán dừng; xem định lý
   Rice, 1953). Cụ thể hơn: có phía nhánh không khả thi trên input hợp lệ (nhánh đọc input thất bại,
   mã phòng thủ, điều kiện mâu thuẫn với ràng buộc đề); LLM có thể không tìm được input trong $K$ lượt;
   mục tiêu vượt quá $M$ bị bỏ (`dropped_targets`).
2. **Không đảm bảo đạt giá trị lớn nhất có thể** của $f_B$, $f_\Pi$ trong số vòng cho phép.
3. **Không đảm bảo tìm được mọi lỗi.** Độ phủ nhánh và độ phủ biên là điều kiện *cần*, không *đủ*, để
   lộ lỗi: một dòng sai có thể được chạy mà output vẫn trùng hợp đúng; ví dụ cụ thể với độ phủ biên ở
   §4.5 (benchmark p012). Ngoài ra kết luận WA dựa trên giả định oracle đúng (§5.3).
4. **Tỷ lệ độ phủ biên không đơn điệu.** $BC(T) = \lvert\mathrm{Hit}(T)\rvert/\lvert\mathrm{Ev}(T)\rvert$ có
   mẫu số là số điểm *đã được tới*, có thể tăng khi test mới tới thêm điểm mà chưa chạm biên ⇒ tỷ lệ
   có thể giảm. Đại lượng đơn điệu là *số đếm* $f_\Pi$. Đây là lý do tập mục tiêu `boundary` được cố
   định khi bắt đầu loại.
5. **Giả định tất định.** Lập luận trên giả định chương trình tất định và profile được ghi; một lần
   chạy bị kill/crash trước khi ghi profile không đóng góp độ phủ (vẫn không làm $f_B$ giảm).

### 3.10 Tái lập và xử lý lỗi

- **Client chung** (`src/llm/client.py`): API tương thích OpenAI; provider chọn theo biến môi trường —
  `DEEPSEEK_API_KEY` (DeepSeek), `OPENAI_API_KEY`, hoặc `DOANTN_LLM_BASE_URL` cho **mô hình mã nguồn mở
  chạy cục bộ qua Ollama** (mặc định `deepseek-coder:6.7b`), phù hợp mục 5.2 của đề cương;
  `DOANTN_MODEL` ghi đè tên model. Vòng bù khoảng trống dùng `temperature = 0.4`, mục đích
  `llm_branch`.
- **Cache:** khóa $= \mathrm{SHA256}(\text{model}\,|\,\text{system}\,|\,\text{prompt}\,|\,\text{temperature})$
  (thêm `|#sample` cho các lần thử lại cùng prompt). `DOANTN_LLM_MODE`: `live` (đọc cache, trượt thì gọi
  API rồi ghi cache), `replay` (chỉ đọc cache; trượt ⇒ ghi prompt vào `pending.jsonl`, trả câu trả
  lời rỗng với cờ `missing`), `off`.
- **Replay thiếu câu trả lời ⇒ dừng mục tiêu đó** (dòng 13 của Thuật toán 9): prompt lượt $k+1$ phụ
  thuộc câu trả lời lượt $k$ (danh sách đã thử), nên không thể sinh đúng prompt sau khi chưa có câu trả
  lời trước.
- **Lỗi API ⇒ dừng cả vòng**, giữ kết quả từng phần; mọi input đã chấm vẫn nằm trong `added_inputs` và
  danh sách lỗi.

### 3.11 Giới hạn

Chất lượng phụ thuộc mô hình LLM và prompt; $M = 8$ cố định trong pipeline (không có biến môi trường);
input không hợp lệ không được báo lại cho LLM (chỉ input hợp lệ mới vào danh sách đã thử; riêng `perf`
ghi lại chương trình sinh ra output không hợp lệ kèm thông báo lỗi); phải có
coverage mới chạy (bài Python không có vòng LLM); số lời gọi tăng tuyến tính theo $K$ nên quét $K$ là
một trục thực nghiệm. Kết quả ([`thuc_nghiem.md`](thuc_nghiem.md) §4.5): $K_{max} = 1, 2, 3$ cho cùng tỷ lệ phát hiện 95,8% và cùng 38,2% mục
tiêu đạt, trong khi số lời gọi tăng 2,3 → 3,3 → 4,4 mỗi lượt; ablation một loại mục tiêu: `branch` 18/24, `boundary`
19/24, `perf` 20/24, `spec` 22/24, đủ bốn loại 23/24.

---

## 4. Độ phủ biên

Mã nguồn: `src/static_analysis/boundary.py`; chạy bản đo ở `sandbox.boundary_events`; tích hợp ở
`orchestrator._run`.

### 4.1 Định nghĩa

**Điểm biên** $p \in \Pi$ là một trong hai loại:

- `rel`: phép so sánh quan hệ $L \mathbin{op} R$, $op \in \{<, \le, >, \ge, ==, \ne\}$, hai toán hạng
  kiểu số học, ít nhất một vế phụ thuộc giá trị lúc chạy;
- `div`: phép chia hoặc lấy dư nguyên $L / R$, $L \% R$, `L /= R`, `L %= R`, với số chia $R$ phụ thuộc
  giá trị lúc chạy.

**Sự kiện** trên một lần chạy:

| Sự kiện | Điều kiện |
|---|---|
| `eval` | Điểm được tính tới (ít nhất một lần) |
| `eq` | `rel` và $L = R$ |
| `near` | `rel`, hai vế không phải `bool`, và $\lvert L - R\rvert = 1$ |
| `zero` | `div` và $R = 0$ (ghi **trước** khi chia) |

Với tập test $T$: $\mathrm{Ev}(T)$ = các điểm có `eval`; $\mathrm{Hit}(T)$ = các điểm thuộc
$\mathrm{Ev}(T)$ có `eq` (với `rel`) hoặc `zero` (với `div`). **Độ phủ biên**:

$$BC(T) = \frac{\lvert \mathrm{Hit}(T)\rvert}{\lvert \mathrm{Ev}(T)\rvert}\times 100\%\quad(\text{không xác định nếu } \mathrm{Ev}(T) = \varnothing),$$

$$NC(T) = \frac{\lvert\{p \in \mathrm{Ev}(T)\cap\Pi_{rel} : \texttt{near}\}\rvert}{\lvert\mathrm{Ev}(T)\cap\Pi_{rel}\rvert}\times 100\%.$$

Mẫu số chỉ tính điểm *được tới*: tới được hay không là việc của độ phủ nhánh; độ phủ biên đo riêng
câu hỏi "khi đã tới, có chạm biên không".

**Trực giác.** Với vị từ $L < R$ trên số nguyên, ranh giới giữa vùng đúng và vùng sai là $L = R$
(điểm ON theo domain testing, White & Cohen 1980), và $\lvert L - R\rvert = 1$ là điểm gần ranh giới
nhất phía bên kia (điểm OFF). Lỗi lệch một kiểu viết `<` thay vì `<=` cho kết quả khác **đúng và chỉ
khi** $L = R$. Với phép chia, giá trị biên của số chia là $0$.

**Bổ đề 4.1 (độ phủ biên là điều kiện cần để giết đột biến lệch một).** Xét điểm `rel` $p$ với toán tử
$op$ và đột biến $p'$ đổi $op$ giữa cặp $\{<, \le\}$ hoặc $\{>, \ge\}$. Nếu không test nào trong $T$
gây sự kiện `eq` tại $p$, thì chương trình gốc và chương trình đột biến cho cùng output trên mọi
$t\in T$ (với chương trình tất định) — tức $T$ không giết được $p'$.

*Chứng minh.* Hai toán tử trong mỗi cặp chỉ khác giá trị khi $L = R$. Quy nạp theo thứ tự các lần
tính $p$ trong một lần chạy $t$: trước lần tính đầu tiên, hai chương trình có cùng trạng thái; tại mỗi
lần tính, $L \ne R$ (không có `eq`) nên hai toán tử cho cùng giá trị, trạng thái tiếp tục trùng nhau.
Vậy toàn bộ thực thi trùng nhau. $\square$

Bổ đề này nối §4 với §8: độ phủ biên của một điểm là điều kiện cần (không đủ) để giết các đột biến ROR
lệch một tại điểm đó.

### 4.2 Ngữ nghĩa của cài đặt đo (source instrumentation)

`instrument(source)` viết lại mã người dùng bằng libclang:

```text
L op R   →  __doantn_bv_rel<id, mã(op)>(L, R)      ▹ trả về L op R, ghi eval / eq / near
L / R    →  L / __doantn_bv_div<id>(R)             ▹ trả về R, ghi eval / zero TRƯỚC khi chia
(tương tự cho %, /=, %=)
```

Các tính chất ngữ nghĩa (đều có kiểm thử trong `tests/test_boundary.py`):

1. **Mỗi toán hạng tính đúng một lần.** $L$, $R$ là đối số của hàm, gắn vào `const A&`, `const B&`; biểu
   thức có hiệu ứng phụ như `i++ < n` giữ nguyên hành vi.
2. **Cùng giá trị trả về.** Kiểu `A`, `B` được suy ra từ chính các biểu thức, và phép so sánh bên trong
   dùng cùng toán tử dựng sẵn, nên chịu cùng các phép chuyển kiểu số học thông thường như mã gốc.
3. **Thứ tự tính toán.** Trong C++17, hai toán hạng của phép so sánh dựng sẵn không có thứ tự tính xác
   định; đối số hàm được tính theo một thứ tự bất định. Với chương trình có hành vi xác định, việc viết
   lại không làm thay đổi kết quả quan sát được.
4. **Giữ đánh giá ngắn mạch.** `&&`, `||`, `?:` không bị viết lại; một phép so sánh ở vế phải của `&&`
   chỉ được tính (và ghi `eval`) khi chương trình gốc cũng tính nó.
5. **Ghi sự kiện bền vững, chi phí thấp.** Mỗi cặp (id, sự kiện) được ghi nối vào file `DOANTN_BV_OUT`
   và `fflush` **ở lần đầu** xảy ra (mảng `__doantn_bv_seen`); các lần sau chỉ tốn một phép tra mảng.
   Nhờ vậy chương trình crash (kể cả do chính phép chia cho 0), abort hay bị kill vì quá giờ vẫn không
   mất sự kiện đã xảy ra, và vòng lặp nóng không bị chậm đáng kể vì ghi file.
6. **Giữ số dòng.** Phần khai báo hàm đo đứng trước chỉ thị `#line 1 "user.cpp"`, nên số dòng của mã
   người dùng không đổi; lỗi biên dịch của bản đo trỏ đúng dòng mã gốc.
7. **Chỉ để đo.** Bản đo biên dịch như bản contest (`g++ -O2`) và *không bao giờ* dùng để chấm. Test
   đã TLE ở bản contest chạy bản đo với TL contest (2 s — sự kiện của vòng lặp nóng đã được ghi sớm),
   test khác với TL nới 6 s.
8. **Tự sửa khi không biên dịch được.** Một số ngữ cảnh hằng không nhận diện được trước (ví dụ đối số
   template trong biểu thức) làm bản đo lỗi biên dịch; `build()` bỏ các điểm trên dòng lỗi rồi biên dịch
   lại, tối đa 3 lần thử lại; vẫn lỗi thì tắt độ phủ biên và ghi lý do (`note`).

Điểm được đánh `id` theo vị trí xuất hiện (vị trí bắt đầu tăng dần, biểu thức ngoài trước biểu thức
trong); các lần chèn văn bản được sắp xếp sao cho biểu thức lồng nhau được bọc đúng thứ tự.

### 4.3 Ngữ cảnh bị bỏ qua và lý do

| Bỏ qua | Lý do |
|---|---|
| Biểu thức sinh từ macro (theo vùng mở rộng macro của libclang); dòng tiền xử lý | Văn bản của biểu thức không tồn tại tại vị trí đó trong file — không viết lại an toàn được |
| Ngữ cảnh hằng: hàm/biến `constexpr`/`consteval`, biến `const` ở phạm vi namespace/lớp, `static_assert`, nhãn `case`, điều kiện `if constexpr`, `enum`, `typedef`/`using`, tham số template, field, phần kiểu và kích thước mảng của khai báo | Lời gọi hàm đo không phải biểu thức hằng ⇒ mã không biên dịch; và không có lần tính lúc chạy để quan sát |
| So sánh mà hai vế đều là hằng | Giá trị không bao giờ đổi — "biên" vô nghĩa |
| Phép chia có số chia hằng | Biết tĩnh là khác 0 (hoặc luôn bằng 0) |
| Toán hạng không phải kiểu số học (con trỏ, `enum`, lớp có toán tử chuyển kiểu như `vector<bool>::reference`) | Không có khái niệm biên số học; bọc lớp làm đổi phân giải nạp chồng |

### 4.4 Đo tích lũy

```text
THUẬT TOÁN 10 — Tracker                                  boundary.Tracker
add(inputs):  new ← các input (theo strip) chưa từng chạy; chạy bản đo trên new;
              hits[id] ← hits[id] ∪ {sự kiện đọc được}
achieved(p):  (p.kind = rel ∧ eq ∈ hits[p]) ∨ (p.kind = div ∧ zero ∈ hits[p])
targets():    [p ∈ Π theo thứ tự id | eval ∈ hits[p] ∧ ¬achieved(p)]
summary():    evaluated = |Ev|, eq_hit = |Hit|, percent = BC, near_percent = NC
```

Mỗi input chạy bản đo **đúng một lần** ⇒ chi phí $O(\lvert T\rvert\cdot T_{bv})$ cho toàn pipeline. Độ
phủ biên được đo cho **mọi** cấu hình, kể cả khi tắt LLM: ngay sau suite thuật toán
(`result["boundary"]["percent_before"]`) và ở cuối (`percent_after`, `near_percent`).
Thực nghiệm ([`thuc_nghiem.md`](thuc_nghiem.md) §4.3, 19 bài đo được): độ phủ biên sau suite → cuối là 84,3% → 94,0% với TL-all (T giữ 84,3%) và
85,5 ± 4,5% → 94,0% với RL-all (R giữ 85,5%).

### 4.5 Giới hạn

1. **Điều kiện cần, chưa đủ.** Ví dụ ghi trong `experiments/README.md` với benchmark p012: điều kiện
   `a[pos - 1] > a[pos]` lẽ ra phải là `>=`; suite thuật toán đã làm hai vế bằng nhau ở cả 4 điểm biên
   của chương trình mà không lộ lỗi — lỗi chỉ lộ khi hai vế bằng nhau *sau ít nhất một vòng lặp* (ví
   dụ dãy `3 2 2 1`). Tiêu chí "chạm biên ít nhất một lần" không phân biệt ngữ cảnh chạm biên.
2. Tỷ lệ $BC$ không đơn điệu theo tập test (§3.9, mục 4).
3. Chỉ đo kiểu số học; với số thực, "bằng nhau" và "$\lvert L-R\rvert = 1$" ít ý nghĩa.
4. Biểu thức trong macro không được đo (mã nhiều macro kiểu `rep(i, 0, n)` mất điểm biên của vòng lặp).
5. Chỉ ghi lần đầu xảy ra, không đếm số lần; điều kiện phức hợp được đo theo từng phép so sánh nguyên tử.

---

## 5. Phát hiện lỗi hai lớp

Mã nguồn: `src/sandbox/runner.py`, `docker/entrypoint.sh`, `docker/Dockerfile`,
`src/localize/sanitizer.py`, `src/oracle/differential.py`, `src/oracle/icpc_verdict.py`,
`src/solver/brute.py`, `src/orchestrator.py`.

### 5.1 Hai bản biên dịch và sandbox

| Bản build | Lệnh (trong container) | Vai trò |
|---|---|---|
| Contest (`.bin`) | `g++ -O2 -std=gnu++17 -pipe` | **Quyết định verdict**: stdout, mã thoát, TLE (TL 2 s); CE |
| Sanitizer + coverage (`.asan`) | `clang++ -O1 -g -std=c++17 -pipe -fsanitize=address,undefined -fno-sanitize-recover=undefined -fno-omit-frame-pointer -fprofile-instr-generate -fcoverage-mapping` | Báo cáo ASan/UBSan có file:dòng; profile llvm-cov (nhánh, dòng); TL nới 6 s |
| Chỉ coverage (`.cov`, khi `DOANTN_ASAN=0`) | `clang++ -O1 -g -std=c++17 -pipe` + cờ coverage | Tắt lớp 1, vẫn đo độ phủ |
| Đo biên (`user_bv.bin`) | Như bản contest | Chỉ đo độ phủ biên (§4) |

**Sandbox Docker** (`runner._start_session`): một container mỗi phiên với `--network=none`,
`--memory=512m` (`DOANTN_MEMORY`), `--cpus=1`, `--pids-limit=128`, `--cap-drop ALL`,
`no-new-privileges`, `/tmp` là tmpfs `noexec`. Biên dịch chạy bằng uid của máy chủ; bài nộp và code LLM viết chạy
bằng nobody, chỉ ghi được `/work/out` (`docs/kien_truc.md` mục 8.4). Mỗi lần chạy dùng `timeout -k 1 <TL>`: quá giờ ⇒ mã 124
⇒ TLE, còn chạy sau 1 s thì bị KILL. `ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:halt_on_error=0`,
`UBSAN_OPTIONS=print_stacktrace=1`. Nhiều test chạy trong một `docker exec` (`batch-run`) với TL riêng
từng test.

**Vì sao hai bản.** (1) Verdict phải giống ban giám khảo thật (Codeforces chấm bằng `g++ -O2`); bản có
sanitizer chậm hơn đáng kể (ghi chú trong mã ước khoảng 2–3 lần) và có khung stack lớn hơn (vùng đệm
redzone), nên chấm bằng nó sẽ sinh TLE oan và tràn stack oan. (2) Sanitizer cho vị trí lỗi chính xác —
nền tảng của "định danh dòng lỗi". (3) Đo coverage cần instrumentation của clang.

```text
THUẬT TOÁN 11 — Gộp(fast, san)                          orchestrator._merge_builds
1  out ← fast                                    ▹ stdout, mã thoát, TLE luôn theo bản contest
2  (bản san chỉ được chạy khi fast không quá TL)
3  nếu san quá TL nới: trả về out                ▹ chậm do instrument ≠ TLE
4  nếu san có báo cáo sanitizer:
5      nếu loại = stack-overflow và fast thoát 0: bỏ báo cáo     ▹ lỗi của công cụ, không của bài nộp
6      ngược lại: out.report ← báo cáo; out.sanitizer ← PhânTích(báo cáo)
7  ngược lại nếu cả hai thoát 0 mà stdout khác nhau:
8      out.compiler_dependent ← đúng             ▹ thứ tự tính tham số, UB không bị bắt…; vẫn chấm theo g++
9  trả về out
```

### 5.2 Lớp 1: sanitizer

AddressSanitizer (Serebryany và cs., 2012) ánh xạ mỗi 8 byte bộ nhớ ứng dụng vào 1 byte *bộ nhớ bóng*
và đặt vùng đệm độc (redzone) quanh mỗi đối tượng; mọi lệnh đọc/ghi được kiểm tra qua bộ nhớ bóng, nên
phát hiện tràn bộ đệm heap/stack/toàn cục, dùng sau khi giải phóng, giải phóng hai lần… ngay tại lệnh
vi phạm. UndefinedBehaviorSanitizer chèn kiểm tra cho tràn số có dấu, chia cho 0, dịch bit sai, con trỏ
null, chỉ số ngoài biên của mảng có kích thước biết tĩnh, thiếu `return`… (tài liệu Clang). Cờ
`-fno-sanitize-recover=undefined` làm chương trình dừng ở lỗi UB đầu tiên.

**Phân tích báo cáo** (`parse_sanitizer_report`): lấy báo cáo đầu tiên trong stderr. ASan: loại lỗi
lấy từ dòng `SUMMARY: AddressSanitizer: <loại>`; UBSan: dòng `file:dòng:cột: runtime error: <thông
điệp>`, 12 mẫu thông điệp được ánh xạ vào 9 loại (`signed-integer-overflow`, `division-by-zero`,
`out-of-bounds-index`, `invalid-shift`, `null-pointer`, `missing-return`, `invalid-value`,
`pointer-overflow`, `float-cast-overflow`), còn lại là `undefined-behavior`. **Vị trí:** vị trí UBSan
nếu nằm trong file người dùng; nếu không (lỗi nổ bên trong `<vector>`), lấy khung stack đầu tiên thuộc
file người dùng — tức dòng người dùng đã gọi `operator[]`. Lưu tối đa 10 khung của file người dùng.

### 5.3 Lớp 2: kiểm thử vi sai với oracle

**Định nghĩa.** Với oracle $O$ (giả định đúng), test $x$ lộ lỗi logic khi
$\mathrm{norm}(P(x)) \ne \mathrm{norm}(O(x))$, trong đó `norm` đổi CRLF thành LF, bỏ khoảng trắng cuối
mỗi dòng và bỏ dòng trống đầu/cuối (`differential.normalize`). Đề có nhiều đáp án đúng: nếu có
*checker* (special judge) đã kiểm chứng trên sample, một kết quả lệch được hỏi lại checker trước khi
kết luận WA.

**Hai chế độ oracle** (`DOANTN_ORACLE`):

| Chế độ | Nguồn | Kiểm chứng | Áp dụng cho |
|---|---|---|---|
| `reference` | Bản cài đặt tham chiếu (`reference.cpp` của benchmark, hoặc mã tham chiếu nhập ở UI) | Biên dịch `g++ -O2`, phải khớp **mọi** sample; không đạt ⇒ quay về `auto` | Mọi test, kể cả test lớn (đủ nhanh) |
| `auto` (mặc định) | Brute-force do LLM viết từ đề | Mỗi lần thử (tối đa 3, C++; dự phòng Python) phải biên dịch được và khớp mọi sample; sinh bản thứ hai độc lập để đối chiếu chéo trên tối đa 5 test nhỏ (lệch ⇒ ghi "độ tin cậy thấp") | Chỉ test nhỏ (`is_small_input`) |

Sample luôn dùng output chính thức của đề (ưu tiên hơn oracle). Không có oracle đã kiểm chứng ⇒ test
sinh ra không có Expected ⇒ `no_expected` (JE), **không bao giờ** AC giả. Chế độ `auto` không đọc
`reference.cpp`: pipeline không nhìn đáp án.

**Xác nhận trước khi báo lỗi.** Một test bị phân loại sai khác oracle được chạy lại cả bài nộp lẫn
oracle rồi phân loại lại; nếu lần sau là `ok` thì coi là đạt (lọc dương tính giả do chập chờn). Sau đó
mới thu nhỏ (Thuật toán 5). Khi suite nhỏ được chạy theo lô trong Docker, bước xác nhận + thu nhỏ chỉ
áp dụng cho các lỗi đầu tiên (đến khi danh sách lỗi có 3 mục) để giới hạn chi phí; lỗi sau đó được ghi
nguyên input.

**Test lớn.** Với oracle `auto`, test lớn chỉ được kiểm crash/TLE/sanitizer: chạy sạch ⇒
`runtime_ok_unchecked` (không vào mẫu số pass rate, không phải AC). Với oracle `reference`, test lớn
cũng được so sánh nên bắt được WA chỉ lộ ở kích thước lớn.

### 5.4 Thứ tự phân loại một test

`differential.classify_failure` (kèm bước checker ở `orchestrator._classify`):

```mermaid
flowchart TD
  A{"Bản contest quá TL?"} -- "có" --> TLE["tle → TLE"]
  A -- "không" --> B{"Có báo cáo sanitizer?"}
  B -- "có" --> C{"Chỉ UBSan runtime error, không phải tràn chỉ số mảng?"}
  C -- "có" --> UB["undefined_behavior → RE"]
  C -- "không" --> MEM["memory_error → RE"]
  B -- "không" --> D{"Mã thoát khác 0?"}
  D -- "có" --> RE["runtime_error → RE"]
  D -- "không" --> E{"Có Expected?"}
  E -- "không" --> JE["no_expected → JE"]
  E -- "có" --> F{"Khớp sau chuẩn hóa?"}
  F -- "có" --> OK["ok → AC"]
  F -- "không" --> G{"Có checker đã kiểm chứng và checker chấp nhận?"}
  G -- "có" --> OK
  G -- "không" --> WA["logic_mismatch → WA"]
```

**Vì sao thứ tự này.** TLE đứng đầu vì output bị cắt ngang, không so được. Báo cáo sanitizer đứng trước
so sánh output vì chương trình có lỗi bộ nhớ vẫn có thể in ra output "trông đúng" — nguyên nhân gốc là
lỗi bộ nhớ. UBSan báo chỉ số ngoài biên (`out of bounds for type`) được xếp vào `memory_error` vì về bản
chất là truy cập vượt mảng, chỉ là UBSan bắt trước ASan. Không có Expected ⇒ JE chứ không AC, tránh
tình trạng "đề nào cũng đúng".

### 5.5 Verdict tổng

| Loại (`kind`) | Verdict |
|---|---|
| `compile_error` | CE |
| `memory_error`, `undefined_behavior`, `runtime_error` | RE |
| `tle` | TLE |
| `logic_mismatch` | WA |
| `no_expected` | JE |
| `ok` | AC |

Độ ưu tiên (`icpc_verdict._PRIORITY`): CE 100 > MLE 80 > RE 70 > TLE 60 > WA 50 > JE 45 > PARTIAL 40 >
AC 0. Verdict tổng (`aggregate_verdict`): có lỗi biên dịch ⇒ CE; ngược lại lấy verdict ưu tiên cao nhất
trên các test fail và danh sách lỗi; nếu kết quả là WA mà có cả test đạt lẫn test sai ⇒ PARTIAL.

**Vì sao JE xếp dưới mọi lỗi đã xác nhận.** RE/TLE không cần oracle; WA đã được oracle xác nhận. Thiếu
Expected ở một test *khác* không được che các lỗi chắc chắn đó; JE chỉ là verdict khi không có lỗi xác
nhận nào.

*Ghi chú:* MLE có trong bảng ưu tiên nhưng bộ phân loại hiện **không** sinh loại `mle` riêng. Trong
sandbox Docker (giới hạn 512 MB), tiến trình vượt bộ nhớ bị dừng với mã thoát khác 0 (hoặc ASan báo lỗi
cấp phát) và được xếp vào RE; chạy cục bộ không qua Docker thì không có giới hạn bộ nhớ.

**Báo cáo lỗi.** Danh sách lỗi giữ tối đa 5 lỗi khác input, lỗi thật (WA/RE/TLE/sanitizer) đứng trước
test chỉ thiếu Expected. Mỗi lỗi gồm: input (đã thu nhỏ nếu có), loại, output của bài nộp, Expected,
thông tin sanitizer, dòng lỗi và nguồn kết luận (`line_source` ∈ {`sanitizer`, `sbfl`, `profile`},
§6.4) — đây là "testcase chứng minh" cùng "định danh dòng lỗi" của đề cương, xuất ra JSON và Markdown
(`src/report/reporter.py`).

**Độ trễ phát hiện** (phục vụ mục 5.1 của đề cương): mỗi test khi được phân loại *lần đầu* được ghi
`(giai đoạn, loại, giây kể từ đầu pipeline)`; `first_bug` là bản ghi lỗi đầu tiên (giai đoạn: `sample`,
`small`, `large`, `llm_<loại>`), `tests_executed_before` là số test đã chấm trước nó, và
`first_bug_by_kind` ghi lần đầu của từng loại lỗi. Trung vị số test trước lỗi đầu tiên: R 4,6 ± 2,1; T 8,5; TL-all
14,0; RL-all 13,0 ± 2,3. Với 18 lỗi T và TL-all cùng phát hiện, số test trùng nhau ở cả 18 bài; trung vị tăng vì 5 lỗi
chỉ TL phát hiện nằm ở cuối hàng đợi ([`thuc_nghiem.md`](thuc_nghiem.md) §4.6).

### 5.6 Giới hạn

Kết luận WA dựa trên giả định oracle đúng — oracle `auto` chỉ được kiểm chứng trên sample và đối chiếu
chéo trên vài test nhỏ, nên vẫn có thể sai; sanitizer chỉ bắt lỗi trên đường thực thi đã chạy và trong
phạm vi các kiểm tra được bật; một số UB không bị bắt có thể làm `g++` và `clang` cho kết quả khác nhau
(được gắn cờ `compiler_dependent` nhưng không tự động là lỗi); phát hiện TLE nhạy với tải CPU của máy;
so sánh output theo dòng (không theo token), nên khác biệt khoảng trắng *giữa* các token bị tính là
khác.

---

## 6. Định vị lỗi

Mã nguồn: `src/localize/sbfl.py`, `src/localize/sanitizer.py`, `orchestrator._profile_tle`,
`scripts/exp_worker.py` (chỉ số đánh giá).

### 6.1 Phổ thực thi

Khi có test sai hoặc có báo cáo sanitizer, pipeline đo **coverage dòng của từng test** trên bản
sanitizer/coverage (`sandbox.line_coverage_per_test`, mỗi test một profile riêng, không lẫn profile tích
lũy). Tập test: tối đa `SBFL_MAX_TESTS = 60`, ưu tiên test sai trước; bỏ test TLE (bị kill nên không có
profile), bỏ test `no_expected` (không biết đúng sai), bỏ test có coverage rỗng (crash trước khi ghi
profile — thiếu dữ liệu chứ không phải "không chạy dòng nào").

Với mỗi dòng thực thi được $s$:

| Ký hiệu | Ý nghĩa |
|---|---|
| $e_f(s)$ | Số test **sai** chạy qua $s$ |
| $e_p(s)$ | Số test **đạt** chạy qua $s$ |
| $n_f(s)$ | Số test sai **không** chạy qua $s$ |
| $n_p(s)$ | Số test đạt không chạy qua $s$ |

### 6.2 Công thức nghi ngờ

Ba công thức dưới đây được trình bày theo tổng quan của Wong và cs. (2016).

Ochiai (Abreu và cs., 2007):

$$\text{Ochiai}(s) = \frac{e_f}{\sqrt{(e_f + n_f)(e_f + e_p)}}$$

Tarantula (Jones & Harrold, 2005):

$$\text{Tarantula}(s) = \frac{\dfrac{e_f}{e_f+n_f}}{\dfrac{e_f}{e_f+n_f} + \dfrac{e_p}{e_p+n_p}}$$

DStar với $* = 2$ (Wong và cs., 2014):

$$\text{DStar}(s) = \frac{e_f^{\,2}}{e_p + n_f}$$

Mẫu số bằng 0 ⇒ điểm 0; riêng DStar khi $e_p + n_f = 0$ và $e_f > 0$ (dòng được *mọi* test sai và
*không* test đạt nào chạy qua) ⇒ $+\infty$.

**Trực giác.** Ochiai là độ tương tự cosin giữa vectơ "test nào chạy qua $s$" và vectơ "test nào sai":
$\lvert A\cap F\rvert/\sqrt{\lvert A\rvert\,\lvert F\rvert}$ với $A$ = test chạy qua $s$, $F$ = test sai.
Tarantula so tỷ lệ test sai chạy qua $s$ với tỷ lệ test đạt chạy qua $s$. DStar khuếch đại $e_f$ và phạt
cả $e_p$ lẫn $n_f$.

**Ví dụ tính tay** (fixture `SbflMathTests` của `tests/test_localize.py`: test 1, 2 sai; 3, 4 đạt; test 5
sai nhưng coverage rỗng nên bị bỏ):

| Dòng | $(e_f, e_p, n_f, n_p)$ | Ochiai | Tarantula | DStar |
|---|---|---|---|---|
| 1 | (2, 2, 0, 0) | $2/\sqrt{8} \approx 0{,}707$ | 0,5 | 2 |
| 2 | (2, 0, 0, 2) | 1 | 1 | $+\infty$ |
| 3 | (1, 1, 1, 1) | 0,5 | 0,5 | 0,5 |
| 4 | (0, 2, 2, 0) | 0 | 0 | 0 |

**Pipeline dùng Ochiai** (`localize`); Tarantula và DStar được cài đặt và kiểm thử để so sánh, không
dùng để kết luận. Lý do chọn Ochiai: Abreu và cs. (2007) báo cáo Ochiai chính xác hơn Tarantula trong
đánh giá của họ, và Ochiai không có trường hợp vô cực như DStar.

### 6.3 Phá hòa

Phổ mức dòng thường cho cả một nhóm dòng cùng điểm (mọi dòng trên một đường thẳng có cùng
$e_f, e_p$), và thứ tự trong nhóm hòa quyết định hạng thực tế người sửa phải xem (Xu và cs., 2011).
`rank_lines` sắp xếp theo khóa

$$\big(-\text{score},\ \ [s \notin \mathcal{P}],\ \ e_f + e_p,\ \ [s \in \mathcal{H}],\ \ s\big),$$

với $\mathcal{P}$ là tập dòng vị từ, $\mathcal{H}$ là tập dòng mở hàm và $[\cdot]$ nhận giá trị 0/1 (0 xếp
trước), tức trong cùng điểm: (1) dòng **vị từ** (dòng có điểm rẽ nhánh theo libclang: `if/while/for/do/switch/
case/?:`, `&&`, `||`; dự phòng regex) trước, vì lỗi logic hay nằm ở vị từ (ý tưởng gỡ lỗi thống kê theo vị từ, Liblit và
cs., 2005; chuyển nhánh vị từ, Zhang và cs., 2006); (2) dòng **ít test chạy qua hơn** trước — chứng cứ
đặc hiệu hơn; (3) dòng **mở hàm** (`int main() {`) sau cùng — llvm-cov chỉ ghi "hàm được gọi" nên dòng
này luôn hòa với câu lệnh đầu thân hàm mà không mang thêm thông tin; (4) số dòng tăng dần. Ở ví dụ trên
với Tarantula (không khai báo dòng vị từ), dòng 1 và 3 cùng 0,5; dòng 3 ($e_f + e_p = 2$) đứng trước
dòng 1 ($= 4$).

Phá hòa chỉ là heuristic: kết quả luôn kèm kích thước nhóm hòa (`tie_size`, `tied_lines`), và các chỉ
số đánh giá (§6.5) tính trường hợp xấu nhất của nhóm hòa nên **không** hưởng lợi từ phá hòa.

### 6.4 Kết luận dòng

- **Dòng kết luận** của `localize`: vị trí sanitizer nếu có (chỗ crash chính xác); nếu không, dòng
  Ochiai cao nhất sau phá hòa với điểm $> 0$; nếu không có, `none`.
- **Dòng cho từng lỗi trong báo cáo:** lỗi có báo cáo sanitizer ⇒ dòng sanitizer
  (`line_source = sanitizer`); lỗi khác (trừ TLE và thiếu Expected) ⇒ dòng Ochiai cao nhất
  (`sbfl`); TLE ⇒ dòng nóng nhất (`profile`, §6.6) vì test TLE không có phổ.

### 6.5 Chỉ số đánh giá: hạng, EXAM, hit@k

Gọi $s^*$ là điểm cao nhất trong các dòng lỗi thật (`bug_lines` của `bug.yaml`), $A$ = số dòng có điểm
$> s^*$, $C$ = số dòng **không** lỗi có điểm $= s^*$:

$$\text{rank}_{best} = A + 1,\qquad \text{rank}_{worst} = A + C + 1,$$

$$\text{EXAM} = \frac{\text{rank}_{worst}}{N},\qquad \text{hit@}k = [\text{rank} \le k],\ k\in\{1, 3, 5\}.$$

EXAM là tỷ lệ mã phải xem trước khi gặp dòng lỗi (càng nhỏ càng tốt). Trong `sbfl.exam_score`, $N$ là
tham số tổng số dòng; trong thực nghiệm (`exp_worker`), $N$ = số dòng thực thi có trong xếp hạng đầy đủ.
Dòng lỗi không được xếp hạng ⇒ EXAM = 1; trong thực nghiệm, khi $s^* = 0$ (không test sai nào chạy qua
dòng lỗi) thì không tính hạng (pipeline cũng không kết luận dòng điểm 0). Hit@k được báo cả theo hạng tốt
nhất và xấu nhất. **Vì sao báo trường hợp xấu nhất:** nhóm hòa lớn làm hiệu quả *biểu kiến* bị thổi phồng
nếu giả định dòng lỗi luôn được xem đầu tiên (Xu và cs., 2011).
Thực nghiệm xác nhận lo ngại này ([`thuc_nghiem.md`](thuc_nghiem.md) §4.7): hit@1 của SBFL là 90,9% (T) và 71,4% (TL-all) ở trường hợp tốt nhất
nhưng 0% ở trường hợp xấu nhất với mọi cấu hình; hit@5 xấu nhất 27,3% và 21,4%; EXAM xấu nhất 0,573 và 0,656. Dòng
sanitizer đúng ở 100% lượt có báo cáo.

### 6.6 Định vị TLE bằng dòng nóng

Test quá giờ bị kill nên không ghi profile — không có phổ SBFL. Thay vào đó:

```text
THUẬT TOÁN 12 — DòngNóng(x_TLE)                        orchestrator._profile_tle
1  cur ← x_TLE
2  dãy ← [cur]; lặp tới khi dãy có 20 input:
3      cands ← trong 6 ứng viên đầu tiên của N(cur) (§1.7), giữ ứng viên ngắn hơn cur và hợp lệ
4      nếu cands rỗng: thoát vòng
5      cur ← ứng viên có độ dài gần |cur|/2 nhất, thêm vào dãy     ▹ bỏ nửa test con / nửa mảng
6  cur ← input đầu tiên của dãy mà bản contest chạy xong trong TLE_PROBE_S = 0,5 s (tìm nhị phân)
   (cả dãy đều chậm: trả về None)
7  hits ← coverage dòng của cur trên bản coverage (TL 6 s)
8  trả về dòng có số lần chạy lớn nhất (hòa: dòng nhỏ hơn) + 5 dòng nóng nhất
```

**Vì sao thu nhỏ còn khoảng một nửa.** Bỏ nửa số test con hoặc nửa mảng giữ nguyên *dạng* giá trị gây
chậm (mảng tăng dần vẫn tăng dần) trong khi giảm thời gian chạy, để profile ghi được trước khi hết giờ.

**Vì sao 20 bước.** Mỗi bước chỉ bỏ khoảng một nửa input, nên input TLE lớn cần nhiều bước mới chạy kịp 0,5 s; hết bước
mà vẫn chậm thì không có dòng nào được báo. Với giới hạn cũ 10 bước, p021 ($10^4$ test cùng giá trị $2^{46}$, khoảng
$1{,}5\cdot 10^5$ ký tự, mỗi test khoảng $8{,}4\cdot 10^6$ vòng lặp) không có dòng ở cả 9 lượt ngay từ lần chạy đầu; khi
chạy lại trên container chậm hơn, p019 ($10^5$ số, khoảng $10^6$ ký tự, cần 11–12 lần chia đôi) cũng chỉ còn dòng ở 3/18
lượt. Với 20 bước, p019 báo dòng 6 ở 18/18 lượt và p021 báo dòng 8 ở 9/9 lượt ([`thuc_nghiem.md`](thuc_nghiem.md) §4.7).

**Độ phức tạp.** $\le 20$ input, mỗi input $\le 6$ lần validator; tìm nhị phân cần $\le 5$ lần chạy $\le 0{,}5$ s; cộng
một lần chạy có profile. Bản trước thử lần lượt từ input dài nhất: p019 chạy 10 lần, bước này mất 6,5 giây; tìm nhị phân
còn 4 lần, 3,0 giây (đo 28/12/2026). Tìm nhị phân dựa vào việc input ngắn hơn chạy nhanh hơn; hai cách báo cùng một dòng
trên cả 24 bài.

**Giới hạn.** Dòng nóng là nơi *tốn* thời gian (thường là vòng lặp trong cùng), có thể khác nơi *gây ra*
nó (ví dụ lời gọi lặp lại một hàm đắt); thu nhỏ có thể làm đổi đường đi chậm; không thu nhỏ được thì
không có kết luận dòng.

### 6.7 Giới hạn chung của SBFL

Giả định một lỗi; dòng mà mọi test đều chạy qua (ví dụ điều kiện vòng lặp chính) không phân biệt được;
ít test sai thì phổ nghèo; *đúng ngẫu nhiên* (test chạy qua dòng sai mà output vẫn đúng) làm tăng $e_p$
của dòng lỗi; độ mịn là dòng nên nhiều câu lệnh trên một dòng bị gộp.

---

## 7. Ước lượng độ phức tạp thực nghiệm

Mã nguồn: `src/static_analysis/complexity.py` (`make_sized_input`, `estimate`, `predict`),
`orchestrator._estimate_complexity`.

**Trực giác.** Nếu $t(n) \approx t_0 + c\cdot n^k$ thì sau khi trừ chi phí cố định $t_0$ (khởi động tiến
trình, đọc input),

$$\log\big(t(n) - t_0\big) = k\log n + \log c,$$

tức một đường thẳng trên thang log–log với độ dốc $k$ xấp xỉ bậc đa thức. Ý tưởng đo độ phức tạp bằng
thực nghiệm theo kích thước input có trong Goldsmith, Aiken & Wilkerson (2007).

```text
THUẬT TOÁN 13 — ĐộPhứcTạpThựcNghiệm(P, S)
1  var ← biến kích thước: int tên n → chuỗi đầu tiên (độ dài) → int đầu tiên; không có ⇒ bỏ qua
2  sizes ← lo, 4·lo, 16·lo, … (< hi), rồi hi          ▹ lo = max(min, 1), hi = max của đề
3  với mỗi size tăng dần:
4      nếu đã có lần chạy > 1 s hoặc quá TL, hoặc tổng thời gian đo > 3 s: bỏ size này
5      x ← make_sized_input(S, size)                 ▹ hợp lệ; bài nhiều test: Σn = size, chia đều
6      t(size) ← min của 3 lần chạy bản contest       ▹ gặp quá TL: ghi điểm timed_out, dừng
7  t0 ← thời gian ở kích thước nhỏ nhất (baseline)
8  fit ← {(log n, log(t − t0)) | điểm sau điểm đầu, t − t0 ≥ 2 ms}
9  nếu |fit| ≥ 2: k ← độ dốc bình phương tối thiểu; R² ; nhãn ← Nhãn(k)
   ngược lại: không gán nhãn (≥ 3 điểm mà không điểm nào vượt ngưỡng: ghi chú "không phân biệt được bậc")
10 dự đoán tại hi (predict) với TL = 2 s
```

**Bình phương tối thiểu** (`_least_squares`) với $x = \log n$, $y = \log(t - t_0)$:

$$\hat k = \frac{\sum (x_i - \bar x)(y_i - \bar y)}{\sum (x_i - \bar x)^2},\qquad R^2 = 1 - \frac{\sum\big(y_i - \bar y - \hat k (x_i - \bar x)\big)^2}{\sum (y_i - \bar y)^2}.$$

**Nhãn theo $k$:**

| $k$ | Nhãn | Giá trị lý thuyết |
|---|---|---|
| $< 0{,}15$ | O(1) | 0 |
| $[0{,}15;\ 0{,}6)$ | O(log n) | nhỏ, phụ thuộc khoảng đo |
| $[0{,}6;\ 1{,}08)$ | O(n) | 1 |
| $[1{,}08;\ 1{,}5)$ | O(n log n) | $1 + 1/\ln n$ |
| $[1{,}5;\ 2{,}5)$ | O(n²) | 2 |
| $[2{,}5;\ 3{,}5)$ | O(n³) | 3 |
| $\ge 3{,}5$ | O(2^n)? | siêu đa thức ("?" vì suy từ vài điểm) |

Độ dốc lý thuyết của $n\log n$ là $\frac{d\log(n\ln n)}{d\log n} = 1 + \frac{1}{\ln n}$, nên ngưỡng 1,08 nằm
giữa O(n) và O(n log n).

**Dự đoán** (`predict`): với điểm đo lớn nhất $(n_{last}, t_{last})$,

$$\hat t(n_{max}) = t_0 + (t_{last} - t_0)\Big(\frac{n_{max}}{n_{last}}\Big)^{k},$$

nhãn O(2^n)? thì nhân đôi mỗi khi $n$ tăng 1 (số lần nhân đôi chặn ở 60 để kết quả hữu hạn). Kết luận
`tle_risk` nếu có điểm đo đã quá giờ hoặc $\hat t > TL$; không có điểm đo ⇒ `unknown`.

**Vì sao các lựa chọn này.**
(1) *Trừ baseline:* ở kích thước nhỏ, chi phí khởi động chiếm ưu thế; không trừ thì độ dốc bị kéo về 0
(O(n) trông như O(1)). (2) *Lấy min của 3 lần đo:* nhiễu hệ điều hành chỉ *cộng thêm* thời gian, nên
min là ước lượng bền. (3) *Ngưỡng 2 ms:* dưới độ phân giải đồng hồ và nhiễu thì $\log(t - t_0)$ vô nghĩa.
(4) *Kích thước tăng $\times 4$ và ngân sách 1 s / 3 s:* đủ điểm trên thang log trong khi giữ tổng thời
gian đo dưới khoảng 4 s. (5) *Dự đoán dùng chính độ dốc đo được* chứ không dùng nhãn, nên nhãn sai
không làm sai dự đoán thời gian.

**Độ phức tạp.** Tối đa $3\lvert\text{sizes}\rvert$ lần chạy, $\lvert\text{sizes}\rvert = O(\log_4(hi/lo))$,
bị chặn thêm bởi ngân sách thời gian.

**Giới hạn.** O(n) và O(n log n) chỉ lệch $1/\ln n$ nên dễ nhầm khi máy nhiễu; O(log n) khó tách khỏi
O(1); hằng số lớn hoặc hành vi phụ thuộc giá trị (không chỉ kích thước) làm sai mô hình; input ngẫu nhiên
không phải trường hợp xấu nhất; khi không khớp được độ dốc (chỉ một điểm vượt ngưỡng) thì dự đoán bằng
thời gian của điểm cuối, không ngoại suy — có thể đánh giá thấp nguy cơ TLE.

---

## 8. Kiểm thử đột biến trong thực nghiệm

Mã nguồn: `scripts/mutate.py`, `scripts/mutation_experiment.py`. Phần này **không** thuộc pipeline
chấm mà là công cụ đo chất lượng suite trong thực nghiệm.

**Trực giác.** Kiểm thử đột biến (DeMillo, Lipton & Sayward, 1978; tổng quan Jia & Harman, 2011) đo
khả năng phát hiện lỗi của một bộ test bằng cách cài các lỗi nhỏ nhân tạo (*mutant*) vào chương trình
đúng và đếm số mutant bị bộ test "giết". Andrews, Briand & Labiche (2005) cho thấy mutant là đại diện
hợp lý cho lỗi thật trong thực nghiệm kiểm thử.

### 8.1 Toán tử đột biến

Mỗi mutant là đúng **một** thay đổi trên token của `reference.cpp` (bỏ qua chuỗi, ký tự, chú thích, dòng
tiền xử lý):

| Toán tử | Phép biến đổi | Ví dụ |
|---|---|---|
| ROR | Đổi toán tử so sánh trong `< <= > >= == !=` (bỏ qua ngoặc template `vector<int>`) | `i < n` → `i <= n` |
| AOR | Đổi toán tử số học hai ngôi trong `+ - * / %` (bỏ qua dấu một ngôi `-x`, `*it`) | `a + b` → `a - b` |
| COR | `&&` ↔ `\|\|` | `a > 0 && b > 0` → `a > 0 \|\| b > 0` |
| UOI | Phủ định điều kiện `if`/`while` | `if (c)` → `if (!(c))` |
| CRP | Hằng số nguyên thập phân $\pm 1$ (bỏ qua kích thước mảng trong khai báo) | `x % 2` → `x % 3` |
| SDL | Bỏ lớp bọc `max`/`min`/`std::max`/`std::min`, giữ một đối số | `max(a, b)` → `(a)` |

Tên viết tắt theo quy ước thường gặp trong tài liệu đột biến, nhưng ngữ nghĩa là đúng như bảng trên;
lưu ý UOI ở đây là phủ định điều kiện, và SDL là dạng *hẹp* (chỉ xóa lời gọi `max`/`min`), không phải
xóa câu lệnh tổng quát.

### 8.2 Quy trình

1. Sinh mọi mutant một-thay-đổi; lấy mẫu tối đa `--max` = 50 mutant mỗi bài (seed `--mutant-seed` = 1,
   giữ thứ tự trong file).
2. Lọc (`--filter-samples`): biên dịch `g++ -O2 -std=gnu++17`; loại mutant không biên dịch được và mutant
   **sai sample** (bài nộp sai sample thì đã lộ ngay, không cần bộ sinh test); mutant cho output giống
   bản gốc trên sample và 20 test của bộ sinh được đánh dấu `likely_equivalent` (vẫn giữ).
3. Suite: **T** = `generate_partitioned_suite` (hằng số trích từ `reference.cpp`, `n_random = 12`) và
   **R0…R4** = `_random_partition` với seed 0..4; mỗi suite = test nhỏ + test lớn, không gồm sample.
4. Mutant bị test $t$ **giết** khi bản tham chiếu chạy xong $t$ (mã 0, trong 2 s) và mutant cho output
   khác (sau chuẩn hóa), crash hoặc quá 2 s.

### 8.3 Điểm đột biến

Định nghĩa kinh điển:

$$MS = \frac{\lvert\text{mutant bị giết}\rvert}{\lvert\text{mutant}\rvert - \lvert\text{mutant tương đương}\rvert}.$$

Xác định mutant tương đương là không quyết định được trong trường hợp tổng quát, nên cài đặt xấp xỉ:
"không tương đương" ≈ bị **ít nhất một** suite (T hoặc bất kỳ R) giết.

$$\text{score} = \frac{\text{killed}}{n_{nonequiv}},\qquad \text{score\_raw} = \frac{\text{killed}}{n_{mutants}},$$

với $n_{mutants}$ là số mutant biên dịch được lúc chấm. Vì mẫu số $n_{nonequiv}$ được xác định bởi chính
các suite đem so, `score` là **cận trên mang tính so sánh tương đối** giữa các suite, không phải điểm
đột biến tuyệt đối; `score_raw` là cận dưới bảo thủ. **Liên hệ lý thuyết:** theo Bổ đề 4.1, một suite
không chạm biên tại điểm $p$ không thể giết các mutant ROR lệch một tại $p$ — đây là giả thuyết kiểm
chứng được về quan hệ giữa độ phủ biên và điểm đột biến ROR (chưa kiểm riêng theo loại mutant).
Thực nghiệm ([`thuc_nghiem.md`](thuc_nghiem.md) §4.1): 179 mutant, 76 không tương đương; T giết 92,1% số mutant không tương đương, R
giết 81,1 ± 4,4%.

**Giới hạn.** Toán tử ở mức token, không theo kiểu; tập toán tử nhỏ; mutant được sinh trên bản tham
chiếu chứ không trên bài nộp có lỗi; xấp xỉ tương đương phụ thuộc tập suite đem so.

---

## 9. Tổng hợp độ phức tạp

| Thành phần | Độ phức tạp | Ghi chú |
|---|---|---|
| Sinh ngẫu nhiên / BVA / special / adversarial | $O(\lvert x\rvert)$ mỗi test; BVA $O(3 + \sum_i\lvert C_i\rvert)$ test | Tuyến tính theo kích thước output |
| Validator | $O(N_{tok} + L_{str} + m\log n)$ | Union-find nén nửa đường |
| Thu nhỏ phản ví dụ | $O(60\cdot T_{exec} + 1200\cdot\lvert x\rvert)$ | Luôn dừng (Mệnh đề 1.1) |
| Duyệt AST file nộp | Gần tuyến tính theo số nút AST của file nộp | Không tính parse header |
| Dựng CFG một hàm | $O(\lvert V\rvert + \lvert E\rvert)$ (cài đặt: $O(S_f + d\lvert E\rvert)$) | Mệnh đề 2.1 |
| Độ phức tạp vòng | $O(1)$ từ $\lvert V\rvert$, $\lvert E\rvert$ | |
| Lát cắt ngược một hàm | $O(n_f + \lvert\text{defs}\rvert\cdot d)$ | Liên thủ tục: $+O(F\cdot L)$ quét vị trí gọi |
| Cài đặt đo biên | Gần tuyến tính theo AST + $O(\lvert\Pi\rvert\log\lvert\Pi\rvert)$ sắp xếp chỗ chèn + kiểm tra vùng macro cho mỗi điểm | Mỗi input chạy bản đo một lần |
| Vòng LLM | $N_{calls} \le K(2M+1) + K_s$; thời gian $O(T_{exec}\cdot N_{iter})$ | Mệnh đề 3.1, §3.8 |
| SBFL | $O(L\cdot N_t + L\log L)$ với $L$ dòng, $N_t \le 60$ test | |
| Dòng nóng TLE | $\le 10$ bước thu nhỏ + 1 lần chạy có profile | |
| Độ phức tạp thực nghiệm | $\le 3\lvert\text{sizes}\rvert$ lần chạy, ngân sách khoảng 4 s | |
| Kiểm thử đột biến | $O(\lvert\text{mutant}\rvert\cdot\lvert T\rvert)$ lần chạy | Chỉ trong thực nghiệm |

---

## 10. Các chỗ chờ số liệu thực nghiệm

Các chỗ dưới đây đã được điền từ `docs/thuc_nghiem.md` (đợt 432 lượt, bản chụp `experiments/report/`); tài liệu
này không đưa con số nào ngoài các số đã đo ở đó.

1. Tỷ lệ phát hiện lỗi theo cấu hình R / T / TL / RL, riêng nhóm bài có nhánh sâu (`deep_branch`).
2. Độ phủ nhánh sau suite và cuối; độ phủ biên sau suite và cuối (§4.4).
3. Số lời gọi LLM thực tế so với cận $K(2M+1) + K_s$ (§3.7); token; tỷ lệ mục tiêu đạt theo loại.
4. Mức rút gọn ngữ cảnh $\rho$ (§3.4).
5. Độ trễ phát hiện: số test và số giây tới lỗi đầu tiên (§5.5).
6. Định vị: hit@1/3/5 (tốt nhất / xấu nhất), EXAM (§6.5).
7. Mutation score T vs R (§8.3).
8. Quét $K_{max}$ và ablation theo loại mục tiêu (§3.11).
9. Thời gian dựng CFG `cfg_ms` theo $\lvert V\rvert + \lvert E\rvert$ (Mệnh đề 2.1).

---

## Phụ lục A. Tham số mặc định

| Tham số | Giá trị mặc định | Nơi định nghĩa / biến môi trường |
|---|---|---|
| $K_{max}$ | 3 | `DOANTN_KMAX` (`orchestrator._run`) |
| Số mục tiêu tối đa mỗi loại $M$ | 8 | `max_targets` (`llm_branch.fill_gaps`) |
| Input tối đa mỗi lượt $I$ | 3 (branch, boundary, perf), 5 (spec) | `llm_branch` |
| $K_s$ (lượt cho spec) | 1 | `DOANTN_SPEC_K` |
| Loại mục tiêu | `all` = branch, boundary, perf, spec | `DOANTN_LLM_OBJECTIVES` |
| Bật vòng LLM | 1 | `DOANTN_LLM_BRANCH` |
| Nhiệt độ LLM (vòng bù khoảng trống) | 0,4 | `llm_branch.call_llm` |
| Chế độ LLM | `live` | `DOANTN_LLM_MODE` (`live` / `replay` / `off`) |
| Oracle | `auto` | `DOANTN_ORACLE` (`auto` / `reference`) |
| Sinh test | `traditional` | `DOANTN_GEN_MODE` (`traditional` / `random`) |
| Lớp sanitizer | bật | `DOANTN_ASAN` |
| TL bản contest | 2 s | `CONTEST_TL_S`, `run_with_input` |
| TL bản sanitizer/coverage | 6 s | `SAN_TIMEOUT_S` |
| TL thăm dò khi thu nhỏ TLE | 0,5 s | `TLE_PROBE_S` |
| Số test tối đa cho SBFL | 60 | `SBFL_MAX_TESTS` |
| Ngân sách thu nhỏ | 60 lần kiểm tra, 1200 ứng viên | `minimize_input(max_calls=60)` |
| Ngân sách nhỏ | giá trị 30, 4 test, 256 token, 8192 byte | `small_budget` |
| Ngân sách lớn | $n, m \le 300$, 8 test, chuỗi 100000, input $\le$ 1 MB | `large_budget`, `generate_partitioned_suite` |
| Test ngẫu nhiên mỗi miền | 12 | `generate_partitioned_suite(n_random=12)` |
| Vòng guided (không LLM) | $\le 5$, dừng khi $\ge 90\%$ hoặc không tăng | `orchestrator._run` |
| Độ phức tạp thực nghiệm | kích thước $\times4$, 3 lần đo, ngưỡng 2 ms, dừng khi > 1 s hoặc tổng > 3 s | `_estimate_complexity`, `estimate` |
| Chương trình sinh của `perf` | 5 s, 4 MB | `runner.run_generator` |
| Sandbox Docker | không mạng, 512 MB, mọi CPU của máy, 128 tiến trình | `DOANTN_MEMORY`, `DOANTN_CPUS`, `DOANTN_PIDS` |
| Số lần biên dịch lại bản đo biên | 3 | `boundary.build(max_retries=3)` |

---

## Tài liệu tham khảo

**Kiểm thử, giá trị biên, thu nhỏ input**

1. Myers, G. J. *The Art of Software Testing*. Wiley, 1979 (bản 3, 2011, đồng tác giả C. Sandler và
   T. Badgett).
2. White, L. J., & Cohen, E. I. A Domain Strategy for Computer Program Testing. *IEEE Transactions on
   Software Engineering*, SE-6(3), 1980.
3. Zeller, A., & Hildebrandt, R. Simplifying and Isolating Failure-Inducing Input. *IEEE Transactions on
   Software Engineering*, 28(2), 2002.
4. Misherghi, G., & Su, Z. HDD: Hierarchical Delta Debugging. *ICSE*, 2006.
5. Claessen, K., & Hughes, J. QuickCheck: A Lightweight Tool for Random Testing of Haskell Programs.
   *ICFP*, 2000.

**Phân tích tĩnh**

6. Aho, A. V., Lam, M. S., Sethi, R., & Ullman, J. D. *Compilers: Principles, Techniques, and Tools*
   (2nd ed.). Addison-Wesley, 2006.
7. McCabe, T. J. A Complexity Measure. *IEEE Transactions on Software Engineering*, SE-2(4), 1976.
8. Weiser, M. Program Slicing. *ICSE*, 1981.
9. Weiser, M. Program Slicing. *IEEE Transactions on Software Engineering*, SE-10(4), 1984.
10. Horwitz, S., Reps, T., & Binkley, D. Interprocedural Slicing Using Dependence Graphs. *ACM
    Transactions on Programming Languages and Systems*, 12(1), 1990.
11. Rice, H. G. Classes of Recursively Enumerable Sets and Their Decision Problems. *Transactions of the
    American Mathematical Society*, 74(2), 1953.

**Sinh test bằng LLM**

12. Lemieux, C., Inala, J. P., Lahiri, S. K., & Sen, S. CodaMosa: Escaping Coverage Plateaus in Test
    Generation with Pre-trained Large Language Models. *ICSE*, 2023.
13. Pizzorno, J. A., & Berger, E. D. CoverUp: Coverage-Guided LLM-Based Test Generation. arXiv, 2024.
14. CodeContests+: High-Quality Test Case Generation for Competitive Programming. arXiv, 2025 (cần kiểm
    tra lại tác giả và nơi công bố chính thức).

**Phát hiện lỗi**

15. Serebryany, K., Bruening, D., Potapenko, A., & Vyukov, D. AddressSanitizer: A Fast Address Sanity
    Checker. *USENIX Annual Technical Conference*, 2012.
16. Tài liệu Clang/LLVM: *AddressSanitizer*, *UndefinedBehaviorSanitizer*, *Source-based Code Coverage*
    (llvm-cov). https://clang.llvm.org/docs/

**Định vị lỗi**

17. Jones, J. A., & Harrold, M. J. Empirical Evaluation of the Tarantula Automatic Fault-Localization
    Technique. *ASE*, 2005.
18. Abreu, R., Zoeteweij, P., & van Gemund, A. J. C. On the Accuracy of Spectrum-based Fault
    Localization. *TAICPART-MUTATION*, 2007.
19. Wong, W. E., Debroy, V., Gao, R., & Li, Y. The DStar Method for Effective Software Fault
    Localization. *IEEE Transactions on Reliability*, 63(1), 2014.
20. Wong, W. E., Gao, R., Li, Y., Abreu, R., & Wotawa, F. A Survey on Software Fault Localization. *IEEE
    Transactions on Software Engineering*, 42(8), 2016.
21. Xu, X., Debroy, V., Wong, W. E., & Guo, D. Ties within Fault Localization Rankings: Exposing and
    Addressing the Problem. *International Journal of Software Engineering and Knowledge Engineering*,
    21(6), 2011.
22. Liblit, B., Naik, M., Zheng, A. X., Aiken, A., & Jordan, M. I. Scalable Statistical Bug Isolation.
    *PLDI*, 2005.
23. Zhang, X., Gupta, N., & Gupta, R. Locating Faults Through Automated Predicate Switching. *ICSE*, 2006.

**Độ phức tạp thực nghiệm**

24. Goldsmith, S. F., Aiken, A. S., & Wilkerson, D. S. Measuring Empirical Computational Complexity.
    *ESEC/FSE*, 2007.

**Kiểm thử đột biến**

25. DeMillo, R. A., Lipton, R. J., & Sayward, F. G. Hints on Test Data Selection: Help for the Practicing
    Programmer. *Computer*, 11(4), 1978.
26. Jia, Y., & Harman, M. An Analysis and Survey of the Development of Mutation Testing. *IEEE
    Transactions on Software Engineering*, 37(5), 2011.
27. Andrews, J. H., Briand, L. C., & Labiche, Y. Is Mutation an Appropriate Tool for Testing
    Experiments? *ICSE*, 2005.
