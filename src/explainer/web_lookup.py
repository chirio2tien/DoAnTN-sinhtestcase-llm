# -*- coding: utf-8 -*-
"""Tra cứu tài liệu thuật toán trên mạng cho câu hỏi kiến thức của trợ giảng (ý định `concept` của qa.py).

Góp ý 20/11/2026: trợ giảng "bị bó quá vào cái code", hỏi về thuật toán hay bài khác thì không trả lời, "không gọi
tool mạng để tra thuật toán". Máy chủ tra trước rồi đưa đoạn trích vào prompt (LLM trả lời có nguồn); không có LLM thì
câu trả lời tự động đưa chính đoạn trích và đường dẫn.

Nguồn: vài trang cp-algorithms cho chủ đề hay gặp, rồi Wikipedia (tiếng Việt trước, tiếng Anh sau) qua API tìm kiếm.
Chỉ gửi đi tên thuật toán nhận ra trong câu hỏi, không gửi code hay cả câu hỏi. Kết quả lưu đĩa 7 ngày
(DOANTN_WEB_CACHE, mặc định .cache/web). Tắt: DOANTN_WEB_LOOKUP=0 (thực nghiệm, máy không có mạng). Mỗi lần tải chờ
tối đa TIMEOUT_S giây; lỗi mạng hay trang hỏng thì bỏ qua nguồn đó, trợ giảng vẫn trả lời.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

TIMEOUT_S = 6.0
MAX_BYTES = 600_000
EXCERPT_CHARS = 2200
TTL_S = 7 * 24 * 3600
_UA = "DoAnTN-tro-giang/1.0 (tra cuu thuat toan)"
_REPO = Path(__file__).resolve().parents[2]

# (từ khóa đã bỏ dấu, tên chủ đề để tìm trên Wikipedia, trang cp-algorithms hoặc None)
TOPICS = (
    (("dijkstra",), "Dijkstra's algorithm", "https://cp-algorithms.com/graph/dijkstra.html"),
    (("bfs", "breadth first", "tim kiem theo chieu rong", "duyet theo chieu rong"), "Breadth-first search",
     "https://cp-algorithms.com/graph/breadth-first-search.html"),
    (("dfs", "depth first", "tim kiem theo chieu sau", "duyet theo chieu sau"), "Depth-first search",
     "https://cp-algorithms.com/graph/depth-first-search.html"),
    (("bellman ford", "bellman-ford"), "Bellman–Ford algorithm", "https://cp-algorithms.com/graph/bellman_ford.html"),
    (("floyd",), "Floyd–Warshall algorithm",
     "https://cp-algorithms.com/graph/all-pair-shortest-path-floyd-warshall.html"),
    (("kruskal",), "Kruskal's algorithm", "https://cp-algorithms.com/graph/mst_kruskal.html"),
    (("prim",), "Prim's algorithm", "https://cp-algorithms.com/graph/mst_prim.html"),
    (("topo", "topological"), "Topological sorting", "https://cp-algorithms.com/graph/topological-sort.html"),
    (("segment tree", "cay phan doan", "interval tree"), "Segment tree",
     "https://cp-algorithms.com/data_structures/segment_tree.html"),
    (("fenwick", "binary indexed tree"), "Fenwick tree", "https://cp-algorithms.com/data_structures/fenwick.html"),
    (("dsu", "union find", "disjoint set", "hop nhat", "disjoint-set"), "Disjoint-set data structure",
     "https://cp-algorithms.com/data_structures/disjoint_set_union.html"),
    (("kmp", "knuth morris pratt", "prefix function"), "Knuth–Morris–Pratt algorithm",
     "https://cp-algorithms.com/string/prefix-function.html"),
    (("z function", "z-function"), "Z-function", "https://cp-algorithms.com/string/z-function.html"),
    (("hash", "bam chuoi", "ham bam"), "Rolling hash", "https://cp-algorithms.com/string/string-hashing.html"),
    (("sang nguyen to", "sang so nguyen to", "eratosthenes"), "Sieve of Eratosthenes",
     "https://cp-algorithms.com/algebra/sieve-of-eratosthenes.html"),
    (("tim kiem nhi phan", "chat nhi phan", "binary search"), "Binary search algorithm",
     "https://cp-algorithms.com/num_methods/binary_search.html"),
    (("quy hoach dong", "dynamic programming", "dp"), "Dynamic programming",
     "https://cp-algorithms.com/dynamic_programming/intro-to-dp.html"),
    (("tham lam", "greedy"), "Greedy algorithm", None),
    (("chia de tri", "divide and conquer"), "Divide-and-conquer algorithm", None),
    (("quay lui", "backtracking"), "Backtracking", None),
    (("hai con tro", "two pointer"), "Two pointers technique", None),
    (("tong tien to", "prefix sum", "mang cong don", "cong don"), "Prefix sum", None),
    (("trie",), "Trie", None),
    (("heap", "hang doi uu tien", "priority queue"), "Heap (data structure)", None),
    (("lca", "to tien chung"), "Lowest common ancestor", "https://cp-algorithms.com/graph/lca.html"),
    (("bitmask", "bit mask", "tap con bang bit"), "Mask (computing)", None),
    (("de quy", "recursion"), "Recursion (computer science)", None),
    (("do thi", "graph theory"), "Graph theory", None),
)


def _fold(text: str) -> str:
    import unicodedata

    text = unicodedata.normalize("NFD", (text or "").lower().replace("đ", "d"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def topics(question: str) -> list[tuple[str, str | None]]:
    """Chủ đề thuật toán nhắc tới trong câu hỏi: [(tên tra Wikipedia, trang cp-algorithms | None)], tối đa 2."""
    plain = " " + re.sub(r"[^a-z0-9]+", " ", _fold(question)) + " "
    out = []
    for keys, title, page in TOPICS:
        if any(f" {re.sub(r'[^a-z0-9]+', ' ', k)} " in plain for k in keys):
            out.append((title, page))
    return out[:2]


def enabled() -> bool:
    return os.environ.get("DOANTN_WEB_LOOKUP", "1") != "0"


def _cache_dir() -> Path:
    return Path(os.environ.get("DOANTN_WEB_CACHE") or _REPO / ".cache" / "web")


def _get(url: str) -> str | None:
    """Nội dung một URL (có cache đĩa); lỗi mạng / HTTP / quá lớn → None."""
    path = _cache_dir() / (hashlib.sha256(url.encode("utf-8")).hexdigest()[:32] + ".json")
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
        if time.time() - cached["ts"] < TTL_S:
            return cached["body"]
    except (OSError, ValueError, KeyError):
        pass
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            raw = r.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return None
        body = raw.decode("utf-8", errors="replace")
    except Exception:  # mất mạng, bị chặn, 404, hết giờ: bỏ qua nguồn này
        return None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"ts": time.time(), "url": url, "body": body}, ensure_ascii=False),
                        encoding="utf-8")
    except OSError:
        pass
    return body


# Đầu trang cp-algorithms ("Last update: … Created: …", "Translated", "From: e-maxx.ru"): chiếm chỗ trong đoạn trích, câu
# trả lời tự động từng đưa đúng dòng ngày cập nhật cho câu hỏi về Dijkstra (lượt thử 20/11/2026)
_BOILER = re.compile(r"(?:Last update:|Created:|Translated$|From: e-maxx|Contributors:|Table of contents$)", re.I)
_DROP = re.compile(r"<(script|style|nav|header|footer|aside)\b.*?</\1\s*>", re.S | re.I)


def html_text(page: str) -> str:
    """Chữ của trang HTML: phần <article> nếu có, bỏ script/menu, gộp khoảng trắng."""
    m = re.search(r"<article\b.*?</article\s*>", page, re.S | re.I)
    page = _DROP.sub(" ", m.group(0) if m else page)
    page = re.sub(r"<br\s*/?>|</p\s*>|</h\d\s*>|</li\s*>", "\n", page, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    lines = [re.sub(r"[ \t\r\f\v]+", " ", x.replace("¶", "")).strip() for x in text.split("\n")]
    return "\n".join(x for x in lines if x and not _BOILER.match(x))


# Đoạn nói về độ phức tạp, giới hạn, truy vết: lượt thử 21/11/2026 (lộ trình hội đồng mục 3.5) cho thấy đoạn trích chỉ
# là 1.312 ký tự phần mở đầu trang Dijkstra, còn độ phức tạp, cạnh âm, truy vết đường đi trong câu trả lời đều do LLM tự
# nhớ, dù giao diện ghi "Nguồn tra cứu: cp-algorithms".
_KEY_LINE = re.compile(r"complexity|\bO\(|negative|predecessor|restor|limitation|cannot|memory|time\b", re.I)


def excerpt(text: str, limit: int = EXCERPT_CHARS, head: int = 900) -> str:
    """Phần mở đầu (≈ head ký tự) + các dòng nói về độ phức tạp / giới hạn / truy vết, giữ thứ tự trong trang."""
    lines = [x for x in text.split("\n") if x.strip()]
    keep, size = [], 0
    for i, x in enumerate(lines):
        if size >= head:
            break
        keep.append(i)
        size += len(x) + 1
    for i, x in enumerate(lines):
        if i not in keep and _KEY_LINE.search(x) and size + len(x) < limit:
            keep.append(i)
            size += len(x) + 1
    out, prev = [], None
    for i in sorted(keep):
        if prev is not None and i != prev + 1:
            out.append("…")
        out.append(lines[i])
        prev = i
    return _clip("\n".join(out), limit)


def _clip(text: str, limit: int = EXCERPT_CHARS) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("\n"))
    return (cut[: end + 1] if end > limit // 2 else cut).rstrip() + " …"


def _wikipedia(title: str) -> dict | None:
    """Đoạn mở đầu bài Wikipedia gần nhất với `title`: tiếng Việt trước, không có thì tiếng Anh."""
    for lang in ("vi", "en"):
        api = f"https://{lang}.wikipedia.org/w/api.php?"
        found = _get(api + urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": title,
                                                    "srlimit": 1, "format": "json", "utf8": 1}))
        try:
            hit = json.loads(found or "")["query"]["search"][0]["title"]
        except (ValueError, KeyError, IndexError, TypeError):
            continue
        page = _get(api + urllib.parse.urlencode({"action": "query", "prop": "extracts", "exintro": 1,
                                                   "explaintext": 1, "titles": hit, "format": "json", "utf8": 1}))
        try:
            extract = next(iter(json.loads(page or "")["query"]["pages"].values()))["extract"]
        except (ValueError, KeyError, StopIteration, TypeError):
            continue
        if extract and extract.strip():
            url = f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(hit.replace(" ", "_"))
            return {"title": f"Wikipedia: {hit}", "url": url, "text": _clip(extract)}
    return None


def lookup(question: str, limit: int = 2) -> list[dict]:
    """[{title, url, text}] cho các chủ đề thuật toán trong câu hỏi; [] khi tắt, không nhận ra chủ đề, hay mất mạng."""
    if not enabled():
        return []
    out = []
    for title, page in topics(question):
        got = None
        if page:
            body = _get(page)
            text = html_text(body) if body else ""
            if len(text) > 200:
                got = {"title": f"cp-algorithms: {title}", "url": page, "text": excerpt(text)}
        got = got or _wikipedia(title)
        if got:
            out.append(got)
        if len(out) >= limit:
            break
    return out
