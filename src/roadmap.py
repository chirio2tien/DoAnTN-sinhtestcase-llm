# -*- coding: utf-8 -*-
"""Lộ trình học: chuỗi chủ đề do giảng viên soạn, mỗi chủ đề gắn vài bài trong Bộ đề CLB, kèm gợi ý theo lỗi hay mắc.

Lộ trình lưu thành JSON trong bảng settings (khóa "roadmap", SQLite hoặc Turso, src/auth.py). Chưa ai soạn thì dùng
DEFAULT dựng từ 24 bài benchmarks/ (id gói = tên thư mục khi bấm "Tạo bộ đề mẫu"). Tiến độ và gợi ý lấy từ bảng
submissions của người đang đăng nhập. Gợi ý chỉ trỏ tới chủ đề, bài cần luyện và một câu tự kiểm tra; không nói cách
sửa bài nào.
"""

from __future__ import annotations

import json
import re

KEY = "roadmap"
MAX_TOPICS = 40
MAX_PROBLEMS = 40
RECENT = 30  # số lần nộp gần nhất dùng cho gợi ý
MIN_PROBLEMS = 2  # nhóm lỗi gặp ở ít nhất từng ấy bài khác nhau mới thành gợi ý

# nhóm lỗi → (nhãn, câu tự kiểm tra). Thứ tự là thứ tự hiện ô chọn ở trang Quản lý.
SKILLS = {
    "sai_ket_qua": ("Sai kết quả", "Trước khi nộp, tự liệt kê input nhỏ nhất, lớn nhất và các giá trị bằng nhau; "
                                   "đoán output của từng input rồi mới chạy."),
    "tran_so": ("Tràn số nguyên", "Ước lượng giá trị lớn nhất của từng biểu thức theo giới hạn đề; tích hai số "
                                  "cỡ 10^5 đã vượt int."),
    "chia_0": ("Chia cho 0", "Tìm mọi phép chia và phép lấy dư, hỏi xem mẫu có bằng 0 được với một input hợp lệ "
                             "không."),
    "bien_mang": ("Truy cập ngoài mảng", "Với mỗi a[i], ghi khoảng giá trị của i rồi so với kích thước mảng; để ý "
                                         "vòng lặp có đọc a[i + 1]."),
    "de_quy": ("Đệ quy quá sâu", "Ước lượng độ sâu đệ quy lớn nhất theo giới hạn đề; quá sâu thì đổi sang vòng lặp."),
    "tle": ("Quá thời gian", "Đếm số phép tính với n lớn nhất trước khi viết code; cỡ 10^8 phép tính đơn giản đã "
                             "chạm giới hạn 1 giây."),
    "loi_chay": ("Lỗi khi chạy khác", "Đọc dòng sanitizer báo ở thẻ Phản ví dụ; kiểm con trỏ, biến chưa khởi tạo, "
                                      "hàm thiếu return."),
}
_SANITIZER = {"stack-buffer-overflow": "bien_mang", "heap-buffer-overflow": "bien_mang",
              "global-buffer-overflow": "bien_mang", "out-of-bounds-index": "bien_mang",
              "signed-integer-overflow": "tran_so", "invalid-shift": "tran_so", "division-by-zero": "chia_0",
              "stack-overflow": "de_quy"}
_FROM_VERDICT = {"WA": "sai_ket_qua", "TLE": "tle", "RE": "loi_chay"}  # bài nộp lưu trước khi có trường "error"
_PKG_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")

