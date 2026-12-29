# -*- coding: utf-8 -*-
"""Thu thập đề Codeforces: URL hoặc dán tay → Problem + constraints."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from html import unescape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import yaml


@dataclass
class SampleTest:
    input_text: str
    output_text: str


@dataclass
class Problem:
    title: str
    statement: str
    samples: list[SampleTest] = field(default_factory=list)
    constraints_yaml: str = ""
    source_url: str | None = None
    rating_hint: int | None = None


def problem_to_dict(p: Problem) -> dict:
    return {
        "title": p.title,
        "statement": p.statement,
        "samples": [{"input": s.input_text, "output": s.output_text} for s in p.samples],
        "constraints_yaml": p.constraints_yaml,
        "source_url": p.source_url,
        "rating_hint": p.rating_hint,
        "limits": parse_limits(p.statement),  # trang chấm ghi giới hạn ở đầu đề (L07)
    }


def _strip_scripts(html: str) -> str:
    html = re.sub(r"<script\b[^>]*>[\s\S]*?</script>", " ", html, flags=re.I)
    html = re.sub(r"<style\b[^>]*>[\s\S]*?</style>", " ", html, flags=re.I)
    return html


def _extract_div_by_class(html: str, class_name: str) -> str:
    """Lấy nội dung <div class=\"... class_name ...\">…</div> (cân bằng thẻ)."""
    pat = re.compile(
        rf'<div([^>]*\bclass="[^"]*\b{re.escape(class_name)}\b[^"]*"[^>]*)>',
        re.I,
    )
    matches = list(pat.finditer(html))
    if not matches:
        return ""
    # Ưu tiên khối trong ttypography (bỏ link CSS trùng tên)
    chosen = matches[0]
    ttyp = html.find('class="ttypography"')
    if ttyp >= 0:
        for m in matches:
            if m.start() > ttyp:
                chosen = m
                break
    else:
        chosen = matches[-1]

    start = chosen.start()
    i = chosen.end()
    depth = 1
    while i < len(html) and depth > 0:
        nxt_open = html.find("<div", i)
        nxt_close = html.find("</div>", i)
        if nxt_close < 0:
            break
        if nxt_open >= 0 and nxt_open < nxt_close:
            depth += 1
            i = nxt_open + 4
        else:
            depth -= 1
            i = nxt_close + 6
    return html[start:i] if depth == 0 else html[start : start + 30000]


def _clean_tex(text: str) -> str:
    # \leq, \leqslant phải khớp cả lệnh: thay "\le" theo kiểu chuỗi biến "\leq" thành "≤q" và "\left" thành "≤ft",
    # regex ràng buộc không khớp, cận của n rơi về mặc định (góp ý 17/11/2026, bài 2232B nhận n ≤ 30)
    text = re.sub(r"\\(?:left|right)(?![a-zA-Z])", "", text)
    text = re.sub(r"\\le(?:q(?:slant)?)?(?![a-zA-Z])", "≤", text)
    text = re.sub(r"\\ge(?:q(?:slant)?)?(?![a-zA-Z])", "≥", text)
    text = re.sub(r"\\lt(?![a-zA-Z])", "<", text)
    # B12 (05/12/2026, đề 2292F): "u_i \ne v_i, c_i\in\{1,2\}" còn nguyên trên trang và bước trích không đọc ra u ≠ v,
    # c ∈ {1, 2}, nên bộ sinh tạo c = 51
    text = re.sub(r"\\neq?(?![a-zA-Z])", "≠", text)
    text = re.sub(r"\\notin(?![a-zA-Z])", "∉", text)
    text = re.sub(r"\\in(?![a-zA-Z])", "∈", text)
    text = re.sub(r"\\sum(?![a-zA-Z])", "Σ", text)
    text = re.sub(r"\\(?:ldots|dots|cdots)(?![a-zA-Z])", "…", text)
    text = re.sub(r"\\gt(?![a-zA-Z])", ">", text)
    text = re.sub(r"\$\$\$\\mathtt\{([^}]*)\}\$\$\$", r"\1", text)
    text = re.sub(r"\$\$\$\\mathrm\{([^}]*)\}\$\$\$", r"\1", text)
    text = re.sub(r"\$\$\$\\text\{([^}]*)\}\$\$\$", r"\1", text)
    text = re.sub(r"\$\$\$\\textbf\{([^}]*)\}\$\$\$", r"\1", text)
    text = re.sub(r"\$\$\$([^$]*?)\$\$\$", r"\1", text)
    text = re.sub(r"\$\$([^$]*?)\$\$", r"\1", text)
    text = re.sub(r"(?<!\$)\$([^$\n]+)\$(?!\$)", r"\1", text)
    # footnote markers còn sót: ^{\text{∗}}
    text = re.sub(r"\^\{?\\text\{[^}]*\}\}?", "", text)
    text = re.sub(r"\^\{?\\mathrm\{[^}]*\}\}?", "", text)
    # số mũ thật (10^{5}, 2^{31}, 10^{-6}, 2^{n}) giữ dạng 10^5 / 10^-6; ^{...} còn lại (\ast, \dagger…) là dấu chú thích
    text = re.sub(r"\^\{\s*([-−]?\s*\w+)\s*\}", lambda m: "^" + re.sub(r"\s+", "", m.group(1)).replace("−", "-"), text)
    text = re.sub(r"\^\{[^}]*\}", "", text)
    text = text.replace("\\_", "_").replace("\\{", "{").replace("\\}", "}")
    return text


