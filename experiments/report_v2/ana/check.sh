#!/bin/bash
# Kiểm từng bài của tập kiểm bằng bench_v2.py check, mỗi bài một log trong $T/chk/; bài đã đạt thì bỏ qua.
# prep.py chỉ lấy những bài có log "1/1 bài đạt".
T=${T:-$(cd "$(dirname "$0")/.." && pwd)/ketqua}
cd "$(dirname "$0")/../../.."
mkdir -p "$T/chk"
DEV=" icpc24_k icpc25_d icpc25_f icpc26_k olp24_kc1 olp24_kc2 olp25_kc3 olp26_ct1 olp26_kc1 olp26_kc2 "
ls benchmarks_v2 | while read p; do [ -f benchmarks_v2/$p/source.yaml ] && [[ "$DEV" != *" $p "* ]] && echo $p; done > "$T/pids.txt"
one() { p=$1; [ -s $T/chk/$p.log ] && grep -q "bài đạt" $T/chk/$p.log && return; python3 -u scripts/bench_v2.py check --stress 2000 --jobs 1 $p > $T/chk/$p.tmp 2>&1; mv $T/chk/$p.tmp $T/chk/$p.log; }
export -f one; export T
xargs -a "$T/pids.txt" -P 4 -I{} bash -c 'one {}'
