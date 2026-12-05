# -*- coding: utf-8 -*-
"""Kiểm tra cấu hình trước khi mở máy chủ cho sinh viên.

    python scripts/preflight.py            # đọc .env của repo; thoát mã 1 nếu còn mục LỖI
    python scripts/preflight.py --strict   # mục CẢNH BÁO cũng tính là lỗi

Mỗi mục: LỖI (không nên mở máy chủ), CẢNH BÁO (chạy được nhưng nên sửa), OK. Script chỉ đọc cấu hình và trạng thái máy,
không sửa gì và không gọi LLM.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FAIL, WARN, OK = "LỖI", "CẢNH BÁO", "OK"
_LLM_KEYS = ("DEEPSEEK_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY",
             "GROQ_API_KEY", "DOANTN_LLM_API_KEY")
BACKUP_MAX_AGE_DAYS = 2


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def checks(sandbox: dict | None = None, backups: Path | None = None,
           system: str | None = None, db_hosts: dict | None = None) -> list[tuple[str, str, str]]:
    """[(mức, tên mục, giải thích)]. sandbox: {docker_active, image_present} (mặc định hỏi Docker thật); system: tên hệ
    điều hành (mặc định platform.system()); db_hosts: {tên máy: lần cuối} (mặc định đọc trong database)."""
    import platform

    out: list[tuple[str, str, str]] = []
    add = lambda level, name, text: out.append((level, name, text))  # noqa: E731

    if (system or platform.system()) != "Linux":
        # Kiểm thử của người dùng trên Windows + Docker Desktop: 6 test cô lập sandbox (tests/test_security.py) hỏng,
        # có test cho thấy bài nộp ghi đè được chương trình khác, vì thư mục gắn vào container không giữ quyền file.
        # Trên Linux cùng các test đó qua hết.
        add(FAIL, "Hệ điều hành", f"Máy chủ chạy {system or platform.system()}: cô lập sandbox chỉ kiểm thử trên "
                                  "Linux. "
                                  "Docker Desktop trên Windows không giữ quyền file của thư mục gắn vào container nên "
                                  "bài nộp ghi đè được chương trình khác. Chỉ dùng để thử trên máy mình.")

    if sandbox is None:
        from src.sandbox import runner

        sandbox = {"docker_active": runner._docker_daemon_up(), "image_present": runner._image_present()} \
            if _env("DOANTN_USE_DOCKER") not in ("0", "false", "False") else {"docker_active": False, "off": True}
    if sandbox.get("off"):
        add(FAIL, "Sandbox", "DOANTN_USE_DOCKER=0: code sinh viên nộp và code LLM viết chạy thẳng trên máy chủ.")
    elif not sandbox.get("docker_active"):
        add(FAIL, "Sandbox", "Docker không chạy. Khởi động Docker rồi kiểm lại.")
    elif not sandbox.get("image_present"):
        add(FAIL, "Sandbox", "Chưa có image sandbox: docker build -t doantn-sandbox docker/")
    else:
        add(OK, "Sandbox", "Docker chạy và có image sandbox.")
    if _env("DOANTN_ALLOW_LOCAL_SANDBOX") == "1":
        add(FAIL, "Sandbox", "DOANTN_ALLOW_LOCAL_SANDBOX=1 cho phép mở máy chủ khi không có sandbox. Bỏ biến này.")
    if _env("DOANTN_ALLOW_UNSAFE_LOCAL") == "1":
        add(FAIL, "Sandbox", "DOANTN_ALLOW_UNSAFE_LOCAL=1 cho phép chấm code không cách ly khi mất Docker. Bỏ biến này.")

    if _env("DOANTN_AUTH") == "0":
        add(FAIL, "Đăng nhập", "DOANTN_AUTH=0: ai cũng dùng được, không có lớp học, lịch sử, phân quyền.")
    else:
        add(OK, "Đăng nhập", "Bật (email trường).")
    admins = [x for x in _env("DOANTN_ADMIN_EMAILS").split(",") if x.strip()]
    if not admins:
        add(FAIL, "Quản trị", "DOANTN_ADMIN_EMAILS trống: tài khoản @tdmu.edu.vn đăng ký đầu tiên sẽ thành Quản trị.")
    elif any(a.strip().lower().endswith("@student.tdmu.edu.vn") for a in admins):
        add(WARN, "Quản trị", "Email Quản trị là email sinh viên (@student.tdmu.edu.vn). Máy chủ vẫn chạy, nhưng nên dùng "
                              "email cán bộ (@tdmu.edu.vn) của người chịu trách nhiệm máy chủ.")
    elif len(admins) > 1:
        add(WARN, "Quản trị", f"{len(admins)} email Quản trị. Nên chỉ một người.")
    else:
        add(OK, "Quản trị", "Một email Quản trị.")
    if not _env("DOANTN_SMTP_HOST"):
        add(WARN, "Xác minh email", "Chưa đặt DOANTN_SMTP_HOST: không xác minh email, không có quên mật khẩu; ai biết "
                                    "email của người khác cũng đăng ký được tài khoản mang email đó. Tài khoản "
                                    "@tdmu.edu.vn mới phải chờ Quản trị duyệt mới thành Giảng viên.")
    else:
        add(OK, "Xác minh email", "Có SMTP: đăng ký phải nhập mã gửi về hộp thư.")
    if _env("DOANTN_TRUST_TDMU_EMAIL") == "1":
        add(FAIL, "Duyệt giảng viên", "DOANTN_TRUST_TDMU_EMAIL=1: ai đăng ký email @tdmu.edu.vn cũng thành Giảng viên "
                                      "ngay, không cần xác minh hay duyệt. Chỉ dùng khi chạy thử nội bộ; bỏ biến này.")

    host = _env("DOANTN_HOST") or "127.0.0.1"
    proxy = _env("DOANTN_TRUST_PROXY") == "1"
    if host in ("127.0.0.1", "localhost", "::1"):
        if proxy:
            add(OK, "Mạng", "Nghe trên 127.0.0.1 sau reverse proxy (DOANTN_TRUST_PROXY=1). HTTPS do proxy lo.")
        else:
            add(WARN, "Mạng", "Nghe trên 127.0.0.1 mà DOANTN_TRUST_PROXY chưa bật. Nếu có reverse proxy phía trước thì "
                              "mọi người đều tới từ IP của proxy và được coi là máy chủ: đặt DOANTN_TRUST_PROXY=1.")
    else:
        add(FAIL if proxy else WARN, "Mạng",
            f"Nghe trực tiếp trên {host}" + (", lại tin header X-Forwarded-For (DOANTN_TRUST_PROXY=1): người ngoài giả "
                                             "được IP. Đặt DOANTN_HOST=127.0.0.1 sau proxy, hoặc bỏ TRUST_PROXY."
                                             if proxy else ": không có HTTPS, mật khẩu đi dạng chữ thường trên mạng. "
                                                           "Đặt sau reverse proxy có HTTPS."))
    if _env("DOANTN_DEBUG") == "1":
        add(FAIL, "Gỡ lỗi", "DOANTN_DEBUG=1 gửi traceback (đường dẫn, tên file trên máy chủ) ra trang.")
    if _env("DOANTN_RATE_LIMIT") == "0":
        add(FAIL, "Giới hạn lượt", "DOANTN_RATE_LIMIT=0 tắt giới hạn nộp bài, đăng nhập, hỏi đáp.")
    else:
        add(OK, "Giới hạn lượt", "Bật.")

    has_llm = any(_env(k) for k in _LLM_KEYS) and _env("DOANTN_LLM_MODE") not in ("off", "replay")
    if not has_llm:
        add(WARN, "LLM", "Không có API key (hoặc LLM tắt): chạy được, giải thích và hỏi đáp dùng nhánh tự động.")
    elif not _env("DOANTN_LLM_DAILY_TOKENS"):  # máy chủ web tự đặt trần mặc định, Quản trị đổi ở Quản lý › Máy LLM
        add(OK, "LLM", "Trần mặc định 2.000.000 token mỗi ngày, chỉnh ở Quản lý › Máy LLM.")
    elif not _env("DOANTN_LLM_DAILY_TOKENS").isdigit() or int(_env("DOANTN_LLM_DAILY_TOKENS")) <= 0:
        add(FAIL, "LLM", "DOANTN_LLM_DAILY_TOKENS không phải số dương: không có trần chi phí mỗi ngày.")
    else:
        add(OK, "LLM", f"Trần {int(_env('DOANTN_LLM_DAILY_TOKENS')):,} token mỗi ngày.".replace(",", "."))

    from src import db

    data = db.data_dir()
    if db.backend() == "turso":
        add(OK if _env("TURSO_AUTH_TOKEN") else FAIL, "Database",
            "Turso." if _env("TURSO_AUTH_TOKEN") else "Có TURSO_DATABASE_URL nhưng thiếu TURSO_AUTH_TOKEN.")
    else:
        probe = data if data.exists() else data.parent
        ok = os.access(probe, os.W_OK)
        add(OK if ok else FAIL, "Database", f"SQLite tại {data}." if ok else f"Không ghi được vào {probe}.")
    # P6 (05/12/2026): máy phát triển ghi chung database với production. Không mở database SQLite chưa có (không
    # tạo thư mục dữ liệu chỉ vì kiểm cấu hình).
    if db_hosts is None and (db.backend() == "turso" or data.exists()):
        from src import auth
        try:
            db_hosts = auth.db_hosts()
        except db.Error:
            db_hosts = None
    if db_hosts:
        from src.auth import SHARED_DB_DAYS, shared_db_hosts
        other = shared_db_hosts(db_hosts)
        add(WARN if other else OK, "Database dùng chung",
            f"Máy {', '.join(sorted(other))} cũng ghi vào database này trong {SHARED_DB_DAYS} ngày qua: lượt chấm thử "
            "trên máy đó lẫn vào dữ liệu thật. Cho máy phát triển một database riêng (deploy/README.md)." if other
            else "Không máy nào khác ghi vào database này gần đây.")
    free = shutil.disk_usage(data if data.exists() else ROOT).free / 2 ** 30
    add(OK if free >= 2 else WARN, "Đĩa", f"Còn {free:.1f} GB trống" + ("." if free >= 2 else ": dưới 2 GB."))

    folder = backups or ROOT / "backups"
    newest = max((p.stat().st_mtime for p in folder.glob("doantn-*.tar.gz")), default=None) if folder.is_dir() else None
    if newest is None:
        add(WARN, "Sao lưu", f"Chưa có bản sao lưu nào trong {folder}: python scripts/backup.py")
    elif time.time() - newest > BACKUP_MAX_AGE_DAYS * 86400:
        add(WARN, "Sao lưu", f"Bản sao lưu mới nhất đã {int((time.time() - newest) // 86400)} ngày. Kiểm lịch sao lưu.")
    else:
        add(OK, "Sao lưu", "Có bản sao lưu trong 2 ngày gần đây.")
    return out


def main(argv: list[str] | None = None) -> int:
    from dotenv import load_dotenv

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--strict", action="store_true", help="CẢNH BÁO cũng làm script thoát mã 1")
    p.add_argument("--env", default=str(ROOT / ".env"), help="file .env cần kiểm")
    p.add_argument("--backups", default=str(ROOT / "backups"), help="thư mục chứa bản sao lưu")
    args = p.parse_args(argv)
    load_dotenv(args.env)
    rows = checks(backups=Path(args.backups))
    for level, name, text in rows:
        print(f"[{level:^8}] {name}: {text}")
    bad = sum(r[0] == FAIL for r in rows)
    warn = sum(r[0] == WARN for r in rows)
    print(f"\n{bad} lỗi, {warn} cảnh báo.")
    return 1 if bad or (args.strict and warn) else 0


if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    sys.exit(main())
