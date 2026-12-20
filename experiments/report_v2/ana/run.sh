#!/bin/bash
# So sánh trên tập kiểm: mỗi cấu hình LLM chạy 1 lần; TL-full thêm 1 lần với oracle tự sinh trên bản lỗi và bản đúng.
# Chạy lại được: lượt đã có kết quả được bỏ qua.
# T: thư mục làm việc (bench/, bench_ref/, kết quả). Mặc định ketqua/ cạnh thư mục ana/.
T=${T:-$(cd "$(dirname "$0")/.." && pwd)/ketqua}
ANA=$(cd "$(dirname "$0")" && pwd)
cd "$ANA/../../.."
python3 "$ANA/prep.py" "$T" || exit 1
B=$(ls -d $T/bench/*/); R=$(ls -d $T/bench_ref/*/)
FREE="env -u DEEPSEEK_API_KEY -u DEEPSEEK_BASE_URL -u TURSO_DATABASE_URL -u TURSO_AUTH_TOKEN DOANTN_LLM_MODE=off"
PAID="env -u TURSO_DATABASE_URL -u TURSO_AUTH_TOKEN"
RUN="python3 scripts/run_experiments.py --jobs 2"
# Dừng trước một bước tính tiền khi số dư DeepSeek dưới 0,5 USD (đã chạy xong thì giữ, chạy lại sẽ bỏ qua).
money() { b=$(curl -s -m 20 https://api.deepseek.com/user/balance -H "Authorization: Bearer $DEEPSEEK_API_KEY" | python3 -c "import json,sys; print(json.load(sys.stdin)['balance_infos'][0]['total_balance'])" 2>/dev/null); echo "số dư $b USD"; python3 -c "import sys; sys.exit(0 if float('${b:-0}') >= 0.5 else 1)"; }
if [ "$1" != "paid" ]; then
  echo "=== free $(date -u +%T)"
  $FREE $RUN --benchmarks $B --configs H T ST FZ --seeds 0 --llm-mode off --out $T/free
  $FREE $RUN --benchmarks $B --configs R --seeds 0 1 2 3 4 --llm-mode off --out $T/free_r
fi
if [ "$1" != "free" ]; then
  echo "=== TL-full $(date -u +%T)"
  $PAID $RUN --benchmarks $B --configs TL --objectives full --seeds 0 --llm-mode live --llm-cache $T/cache_r1 --out $T/full_r1
  money || exit 2
  echo "=== CB $(date -u +%T)"
  $PAID $RUN --benchmarks $B $R --configs CB --seeds 0 --llm-mode live --llm-cache $T/cache_cb_r1 --out $T/cb_r1
  money || exit 2
  echo "=== LG L0 $(date -u +%T)"
  $PAID $RUN --benchmarks $B --configs LG L0 --seeds 0 --llm-mode live --llm-cache $T/cache_r1 --out $T/comp_r1
  money || exit 2
  echo "=== TL-full auto $(date -u +%T)"
  AUTO="$R"; b=$(money | sed "s/số dư //; s/ USD//"); python3 -c "import sys; sys.exit(0 if float('${b:-0}') >= 4.5 else 1)" && AUTO="$B $R"; echo "oracle tự sinh trên: $(echo $AUTO | wc -w) thư mục"
  $PAID $RUN --benchmarks $AUTO --configs TL --objectives full --seeds 0 --oracle auto --llm-mode live --llm-cache $T/cache_auto --out $T/full_auto
  echo "=== LG CB auto $(date -u +%T)"
  # Gộp bộ nhớ đệm để LG, CB dùng lại câu trả lời đã có (bộ sinh LG, câu trả lời CB, lời giải vét cạn của full_auto).
  mkdir -p $T/cache_comp_auto && for d in cache_r1 cache_cb_r1 cache_auto; do cp -r --update=none $T/$d/. $T/cache_comp_auto/; done
  $PAID $RUN --benchmarks $B $R --configs LG CB --seeds 0 --oracle auto --llm-mode live --llm-cache $T/cache_comp_auto --out $T/comp_auto
fi
echo "=== done $(date -u +%T)"
