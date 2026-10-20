#!/usr/bin/env bash
# Sandbox entrypoint: compile | run | run-python | run-py | batch-run | run-prof | lcov | coverage | version
set -euo pipefail

cmd="${1:-help}"
shift || true

case "$cmd" in
  compile)
    src="${1:?src required}"
    out="${2:?out required}"
    mode="${3:-}"
    # Contest (như Codeforces): g++ -O2 -std=gnu++17
    # ASan/cov vẫn dùng clang++; -g để báo cáo sanitizer/coverage có file:dòng
    if [[ "$mode" == "--asan" ]]; then
      exec clang++ -O1 -g -std=c++17 -pipe \
        -fsanitize=address,undefined -fno-sanitize-recover=undefined -fno-omit-frame-pointer \
        -fprofile-instr-generate -fcoverage-mapping \
        "$src" -o "$out"
    elif [[ "$mode" == "--cov" ]]; then
      exec clang++ -O1 -g -std=c++17 -pipe \
        -fprofile-instr-generate -fcoverage-mapping \
        "$src" -o "$out"
    else
      exec g++ -O2 -std=gnu++17 -pipe "$src" -o "$out"
    fi
    ;;

  run)
    bin="${1:?binary required}"
    export ASAN_OPTIONS="${ASAN_OPTIONS:-detect_leaks=0:abort_on_error=0:halt_on_error=0}"
    export UBSAN_OPTIONS="${UBSAN_OPTIONS:-print_stacktrace=1}"
    # LLVM profile khi binary có instrumentation
    export LLVM_PROFILE_FILE="${LLVM_PROFILE_FILE:-/work/default_%p.profraw}"
    # Quá TL ($2 giây): TERM (timeout trả 124 = TLE), còn chạy sau 1 s thì KILL — không để tiến
    # trình treo chiếm CPU của container dùng chung (kill docker CLI không dừng được nó)
    exec timeout -k 1 "${2:-2}" "$bin"
    ;;

  run-python)
    # Bài nộp Python: $1 = python3 | pypy3 (như Codeforces), stdin là input; quá TL $3 giây → 124
    interp="${1:?interpreter required}"
    script="${2:?script required}"
    if [[ "$interp" != python3 && "$interp" != pypy3 ]]; then
      echo "interpreter không hỗ trợ: $interp" >&2
      exit 2
    fi
    exec timeout -k 1 "${3:-2}" "$interp" "$script"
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
    export LLVM_PROFILE_FILE="${LLVM_PROFILE_FILE:-/work/batch_%p_%m.profraw}"
    : > "$out"
    block=""
    idx=0
    while IFS= read -r line || [[ -n "$line" ]]; do
      if [[ "$line" == "---" ]]; then
        set +e
        # TL từng test như lệnh run: quá giờ → 124 → cờ quá TL (cột 5)
        result=$(printf '%s' "$block" | timeout -k 1 "$tl" "$bin" 2>/tmp/doantn_err)
        ec=$?
        set -e
        err=$(cat /tmp/doantn_err 2>/dev/null || true)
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
        block=""
        idx=$((idx + 1))
      else
        block+="$line"$'\n'
      fi
    done < "$tests"
    ;;

  run-prof)
    # Chạy 1 test với profile riêng (coverage từng test cho SBFL, không lẫn /work/*.profraw);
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
    data="${prof%.profraw}.profdata"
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
    profs=(/work/*.profraw)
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
    profs=(/work/*.profraw)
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
  lcov <binary> <profraw>
  coverage <binary>
  coverage-json <binary>
  version
EOF
    ;;
esac