DEFAULT = {"topics": [
    {"title": "Cài đặt và số học cơ bản",
     "note": "Đọc kỹ giới hạn, thử tay các giá trị nhỏ nhất như 1 và 2 trước khi nộp.",
     "problems": ["p001_example", "p002_elephant", "p003_domino", "p004_bananas", "p005_bear"],
     "skills": ["sai_ket_qua"]},
    {"title": "Kiểu dữ liệu, tràn số, chia cho 0",
     "note": "Ước lượng độ lớn của từng phép tính trước khi chọn kiểu; tìm chỗ mẫu số có thể bằng 0.",
     "problems": ["p016_area", "p017_water", "p009_different_divisors"],
     "skills": ["tran_so", "chia_0"]},
    {"title": "Mảng và chỉ số",
     "note": "Chỉ số chạy từ đâu tới đâu, mảng khai báo bao nhiêu phần tử.",
     "problems": ["p013_firstdrop", "p014_maxfreq", "p015_capitalize", "p018_stackreduce", "p008_advantage"],
     "skills": ["bien_mang"]},
    {"title": "Xâu và nhiều test trong một input",
     "note": "Mỗi test phải bắt đầu từ trạng thái sạch và đọc hết phần input của nó.",
     "problems": ["p010_distracted", "p011_last_year", "p022_alphabetical", "p023_increasing"],
     "skills": ["sai_ket_qua"]},
    {"title": "Tham lam và chia trường hợp",
     "note": "Viết ra mọi trường hợp trước khi code, tìm input rơi vào từng trường hợp.",
     "problems": ["p006_taxi", "p007_odd_selection", "p012_make_good", "p024_xxxxx"],
     "skills": ["sai_ket_qua"]},
    {"title": "Độ phức tạp thời gian",
     "note": "Ước lượng số phép tính với input lớn nhất trước khi viết code.",
     "problems": ["p019_tprimes", "p020_distinct_split", "p021_odd_divisor"],
     "skills": ["tle"]},
]}


def error_group(result: dict) -> str | None:
    """Nhóm lỗi của một lượt chấm (lỗi đầu tiên), None nếu không có lỗi luyện được (AC, CE, chưa có kết quả đúng)."""
    bugs = result.get("bugs") or []
    if not bugs:
        return _FROM_VERDICT.get(str((result.get("dmoj") or {}).get("verdict") or ""))
    bug = bugs[0]
    kind = bug.get("kind") or ""
    if kind == "logic_mismatch":
        return "sai_ket_qua"
    if kind == "tle":
        return "tle"
    if kind in ("memory_error", "undefined_behavior", "runtime_error"):
        san = bug.get("sanitizer") or (result.get("localization") or {}).get("sanitizer") or {}
        return _SANITIZER.get(san.get("kind") or "", "loi_chay") if isinstance(san, dict) else "loi_chay"
    return None


