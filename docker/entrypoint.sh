#!/usr/bin/env bash
# Sandbox entrypoint: compile | run | coverage | shell
set -euo pipefail

cmd="${1:-help}"
shift || true

case "$cmd" in
  compile)
    # compile <src> <out> [--asan]
    src="${1:?src required}"
    out="${2:?out required}"
    mode="${3:-}"
    flags=(-O1 -std=c++17 -pipe)
    if [[ "$mode" == "--asan" ]]; then
      flags+=(-fsanitize=address -fno-omit-frame-pointer -fprofile-instr-generate -fcoverage-mapping)
    fi
    exec clang++ "${flags[@]}" "$src" -o "$out"
    ;;

  run)
    # run <binary>   (stdin = test input)
    bin="${1:?binary required}"
    export ASAN_OPTIONS="${ASAN_OPTIONS:-detect_leaks=0:abort_on_error=0:halt_on_error=0}"
    export LLVM_PROFILE_FILE="${LLVM_PROFILE_FILE:-/work/default-%p.profraw}"
    exec "$bin"
    ;;

  run-py)
    py="${1:?script required}"
    exec python3 "$py"
    ;;

  coverage)
    # coverage <binary> [merged.profdata]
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
    llvm-cov export "$bin" "-instr-profile=$merged" -format=text > /work/coverage.txt || true
    ;;

  version)
    echo "doantn-sandbox"
    clang++ --version | head -n1
    llvm-cov --version | head -n1
    python3 --version
    ;;

  help|*)
    cat <<'EOF'
DoAnTN sandbox commands:
  compile <src.cpp> <out> [--asan]
  run <binary>              # stdin = testcase
  run-py <script.py>
  coverage <binary>
  version
EOF
    ;;
esac
