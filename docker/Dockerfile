# DoAnTN sandbox — biên dịch/chạy C++/Python cô lập
# clang-14 + ASan + llvm-cov | host giới hạn: --network=none --memory --cpus --pids-limit
FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:halt_on_error=0 \
    LLVM_PROFILE_FILE=/work/default-%p.profraw

RUN apt-get update && apt-get install -y --no-install-recommends \
        clang-14 \
        llvm-14 \
        make \
        g++ \
        python3 \
        time \
    && ln -sf /usr/bin/clang++-14 /usr/local/bin/clang++ \
    && ln -sf /usr/bin/clang-14 /usr/local/bin/clang \
    && ln -sf /usr/bin/llvm-profdata-14 /usr/local/bin/llvm-profdata \
    && ln -sf /usr/bin/llvm-cov-14 /usr/local/bin/llvm-cov \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /work /opt/doantn

# Giữ root trong image để bind-mount Windows/macOS ghi được /work.
# Cô lập thật nằm ở docker run: network=none, cap-drop, no-new-privileges, mem/cpu/pids.
COPY entrypoint.sh /opt/doantn/entrypoint.sh
RUN sed -i 's/\r$//' /opt/doantn/entrypoint.sh && chmod +x /opt/doantn/entrypoint.sh

WORKDIR /work
ENTRYPOINT ["/opt/doantn/entrypoint.sh"]
CMD ["help"]
