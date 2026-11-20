"""Kiểm chứng bộ benchmark: mọi benchmarks/p*/ có bug.yaml phải load được đề, constraints
parse được, trigger hợp lệ, reference qua mọi sample và buggy lộ lỗi trên trigger:
logic → output khác reference; memory/ub → báo cáo ASan/UBSan (clang++ -fsanitize);
tle → chạy quá TLE_SECONDS trong khi reference xong kịp.

Trigger lấy từ `trigger` (chuỗi input). Khi `trigger: null`, dùng `trigger_py`: đoạn mã
Python chạy trong thư mục benchmark, stdout là input; nếu không in gì thì coi nó là
biểu thức trả về chuỗi input.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

from src.generator.validation import validate_input
from src.problem_ingest.ingest import load_from_benchmark_dir, parse_constraints_yaml

ROOT = Path(__file__).resolve().parents[1] / "benchmarks"
BENCHES = sorted(p for p in ROOT.glob("p*") if (p / "bug.yaml").is_file())
TYPES = ("logic", "memory", "ub", "tle")
TLE_SECONDS = 2
CXX = shutil.which("g++") or shutil.which("clang++")
CONTEST_FLAGS = ["-O2", "-std=gnu++17" if CXX and "g++" in CXX else "-std=c++17"]
SAN_FLAGS = ["-O1", "-g", "-std=c++17", "-fsanitize=address,undefined",
             "-fno-sanitize-recover=undefined", "-fno-omit-frame-pointer"]
SAN_ENV = dict(os.environ, ASAN_OPTIONS="detect_leaks=0", UBSAN_OPTIONS="print_stacktrace=1")
SAN_MARKERS = ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:")


def _meta(bench: Path) -> dict:
    return yaml.safe_load((bench / "bug.yaml").read_text(encoding="utf-8")) or {}


def _compile(cxx: str, flags: list[str], src: Path, out: Path) -> tuple[str | None, str]:
    """Trả (đường dẫn binary, stderr); binary None nếu compile lỗi."""
    r = subprocess.run([cxx, *flags, str(src), "-o", str(out)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120)
    return (str(out) if r.returncode == 0 else None), r.stderr


def _run(binary: str, text: str, timeout: float = 10, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([binary], input=text, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env)


def _sanitizer_works() -> bool:
    """clang++ build được và chạy được chương trình rỗng với ASan+UBSan."""
    if not shutil.which("clang++"):
        return False
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "p.cpp"
        src.write_text("int main(){}\n", encoding="utf-8")
        binary, _ = _compile("clang++", SAN_FLAGS, src, Path(d) / "p")
        return binary is not None and _run(binary, "", env=SAN_ENV).returncode == 0


HAS_SAN = _sanitizer_works()


def _trigger(bench: Path, meta: dict) -> str:
    if meta.get("trigger") is not None:
        return meta["trigger"]
    code = meta["trigger_py"]
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60, cwd=bench)
    if r.returncode != 0:
        raise RuntimeError(f"trigger_py lỗi: {r.stderr}")
    return r.stdout or eval(code, {})


class BenchmarkMetadataTests(unittest.TestCase):
    def test_benchmarks_found(self):
        self.assertTrue(BENCHES, "không tìm thấy benchmark nào có bug.yaml")

    def test_bug_yaml_fields(self):
        for bench in BENCHES:
            with self.subTest(bench=bench.name):
                meta = _meta(bench)
                self.assertIn(meta.get("type"), TYPES)
                n_lines = len((bench / "buggy.cpp").read_text(encoding="utf-8").splitlines())
                lines = meta.get("bug_lines")
                self.assertTrue(lines, "bug_lines trống")
                self.assertTrue(all(isinstance(x, int) and 1 <= x <= n_lines for x in lines), lines)
                self.assertTrue(meta.get("trigger") is not None or meta.get("trigger_py"), "thiếu trigger")
                for key in ("deep_branch", "samples_pass"):
                    self.assertIsInstance(meta.get(key), bool, key)

    def test_problem_constraints_and_trigger(self):
        for bench in BENCHES:
            with self.subTest(bench=bench.name):
                problem = load_from_benchmark_dir(bench)
                self.assertTrue(problem.samples, "problem.md không có sample")
                constraints = parse_constraints_yaml(problem.constraints_yaml)
                self.assertTrue(constraints.get("input_format"))
                for k, sample in enumerate(problem.samples, 1):
                    self.assertTrue(validate_input(sample.input_text, constraints), f"sample {k} sai constraints")
                self.assertTrue(validate_input(_trigger(bench, _meta(bench)), constraints), "trigger không hợp lệ")


@unittest.skipUnless(CXX, "cần g++ hoặc clang++")
class BenchmarkExecutionTests(unittest.TestCase):
    """Compile song song một lần cho mỗi benchmark rồi chạy sample/trigger."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        jobs = {}
        with ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as pool:
            for bench in BENCHES:
                kind = _meta(bench).get("type")
                jobs[bench.name, "ref"] = pool.submit(
                    _compile, CXX, CONTEST_FLAGS, bench / "reference.cpp", tmp / f"{bench.name}_ref")
                if kind in ("memory", "ub"):
                    if HAS_SAN:
                        jobs[bench.name, "san"] = pool.submit(
                            _compile, "clang++", SAN_FLAGS, bench / "buggy.cpp", tmp / f"{bench.name}_san")
                else:
                    jobs[bench.name, "bug"] = pool.submit(
                        _compile, CXX, CONTEST_FLAGS, bench / "buggy.cpp", tmp / f"{bench.name}_bug")
        cls.builds = {key: job.result() for key, job in jobs.items()}

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def binary(self, bench: Path, tag: str) -> str:
        path, err = self.builds[bench.name, tag]
        if path is None:
            self.fail(f"{bench.name}: compile {tag} lỗi:\n{err}")
        return path

    def test_reference_passes_samples(self):
        for bench in BENCHES:
            with self.subTest(bench=bench.name):
                ref = self.binary(bench, "ref")
                for k, sample in enumerate(load_from_benchmark_dir(bench).samples, 1):
                    out = _run(ref, sample.input_text + "\n")
                    self.assertEqual(out.returncode, 0, f"sample {k}")
                    self.assertEqual(out.stdout.split(), sample.output_text.split(), f"sample {k}")

    def test_logic_samples_pass_flag(self):
        for bench in BENCHES:
            meta = _meta(bench)
            if meta.get("type") != "logic":
                continue
            with self.subTest(bench=bench.name):
                bug = self.binary(bench, "bug")
                passed = all(_run(bug, s.input_text + "\n").stdout.split() == s.output_text.split()
                             for s in load_from_benchmark_dir(bench).samples)
                self.assertEqual(passed, meta["samples_pass"])

    def test_bug_exposed_on_trigger(self):
        for bench in BENCHES:
            meta = _meta(bench)
            with self.subTest(bench=bench.name, type=meta.get("type")):
                trigger = _trigger(bench, meta)
                kind = meta["type"]
                if kind == "logic":
                    expected = _run(self.binary(bench, "ref"), trigger)
                    self.assertEqual(expected.returncode, 0, "reference lỗi trên trigger")
                    got = _run(self.binary(bench, "bug"), trigger)
                    self.assertNotEqual(got.stdout.split(), expected.stdout.split())
                elif kind in ("memory", "ub"):
                    if not HAS_SAN:
                        self.skipTest("cần clang++ có ASan/UBSan")
                    out = _run(self.binary(bench, "san"), trigger, env=SAN_ENV)
                    self.assertTrue(any(m in out.stderr for m in SAN_MARKERS), out.stderr[-2000:])
                else:
                    _run(self.binary(bench, "ref"), trigger, timeout=TLE_SECONDS)
                    with self.assertRaises(subprocess.TimeoutExpired):
                        _run(self.binary(bench, "bug"), trigger, timeout=TLE_SECONDS)


if __name__ == "__main__":
    unittest.main()