def _clean(text: str) -> str:
    text = unescape(text or "")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</(?:p|div|li|h\d|tr)>", "\n", text, flags=re.I)
    text = re.sub(r"<li[^>]*>", "- ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = _clean_tex(text)
    text = text.replace("\xa0", " ").replace("\u2009", " ").replace("\u200b", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def _pre_inner(html: str) -> str:
    # CF mới: mỗi dòng trong <div class="test-example-line">
    if "test-example-line" in html:
        lines = re.findall(
            r'class="test-example-line[^"]*"[^>]*>([\s\S]*?)</div>',
            html,
            flags=re.I,
        )
        if lines:
            return "\n".join(_clean(x) for x in lines).strip()
    return _clean(html)


def _looks_like_junk(statement: str) -> bool:
    s = (statement or "").lstrip()
    if not s or len(s) < 20:
        return True
    bad_starts = ("window.", "function ", "var ", "let ", "const ", "gtag(", "/*")
    if any(s.startswith(b) for b in bad_starts):
        return True
    if "dataLayer" in s[:200] or "adjustViewport" in s[:400]:
        return True
    return False


def _section_text(block_html: str, class_name: str) -> str:
    part = _extract_div_by_class(block_html, class_name)
    if not part:
        return ""
    return _clean(part)


def _story_between_header_and_input(ps_html: str) -> str:
    """Lấy đoạn mô tả giữa .header và .input-specification."""
    header_html = _extract_div_by_class(ps_html, "header")
    if not header_html:
        return ""
    pos = ps_html.find(header_html)
    if pos < 0:
        return ""
    rest = ps_html[pos + len(header_html) :]
    cut = re.search(r'<div[^>]*class="[^"]*\binput-specification\b', rest, flags=re.I)
    chunk = rest[: cut.start()] if cut else rest[:4000]
    # thường là một <div>…</div> bao mô tả
    m = re.search(r"<div>([\s\S]*)</div>\s*$", chunk.strip(), flags=re.I)
    return _clean(m.group(1) if m else chunk)


def _build_statement(ps_html: str, title: str) -> str:
    """Ghép STATEMENT sạch: mô tả + Input + Output (+ Note), không kèm sample/JS."""
    if not ps_html:
        return ""

    header = _section_text(ps_html, "header")
    inp = _section_text(ps_html, "input-specification")
    out = _section_text(ps_html, "output-specification")
    note = _section_text(ps_html, "note")
    body = _story_between_header_and_input(ps_html)

    parts: list[str] = []
    if title:
        parts.append(title)
    if header:
        hm = re.search(r"time limit per test\s*([^\n]+)", header, re.I)
        mm = re.search(r"memory limit per test\s*([^\n]+)", header, re.I)
        meta = []
        if hm:
            meta.append(f"Time: {hm.group(1).strip()}")
        if mm:
            meta.append(f"Memory: {mm.group(1).strip()}")
        if meta:
            parts.append(" · ".join(meta))
    if body:
        parts.append(body)
    if inp:
        parts.append(inp if inp.lower().startswith("input") else "Input\n" + inp)
    if out:
        parts.append(out if out.lower().startswith("output") else "Output\n" + out)
    if note:
        parts.append(note if note.lower().startswith("note") else "Note\n" + note)
    return "\n\n".join(p for p in parts if p).strip()


def normalize_cf_url(url: str) -> str:
    """Chuẩn hóa URL CF về dạng problemset/contest có thể fetch."""
    url = (url or "").strip()
    if not url:
        raise ValueError("URL trống")
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    m = re.search(
        r"codeforces\.com/(?:problemset/problem|contest)/(\d+)/?(?:problem/)?([A-Za-z]\d*)",
        url,
        re.I,
    )
    host = (urlparse(url).hostname or "").lower()
    # Kiểm tra theo TÊN MÁY: chuỗi "codeforces.com" nằm ở path/query (http://10.0.0.1/?codeforces.com) không
    # được phép làm máy chủ tải trang nội bộ (SSRF)
    if host != "codeforces.com" and not host.endswith(".codeforces.com"):
        raise ValueError("Chỉ hỗ trợ URL codeforces.com")
    if m:
        cid, idx = m.group(1), m.group(2).upper()
        return f"https://codeforces.com/problemset/problem/{cid}/{idx}"
    return url.split("?")[0].rstrip("/")


def fetch_from_url(url: str, timeout: int = 20) -> Problem:
    """Tải HTML đề CF và parse. Fail → raise; caller dùng dán tay."""
    url = normalize_cf_url(url)
    req = Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            html = resp.read().decode("utf-8", errors="replace")
    except HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} khi tải đề — thử dán tay") from e
    except URLError as e:
        raise RuntimeError(f"Không kết nối được Codeforces: {e.reason}") from e

    problem = parse_codeforces_html(html, source_url=url)
    if _looks_like_junk(problem.statement):
        raise RuntimeError(
            "Không trích được STATEMENT (HTML CF đổi / bị chặn). Hãy dùng «Dán tay»."
        )
    if not problem.samples and len(problem.statement) < 40:
        raise RuntimeError("Parse thất bại (CF chặn hoặc HTML đổi) — hãy dán tay đề")
    return problem


def parse_codeforces_html(html: str, source_url: str | None = None) -> Problem:
    html = _strip_scripts(html)

    title_m = re.search(
        r'<div class="title">\s*([A-Za-z]\d*\.?\s*[^<]+)</div>',
        html,
    )
    title = _clean(title_m.group(1)) if title_m else "Unknown"
    if source_url:
        um = re.search(r"/problem/(\d+)/([A-Za-z]\d*)", source_url)
        if um and not re.match(r"^\d", title):
            rest = re.sub(r"^[A-Za-z]\d*\.?\s*", "", title).strip()
            title = f"{um.group(1)}{um.group(2).upper()} — {rest or title}"

    ps_html = _extract_div_by_class(html, "problem-statement")
    statement = _build_statement(ps_html, title)
    if _looks_like_junk(statement):
        # thử ttypography
        ttyp = _extract_div_by_class(html, "ttypography")
        if ttyp:
            statement = _build_statement(
                _extract_div_by_class(ttyp, "problem-statement") or ttyp,
                title,
            )

    samples: list[SampleTest] = []
    for inp, out in re.findall(
        r'<div class="input">[\s\S]*?<pre[^>]*>([\s\S]*?)</pre>[\s\S]*?'
        r'<div class="output">[\s\S]*?<pre[^>]*>([\s\S]*?)</pre>',
        html,
    ):
        samples.append(SampleTest(_pre_inner(inp), _pre_inner(out)))

    rating = None
    rm = re.search(r">\s*(\d{3,4})\s*<", _extract_div_by_class(html, "tag-box") or "")
    if rm:
        try:
            rating = int(rm.group(1))
        except ValueError:
            pass

    # SPEC ưu tiên từ input-specification
    spec_src = _section_text(ps_html, "input-specification") or statement
    problem = Problem(
        title=title,
        statement=statement,
        samples=samples,
        source_url=source_url,
        rating_hint=rating,
    )
    problem.constraints_yaml = extract_constraints_from_text(
        spec_src + "\n" + statement, samples=samples
    )
    return problem


_EXAMPLE_HEAD = re.compile(r"(?im)^[ \t]*(?:#+[ \t]*)?(?:examples?|samples?(?:[ \t]+tests?)?|ví[ \t]*dụ(?:[ \t]+mẫu)?)"
                           r"(?:[ \t]*\d+)?[ \t]*:?[ \t]*$")
_SAMPLE_IO_HEAD = re.compile(r"(?im)^[ \t]*(?:#+[ \t]*)?sample[ \t]+input")
_NOTE_HEAD = re.compile(r"(?im)^[ \t]*(?:#+[ \t]*)?(?:notes?|ghi[ \t]*chú|giải[ \t]*thích)[ \t]*:?[ \t]*$")
_IO_LINE = re.compile(r"(?i)^[ \t]*(?:#+[ \t]*)?(?:sample[ \t]+)?(input|output|đầu[ \t]*vào|đầu[ \t]*ra)"
                      r"(?:[ \t]*copy)?(?:[ \t]*\d+)?[ \t]*:?[ \t]*$")
# Đề kiểu Themis / HSG: ví dụ ghi tên tệp (CHIA.INP / CHIA.OUT) thay cho Input / Output — một dòng chỉ có tên tệp, hoặc
# dòng đầu của bảng 2 cột (dán từ Word: hai ô cách nhau bởi tab; markdown: | CHIA.INP | CHIA.OUT |)
_FILE_LINE = re.compile(r"(?im)^[ \t]*(?:#+[ \t]*)?[\w-]+\.(inp|in|out|ans)[ \t]*:?[ \t]*$")
_FILE_TABLE = re.compile(r"(?im)^[ \t]*\|?[ \t]*[\w-]+\.(?:inp|in)[ \t]*[\t|][ \t]*[\w-]+\.(?:out|ans)[ \t]*\|?[ \t]*$")


def _first_file_sample(text: str) -> re.Match | None:
    """Dòng tên tệp input mở đầu ví dụ kiểu Themis. Bảng đầu đề HSG dán từ Word (Tên bài / File dữ liệu / File kết quả,
    mỗi ô một dòng) có CHIA.INP rồi ngay sau là CHIA.OUT: đó là tiêu đề, ví dụ còn ở phía sau."""
    for m in _FILE_LINE.finditer(text):
        if m.group(1).lower() in ("inp", "in"):
            nxt = next((line for line in text[m.end():].splitlines() if line.strip()), "")
            if not _FILE_LINE.match(nxt):
                return m
    return None


def _heading_samples(text: str) -> list[SampleTest]:
    """Ví dụ có tiêu đề Input/Output không kèm dấu ':' — chép từ trang Codeforces (Examples / InputCopy /
    OutputCopy), Sample Input 1 / Sample Output 1, Ví dụ / Đầu vào / Đầu ra, tên tệp kiểu Themis (CHIA.INP /
    CHIA.OUT, dọc hoặc bảng 2 cột). Chỉ đọc từ tiêu đề ví dụ trở đi để không nhầm với mục mô tả Input/Output của
    đề; dừng ở Note / Ghi chú."""
    m = _EXAMPLE_HEAD.search(text)
    start = m.end() if m else None
    if start is None:
        m = _SAMPLE_IO_HEAD.search(text) or _first_file_sample(text) or _FILE_TABLE.search(text)
        start = m.start() if m else None
    if start is None:
        return []
    body = text[start:]
    note = _NOTE_HEAD.search(body)
    if note:
        body = body[: note.start()]
    pairs: list[dict] = []
    block: dict[str, list[str]] = {}
    cur, table = None, False
    for line in body.splitlines():
        if _FILE_TABLE.match(line):  # bảng 2 cột: mỗi dòng sau = ô input | ô output, hết bảng ở dòng trống
            if "output" in block:
                pairs.append(block)
            block, cur, table = {"input": [], "output": []}, None, True
            continue
        if table:
            if not line.strip():
                table = False
                continue
            cells = [c.strip() for c in (line.strip().strip("|").split("|") if "|" in line else line.split("\t"))]
            if all(set(c) <= set("-: ") for c in cells):
                continue  # dòng kẻ |---|---| của bảng markdown
            for side, cell in zip(("input", "output"), cells):
                if cell:
                    block[side].append(cell)
            continue
        io = _IO_LINE.match(line) or _FILE_LINE.match(line)
        if io:
            cur = "output" if re.match(r"(?i)out|ans|đầu[ \t]*ra", io.group(1)) else "input"
            if cur == "input" and "output" in block:
                pairs.append(block)
                block = {}
            block[cur] = []
        elif cur and not _EXAMPLE_HEAD.match(line) and not line.strip().startswith("```"):
            block[cur].append(line)
    if "output" in block:
        pairs.append(block)
    return [SampleTest("\n".join(b["input"]).strip(), "\n".join(b["output"]).strip())
            for b in pairs if "input" in b]


_COLON_INPUT = re.compile(r"(?im)^[ \t]*(?:#+[ \t]*)?(?:sample\s*\d*\s*)?input\s*:")


def strip_samples(text: str) -> str:
    """Phần đề đứng trước mục ví dụ, tìm theo cùng thứ tự parse_pasted tìm ví dụ (tiêu đề Ví dụ / Examples / Sample n,
    "Sample Input", tên tệp Themis, rồi dấu "Input:"). Dùng khi ghi đề kèm ví dụ theo định dạng chuẩn (problem.md của
    gói Bộ đề CLB) để ví dụ không xuất hiện hai lần."""
    for find in (_EXAMPLE_HEAD.search, _SAMPLE_IO_HEAD.search, _first_file_sample, _FILE_TABLE.search,
                 _COLON_INPUT.search):
        m = find(text or "")
        if m:
            return text[: m.start()]
    return text or ""


_HIDDEN = re.compile("[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad\ud800-\udfff\x00-\x08\x0e-\x1f\x7f]")
_SPACES = re.compile("[\u00a0\u2000-\u200a\u202f\u205f\u3000\x0b\x0c]")
# chữ, số toàn góc (１ ａ) và chữ nghiêng / đậm kiểu toán (𝑛 𝟓 ℎ); không đổi số mũ ⁵ như NFKC cả đoạn
_WIDE = re.compile("[\uff0b\uff0d\uff10-\uff19\uff21-\uff3a\uff41-\uff5a\u210e\U0001d400-\U0001d7ff]")


def clean_chars(text: str) -> str:
    """Đưa ký tự lạ khi chép đề từ web / PDF về ký tự thường (góp ý 28/12/2026): dấu cách không ngắt, dấu trừ dài, ký tự
    ẩn, số toàn góc nằm trong ví dụ làm code đúng đọc sai input (WA oan); chữ Việt có dấu tách rời (NFD) làm mất ví dụ."""
    text = re.sub("\r\n?|[\u2028\u2029]", "\n", text)
    text = _SPACES.sub(" ", _HIDDEN.sub("", text))
    text = _WIDE.sub(lambda m: unicodedata.normalize("NFKC", m.group()), unicodedata.normalize("NFC", text))
    return re.sub(r"(?<!\S)–(?=\d)", "-", text.replace("\u2212", "-"))


def parse_pasted(text: str) -> Problem:
    """Parse đề dán tay: tách sample theo Input/Output markers."""
    text = clean_chars(text or "").strip()
    if not text:
        raise ValueError("Nội dung dán trống")

    title = "Pasted problem"
    first_line = text.splitlines()[0] if text else title
    if len(first_line) < 100:
        title = first_line.lstrip("# ").strip() or title

    def strip_fence(s: str) -> str:
        s = s.strip()
        m = re.search(r"```(?:\w+)?\s*\n([\s\S]*?)```", s)
        if m:
            return m.group(1).strip()
        s = re.sub(r"^```\w*\s*", "", s)
        s = re.sub(r"```[\s\S]*$", "", s)
        s = re.split(r"\n#{1,3}\s+|\n(?=(?:###\s*)?(?:Sample|Input|Output)\b)", s, maxsplit=1)[0]
        return s.strip()

    samples: list[SampleTest] = []
    head = _EXAMPLE_HEAD.search(text)  # có tiêu đề Ví dụ: "Input: …" của phần mô tả phía trên không phải ví dụ
    parts = re.split(r"(?i)(?:###\s*)?(?:sample\s*\d*\s*)?\binput\s*:", text[head.end():] if head else text)
    for part in parts[1:]:
        out_split = re.split(r"(?i)(?:###\s*)?\boutput\s*:", part, maxsplit=1)
        if len(out_split) == 2:
            inp = strip_fence(out_split[0])
            out_raw = re.split(
                r"(?i)(?:###\s*)?(?:sample\s*\d*|input\s*:)", out_split[1], maxsplit=1
            )[0]
            out = strip_fence(out_raw)
            if inp or out:
                samples.append(SampleTest(inp, out))
    if not samples:
        samples = _heading_samples(text)

    problem = Problem(title=title, statement=_clean_tex(text), samples=samples)
    problem.constraints_yaml = extract_constraints_from_text(
        problem.statement, samples=samples
    )
    return problem


_TL_RE = re.compile(r"(?i)\b(?:time limit(?: per test)?|time|giới hạn thời gian)\s*:?\s*(\d+(?:[.,]\d+)?)\s*"
                    r"(milliseconds?|ms|minutes?|mins?\b|phút|seconds?|s\b|giây)")
# Trần mỗi test: đề ghi 10 phút, 10 GB thì một code lặp vô hạn chiếm máy chấm cả lượt
MAX_TL_S, MAX_ML_MB = 10.0, 1024
_ML_RE = re.compile(r"(?i)\b(?:memory limit(?: per test)?|memory|giới hạn bộ nhớ)\s*:?\s*(\d+(?:[.,]\d+)?)\s*"
                    r"(megabytes?|mb|gigabytes?|gb|kilobytes?|kb)\b")


def parse_limits(text: str) -> dict:
    """Giới hạn thời gian (giây) và bộ nhớ (MB) ghi trong đề: dòng "Time: 1 second · Memory: 64 megabytes" mà
    parse_codeforces_html giữ từ phần đầu đề Codeforces, "Time limit: 2 seconds." của benchmark, hay "Giới hạn thời
    gian: 1 giây" của đề dán tay. Không ghi → None (máy chấm dùng mặc định). Báo cáo kiểm thử 03/12/2026, L07. Đề ghi quá
    trần → lấy MAX_TL_S, MAX_ML_MB."""
    tl = ml = None
    m = _TL_RE.search(text or "")
    if m:
        v = float(m.group(1).replace(",", "."))
        unit = m.group(2).lower()
        tl = min(MAX_TL_S, v * 60 if unit.startswith(("min", "ph")) else v / 1000 if unit.startswith("m") else v)
    m = _ML_RE.search(text or "")
    if m:
        v, unit = float(m.group(1).replace(",", ".")), m.group(2).lower()
        ml = min(MAX_ML_MB, int(v * 1024 if unit.startswith("g") else v / 1024 if unit.startswith("k") else v))
    return {"time_limit_s": tl, "memory_limit_mb": ml}


def load_from_benchmark_dir(path: str | Path) -> Problem:
    """Load problem.md + constraints.yaml từ thư mục benchmark."""
    root = Path(path)
    md = (root / "problem.md").read_text(encoding="utf-8")
    problem = parse_pasted(md)
    cy = root / "constraints.yaml"
    if cy.exists():
        problem.constraints_yaml = cy.read_text(encoding="utf-8")
    return problem


PROMPT_SAMPLE_MAX = 2000  # ký tự tối đa của một ví dụ khi gửi cho LLM; code vẫn chạy trên ví dụ đầy đủ


def clip_sample(text: str, limit: int = PROMPT_SAMPLE_MAX) -> str:
    """Ví dụ dài (đề n ≤ 5·10^5 kèm ví dụ cỡ lớn) chỉ giữ phần đầu khi gửi LLM: LLM cần thấy định dạng, không cần cả
    trăm nghìn số."""
    text = text or ""
    if len(text) <= limit:
        return text
    return text[:limit].rsplit("\n", 1)[0] + f"\n…(ví dụ dài {len(text)} ký tự, đã lược)"


def statement_without_long_samples(statement: str, samples, limit: int = PROMPT_SAMPLE_MAX) -> str:
    """Đề dán tay chứa nguyên văn các ví dụ. Thay mỗi ví dụ dài hơn limit trong đề bằng bản lược (limit = 0: bỏ hẳn,
    dùng để đo độ dài phần chữ của đề). Ví dụ ngắn (≤ 200 ký tự) luôn giữ: thay chuỗi ngắn như "6" sẽ xóa nhầm chữ số
    ở chỗ khác trong đề. samples: SampleTest, dict {input, output} hoặc chuỗi."""
    statement = statement or ""
    texts = []
    for s in samples or []:
        if isinstance(s, SampleTest):
            texts += [s.input_text, s.output_text]
        elif isinstance(s, dict):
            texts += [s.get("input") or s.get("input_text"), s.get("output") or s.get("output_text")]
        else:
            texts.append(s)
    for t in sorted({str(t or "").strip() for t in texts}, key=len, reverse=True):
        if len(t) > max(limit, 200) and t in statement:
            statement = statement.replace(t, clip_sample(t, limit) if limit else "")
    return statement


_NUM = r"(?:\d+\s*[⋅·*]\s*)?(?:10\^\d+|\d+\^\d+|\d+[eE]\d+|\d+)"


def _parse_hi(hi: str) -> int:
    """Parse 10^9 / 2*10^5 / 2⋅10^5 / 1e5."""
    hi = (hi or "").replace(" ", "").replace(",", "")
    hi = hi.replace("·", "*").replace("⋅", "*").replace(r"\cdot", "*")
    m = re.fullmatch(r"(\d+)\*(\d+)\^(\d+)", hi)
    if m:
        return int(m.group(1)) * (int(m.group(2)) ** int(m.group(3)))
    m = re.fullmatch(r"(\d+)\^(\d+)", hi)
    if m:
        return int(m.group(1)) ** int(m.group(2))
    if re.fullmatch(r"(?i)\d+e\d+", hi):
        return int(float(hi))
    m = re.fullmatch(r"(\d+)\*(\d+)", hi)
    if m:
        return int(m.group(1)) * int(m.group(2))
    return int(hi)


_LO = rf"(-?\s*{_NUM})"  # cận dưới có thể âm: -10^9 ≤ a_i, -1000000000 ≤ a_i


def _parse_lo(lo: str) -> int:
    lo = (lo or "").replace(" ", "")
    return -_parse_hi(lo[1:]) if lo.startswith("-") else _parse_hi(lo)


ASSUMED_MARK = "# Không đọc được cận trong đề, đang dùng mặc định:"
WIDENED_MARK = "# Ví dụ trong đề nằm ngoài cận đọc được, đã nới cận:"
_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def _widen_by_samples(data: dict, samples: list | None) -> list[str]:
    """Đối chiếu cận số nguyên đã đọc với ví dụ trong đề: ví dụ là input hợp lệ, nên giá trị của ví dụ nằm ngoài cận thì
    cận đọc sai (đề ghi "0 ≤ n" mà đọc ra 1 thì test n = 0 không bao giờ được sinh). Nới cận theo ví dụ, trả ghi chú
    "n = 0 nhỏ hơn cận dưới 1". Dạng input validator không đọc được thì bỏ qua."""
    from copy import deepcopy

    from src.generator.validation import parse_input

    ints = [f for f in data.get("input_format") or []
            if isinstance(f, dict) and f.get("type") in ("int", "integer", "int_array")]
    if not ints or not samples:
        return []
    loose = deepcopy(data)
    for f in loose.get("input_format") or []:
        if isinstance(f, dict) and f.get("type") in ("int", "integer", "int_array"):
            f.pop("min", None)
            f.pop("max", None)
    seen: dict[str, list[int]] = {}
    for s in samples:
        text = getattr(s, "input_text", None) or (s.get("input") if isinstance(s, dict) else "") or ""
        try:
            blocks = parse_input(text, loose)
        except Exception:  # noqa: BLE001 — ví dụ không đúng dạng đã suy ra: không dùng để đối chiếu
            continue
        for b in blocks:
            for f in ints:
                v = b.get(f["name"])
                seen.setdefault(f["name"], []).extend(v if isinstance(v, list) else [v] if isinstance(v, int) else [])
    notes = []
    for f in ints:
        vals = seen.get(f["name"])
        if not vals:
            continue
        lo, hi = min(vals), max(vals)
        if f.get("min") is not None and lo < int(f["min"]):
            notes.append(f"{f['name']} = {lo} nhỏ hơn cận dưới {f['min']}")
            f["min"] = lo
        if f.get("max") is not None and hi > int(f["max"]):
            notes.append(f"{f['name']} = {hi} lớn hơn cận trên {f['max']}")
            f["max"] = hi
    return notes


_LE = r"(?:≤|<=)"
_VARS = r"[a-zA-Z]\w*(?:\s*,\s*[a-zA-Z]\w*)*"


def _plain_bounds(text: str) -> str:
    """Các cách ghi cận khác → dạng "1 ≤ n ≤ 200000" (góp ý 28/12/2026: trước đây đọc ra 200 hoặc dùng mặc định 50):
    ⩽, =<, 10**5, 200,000, 200.000, 1 < n < X. Cận chỉ có một vế (n ≤ X, n không quá X, |x| ≤ X) thêm thành dòng ở cuối
    để cận hai vế có sẵn trong đề được ưu tiên; nhiều vế (subtask) thì lấy số lớn nhất."""
    text = re.sub(r"[⩽≦]|=<", "≤", text)
    text = re.sub(r"(\d)\*\*(?=\d)", r"\1^", text)
    # nhóm nghìn chỉ gộp ở vị trí của cận; đề có số thực thì 200.000 là số thập phân
    real = re.search(r"số thực|\breal\b|floating|decimal", text, re.I)
    group = r"[1-9]\d{0,2}(?:,\d{3})+" + ("" if real else r"|[1-9]\d{0,2}(?:\.\d{3})+")
    join = lambda m: re.sub(r"[.,](?=\d{3})", "", m.group())  # noqa: E731
    text = re.sub(rf"(?:≤|<=?|quá|exceed|at most)\s*(?:{group})(?![\d^]|[.,]\d)", join, text)
    text = re.sub(rf"(?<![\d.,^])(?:{group})(?=\s*(?:≤|<))", join, text)
    # dấu nhỏ hơn hẳn, khi có số ở cả hai đầu
    text = re.sub(rf"({_NUM}\s*(?:≤|<=?)\s*{_VARS})\s*<(?!=)\s*({_NUM})",
                  lambda m: f"{m.group(1)} ≤ {_parse_hi(m.group(2)) - 1}", text)
    text = re.sub(rf"(?<![\w^]){_LO}\s*<(?!=)\s*({_VARS}\s*{_LE}\s*{_NUM})",
                  lambda m: f"{_parse_lo(m.group(1)) + 1} ≤ {m.group(2)}", text)
    both = {n for m in re.finditer(rf"{_NUM}\s*{_LE}\s*({_VARS}(?:\s*{_LE}\s*{_VARS})*)\s*{_LE}\s*{_NUM}", text)
            for n in re.findall(r"[a-zA-Z]\w*", m.group(1))}
    one: dict[str, int] = {}
    for m in re.finditer(rf"(?<![\w|])({_VARS})\s*(≤|<=?)\s*({_NUM})(?![\d.])", text):
        if re.search(r"(?:nếu|khi|\bif|\bwhen)\s*$", text[:m.start()][-12:], re.I):
            continue  # "nếu n ≤ 2 thì in…" không phải giới hạn của đề
        for name in re.split(r"\s*,\s*", m.group(1)):
            if re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,3}", name) and name not in ("i", "j"):
                one[name] = max(one.get(name, 0), _parse_hi(m.group(3)) - (m.group(2) == "<"))
    for m in re.finditer(rf"(?<!\w)([a-zA-Z](?:_\w{{1,2}}|\d)?)\s+(?:không\s+(?:vượt\s+)?quá|(?:does|do)\s+not\s+exceed"
                         rf"|(?:is\s+)?at\s+most)\s+({_NUM})(?![\d.])", text, re.I):
        one[m.group(1)] = max(one.get(m.group(1), 0), _parse_hi(m.group(2)))
    lines = [f"1 ≤ {name} ≤ {hi}" for name, hi in one.items() if hi >= 1 and name not in both]
    for m in re.finditer(rf"\|\s*([a-zA-Z]\w*)\s*\|\s*{_LE}\s*({_NUM})(?![\d.])", text):
        if m.group(1) not in both | {"s", "t", "S", "T"}:  # |s| là độ dài xâu
            hi = _parse_hi(m.group(2))
            lines.append(f"-{hi} ≤ {m.group(1)} ≤ {hi}")
    return text + "".join("\n" + line for line in lines)


