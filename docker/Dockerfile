# Sandbox thực thi testcase: clang + llvm-cov + AddressSanitizer (Tuần 1-2)
FROM ubuntu:22.04

RUN apt-get update && apt-get install -y --no-install-recommends \
    clang \
    llvm \
    make \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /work

# Container được chạy với giới hạn tài nguyên từ src/sandbox/runner.py:
#   docker run --rm --network=none --memory=512m --cpus=1 doantn-sandbox ...
CMD ["/bin/bash"]