import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.static_analysis import analyzer, clang_ast

ROOT = Path(__file__).resolve().parents[1]
HAVE_CLANG = clang_ast.available()
HAVE_CLANGXX = HAVE_CLANG and bool(shutil.which("clang++"))
HAVE_COV = HAVE_CLANGXX and bool(shutil.which("llvm-profdata") and shutil.which("llvm-cov"))

SINGLE_IF = """#include <cstdio>
int main() {
    int x;
    scanf("%d", &x);
    if (x > 0) printf("pos\\n");
    return 0;
}
"""

ELSE_IF = """#include <bits/stdc++.h>
using namespace std;

int sign(int x) {
    if (x > 0) return 1;
    else if (x < 0) return -1;
    else return 0;
}
int main() {
    int n;
    cin >> n;
    cout << sign(n) << "\\n";
    return 0;
}
"""

# f: vòng lặp + break/continue + do-while + switch; g: && || ?: for(;;); h: else-if + goto
LOOPS = """#include <cstdio>
int f(int n) {
    int s = 0;
    for (int i = 0; i < n; i++) {
        if (i % 3 == 0) continue;
        if (s > 100) break;
        s += i;
    }
    while (n > 0) { n /= 2; s++; }
    do { s--; } while (s > 50);
    switch (s % 4) {
        case 0: s = 1; break;
        case 1:
        case 2: s = 2; break;
        default: s = 3;
    }
    return s;
}
int g(int a, int b) {
    if (a > 0 && b > 0 || a == b) return a;
    for (;;) { if (a > b) break; a += 2; }
    return a < b ? a : b;
}
int h(int x) {
    if (x > 10) { x = 1; }
    else if (x > 5) { x = 2; }
    else if (x > 0) x = 3;
    else { goto done; }
    x *= 2;
done:
    return x;
}
int main() { int n; if (scanf("%d", &n) != 1) return 1; printf("%d %d %d\\n", f(n), g(n, 3), h(n)); return 0; }
"""

LAMBDAS = """#include <bits/stdc++.h>
using namespace std;
struct S { int v; bool ok() const { if (v > 0) return true; return false; } };
template <class T> T mx(T a, T b) { return a < b ? b : a; }
int main() {
    int n; cin >> n;
    vector<vector<int>> g(n);
    function<void(int,int)> dfs = [&](int u, int p) { for (int v : g[u]) if (v != p) dfs(v, u); };
    vector<int> a(n); sort(a.begin(), a.end(), [](int x, int y){ return x > y; });
    string s; getline(cin, s); scanf("%d", &n);
    do { n--; } while (n > 5);
    switch (n) { case 1: case 2: n++; break; default: break; }
    cout << mx(1, n) << endl;
}
"""

MACROS = """#include <cstdio>
#define rep(i,a,b) for(int i=(a);i<(b);++i)
#define N 100
#define int long long
const int M = 2e5 + 5;
const int MOD = 1e9 + 7;
int a[M];
signed main() {
    int n = 5, s = 0;
    rep(i,0,n) { if (a[i] > N && i % 3 == 0) s = (s + a[i]) % MOD; }
    printf("%lld\\n", s);
}
"""

SLICE = """#include <bits/stdc++.h>
using namespace std;
int main() {
    int n, k;
    cin >> n >> k;
    int unused = 7;
    long long s = 0;
    for (int i = 0; i < n; i++) {
        int x;
        cin >> x;
        if (x > k) s += x;
    }
    cout << unused << "\\n";
    if (s % 2 == 1) cout << "odd";
    return 0;
}
"""

SLICE_LOOP = """int f(int x) {
    int y = 0;
    while (x > 1) {
        y++;
        x = x / 2;
    }
    return y;
}
int main() { return f(10); }
"""


def _cfg(result: dict, name: str) -> dict:
    return next(g for g in result["cfg"]["functions"] if g["name"] == name)


def _branches(result: dict, name: str) -> list[dict]:
    return [b for b in result["branches"] if b["function"] == name]


