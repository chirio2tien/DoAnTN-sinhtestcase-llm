# -*- coding: utf-8 -*-
"""Sinh bộ test CLB kiểu Themis cho bài mẫu: TestXX/MAXSUB.INP + MAXSUB.OUT, đáp án từ loi_giai.cpp, nén tests.zip.
    python examples/bai_mau_clb/tao_test.py"""
import random
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIM = 10 ** 9
rng = random.Random(2024)


def arr(n, lo=-LIM, hi=LIM):
    return [rng.randint(lo, hi) for _ in range(n)]


TESTS = [
    [-2, 1, -3, 4, -1],                                   # 01 ví dụ 1
    [-5],                                                 # 02 n = 1, số âm
    [LIM],                                                # 03 n = 1, cận trên giá trị
    [-3, -1, -7, -2, -9],                                 # 04 toàn số âm: đáp án âm
    [0] * 7,                                              # 05 toàn số 0
    arr(20, -10, 10),                                     # 06 nhỏ ngẫu nhiên
    arr(1000),                                            # 07 vừa, giá trị lớn
    [LIM] * 100000,                                       # 08 n max, toàn 10^9: tổng 10^14 (tràn int)
    [-LIM] * 100000,                                      # 09 n max, toàn -10^9
    arr(100000),                                          # 10 n max ngẫu nhiên
    [LIM if i % 2 == 0 else -1 for i in range(100000)],   # 11 n max xen kẽ: đoạn dài nhất là tốt nhất
    arr(100000, -10, 10),                                 # 12 n max giá trị nhỏ
]


def main():
    work = Path(tempfile.mkdtemp(prefix="maxsub_"))
    exe = work / "loi_giai"
    subprocess.run(["g++", "-O2", "-o", str(exe), str(HERE / "loi_giai.cpp")], check=True)
    root = work / "tests"
    for i, a in enumerate(TESTS, 1):
        d = root / f"Test{i:02d}"
        d.mkdir(parents=True)
        inp = f"{len(a)}\n{' '.join(map(str, a))}\n"
        out = subprocess.run([str(exe)], input=inp, capture_output=True, text=True, check=True).stdout
        (d / "MAXSUB.INP").write_text(inp)
        (d / "MAXSUB.OUT").write_text(out)
        print(f"Test{i:02d}: n = {len(a):6d} → {out.strip()}")
    with zipfile.ZipFile(HERE / "tests.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(root.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(root).as_posix())
    shutil.rmtree(work)
    print("→", HERE / "tests.zip")


if __name__ == "__main__":
    main()