def extract_constraints_from_text(text: str, samples: list | None = None) -> str:
    """Regex bound + suy luận structure stdin từ sample/Input → constraints.yaml."""
    from .structure import merge_constraints_with_structure

    text = _clean_tex(clean_chars(text or ""))
    text = text.replace(r"\cdot", "⋅").replace(r"\times", "*")
    # số mũ viết bằng chữ số mũ: 10¹⁸ → 10^18 (trước đây đọc thành 10)
    text = re.sub(r"(\d)([⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: m.group(1) + "^" + m.group(2).translate(_SUP), text)
    # tích viết kiểu khác (góp ý 20/12/2026, "5×10^5" đọc ra 5): 5×10^5, 5 x 10^5, 5.10^5 → 5*10^5; 10^5*5 → 5*10^5
    text = re.sub(r"(\d)\s*(?:[×xX]|\.(?=10\^))\s*(?=10\^\d)", r"\1*", text)
    text = re.sub(r"\b(10\^\d+)\s*[*⋅·×]\s*(\d+)(?![\d^.])", r"\2*\1", text)
    # nhóm nghìn ngay sau ≤: "n ≤ 500 000" → 500000 (chỉ sau ≤, để không gộp các số cách nhau ở chỗ khác)
    text = re.sub(r"((?:≤|<=)\s*)(\d{1,3}(?:[ \u202f]\d{3})+)(?![\d^])",
                  lambda m: m.group(1) + re.sub(r"[ \u202f]", "", m.group(2)), text)
    statement, text = text, _plain_bounds(text)
    vars_found: list[dict] = []
    seen: set[str] = set()

    for m in re.finditer(
        rf"{_LO}\s*(?:≤|<=)\s*([a-zA-Z]\w*)\s*(?:≤|<=)\s*([a-zA-Z]\w*)\s*(?:≤|<=)\s*({_NUM})",
        text,
    ):
        lo, a, b, hi = m.group(1), m.group(2), m.group(3), m.group(4)
        hi_v = _parse_hi(hi)
        for name in (a, b):
            if name not in seen:
                seen.add(name)
                vars_found.append({"name": name, "type": "int", "min": _parse_lo(lo), "max": hi_v})

    patterns = [
        rf"{_LO}\s*(?:≤|<=)\s*([a-zA-Z]\w*)\s*(?:≤|<=)\s*({_NUM})",
        rf"{_LO}\s*(?:≤|<=)\s*([a-zA-Z]\w*(?:\s*,\s*[a-zA-Z]\w*)+)\s*(?:≤|<=)\s*({_NUM})",
    ]
    for pat in patterns:
        for m in re.finditer(pat, text):
            lo, names, hi = m.group(1), m.group(2), m.group(3)
            hi_v = _parse_hi(hi)
            for name in re.split(r"\s*,\s*", names):
                name = name.strip()
                if not name or name in seen:
                    continue
                seen.add(name)
                vars_found.append({"name": name, "type": "int", "min": _parse_lo(lo), "max": hi_v})

    # 1 ≤ a_i ≤ 10^9 / 1 ≤ ai ≤ 1e9
    for m in re.finditer(
        rf"{_LO}\s*(?:≤|<=)\s*a_?i\s*(?:≤|<=)\s*({_NUM})",
        text,
        flags=re.I,
    ):
        lo, hi = _parse_lo(m.group(1)), _parse_hi(m.group(2))
        if "ai" not in seen:
            seen.add("ai")
            vars_found.append({"name": "ai", "type": "int", "min": lo, "max": hi})

    # |s| / length of string: 1 ≤ |s| ≤ 100 / 1 ≤ n ≤ ... already covered as n
    for m in re.finditer(
        rf"(\d+)\s*(?:≤|<=)\s*\|?\s*s\s*\|?\s*(?:≤|<=)\s*({_NUM})",
        text,
        flags=re.I,
    ):
        lo, hi = int(m.group(1)), _parse_hi(m.group(2))
        if "n" not in seen:
            seen.add("n")
            vars_found.append({"name": "n", "type": "int", "min": lo, "max": hi})

    if not vars_found:
        vars_found = [{"name": "n", "type": "int", "min": 1, "max": 100}]

    data = merge_constraints_with_structure(
        vars_found, statement=statement, samples=samples
    )
    _edge_rules(data, text)
    _sum_limits(data, text)
    widened = _widen_by_samples(data, samples)
    out = yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    if widened:
        out = f"{WIDENED_MARK} {'; '.join(widened)}. Kiểm lại theo đề.\n" + out
    # Biến số nguyên mà đề không ghi được cận (hoặc regex không đọc ra): cận là giá trị mặc định, có thể nhỏ hơn đề
    # nhiều (n ≤ 30), test sinh ra không chạm cỡ tối đa. Ghi chú YAML ở đầu để trang chấm cảnh báo; parser bỏ qua.
    assumed = [f"{f['name']} ≤ {f['max']}" for f in data.get("input_format") or []
               if isinstance(f, dict) and f.get("type") == "int" and f.get("max") is not None
               and f.get("name") not in seen]
    if assumed:
        out = f"{ASSUMED_MARK} {', '.join(assumed)}. Sửa theo đề nếu sai.\n" + out
    return out


_SET = re.compile(r"([a-zA-Z]\w*)\s*∈\s*\{([^{}]*)\}")


def _base(name: str) -> str:
    """c_i, c_{i}, ci → c (tên thành phần của cạnh trong đề)."""
    return re.sub(r"_?\{?i\}?$", "", name) or name


def _edge_rules(data: dict, text: str) -> None:
    """Ràng buộc từng cạnh mà đề viết bằng chữ (B12, 2292F): u ≠ v / không khuyên → allow_self_loops: false; không cạnh
    lặp → allow_multi_edges: false; cận hoặc miền của thành phần thứ ba (1 ≤ w_i ≤ 10^9, c_i ∈ {1, 2}) → weight.
    Đầu mút 1..n validator đã kiểm sẵn."""
    el = next((f for f in data.get("input_format") or [] if isinstance(f, dict) and f.get("type") == "edge_list"), None)
    if el is None:
        return
    # tên các thành phần của cạnh: "three integers u_i, v_i, c_i" / "two integers a and b"; không có thì u, v, w
    # ("two integers n and m" của dòng kích thước đứng trước thì bỏ qua)
    m = next((x for x in re.finditer(r"(?:two|three|hai|ba) (?:integers|số nguyên)\s+([a-zA-Z]\w*)\s*(?:,|and|và)\s*"
                                     r"([a-zA-Z]\w*)(?:\s*(?:,|and|và)\s*([a-zA-Z]\w*))?", text, re.I)
              if not {_base(x.group(1)), _base(x.group(2))} <= {"n", "m", "t", "k", "q"}), None)
    ends = {_base(m.group(1)), _base(m.group(2))} if m else {"u", "v"}
    third = _base(m.group(3)) if m and m.group(3) else None
    loops = any({_base(x.group(1)), _base(x.group(2))} == ends
                for x in re.finditer(r"([a-zA-Z]\w*)\s*≠\s*([a-zA-Z]\w*)", text))
    if loops or re.search(r"self[- ]?loops?\s+(?:are|is)\s+not|no\s+self[- ]?loops?|without\s+self[- ]?loops?"
                          r"|không có khuyên|không có cạnh nối một đỉnh với chính nó", text, re.I):
        el["allow_self_loops"] = False
    if re.search(r"no\s+(?:multiple|parallel|multi)[- ]?edges|(?:multiple|parallel)\s+edges\s+(?:are|is)\s+not"
                 r"|at most one edge|không có (?:cạnh lặp|hai cạnh)", text, re.I):
        el["allow_multi_edges"] = False
    if int(el.get("arity") or 2) < 3:
        return
    names = [third] if third else ["w", "c", "d", "l", "x"]
    for sm in _SET.finditer(text):
        if _base(sm.group(1)) in names:
            vals = sorted({int(v) for v in re.findall(r"-?\d+", sm.group(2))})
            if vals:
                contiguous = vals == list(range(vals[0], vals[-1] + 1))
                el["weight"] = {"name": _base(sm.group(1)), **({"min": vals[0], "max": vals[-1]} if contiguous
                                                                else {"values": vals})}
                return
    for m2 in re.finditer(rf"{_LO}\s*(?:≤|<=)\s*([a-zA-Z]\w*)\s*(?:≤|<=)\s*({_NUM})", text):
        if _base(m2.group(2)) in names:
            el["weight"] = {"name": _base(m2.group(2)), "min": _parse_lo(m2.group(1)), "max": _parse_hi(m2.group(3))}
            return


def _sum_limits(data: dict, text: str) -> None:
    """"the sum of n over all test cases does not exceed 2⋅10^5", "Both the sum of n and the sum of m … do not exceed
    10^5", "Σ n ≤ 10^5" → sum_limits: {n: …} (B12). Chỉ đề nhiều test và biến có trong input_format."""
    ints = {f.get("name") for f in data.get("input_format") or [] if isinstance(f, dict)}
    if not any(isinstance(f, dict) and f.get("role") == "test_count" for f in data.get("input_format") or []):
        return
    limits = dict(data.get("sum_limits") or {})
    for sent in re.split(r"(?<=[.!?])\s+|\n", text):
        if not re.search(r"\bsum\b|Σ|tổng", sent, re.I):
            continue
        names = [n for n in re.findall(r"(?:\bsum\s+of\s+(?:the\s+)?(?:values\s+of\s+)?|Σ\s*|tổng\s+(?:các\s+)?)"
                                       r"([a-zA-Z]\w*)", sent, re.I) if n in ints]
        hi = re.search(rf"(?:exceed|≤|<=|at most|không vượt quá|không quá)\s*({_NUM})", sent, re.I)
        if names and hi:
            for n in names:
                limits.setdefault(n, _parse_hi(hi.group(1)))
    if limits:
        data["sum_limits"] = limits


def add_statement_rules(data: dict, statement: str) -> dict:
    """Thêm ràng buộc từng cạnh và giới hạn tổng đọc lại từ đề vào constraints đã lưu (B13): lượt chấm trước ngày
    05/12/2026 lưu YAML thiếu c ∈ {1, 2}, u ≠ v của đề 2292F nên trợ giảng không biết test `2 1 51` sai đề."""
    text = _clean_tex(statement or "")
    old = dict(data.get("sum_limits") or {})
    _edge_rules(data, text)
    _sum_limits(data, text)
    if old:
        data["sum_limits"] = {**(data.get("sum_limits") or {}), **old}
    return data


def extract_constraints(problem: Problem) -> str:
    return extract_constraints_from_text(problem.statement, samples=problem.samples)


def parse_constraints_yaml(text: str) -> dict:
    return yaml.safe_load(text) or {}
