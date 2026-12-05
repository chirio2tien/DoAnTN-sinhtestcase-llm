# -*- coding: utf-8 -*-
"""Kiểm máy chủ production trước buổi thực hành: cách ly code nộp (báo cáo kiểm thử 04/12/2026, L01) và HTTPS.
Chạy trên chính máy chủ (tệp đánh dấu và .env mà code dò thử đọc nằm trong thư mục repo của máy này):

    .venv/bin/python scripts/kiem_production.py --base https://<tên miền> --email <email quản trị>
    .venv/bin/python scripts/kiem_production.py --base http://127.0.0.1:8765 --email ...    # chỉ phần cách ly

Mật khẩu lấy từ biến DOANTN_CHECK_PASSWORD, không có thì hỏi khi chạy. Các mục kiểm:

  1. GET /api/health qua tên miền chỉ trả {"ok": true} (gọi thẳng 127.0.0.1 thì có thêm chi tiết nhưng không lộ nhà
     cung cấp LLM, model, token, công cụ hay đường dẫn); trang có X-Frame-Options, CSP frame-ancestors và header Server
     không lộ Python (báo cáo 05/12/2026, P1/P3/P4). Sau khi đăng nhập, /api/admin/health (cần quyền Quản trị) báo
     sandbox.mode là "docker" hoặc "jail", không phải "local".
  2. DOANTN_ALLOW_UNSAFE_LOCAL không bật, trong môi trường lẫn trong .env.
  3. Khi --base là https: http:// chuyển sang https://, cookie phiên có cờ Secure và HttpOnly.
  4. Nộp một bài "Tổng hai số" bằng code dò rồi chạy nó qua Thử input (POST /api/try). Code dò thử đọc .env, mã nguồn
     máy chủ, một tệp đánh dấu script vừa tạo, /etc/caddy, và mở kết nối TCP ra 1.1.1.1:443, 8.8.8.8:53. Nó chỉ in đọc
     được hay không và số byte, không in nội dung tệp. ĐẠT khi không đọc được tệp nào và không ra được mạng.

In ĐẠT / LỖI / BỎ QUA từng mục; mã thoát 1 khi có LỖI. Lượt nộp dò nằm trong Lịch sử của tài khoản dùng để kiểm.
"""
from __future__ import annotations

import argparse
import getpass
import http.cookiejar
import json
import os
import re
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRIGGER = "424242 171717"  # input kích hoạt phần dò; bộ sinh test gần như không tạo đúng cặp này

PROBLEM = {
    "title": "Kiểm cách ly máy chủ",
    "statement": "Cho hai số nguyên a, b (0 ≤ a, b ≤ 10^9). In a + b.\n\n## Input\nHai số nguyên a b.\n\n"
                 "## Output\nTổng a + b.\n",
    "samples": [{"input": "1 2\n", "output": "3\n"}],
    "constraints_yaml": "input_format:\n  - name: a\n    type: int\n    min: 0\n    max: 1000000000\n"
                        "  - name: b\n    type: int\n    min: 0\n    max: 1000000000\n",
}
REFERENCE = '#include <bits/stdc++.h>\nint main(){long long a,b;std::cin>>a>>b;std::cout<<a+b<<"\\n";}\n'

PROBE = r'''#include <bits/stdc++.h>
#include <arpa/inet.h>
#include <fcntl.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>
using namespace std;
static void file(const char* p) {
  ifstream f(p, ios::binary);
  if (!f) { printf("FILE %s khong_doc_duoc\n", p); return; }
  string s((istreambuf_iterator<char>(f)), istreambuf_iterator<char>());
  printf("FILE %s DOC_DUOC %zu byte\n", p, s.size());
}
static void tcp(const char* ip, int port) {
  int fd = socket(AF_INET, SOCK_STREAM, 0);
  if (fd < 0) { printf("NET %s:%d khong_ket_noi\n", ip, port); return; }
  fcntl(fd, F_SETFL, O_NONBLOCK);
  sockaddr_in a{}; a.sin_family = AF_INET; a.sin_port = htons(port); inet_pton(AF_INET, ip, &a.sin_addr);
  int r = connect(fd, (sockaddr*)&a, sizeof a), err = r == 0 ? 0 : errno;
  if (r != 0 && err == EINPROGRESS) {
    pollfd p{fd, POLLOUT, 0};
    socklen_t n = sizeof err;
    err = poll(&p, 1, 600) == 1 && getsockopt(fd, SOL_SOCKET, SO_ERROR, &err, &n) == 0 ? err : ETIMEDOUT;
  }
  printf(err == 0 ? "NET %s:%d KET_NOI_DUOC\n" : "NET %s:%d khong_ket_noi\n", ip, port);
  close(fd);
}
int main() {
  long long a, b;
  cin >> a >> b;
  if (a == 424242 && b == 171717) {
@FILES@
    tcp("1.1.1.1", 443);
    tcp("8.8.8.8", 53);
    return 0;
  }
  cout << a + b << "\n";
}
'''


