#!/usr/bin/env bash
# Sandbox entrypoint: compile | run | run-python | run-py | batch-run | run-prof | lcov | coverage | version
# Người chạy (src/sandbox/runner.py): lcov, coverage và biên dịch lời giải chuẩn riêng tư chạy bằng uid của máy chủ;
# biên dịch code không tin cậy chạy bằng uid 65533 / 65532 (ghi bản chạy vào /work/out, máy chủ chép sang /work); run, run-python, run-py,
# batch-run, run-prof chạy bằng nobody — chỉ ghi được /work/out và /tmp, nên profile coverage và file kết quả của
# các lệnh đó nằm trong /work/out; lệnh tin cậy chỉ ghi vào /work.
set -euo pipefail
# Tiến trình docker exec nhận umask của dockerd, có máy là 0: bản chạy thành 0777 và code nộp (nobody) ghi đè được bản
# chạy của oracle. Tệp tạo ở đây chỉ chủ ghi được; lời giải chuẩn riêng tư (DOANTN_PRIVATE=1) thì chỉ chủ đọc được.
umask 022
if [[ "${DOANTN_PRIVATE:-}" == 1 ]]; then umask 077; fi
# Code không tin cậy có thể fork rồi setsid để sống tiếp sau khi lệnh của nó hết giờ, rồi sửa tệp kết quả của chương
# trình chạy sau (cũng là nobody) trước khi máy chủ đọc. Lệnh chạy bằng nobody giết mọi tiến trình nobody còn sót trước
# khi bắt đầu (trên Linux kill -1 không gửi cho chính tiến trình gọi); lệnh của máy chủ không làm.
# 65533, 65532: uid của trình biên dịch (runner.COMPILE_USERS), nên biên dịch song song không giết nhau và không giết
# chương trình đang chạy bằng nobody.
if (( EUID >= 65532 && EUID <= 65534 )); then kill -9 -1 2>/dev/null || true; fi

cmd="${1:-help}"
shift || true

