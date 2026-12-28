# DoAnTN sandbox — g++ (chấm như Codeforces) + clang/llvm (ASan/UBSan/cov)
# + python3 (numpy, sortedcontainers) và pypy3 cho bài nộp Python.
# Ubuntu 24.04 + clang-18: ASan của clang 14–17 crash ngẫu nhiên (SEGV ngay khi khởi động, cả với chương trình đúng)
# trên kernel đặt vm.mmap_rnd_bits = 32, mặc định của Ubuntu 24.04. Đo trong image cũ (clang-14): 25/100 lần chạy
# crash; người dùng báo khoảng 27%. LLVM sửa ở bản 18.
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:halt_on_error=0 \
    UBSAN_OPTIONS=print_stacktrace=1 \
    ASAN_SYMBOLIZER_PATH=/usr/local/bin/llvm-symbolizer

RUN apt-get update && apt-get install -y --no-install-recommends \
        g++ \
        clang-18 \
        libclang-rt-18-dev \
        llvm-18 \
        python3 \
        python3-pip \
        pypy3 \
        ca-certificates \
    && ln -sf /usr/bin/clang++-18 /usr/local/bin/clang++ \
    && ln -sf /usr/bin/clang-18 /usr/local/bin/clang \
    && ln -sf /usr/bin/llvm-profdata-18 /usr/local/bin/llvm-profdata \
    && ln -sf /usr/bin/llvm-cov-18 /usr/local/bin/llvm-cov \
    && ln -sf /usr/bin/llvm-symbolizer-18 /usr/local/bin/llvm-symbolizer \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /work /opt/doantn

# Thư viện bên thứ ba hay dùng khi nộp Python. CPython: numpy + sortedcontainers (pip, cố định phiên bản).
# PyPy: stdlib + sortedcontainers (thuần Python, chép sang site-packages của pypy3); không có numpy.
# Ubuntu 24.04 khóa pip hệ thống (PEP 668); image chỉ dùng cho sandbox nên cài thẳng
RUN pip3 install --no-cache-dir --break-system-packages numpy==2.2.6 sortedcontainers==2.4.0 \
    && sc="$(python3 -c 'import os, sortedcontainers; print(os.path.dirname(sortedcontainers.__file__))')" \
    && dst="$(pypy3 -c 'import site; print(site.getsitepackages()[0])')" \
    && mkdir -p "$dst" && cp -r "$sc" "$dst/" \
    && pypy3 -c 'import sortedcontainers'

# Bản biên dịch sẵn của bits/stdc++.h, mỗi bộ cờ của lệnh compile trong entrypoint.sh một bản: gần như bài nào cũng
# include header này, đọc lại nó chiếm phần lớn thời gian biên dịch (đo 28/12/2026: g++ 1,48 → 0,19 giây). Đổi cờ ở
# entrypoint.sh thì đổi ở đây. Tệp stdc++.h cạnh bản .gch: khi g++ không dùng được bản sẵn (vd #include lần thứ hai) thì
# nó đọc tệp này, thiếu là lỗi biên dịch.
RUN h="$(echo '#include <bits/stdc++.h>' | g++ -std=gnu++17 -M -x c++ - | tr ' ' '\n' | grep 'bits/stdc++.h$')" \
    && d=/opt/doantn/pch && mkdir -p "$d/bits" && cov="-fprofile-instr-generate -fcoverage-mapping" \
    && san="-fsanitize=address,undefined -fno-sanitize-recover=undefined -fno-omit-frame-pointer" \
    && g++ -O2 -std=gnu++17 -x c++-header "$h" -o "$d/bits/stdc++.h.gch" \
    && clang++ -O1 -g -std=c++17 $san $cov -x c++-header "$h" -o "$d/asan.pch" \
    && clang++ -O1 -g -std=c++17 $cov -x c++-header "$h" -o "$d/cov.pch" \
    && echo '#include_next <bits/stdc++.h>' > "$d/bits/stdc++.h" \
    && chmod -R a+rX "$d"

COPY entrypoint.sh /opt/doantn/entrypoint.sh
RUN sed -i 's/\r$//' /opt/doantn/entrypoint.sh && chmod +x /opt/doantn/entrypoint.sh

WORKDIR /work
ENTRYPOINT ["/opt/doantn/entrypoint.sh"]
CMD ["help"]
