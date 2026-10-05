#!/usr/bin/env bash
# Sandbox entrypoint: compile | run | batch-run | coverage | version
set -euo pipefail

cmd="${1:-help}"
shift || true

case "$cmd" in
  compile)
    src="${1:?src required}"
    out="${2:?out required}"
    mode="${3:-}"
    # Contest (như Codeforces): g++ -O2 -std=gnu++17
    # ASan/cov vẫn dùng clang++
    if [[ "$mode" == "--asan" ]]; then
      exec clang++ -O1 -std=c++17 -pipe \
        -fsanitize=address -fno-omit-frame-pointer \
        -fprofile-instr-generate -fcoverage-mapping \
        "$src" -o "$out"
    elif [[ "$mode" == "--cov" ]]; then
      exec clang++ -O1 -std=c++17 -pipe \
        -fprofile-instr-generate -fcoverage-mapping \
        "$src" -o "$out"
    else
      exec g++ -O2 -std=gnu++17 -pipe "$src" -o "$out"
    fi
    ;;

  run)
    bin="${1:?binary required}"
    export ASAN_OPTIONS="${ASAN_OPTIONS:-detect_leaks=0:abort_on_error=0:halt_on_error=0}"
    # LLVM profile khi binary có instrumentation
    export LLVM_PROFILE_FILE="${LLVM_PROFILE_FILE:-/work/default_%p.profraw}"
    exec "$bin"
    ;;

  run-py)
    exec python3 "${1:?script required}"
    ;;

  batch-run)
    bin="${1:?binary required}"
    tests="${2:?tests file required}"
    out="${3:?results file required}"
    export ASAN_OPTIONS="${ASAN_OPTIONS:-detect_leaks=0:abort_on_error=0:halt_on_error=0}"
    export LLVM_PROFILE_FILE="${LLVM_PROFILE_FILE:-/work/batch_%p_%m.profraw}"
    : > "$out"
    block=""
    idx=0
    while IFS= read -r line || [[ -n "$line" ]]; do
      if [[ "$line" == "---" ]]; then
        set +e
        result=$(printf '%s' "$block" | "$bin" 2>/tmp/doantn_err)
        ec=$?
        set -e
        err=$(cat /tmp/doantn_err 2>/dev/null || true)
        asan=0
        [[ "$err" == *AddressSanitizer* ]] && asan=1
        b64=$(printf '%s' "$result" | base64 -w0 2>/dev/null || printf '%s' "$result" | base64)
        printf '%s|%s|%s\n' "$ec" "$b64" "$asan" >> "$out"
        block=""
        idx=$((idx + 1))
      else
        block+="$line"$'\n'
      fi
    done < "$tests"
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
    ;;

  help|*)
    cat <<'EOF'
DoAnTN sandbox:
  compile <src.cpp> <out> [--asan|--cov]
  run <binary>
  run-py <script.py>
  batch-run <binary> <tests.txt> <results.txt>
  coverage <binary>
  coverage-json <binary>
  version
EOF
    ;;
esac