case "$cmd" in
  compile)
    src="${1:?src required}"
    out="${2:?out required}"
    mode="${3:-}"
    # --pch: file bắt đầu bằng #include <bits/stdc++.h> (runner.bits_first) → dùng header biên dịch sẵn của image. g++
    # tự bỏ qua bản không khớp; clang chỉ nhận qua -include-pch
    pch=()
    if [[ "${4:-}" == "--pch" ]]; then
      case "$mode" in
        --asan|--cov) f="/opt/doantn/pch/${mode#--}.pch"; if [[ -r "$f" ]]; then pch=(-include-pch "$f"); fi ;;
        *) pch=(-I /opt/doantn/pch) ;;
      esac
    fi
    # Contest (như Codeforces): g++ -O2 -std=gnu++17
    # ASan/cov vẫn dùng clang++; -g để báo cáo sanitizer/coverage có file:dòng
    if [[ "$mode" == "--asan" ]]; then
      exec clang++ -O1 -g -std=c++17 -pipe \
        "${pch[@]}" -fsanitize=address,undefined -fno-sanitize-recover=undefined -fno-omit-frame-pointer \
        -fprofile-instr-generate -fcoverage-mapping \
        "$src" -o "$out"
    elif [[ "$mode" == "--cov" ]]; then
      exec clang++ -O1 -g -std=c++17 -pipe "${pch[@]}" \
        -fprofile-instr-generate -fcoverage-mapping \
        "$src" -o "$out"
    else
      exec g++ -O2 -std=gnu++17 -pipe "${pch[@]}" "$src" -o "$out"
    fi
    ;;

  run)
    bin="${1:?binary required}"
    export ASAN_OPTIONS="${ASAN_OPTIONS:-detect_leaks=0:abort_on_error=0:halt_on_error=0}"
    export UBSAN_OPTIONS="${UBSAN_OPTIONS:-print_stacktrace=1}"
    # LLVM profile khi binary có instrumentation
    export LLVM_PROFILE_FILE="${LLVM_PROFILE_FILE:-/work/out/default_%p.profraw}"
    # Quá TL ($2 giây): TERM (timeout trả 124 = TLE), còn chạy sau 1 s thì KILL — không để tiến
    # trình treo chiếm CPU của container dùng chung (kill docker CLI không dừng được nó)
    exec timeout -k 1 "${2:-2}" "$bin"
    ;;

  run-python)
    # Bài nộp Python: $1 = python3 | pypy3 (như Codeforces), stdin là input; thời gian CPU (user+sys) quá TL $3
    # giây → 124. Đo CPU chứ không đo giờ thực: máy bận / đĩa nguội làm `import numpy` chờ I/O vài giây mà
    # chương trình không chậm. Vòng lặp vô hạn bị ulimit -t (SIGXCPU) cắt ở ⌈TL⌉+1 giây CPU; giờ thực vẫn chặn
    # ở 3×TL+1 (chương trình ngủ / chờ stdin)
    interp="${1:?interpreter required}"
    script="${2:?script required}"
    tl="${3:-2}"
    if [[ "$interp" != python3 && "$interp" != pypy3 ]]; then
      echo "interpreter không hỗ trợ: $interp" >&2
      exit 2
    fi
    rc=0
    (ulimit -t "$(awk -v t="$tl" 'BEGIN { print int(t) + (t > int(t)) + 1 }')"
     exec timeout -k 1 "$(awk -v t="$tl" 'BEGIN { print 3 * t + 1 }')" "$interp" "$script") || rc=$?
    # dòng 2 của `times` = thời gian user, sys của tiến trình con, dạng 0m1.234s 0m0.010s. Ghi ra file: `times`
    # trong pipe / $(...) chạy ở subshell, không thấy tiến trình con của shell này
    cpu_file="$(mktemp)"
    times > "$cpu_file"
    if [[ $rc -eq 124 ]] || awk -v t="$tl" 'NR == 2 {
        split($1, u, /[ms]/); split($2, s, /[ms]/)
        exit !(u[1] * 60 + u[2] + s[1] * 60 + s[2] > t) }' "$cpu_file"; then
      rm -f "$cpu_file"
      exit 124
    fi
    rm -f "$cpu_file"
    exit "$rc"
    ;;

  run-py)
    # Chương trình Python (vd bộ sinh input do LLM viết): quá $2 giây → 124; stdout cắt ở $3 byte
    script="${1:?script required}"
    timeout -k 1 "${2:-5}" python3 -I "$script" | head -c "${3:-4194305}"
    ;;

  batch-run)
    bin="${1:?binary required}"
    tests="${2:?tests file required}"
    out="${3:?results file required}"
    tl="${4:-2}"
    export ASAN_OPTIONS="${ASAN_OPTIONS:-detect_leaks=0:abort_on_error=0:halt_on_error=0}"
    export UBSAN_OPTIONS="${UBSAN_OPTIONS:-print_stacktrace=1}"
    export LLVM_PROFILE_FILE="${LLVM_PROFILE_FILE:-/work/out/batch_%p_%m.profraw}"
    : > "$out"
    errf=$(mktemp)  # stderr từng test: tệp riêng của lần chạy này (nobody và chủ không dùng chung một tệp)
    block=""
    idx=0
    while IFS= read -r line || [[ -n "$line" ]]; do
      if [[ "$line" == "---" ]]; then
        set +e
        # TL từng test như lệnh run: quá giờ → 124 → cờ quá TL (cột 5)
        result=$(printf '%s' "$block" | timeout -k 1 "$tl" "$bin" 2>"$errf")
        ec=$?
        set -e
        err=$(cat "$errf" 2>/dev/null || true)
        # Cờ sanitizer: ASan hoặc UBSan ("runtime error:"); kèm stderr (base64) để định vị dòng
        asan=0
        [[ "$err" == *AddressSanitizer* || "$err" == *"runtime error:"* ]] && asan=1
        b64=$(printf '%s' "$result" | base64 -w0 2>/dev/null || printf '%s' "$result" | base64)
        errb64=""
        if (( asan == 1 )); then
          errb64=$(printf '%s' "$err" | base64 -w0 2>/dev/null || printf '%s' "$err" | base64)
        fi
        to=0
        (( ec == 124 )) && to=1
        printf '%s|%s|%s|%s|%s\n' "$ec" "$b64" "$asan" "$errb64" "$to" >> "$out"
        if (( to == 1 )) && [[ "${5:-0}" == 1 ]]; then break; fi  # $5 = 1: dừng ở test quá giờ đầu tiên
        block=""
        idx=$((idx + 1))
      else
        block+="$line"$'\n'
      fi
    done < "$tests"
    rm -f "$errf"
    ;;

  batch-files)
    # Chạy nhiều việc trong một docker exec: $1/jobs mỗi dòng "<bản chạy> <i> <TL giây> [tệp profile]" (tên tệp,
    # bản chạy ở thư mục cha của $1, profile ở out/ của nó), input là
    # $1/<i>.in nên input lớn không đi qua bash. Kết quả ghi vào $2 như batch-run, thêm cột 6 = thời gian chạy (ms).
    # Dừng khi tổng thời gian quá $3 giây; $4 = 1 thì chạy tiếp qua test hỏng, không thì dừng ở test đầu tiên hỏng
    # (mã khác 0, quá TL, báo cáo sanitizer)
    dir="${1:?jobs dir required}"
    work="${dir%/*}"
    all_prof="${LLVM_PROFILE_FILE:-$work/out/batch_%p_%m.profraw}"
    out="${2:?results file required}"
    export ASAN_OPTIONS="${ASAN_OPTIONS:-detect_leaks=0:abort_on_error=0:halt_on_error=0}"
    export UBSAN_OPTIONS="${UBSAN_OPTIONS:-print_stacktrace=1}"
    : > "$out"
    errf=$(mktemp)
    spent=0
    while read -r -u 9 bin i tl prof; do
      t0=${EPOCHREALTIME/[.,]/}
      ec=0
      kill_opt=(-k 1)
      if [[ -n "$prof" ]]; then kill_opt=(-s KILL) prof="$work/out/$prof"; fi  # như run-prof
      b64=$(LLVM_PROFILE_FILE="${prof:-$all_prof}" timeout "${kill_opt[@]}" "$tl" "$work/$bin" \
              < "$dir/$i.in" 2>"$errf" 9<&- | base64 -w0; exit "${PIPESTATUS[0]}") || ec=$?
      ms=$(( (${EPOCHREALTIME/[.,]/} - t0) / 1000 ))
      if (( EUID == 65534 )); then kill -9 -1 2>/dev/null || true; fi  # tiến trình con còn sót của test vừa chạy
      asan=0
      errb64=""
      if grep -q -e AddressSanitizer -e "runtime error:" "$errf"; then asan=1; errb64=$(base64 -w0 "$errf"); fi
      to=0
      if (( ec == 124 )); then to=1; fi
      printf '%s|%s|%s|%s|%s|%s\n' "$ec" "$b64" "$asan" "$errb64" "$to" "$ms" >> "$out"
      spent=$((spent + ms))
      if (( spent > $3 * 1000 )) || [[ "${4:-0}" != 1 && ( $ec != 0 || $asan == 1 ) ]]; then break; fi
    done 9< "$dir/jobs"
    rm -f "$errf"
    ;;

  run-prof)
    # Chạy 1 test với profile riêng (coverage từng test cho SBFL, đuôi khác .profraw nên không lẫn vào bản tích lũy);
    # quá giờ thì KILL như nhánh local (không để tiến trình treo trong container dùng chung)
    bin="${1:?binary required}"
    export LLVM_PROFILE_FILE="${2:?profraw path required}"
    export ASAN_OPTIONS="${ASAN_OPTIONS:-detect_leaks=0:abort_on_error=0:halt_on_error=0}"
    export UBSAN_OPTIONS="${UBSAN_OPTIONS:-print_stacktrace=1}"
    exec timeout -s KILL "${3:-2}" "$bin"
    ;;

  lcov)
    # Coverage dòng (lcov: SF/DA) của đúng 1 profraw
    bin="${1:?binary required}"
    prof="${2:?profraw required}"
    data="${3:-/work/_lcov.profdata}"  # ghi vào /work (code không tin cậy không tạo được gì ở đây), không cạnh profile
    # profraw rỗng = tiến trình bị kill/crash trước khi ghi profile → không có dữ liệu
    if [[ ! -s "$prof" ]]; then
      echo "EMPTY_PROFRAW" >&2
      exit 2
    fi
    llvm-profdata merge -sparse "$prof" -o "$data"
    llvm-cov export "$bin" "-instr-profile=$data" -format=lcov
    ;;

  coverage)
    bin="${1:?binary required}"
    merged="${2:-/work/merged.profdata}"
    shopt -s nullglob
    profs=("${3:-/work/out}"/*.profraw)  # profile của code không tin cậy (runner: /work/out)
    if (( ${#profs[@]} == 0 )); then
      echo "NO_PROFRAW" >&2
      exit 2
    fi
    llvm-profdata merge -sparse "${profs[@]}" -o "$merged"
    llvm-cov report "$bin" "-instr-profile=$merged"
    ;;

  coverage-json)
    # Coverage từng nhánh (JSON) cho vòng LLM bù nhánh chưa phủ
    bin="${1:?binary required}"
    merged="${2:-/work/merged.profdata}"
    shopt -s nullglob
    profs=("${3:-/work/out}"/*.profraw)  # profile của code không tin cậy (runner: /work/out)
    if (( ${#profs[@]} == 0 )); then
      echo "NO_PROFRAW" >&2
      exit 2
    fi
    llvm-profdata merge -sparse "${profs[@]}" -o "$merged"
    llvm-cov export "$bin" "-instr-profile=$merged" -format=text -skip-expansions
    ;;

  version)
    echo "doantn-sandbox"
    clang++ --version | head -n1
    llvm-cov --version | head -n1
    python3 --version
    pypy3 --version
    ;;

  help|*)
    cat <<'EOF'
DoAnTN sandbox:
  compile <src.cpp> <out> [--asan|--cov]
  run <binary> [timeout_s]
  run-python <python3|pypy3> <script.py> [timeout_s]
  run-py <script.py> [timeout_s] [max_bytes]
  batch-run <binary> <tests.txt> <results.txt> [timeout_s]
  run-prof <binary> <profraw> [timeout_s]
  lcov <binary> <profraw> [profdata]
  coverage <binary> [merged] [profdir]
  coverage-json <binary> [merged] [profdir]
  version
EOF
    ;;
esac