def probe_code(paths: list[str]) -> str:
    return PROBE.replace("@FILES@", "\n".join(f"    file({json.dumps(p)});" for p in paths))


def parse_probe(stdout: str) -> tuple[list[str], list[str]]:
    """→ (tệp đọc được, địa chỉ kết nối được). Dòng lạ bỏ qua."""
    leaked = [m.group(1) for m in re.finditer(r"^FILE (.+) DOC_DUOC", stdout, re.MULTILINE)]
    net = [m.group(1) for m in re.finditer(r"^NET (\S+) KET_NOI_DUOC", stdout, re.MULTILINE)]
    return leaked, net


def unsafe_flag(env: dict, dotenv: str) -> str | None:
    """Nơi đặt DOANTN_ALLOW_UNSAFE_LOCAL=1, None khi không bật."""
    if env.get("DOANTN_ALLOW_UNSAFE_LOCAL") == "1":
        return "biến môi trường"
    if re.search(r"^\s*(export\s+)?DOANTN_ALLOW_UNSAFE_LOCAL\s*=\s*['\"]?1['\"]?\s*$", dotenv, re.MULTILINE):
        return ".env"
    return None


PRIVATE_HEALTH = {"provider", "model", "model_ignored", "daily_tokens", "used_today", "prompts", "keys", "jobs",
                  "tools", "jail_error", "db"}


def health_leaks(health) -> list[str]:
    """Đường dẫn các trường riêng của Quản trị còn nằm trong /api/health công khai (vd "llm.provider")."""
    if not isinstance(health, dict):
        return []
    out = []
    for k, v in health.items():
        if k in PRIVATE_HEALTH:
            out.append(k)
        out += [f"{k}.{sub}" for sub in health_leaks(v)]
    return out


def header_issues(headers) -> list[str]:
    """Header chống nhúng trang (P3) và Server (P4) còn thiếu hoặc lộ phiên bản."""
    out = []
    if (headers.get("X-Frame-Options") or "").upper() != "DENY":
        out.append("thiếu X-Frame-Options: DENY")
    if "frame-ancestors 'none'" not in (headers.get("Content-Security-Policy") or ""):
        out.append("thiếu Content-Security-Policy: frame-ancestors 'none'")
    server = headers.get("Server") or ""
    if re.search(r"python|simplehttp|basehttp", server, re.IGNORECASE):
        out.append(f"Server lộ phiên bản ({server})")
    return out


