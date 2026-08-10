# Sandbox: clang + llvm-cov + AddressSanitizer
FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    clang \
    llvm \
    make \
    g++ \
    python3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /work
# Chạy từ host: docker run --rm --network=none --memory=512m --cpus=1 -v ... doantn-sandbox ...
CMD ["/bin/bash"]