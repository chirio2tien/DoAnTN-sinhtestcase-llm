# DoAnTN sandbox — g++ (chấm như Codeforces) + clang/llvm (ASan/UBSan/cov).
FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:halt_on_error=0 \
    UBSAN_OPTIONS=print_stacktrace=1 \
    ASAN_SYMBOLIZER_PATH=/usr/local/bin/llvm-symbolizer

RUN apt-get update && apt-get install -y --no-install-recommends \
        g++ \
        clang-14 \
        llvm-14 \
        python3 \
        ca-certificates \
    && ln -sf /usr/bin/clang++-14 /usr/local/bin/clang++ \
    && ln -sf /usr/bin/clang-14 /usr/local/bin/clang \
    && ln -sf /usr/bin/llvm-profdata-14 /usr/local/bin/llvm-profdata \
    && ln -sf /usr/bin/llvm-cov-14 /usr/local/bin/llvm-cov \
    && ln -sf /usr/bin/llvm-symbolizer-14 /usr/local/bin/llvm-symbolizer \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /work /opt/doantn

COPY entrypoint.sh /opt/doantn/entrypoint.sh
RUN sed -i 's/\r$//' /opt/doantn/entrypoint.sh && chmod +x /opt/doantn/entrypoint.sh

WORKDIR /work
ENTRYPOINT ["/opt/doantn/entrypoint.sh"]
CMD ["help"]