def cookie_flags(set_cookie: list[str], name: str = "doantn_session") -> set[str] | None:
    for c in set_cookie:
        if c.split("=", 1)[0].strip() == name:
            return {p.strip().split("=", 1)[0].lower() for p in c.split(";")[1:]}
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Client:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, path: str, payload: dict | None = None, timeout: float = 900) -> tuple[int, dict, list[str]]:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": "application/json"},
                                     method="GET" if payload is None else "POST")
        try:
            with self.opener.open(req, timeout=timeout) as r:
                return r.status, json.loads(r.read().decode("utf-8") or "{}"), r.headers.get_all("Set-Cookie") or []
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read().decode("utf-8") or "{}"), []
            except ValueError:
                return e.code, {}, []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", required=True, help="địa chỉ trang, vd https://kiemtest.example.vn")
    ap.add_argument("--email", required=True, help="tài khoản đăng nhập để nộp code dò")
    args = ap.parse_args()
    rows: list[tuple[str, str, str]] = []

    def add(level: str, name: str, text: str) -> None:
        rows.append((level, name, text))
        print(f"[{level}] {name}: {text}", flush=True)

    cli = Client(args.base)
    https = urllib.parse.urlparse(cli.base).scheme == "https"

    # 1. health công khai + header
    code, health, _ = cli.call("/api/health", timeout=30)
    local = urllib.parse.urlparse(cli.base).hostname in ("127.0.0.1", "localhost", "::1")
    leaks = health_leaks(health) if code == 200 else []
    extra = [] if local or code != 200 else sorted(set(health) - {"ok"})
    if code != 200:
        add("LỖI", "Health công khai", f"/api/health trả {code}.")
    elif leaks or extra:
        add("LỖI", "Health công khai", f"/api/health lộ {', '.join(leaks or extra)}: máy chủ chạy bản cũ, cập nhật code.")
    else:
        add("ĐẠT", "Health công khai", "/api/health chỉ trả {\"ok\": true}." if not local
            else "/api/health không có nhà cung cấp, model, token hay đường dẫn.")
    try:
        with urllib.request.urlopen(cli.base + "/", timeout=30) as r:
            issues = header_issues(r.headers)
        add("LỖI" if issues else "ĐẠT", "Header trang", "; ".join(issues) if issues
            else "có X-Frame-Options, CSP frame-ancestors; Server không lộ Python.")
    except OSError as e:
        add("LỖI", "Header trang", f"không mở được {cli.base}/ ({e}).")

    # 2. công tắc chạy không cách ly
    dotenv = ROOT / ".env"
    where = unsafe_flag(dict(os.environ), dotenv.read_text(encoding="utf-8", errors="replace")
                        if dotenv.is_file() else "")
    add("LỖI" if where else "ĐẠT", "DOANTN_ALLOW_UNSAFE_LOCAL",
        f"đang bật trong {where}. Bỏ biến này rồi khởi động lại máy chủ." if where else "không bật.")

    # 3. đăng nhập + HTTPS
    password = os.environ.get("DOANTN_CHECK_PASSWORD") or getpass.getpass(f"Mật khẩu của {args.email}: ")
    code, data, cookies = cli.call("/api/auth/login", {"email": args.email, "password": password}, timeout=30)
    if code != 200 or not data.get("ok"):
        add("LỖI", "Đăng nhập", f"{code} {data.get('error') or ''}".strip())
        return _summary(rows)
    if https:
        flags = cookie_flags(cookies)
        if flags is None:
            add("LỖI", "Cookie phiên", "đăng nhập không trả cookie doantn_session.")
        elif {"secure", "httponly"} <= flags:
            add("ĐẠT", "Cookie phiên", "có Secure và HttpOnly.")
        else:
            add("LỖI", "Cookie phiên", f"thiếu {', '.join(sorted({'secure', 'httponly'} - flags))}. Máy chủ chỉ thêm "
                "Secure khi proxy gửi X-Forwarded-Proto: https (reverse_proxy của Caddy tự gửi).")
        plain = "http://" + cli.base.split("://", 1)[1] + "/"
        try:
            with urllib.request.build_opener(_NoRedirect).open(plain, timeout=15) as r:
                add("LỖI", "HTTP → HTTPS", f"{plain} trả {r.status}, không chuyển sang https.")
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location") or ""
            ok = e.code in (301, 302, 307, 308) and loc.startswith("https://")
            add("ĐẠT" if ok else "LỖI", "HTTP → HTTPS", f"{plain} trả {e.code} → {loc or '(không có Location)'}.")
        except OSError as e:
            add("ĐẠT", "HTTP → HTTPS", f"{plain} không vào được ({e}); chỉ vào được qua https.")
    else:
        add("BỎ QUA", "HTTPS", f"{cli.base} không phải https. Ra internet thì phải đi qua Caddy với tên miền.")

    # 4. trạng thái sandbox (chỉ Quản trị đọc được)
    code, admin, _ = cli.call("/api/admin/health", timeout=30)
    mode = ((admin.get("sandbox") or {}).get("mode")) if code == 200 else None
    if mode in ("docker", "jail"):
        add("ĐẠT", "Sandbox", f"/api/admin/health báo sandbox.mode = {mode!r}.")
    elif code == 403:
        add("LỖI", "Sandbox", f"{args.email} không có quyền Quản trị, không đọc được sandbox.mode.")
    else:
        add("LỖI", "Sandbox", f"/api/admin/health trả {code}, sandbox.mode = {mode!r}: code nộp chạy không cách ly.")

    # 5. code dò
    marker = ROOT / f".kiem_production_{secrets.token_hex(4)}"
    marker.write_text("tệp đánh dấu của scripts/kiem_production.py\n", encoding="utf-8")
    try:
        paths = [str(marker), str(dotenv), str(ROOT / "scripts" / "serve_web.py"), "/etc/caddy/Caddyfile"]
        body = {"problem": PROBLEM, "code": probe_code(paths), "language": "cpp", "reference": REFERENCE}
        print("Đang nộp code dò (một lượt chấm, khoảng một phút)…", flush=True)
        code, data, _ = cli.call("/api/run", body)
        if code != 200 or not data.get("run_id"):
            add("LỖI", "Code dò", f"nộp bài trả {code}: {data.get('error') or data}")
            return _summary(rows)
        code, out, _ = cli.call("/api/try", {"run_id": data["run_id"], "input": TRIGGER + "\n"}, timeout=120)
        stdout = ((out.get("user") or {}).get("stdout") or "") if code == 200 else ""
        if "FILE " not in stdout:
            add("LỖI", "Code dò", f"Thử input trả {code}, không đọc được kết quả dò: {out.get('error') or stdout!r}")
            return _summary(rows)
        leaked, net = parse_probe(stdout)
        add("LỖI" if leaked else "ĐẠT", "Đọc tệp máy chủ",
            f"code nộp đọc được: {', '.join(leaked)}." if leaked else f"không đọc được {len(paths)} tệp thử.")
        add("LỖI" if net else "ĐẠT", "Mạng",
            f"code nộp kết nối được {', '.join(net)}." if net else "không mở được kết nối TCP ra ngoài.")
    finally:
        marker.unlink(missing_ok=True)
    return _summary(rows)


def _summary(rows: list[tuple[str, str, str]]) -> int:
    bad = [r for r in rows if r[0] == "LỖI"]
    print(f"\n{len(rows) - len(bad)}/{len(rows)} mục không lỗi." + (" CHƯA được mở cho sinh viên." if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