def clang_dump_cfg(path: str) -> dict:
    """CFG của chính Clang (debug.DumpCFG): mỗi hàm → V, E, số terminator điều kiện."""
    r = subprocess.run(["clang++", "-fsyntax-only", "-w", "-Xclang", "-analyze",
                        "-Xclang", "-analyzer-checker=debug.DumpCFG", path],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    funcs, cur, term = {}, None, None
    for line in r.stderr.splitlines():
        if line and not line[0].isspace():
            cur = funcs.setdefault(re.search(r"(\w+)\s*\(", line).group(1), {"V": 0, "E": 0, "decisions": 0})
            continue
        s = line.strip()
        if re.match(r"\[B\d+", s):
            cur["V"] += 1
            term = None
        elif s.startswith("T: "):
            term = s[3:]
        elif s.startswith("Succs ("):
            succ = [t for t in s.split(":", 1)[1].split() if t != "NULL"]
            cur["E"] += len(succ)
            if term and not re.match(r"(break|continue|goto)\b", term) and len(succ) >= 2:
                cur["decisions"] += 1
    return funcs


@unittest.skipUnless(HAVE_CLANG, "libclang không khả dụng")
class ClangStructureTests(unittest.TestCase):
    def test_single_if_cyclomatic_two(self):
        g = _cfg(clang_ast.analyze_source(SINGLE_IF), "main")
        self.assertEqual((g["V"], g["E"], g["cyclomatic"]), (6, 6, 2))
        self.assertGreaterEqual(g["cfg_ms"], 0)  # thời gian dựng CFG riêng, không gồm parse header
        self.assertEqual([n["kind"] for n in g["nodes"]].count("cond"), 1)
        self.assertEqual(sorted(e["label"] for e in g["edges"] if e["label"]), ["F", "T"])

    def test_else_if_chain_with_bits_stdcpp(self):
        r = clang_ast.analyze_source(ELSE_IF)
        self.assertEqual(r["errors"], [])
        self.assertGreater(r["parse_ms"], 0)
        self.assertEqual(r["functions"], [
            {"name": "sign", "start": 4, "end": 8, "params": ["x"]},
            {"name": "main", "start": 9, "end": 14, "params": []},
        ])
        self.assertEqual(r["branches"], [
            {"line": 5, "col": 9, "kind": "if", "cond": "x > 0", "function": "sign"},
            {"line": 6, "col": 14, "kind": "if", "cond": "x < 0", "function": "sign"},
        ])
        sign = _cfg(r, "sign")
        self.assertEqual((sign["V"], sign["E"], sign["cyclomatic"]), (7, 8, 3))
        exit_id = next(n["id"] for n in sign["nodes"] if n["kind"] == "exit")
        self.assertEqual(sum(e["dst"] == exit_id for e in sign["edges"]), 3)  # ba return
        self.assertEqual(_cfg(r, "main")["cyclomatic"], 1)
        self.assertEqual(r["constants"], [0])
        self.assertEqual(r["bva_hints"], {"x": [-1, 0, 1]})
        self.assertEqual(r["call_graph"], {"sign": [], "main": ["sign"]})
        self.assertEqual(r["loop_depth"], {"sign": 0, "main": 0})
        self.assertEqual(r["input_lines"], [11])

    def test_loops_switch_break_continue(self):
        r = clang_ast.analyze_source(LOOPS)
        fb = _branches(r, "f")
        self.assertEqual([(b["line"], b["kind"]) for b in fb], [
            (4, "for"), (5, "if"), (6, "if"), (9, "while"), (10, "do"), (11, "switch"),
            (12, "case"), (13, "case"), (14, "case"), (15, "case")])
        self.assertEqual([b["cond"] for b in fb if b["kind"] == "case"], ["0", "1", "2", "default"])
        self.assertEqual(fb[0]["cond"], "i < n")
        f = _cfg(r, "f")
        self.assertEqual(f["cyclomatic"], 9)  # 5 quyết định nhị phân + switch 4 nhánh (3) + 1
        sw = next(n["id"] for n in f["nodes"] if n["label"].startswith("switch"))
        self.assertEqual(sorted(e["label"] for e in f["edges"] if e["src"] == sw),
                         ["case 0", "case 1", "case 2", "default"])
        for_h = next(n["id"] for n in f["nodes"] if n["kind"] == "loop" and n["label"].startswith("for"))
        self.assertTrue(any(e["dst"] == for_h and e["label"] == "back" for e in f["edges"]))
        do_w = next(n["id"] for n in f["nodes"] if n["label"].startswith("do …"))
        do_b = next(n["id"] for n in f["nodes"] if n["label"] == "do")
        self.assertIn({"src": do_w, "dst": do_b, "label": "T"}, f["edges"])
        self.assertEqual(r["loop_depth"], {"f": 1, "g": 1, "h": 0, "main": 0})
        self.assertTrue({2, 3, 4, 50, 100, 5, 10} <= set(r["constants"]))
        self.assertEqual(r["bva_hints"]["s"], [49, 50, 51, 99, 100, 101])

    def test_and_or_ternary_and_infinite_for(self):
        r = clang_ast.analyze_source(LOOPS)
        self.assertEqual([(b["line"], b["col"], b["kind"], b["cond"]) for b in _branches(r, "g")], [
            (20, 9, "if", "a > 0 && b > 0 || a == b"), (20, 18, "and", "b > 0"), (20, 27, "or", "a == b"),
            (21, 20, "if", "a > b"), (22, 12, "ternary", "a < b")])  # for(;;) không phải nhánh
        self.assertEqual(_cfg(r, "g")["cyclomatic"], 3)  # &&, ||, ?: không tách nút CFG
        self.assertEqual(_cfg(r, "h")["cyclomatic"], 4)

    def test_lambda_method_template(self):
        r = clang_ast.analyze_source(LAMBDAS)
        self.assertEqual([(f["name"], f["start"], f["params"]) for f in r["functions"]], [
            ("ok", 3, []), ("mx", 4, ["a", "b"]), ("main", 5, []), ("dfs", 8, ["u", "p"]),
            ("lambda@9", 9, ["x", "y"])])
        self.assertEqual(r["call_graph"]["main"], ["mx"])
        self.assertEqual(r["call_graph"]["dfs"], ["dfs"])
        self.assertEqual(r["loop_depth"]["dfs"], 1)
        self.assertEqual([b["kind"] for b in _branches(r, "dfs")], ["for", "if"])
        self.assertEqual([b["cond"] for b in _branches(r, "main") if b["kind"] == "case"], ["1", "2", "default"])
        self.assertEqual(r["input_lines"], [6, 10])
        self.assertEqual(_cfg(r, "main")["cyclomatic"], 4)  # do-while + switch 3 nhánh

    def test_constants_macros_and_const_expressions(self):
        r = clang_ast.analyze_source(MACROS)
        self.assertTrue({200005, 100, 3, 1000000007} <= set(r["constants"]), r["constants"])
        self.assertEqual([f["name"] for f in r["functions"]], ["main"])
        self.assertEqual([b["kind"] for b in r["branches"]], ["for", "if", "and"])
        self.assertEqual(r["loop_depth"], {"main": 1})
        self.assertEqual(_cfg(r, "main")["cyclomatic"], 3)


@unittest.skipUnless(HAVE_CLANGXX, "cần libclang + clang++")
class ClangCrossCheckTests(unittest.TestCase):
    def test_decisions_and_cyclomatic_match_clang_cfg(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "x.cpp")
            path.write_text(LOOPS, encoding="utf-8")
            ref = clang_dump_cfg(str(path))
        r = clang_ast.analyze_source(LOOPS)
        self.assertEqual(set(ref), {"f", "g", "h", "main"})
        for name, c in ref.items():
            kinds = [b["kind"] for b in _branches(r, name)]
            # Clang: mỗi if/for/while/do/switch/&&/||/?: là một terminator điều kiện
            self.assertEqual(c["decisions"], sum(k != "case" for k in kinds), name)
            # CFG của ta không tách &&, ||, ?: → mỗi cái thiếu đúng 1 so với CFG Clang
            short = sum(k in ("and", "or", "ternary") for k in kinds)
            self.assertEqual(c["E"] - c["V"] + 2, _cfg(r, name)["cyclomatic"] + short, name)

    @unittest.skipUnless(HAVE_COV, "cần llvm-profdata + llvm-cov")
    def test_branch_positions_match_llvm_cov_regions(self):
        with tempfile.TemporaryDirectory() as d:
            src, exe = Path(d, "user.cpp"), Path(d, "user")
            src.write_text(LOOPS, encoding="utf-8")
            subprocess.run(["clang++", "-fprofile-instr-generate", "-fcoverage-mapping", str(src), "-o", str(exe)],
                           check=True, capture_output=True, timeout=120)
            subprocess.run([str(exe)], input="7\n", text=True,
                           encoding="utf-8", errors="replace", capture_output=True, timeout=30,
                           env={"LLVM_PROFILE_FILE": str(Path(d, "u.profraw"))})
            subprocess.run(["llvm-profdata", "merge", "-sparse", str(Path(d, "u.profraw")), "-o",
                            str(Path(d, "u.profdata"))], check=True, capture_output=True, timeout=60)
            out = subprocess.run(["llvm-cov", "export", str(exe), f"-instr-profile={Path(d, 'u.profdata')}",
                                  "-format=text", "-skip-expansions"], check=True, capture_output=True,
                                 text=True, encoding="utf-8", errors="replace", timeout=60).stdout
        data = json.loads(out)["data"][0]
        cov = {(b[0], b[1]) for f in data["files"] for b in f["branches"]}
        mine = {(b["line"], b["col"]) for b in clang_ast.analyze_source(LOOPS)["branches"] if b["kind"] != "switch"}
        self.assertEqual(mine, cov)


@unittest.skipUnless(HAVE_CLANG, "libclang không khả dụng")
class HeaderSearchTests(unittest.TestCase):
    """Gói pip libclang không tự tìm header chuẩn: máy chỉ có g++ (MinGW) hay không có compiler nào trước đây làm
    phân tích biên báo "bỏ qua: libclang: 'bits/stdc++.h' file not found"."""

    SRC = ("#include <bits/stdc++.h>\nusing namespace std;\nint main(){int n;cin>>n;vector<int>a(n);\n"
           "if(n==0)cout<<1;\nfor(int i=0;i<n;i++) if(a[i]>5) n--;}\n")

    def branches(self, which):
        from src.static_analysis import boundary

        for f in (clang_ast._parse, clang_ast._resource_dir, clang_ast._system_includes, boundary._parse):
            f.cache_clear()
        self.addCleanup(lambda: [f.cache_clear() for f in (clang_ast._parse, clang_ast._resource_dir,
                                                            clang_ast._system_includes, boundary._parse)])
        with patch.object(clang_ast.shutil, "which", side_effect=which):
            _, stubs = clang_ast.parse_tu(self.SRC)
            boundary.instrument(self.SRC)  # không RuntimeError
            return stubs, [(b["line"], b["kind"]) for b in clang_ast.analyze_source(self.SRC)["branches"]]

    @unittest.skipUnless(shutil.which("g++"), "cần g++")
    def test_gpp_include_dirs_without_clang(self):
        real = shutil.which
        self.assertEqual(self.branches(lambda n: real(n) if n in ("g++", "c++") else None),
                         (0, [(4, "if"), (5, "for"), (5, "if")]))

    def test_no_compiler_stubs_missing_headers(self):
        stubs, branches = self.branches(lambda n: None)
        self.assertGreater(stubs, 0)
        self.assertEqual(branches, [(4, "if"), (5, "for"), (5, "if")])


class UntypedMainTests(unittest.TestCase):
    """Code kiểu Codeforces "#define int long long" + "main()": g++ chỉ cảnh báo, Clang báo lỗi → trước đây mất hàm
    main trong CFG và bản build coverage hỏng, đồ thị không có đường đi."""

    SRC = ("#include <bits/stdc++.h>\nusing namespace std;\n#define int long long\n"
           "main(){ int t; cin>>t;\n  while(t--){ int x; cin>>x; if(x>0) cout<<x; }\n}\n")

    def test_compat_keeps_lines(self):
        from src.sandbox.runner import clang_compat

        fixed = clang_compat(self.SRC)
        self.assertIn("\nsigned main(){", fixed)
        self.assertEqual(fixed.count("\n"), self.SRC.count("\n"))
        self.assertIsNone(clang_compat("int main(){}\n"))
        self.assertIsNone(clang_compat("signed main(){}\n"))

    @unittest.skipUnless(HAVE_CLANG, "libclang không khả dụng")
    def test_main_kept_in_cfg(self):
        clang_ast._parse.cache_clear()
        r = clang_ast.analyze_source(self.SRC)
        self.assertIn("main", [f["name"] for f in r["cfg"]["functions"]])
        self.assertEqual([(b["line"], b["kind"]) for b in r["branches"]], [(5, "while"), (5, "if")])

    @unittest.skipUnless(HAVE_CLANGXX, "cần libclang + clang++")
    def test_coverage_build_compiles(self):
        from src.sandbox import runner

        with tempfile.TemporaryDirectory() as d, patch.object(runner, "USE_DOCKER", False):
            src = Path(d) / "a.cpp"
            src.write_text(self.SRC, encoding="utf-8")
            out = runner.compile_program(str(src), work_dir=d, mode="cov")
            self.assertTrue(Path(out).exists())
            self.assertEqual(src.read_text(encoding="utf-8"), self.SRC)  # file của người học giữ nguyên


@unittest.skipUnless(HAVE_CLANG, "libclang không khả dụng")
class BackwardSliceTests(unittest.TestCase):
    def test_slice_after_loop(self):
        # s ← s += x (dòng 11, trong for/if) ← x (9, 10) ← for (8: i, n) ← n, k (4, 5); bỏ 6, 13, 15
        self.assertEqual(clang_ast.backward_slice(SLICE, 14), [3, 4, 5, 7, 8, 9, 10, 11, 14])

    def test_slice_inside_loop(self):
        self.assertEqual(clang_ast.backward_slice(SLICE, 11), [3, 4, 5, 8, 9, 10, 11])

    def test_loop_carried_definition_after_condition(self):
        # x = x / 2 (dòng 5) nằm SAU điều kiện nhưng quay lại qua cạnh back; y không liên quan
        self.assertEqual(clang_ast.backward_slice(SLICE_LOOP, 3), [1, 3, 5])
        self.assertEqual(clang_ast.backward_slice(SLICE_LOOP, 7), [1, 2, 3, 4, 5, 7])

    def test_line_outside_function(self):
        self.assertEqual(clang_ast.backward_slice(SLICE, 1), [])


class ToDotTests(unittest.TestCase):
    def test_dot_shapes_edges_and_escaping(self):
        g = {"name": "main", "V": 4, "E": 4, "cyclomatic": 2,
             "nodes": [{"id": 0, "kind": "entry", "start": 1, "end": 1, "label": "main"},
                       {"id": 1, "kind": "exit", "start": 5, "end": 5, "label": "exit"},
                       {"id": 2, "kind": "cond", "start": 2, "end": 2, "label": 'if (s == "a")'},
                       {"id": 3, "kind": "block", "start": 3, "end": 4, "label": "x++"}],
             "edges": [{"src": 0, "dst": 2, "label": ""}, {"src": 2, "dst": 3, "label": "T"},
                       {"src": 2, "dst": 1, "label": "F"}, {"src": 3, "dst": 1, "label": ""}]}
        dot = clang_ast.to_dot(g)
        self.assertTrue(dot.startswith('digraph "main" {'))
        self.assertEqual(dot.count("->"), g["E"])
        self.assertIn('n2 [shape=diamond, label="L2: if (s == \\"a\\")"];', dot)
        self.assertIn('n3 [shape=box, label="L3-4: x++"];', dot)
        self.assertIn('n2 -> n3 [label="T"];', dot)


class AnalyzerFallbackTests(unittest.TestCase):
    def _write(self, d: str, text: str) -> str:
        path = Path(d, "buggy.cpp")
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_regex_when_libclang_unavailable(self):
        with tempfile.TemporaryDirectory() as d, patch.object(clang_ast, "available", return_value=False):
            r = analyzer.analyze_file(self._write(d, SINGLE_IF))
            with self.assertRaises(RuntimeError):
                clang_ast.analyze_source(SINGLE_IF)
        self.assertEqual(r["static_backend"], "regex")
        self.assertIsNone(r["clang"])
        self.assertEqual(r["constants"], analyzer.extract_constants_from_source(SINGLE_IF))
        self.assertEqual(r["cfg"], analyzer.rough_cfg_nodes(SINGLE_IF))
        self.assertEqual(r["source"], SINGLE_IF)

    def test_regex_when_parse_fails(self):
        with tempfile.TemporaryDirectory() as d, \
                patch.object(clang_ast, "available", return_value=True), \
                patch.object(clang_ast, "analyze_source", side_effect=RuntimeError("parse")):
            r = analyzer.analyze_file(self._write(d, SINGLE_IF))
        self.assertEqual((r["static_backend"], r["clang"]), ("regex", None))

    def test_python_source_skips_libclang(self):
        """Bài nộp Python: không parse bằng libclang (báo cáo không được ghi backend libclang)."""
        with tempfile.TemporaryDirectory() as d, \
                patch.object(clang_ast, "available", return_value=True), \
                patch.object(clang_ast, "analyze_source") as parse:
            path = Path(d, "buggy.py")
            path.write_text("w = int(input())\nif w % 2 == 0:\n    print('YES')\n", encoding="utf-8")
            r = analyzer.analyze_file(str(path))
        parse.assert_not_called()
        self.assertEqual((r["static_backend"], r["clang"]), ("regex", None))

    @unittest.skipUnless(HAVE_CLANG, "libclang không khả dụng")
    def test_missing_header_is_stubbed_not_fatal(self):
        # trước: header không tìm thấy là lỗi fatal → cả bài rơi về regex (mất CFG, phân tích biên)
        text = "#include <no_such_header_doantn.h>\nint main() { if (1 > 0) return 0; }\n"
        self.assertEqual([b["kind"] for b in clang_ast.analyze_source(text)["branches"]], ["if"])
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(analyzer.analyze_file(self._write(d, text))["static_backend"], "libclang")

    @unittest.skipUnless(HAVE_CLANG, "libclang không khả dụng")
    def test_deep_expression_does_not_kill_the_process(self):
        # code hợp lệ ~40 KB: AST sâu 20 000 tầng làm libclang tràn stack, chết cả tiến trình gọi nó (worker chấm,
        # hoặc server khi hỏi đáp) thay vì ném lỗi để rơi về regex
        with tempfile.TemporaryDirectory() as d:
            path = self._write(d, "int main() { int x = 0; x = " + "+".join(["1"] * 20000) + "; return x; }\n")
            code = ("import sys\nfrom src.static_analysis import analyzer\n"
                    "print(analyzer.analyze_file(sys.argv[1])['static_backend'])\n")
            r = subprocess.run([sys.executable, "-c", code, path], cwd=ROOT, capture_output=True, text=True,
                               encoding="utf-8", errors="replace",
                               timeout=300)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "regex"), r.stderr[-500:])

    @unittest.skipUnless(HAVE_CLANG, "libclang không khả dụng")
    def test_static_and_boundary_share_one_probe(self):
        # parse thử tốn ~2 s với bits/stdc++.h; phân tích tĩnh và đo biên parse cùng một source, nên mỗi lượt chấm chỉ
        # parse thử một lần (source dài hơn SAFE_CHARS: code ngắn không cần parse thử)
        from src.static_analysis import boundary

        src = "int main() { int x; std::cin >> x; if (x > 3) return 1; return 0; } // một lần\n" + "// chú thích\n" * 300
        for f in (clang_ast._crash_reason, clang_ast._parse, boundary._parse):
            f.cache_clear()
        with patch.object(clang_ast.subprocess, "run", wraps=clang_ast.subprocess.run) as run:
            clang_ast.analyze_source(src)
            boundary.instrument(src)
        probes = [c for c in run.call_args_list if c.args and c.args[0][:2] == [sys.executable, "-c"]]
        self.assertEqual(len(probes), 1)

    @unittest.skipUnless(HAVE_CLANG, "libclang không khả dụng")
    def test_libclang_fills_legacy_keys(self):
        with tempfile.TemporaryDirectory() as d:
            r = analyzer.analyze_file(self._write(d, SINGLE_IF))
        self.assertEqual(r["static_backend"], "libclang")
        self.assertEqual(r["cfg"], {"approx_nodes": 6, "approx_branches": 2, "ifs": 1, "loops": 0})
        self.assertTrue(set(analyzer.extract_constants_from_source(SINGLE_IF)) <= set(r["constants"]))
        self.assertEqual(r["clang"]["branches"][0]["cond"], "x > 0")


@unittest.skipUnless(HAVE_CLANG, "libclang không khả dụng")
class DumpCfgScriptTests(unittest.TestCase):
    def test_dot_and_summary(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "x.cpp")
            path.write_text(SINGLE_IF, encoding="utf-8")
            run = lambda *a: subprocess.run([sys.executable, str(ROOT / "scripts" / "dump_cfg.py"), str(path), *a],
                                            capture_output=True, text=True,
                                                encoding="utf-8", errors="replace", timeout=120, cwd=ROOT)
            dot, summary, js = run("--dot", "--function", "main"), run(), run("--json")
        self.assertEqual(dot.returncode, 0, dot.stderr)
        self.assertTrue(dot.stdout.startswith('digraph "main" {'))
        self.assertIn("main", summary.stdout)
        self.assertIn("cyclomatic", js.stdout)
        self.assertEqual(json.loads(js.stdout)["cfg"]["functions"][0]["cyclomatic"], 2)


if __name__ == "__main__":
    unittest.main()