def _text(value, limit: int, what: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{what} phải là chữ")
    value = value.strip()
    if len(value) > limit:
        raise ValueError(f"{what} dài quá {limit} ký tự")
    return value


def normalize(data) -> dict:
    """Kiểm và chuẩn hóa lộ trình gửi lên → {"topics": [...]}; sai → ValueError (câu tiếng Việt)."""
    topics = data.get("topics") if isinstance(data, dict) else None
    if not isinstance(topics, list):
        raise ValueError("Lộ trình phải có danh sách chủ đề")
    if len(topics) > MAX_TOPICS:
        raise ValueError(f"Tối đa {MAX_TOPICS} chủ đề")
    out = []
    for i, t in enumerate(topics, 1):
        if not isinstance(t, dict):
            raise ValueError(f"Chủ đề {i} không đúng định dạng")
        title = _text(t.get("title") or "", 80, f"Tên chủ đề {i}")
        if not title:
            raise ValueError(f"Chủ đề {i} chưa có tên")
        probs = t.get("problems") or []
        skills = t.get("skills") or []
        if not isinstance(probs, list) or not isinstance(skills, list):
            raise ValueError(f"Chủ đề {i} không đúng định dạng")
        bad = [p for p in probs if not isinstance(p, str) or not _PKG_ID.fullmatch(p)]
        if bad:
            raise ValueError(f"Chủ đề {i}: mã bài không hợp lệ {str(bad[0])[:40]!r}")
        if len(probs) > MAX_PROBLEMS:
            raise ValueError(f"Chủ đề {i}: tối đa {MAX_PROBLEMS} bài")
        unknown = [s for s in skills if s not in SKILLS]
        if unknown:
            raise ValueError(f"Chủ đề {i}: không biết nhóm lỗi {str(unknown[0])[:40]!r}")
        out.append({"title": title, "note": _text(t.get("note") or "", 400, f"Ghi chú chủ đề {i}"),
                    "problems": list(dict.fromkeys(probs)), "skills": [s for s in SKILLS if s in skills]})
    return {"topics": out}


def load() -> tuple[dict, bool]:
    """(lộ trình, có phải bản giảng viên soạn). Bản lưu hỏng hoặc chưa có → DEFAULT."""
    from src import auth

    raw = auth.get_setting(KEY)
    if raw:
        try:
            return normalize(json.loads(raw)), True
        except ValueError:
            pass
    return normalize(DEFAULT), False


def save(data) -> dict:
    """Lưu bản giảng viên soạn; data = None → quay về DEFAULT."""
    from src import auth

    if data is None:
        auth.set_setting(KEY, "")
        return normalize(DEFAULT)
    roadmap = normalize(data)
    auth.set_setting(KEY, json.dumps(roadmap, ensure_ascii=False))
    return roadmap


def _suggest(rows: list[dict], topics: list[dict]) -> list[dict]:
    """Nhóm lỗi gặp ở ≥ MIN_PROBLEMS bài khác nhau trong các lần nộp gần nhất → chủ đề luyện và bài nên làm tiếp."""
    seen: dict[str, set] = {}
    for r in rows:
        if r.get("verdict") in ("AC", "AC?", "CE", "JE", ""):
            continue
        try:
            summary = json.loads(r.get("summary") or "{}")
        except ValueError:
            summary = {}
        if not isinstance(summary, dict):
            summary = {}
        group = summary.get("error") if "error" in summary else _FROM_VERDICT.get(r.get("verdict") or "")
        if group in SKILLS:
            seen.setdefault(group, set()).add(r.get("package") or r.get("problem"))
    ranked = sorted(((len(v), g) for g, v in seen.items() if len(v) >= MIN_PROBLEMS), key=lambda x: (-x[0], x[1]))
    out = []
    for n, group in ranked[:2]:
        train = [t for t in topics if group in t["skills"]]
        nxt = next(({k: p[k] for k in ("id", "title", "status")} for t in train for p in t["problems"]
                    if p["available"] and p["status"] != "ac"), None)
        label, tip = SKILLS[group]
        # available: số bài của các chủ đề luyện có trong kho; 0 thì trang không được nói "đã AC mọi bài"
        out.append({"skill": group, "label": label, "tip": tip, "problems": n,
                    "topics": [t["title"] for t in train], "next": nxt,
                    "available": sum(p["available"] for t in train for p in t["problems"])})
    return out


def _benchmark_title(pid: str) -> str | None:
    """Tên đề của bộ đề mẫu benchmarks/<pid>/problem.md (dòng "# ..."), cho bài lộ trình chưa nạp vào kho đề."""
    from pathlib import Path

    if not pid.replace("_", "").isalnum():
        return None
    path = Path(__file__).resolve().parents[1] / "benchmarks" / pid / "problem.md"
    try:
        first = path.read_text(encoding="utf-8").lstrip().splitlines()[0]
    except (OSError, IndexError):
        return None
    return first.lstrip("#").strip() or None


def view(email: str | None) -> dict:
    """Lộ trình cho trang chấm: tên bài, trạng thái từng bài (ac / tried / new), chủ đề đang học, gợi ý theo lỗi."""
    from src import api_run, auth

    roadmap, custom = load()
    titles = {p["id"]: p["title"] for p in api_run.list_packages()}
    progress = auth.package_progress(email) if email else {}
    topics, current = [], None
    for i, t in enumerate(roadmap["topics"]):
        probs = []
        for pid in t["problems"]:
            st = progress.get(pid) or {}
            # bài chưa có trong kho: tên trong bộ đề mẫu nếu có (báo cáo kiểm thử 03/12/2026, L05: hiện mã thô)
            probs.append({"id": pid, "title": titles.get(pid) or _benchmark_title(pid) or pid, "available": pid in titles,
                          "status": "ac" if st.get("ac") else "tried" if st.get("n") else "new"})
        avail = [p for p in probs if p["available"]]
        solved = sum(p["status"] == "ac" for p in avail)
        done = bool(avail) and solved == len(avail)
        if current is None and avail and not done:
            current = i
        topics.append({**t, "problems": probs, "solved": solved, "total": len(avail), "done": done,
                       "missing": len(probs) - len(avail)})
    suggestions = _suggest(auth.recent_submissions(email, RECENT), topics) if email else []
    return {"topics": topics, "current": current, "custom": custom, "progress": bool(email),
            "suggestions": suggestions, "recent": RECENT, "skills": {k: v[0] for k, v in SKILLS.items()}}
