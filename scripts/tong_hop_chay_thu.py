# -*- coding: utf-8 -*-
"""Tổng hợp số liệu buổi chạy thử với sinh viên (docs/ke_hoach_san_pham.md mục 6) ra Markdown.

    python scripts/tong_hop_chay_thu.py                                    # mọi sinh viên, mọi lúc
    python scripts/tong_hop_chay_thu.py --class 3 --from 2026-12-01 --to 2026-12-15 --out chay_thu.md

Đọc database máy chủ đang cấu hình (SQLite trong DOANTN_DATA_DIR, hoặc Turso qua TURSO_DATABASE_URL), quyền Quản trị,
cùng cách tính với tab Hiệu quả của trang Quản lý (src/learning.py report). Chỉ in số tổng hợp, không in email hay câu
hỏi của sinh viên; dữ liệu từng cặp sinh viên × bài tải ở tab Hiệu quả (nút Tải CSV).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import auth, db, learning  # noqa: E402

ADMIN = {"email": "", "role": "admin"}
INTENT_VI = {"why_wrong": "Vì sao sai", "explain_flow": "Chạy tay", "optimize": "Tối ưu", "general": "Chung",
             "boundary": "Trường hợp biên", "off_topic": "Bị từ chối: ngoài phạm vi",
             "prompt": "Bị từ chối: hỏi lời dặn hệ thống", "code_request": "Xin code khi lời giải khóa",
             "concept": "Kiến thức thuật toán"}


def day(text: str | None, end: bool = False) -> float | None:
    """"YYYY-MM-DD" theo giờ máy → đầu ngày đó; end=True → đầu ngày hôm sau (ngày cuối tính trọn)."""
    if not text:
        return None
    ts = time.mktime(time.strptime(text, "%Y-%m-%d"))
    return time.mktime(time.localtime(ts + 36 * 3600)[:3] + (0, 0, 0, 0, 0, -1)) if end else ts


def pct(a: int, b: int) -> str:
    return f"{a} / {b} ({round(100 * a / b)}%)" if b else f"{a} / 0"


def num(v) -> str:
    return "–" if v is None else f"{v:g}"


def render(d: dict, scope: str) -> str:
    o, qa, rp = d["outcome"], d["qa"], d["reports"]
    out = [f"# Tổng hợp chạy thử\n\nPhạm vi: {scope}. Đọc lúc {time.strftime('%d/%m/%Y %H:%M')}.\n",
           f"Dữ liệu: {d['students']} sinh viên đã nộp bài, {d['pairs']} cặp sinh viên × bài. Một cặp từng sai khi có "
           "lần nộp WA, TLE, RE hoặc MLE trước lần AC đầu tiên. Không có nhóm đối chứng: các số là quan sát, không "
           "chứng minh trợ giúp làm sinh viên sửa được bài."
           + (" Số bài nộp chạm mức đọc tối đa, số liệu bị cắt: thu hẹp lớp hoặc khoảng ngày."
              if d["truncated"] else ""),
           "\n## Chỉ số chính\n", "| Chỉ số | Giá trị |", "|---|---|",
           f"| Cặp từng sai | {pct(o['trouble'], d['pairs'])} |",
           f"| Sửa được tới AC | {pct(o['fixed'], o['trouble'])} |",
           f"| AC mà trước đó không xem lời giải | {pct(o['fixed_no_solution'], o['trouble'])} |",
           f"| AC không dùng trợ giúp nào | {pct(o['fixed_alone'], o['trouble'])} |",
           f"| Số lần nộp tới AC, trung vị | {num(o['median_tries'])} |",
           f"| Phút từ lần sai đầu tới AC, trung vị | {num(o['median_minutes'])} |",
           f"| Viết câu tự giải thích sau khi sửa | {pct(o['reflected'], o['fixed'])} cặp đã sửa được |",
           f"| Câu trả lời trợ giảng bị đánh dấu Không | {pct(qa['unhelpful'], qa['voted'])} câu được đánh giá |",
           f"| Báo \"chấm sai\" được xác nhận | {pct(rp['wrong'], rp['wrong'] + rp['right'])} báo cáo đã kết luận,"
           f" {rp['open']} chờ xem |",
           "\n## Theo nhóm lỗi của lần sai đầu\n",
           "| Nhóm lỗi | Cặp từng sai | Đã AC | AC, không xem lời giải | Lần nộp tới AC (trung vị)"
           " | Phút tới AC (trung vị) |",
           "|---|---:|---:|---:|---:|---:|"]
    out += [f"| {g['label']} | {g['trouble']} | {g['fixed']} | {g['fixed_no_solution']} | {num(g['median_tries'])} |"
            f" {num(g['median_minutes'])} |" for g in d["groups"]] or ["| (chưa có) | | | | | |"]
    out += ["\n## Theo trợ giúp đã dùng trước khi AC\n", "| Trợ giúp cao nhất | Cặp từng sai | Đã AC |",
            "|---|---:|---:|"]
    out += [f"| {h['label']} | {h['pairs']} | {pct(h['fixed'], h['pairs'])} |" for h in d["help"]]
    out += ["\n## Đánh giá câu trả lời của trợ giảng\n",
            f"{qa['answers']} câu trả lời, {pct(qa['voted'], qa['answers'])} được đánh giá: {qa['helpful']} có ích, "
            f"{qa['unhelpful']} không.\n",
            "| Loại câu hỏi / nguồn | Câu trả lời | Được đánh giá | Có ích | Không |", "|---|---:|---:|---:|---:|"]
    rows = [(INTENT_VI.get(x["intent"], x["intent"]), x) for x in qa["by_intent"]]
    rows += [(f"Nguồn: {x['label']}", x) for x in qa["by_source"]]
    out += [f"| {label} | {x['answers']} | {x['voted']} | {x['helpful']} | {x['unhelpful']} |" for label, x in rows]
    why = [f"{d['reason_labels'].get(k, 'không nêu lý do') if k else 'không nêu lý do'}: {n}"
           for k, n in qa["reasons"].items() if n]
    if why:
        out.append(f"\nLý do chọn Không: {'; '.join(why)}.")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--class", dest="class_id", type=int, help="id lớp (tab Lớp học); bỏ trống = mọi sinh viên")
    ap.add_argument("--from", dest="start", help="ngày đầu, YYYY-MM-DD")
    ap.add_argument("--to", dest="end", help="ngày cuối (tính trọn ngày), YYYY-MM-DD")
    ap.add_argument("--out", help="ghi ra file thay vì in ra màn hình")
    args = ap.parse_args(argv)
    try:
        since, until = day(args.start), day(args.end, end=True)
    except ValueError:
        ap.error("ngày phải dạng YYYY-MM-DD")
    if since is not None and until is not None and since >= until:
        ap.error("--from phải trước --to")
    if db.backend() == "sqlite" and not (db.data_dir() / "doantn.db").exists():  # mở là tạo file rỗng, in toàn số 0
        ap.error(f"không thấy database {db.data_dir() / 'doantn.db'}: đặt DOANTN_DATA_DIR hoặc TURSO_DATABASE_URL")
    try:
        data = learning.report(ADMIN, args.class_id, since=since, until=until)
    except auth.AuthError as exc:  # không có lớp này
        ap.error(str(exc))
    scope = "mọi sinh viên"
    if args.class_id is not None:
        with auth._db() as con:
            name = con.execute("SELECT name FROM classes WHERE id = ?", (args.class_id,)).fetchone()["name"]
        scope = f"lớp \"{name}\" (id {args.class_id})"
    if args.start or args.end:
        scope += f", từ {args.start or 'đầu'} tới {args.end or 'nay'}"
    text = render(data, scope)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Đã ghi {args.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    sys.exit(main())
