"""Bố cục trang chấm và trang Quản lý (06/12/2026): thanh ngang hai hàng (tabs, mặc định) hoặc cuộn dọc như trước
(scroll). Người dùng chọn khi đăng ký hoặc bằng nút ở đầu trang; lựa chọn lưu theo tài khoản (cột users.layout). Phần
giao diện chạy trong Chromium thật (Playwright), tự bỏ qua khi máy thiếu node hoặc gói playwright. LLM tắt."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

from src import auth
from tests import test_auth
from tests.test_auth import DataDirCase
from tests.test_security import _load_serve_web
from tests.test_ui import NODE, ROOT, _have_playwright

PW = "12345678"
A, B, C = "a@student.tdmu.edu.vn", "b@student.tdmu.edu.vn", "c@student.tdmu.edu.vn"


class LayoutAccountTests(DataDirCase):
    def test_register_keeps_the_choice_and_unset_means_none(self):
        self.assertEqual(auth.register(A, PW, layout="scroll")["layout"], "scroll")
        self.assertEqual(auth.register(B, PW, layout="tabs")["layout"], "tabs")
        # chưa chọn (tài khoản cũ, hoặc giá trị lạ): None, trang tự dùng lựa chọn trên trình duyệt rồi tới "tabs"
        self.assertIsNone(auth.register(C, PW)["layout"])
        self.assertIsNone(auth.register("d@student.tdmu.edu.vn", PW, layout="grid")["layout"])
        self.assertEqual(auth.login(A, PW)[1]["layout"], "scroll")

    def test_set_layout_is_per_account(self):
        auth.register(A, PW, layout="scroll")
        auth.register(B, PW)
        self.assertEqual(auth.set_layout(B, "tabs")["layout"], "tabs")
        self.assertEqual(auth.set_layout(A, "tabs")["layout"], "tabs")
        self.assertEqual(auth.set_layout(A, "scroll")["layout"], "scroll")
        self.assertEqual({u["email"]: u["layout"] for u in auth.list_users()}, {A: "scroll", B: "tabs"})
        with self.assertRaises(auth.AuthError):
            auth.set_layout(A, "grid")


class LayoutServerTests(DataDirCase):
    client = test_auth.ServerAuthTests.client
    call = test_auth.ServerAuthTests.call

    @classmethod
    def setUpClass(cls):
        cls.web = _load_serve_web()
        cls.web.AUTH_ON = True
        cls.httpd = cls.web.ThreadingHTTPServer(("127.0.0.1", 0), cls.web.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_register_and_settings_endpoints(self):
        c = self.client()
        code, data = self.call(c, "/api/auth/register", {"email": A, "password": PW, "consent": True, "layout": "scroll"})
        self.assertEqual((code, data["user"]["layout"]), (200, "scroll"))
        self.assertEqual(self.call(c, "/api/auth/me", None)[1]["user"]["layout"], "scroll")
        code, data = self.call(c, "/api/me/settings", {"layout": "tabs"})
        self.assertEqual((code, data["user"]["layout"]), (200, "tabs"))
        self.assertEqual(self.call(c, "/api/me/settings", {"layout": "grid"})[0], 400)
        self.assertEqual(self.call(c, "/api/me/settings", {"layout": "<b>"})[0], 400)
        self.assertEqual(self.call(self.client(), "/api/me/settings", {"layout": "tabs"})[0], 401)
        self.assertFalse(self.call(c, "/api/auth/me", None)[1]["user"]["llm_private"])  # không đụng cài đặt khác
        c2 = self.client()
        code, data = self.call(c2, "/api/auth/register", {"email": B, "password": PW, "consent": True, "layout": 7})
        self.assertEqual((code, data["user"]["layout"]), (200, None))


# Một script, ba việc (argv[3]): register (chọn bố cục trong form đăng ký, đổi bằng nút ở đầu trang), grade (hai hàng
# tab của trang chấm, máy tính và điện thoại), admin (thanh nhóm + hàng mục con của trang Quản lý, đổi qua menu cũ).
SCRIPT = r"""
const { chromium, devices } = require('playwright');
const [base, adminEmail, mode] = process.argv.slice(2);
const skipWelcome = () => document.addEventListener('DOMContentLoaded', () => new MutationObserver(() => {
  const d = document.getElementById('dlg-welcome');
  if (d && d.open) d.close();
}).observe(document.body, { childList: true }));
const me = (p) => p.evaluate(() => fetch('/api/auth/me').then((r) => r.json()).then((d) => d.user && d.user.layout));
const lay = (p) => p.evaluate(() => document.documentElement.dataset.layout);
const visible = (p, sel) => p.locator(sel).first().isVisible();
const subs = (p, sel) => p.$$eval(sel, (bs) => bs.map((b) => b.textContent.trim() + (b.getAttribute('aria-selected') === 'true' ? '*' : '')));

async function registerUi(browser, email, choice, viewport) {
  const ctx = await browser.newContext({ viewport: viewport || { width: 1280, height: 860 } });
  await ctx.addInitScript(skipWelcome);
  const page = await ctx.newPage();
  page.errors = [];
  page.on('pageerror', (e) => page.errors.push(e.message));
  await page.goto(base + '/');
  await page.waitForSelector('#dlg-auth[open]');
  await page.click('#dlg-auth [data-mode="register"]');
  const shown = await page.isVisible('#auth-layout-field');
  const checkedBefore = await page.$eval('input[name="auth-layout"]:checked', (r) => r.value);
  await page.fill('#auth-name', 'Thử');
  await page.fill('#auth-email', email);
  await page.fill('#auth-password', '12345678');
  await page.check('#auth-consent');
  if (choice) await page.click(`.lay-card:has(input[value="${choice}"])`);
  await Promise.all([page.waitForNavigation(), page.click('#auth-submit')]);
  await page.waitForFunction(() => window.DoanAuth && window.DoanAuth.state.user);
  return { page, ctx, shown, checkedBefore };
}

(async () => {
  const browser = await chromium.launch();
  const out = { errors: [] };
  if (mode === 'register') {
    const s = await registerUi(browser, 'r1@student.tdmu.edu.vn', 'scroll');
    out.scroll = { shown: s.shown, checkedBefore: s.checkedBefore, account: await me(s.page), page: await lay(s.page),
      steps: await visible(s.page, '.steps-wrap'), ltabs: await visible(s.page, '#ltabs') };
    await s.page.click('label[for="layout-tabs"]');  // nút ở đầu trang: đổi ngay, lưu vào tài khoản
    await s.page.waitForFunction(() => window.DoanAuth.state.user.layout === 'tabs');
    out.toggled = { account: await me(s.page), page: await lay(s.page), ltabs: await visible(s.page, '#ltabs'),
      steps: await visible(s.page, '.steps-wrap') };
    // tài khoản đi theo người dùng: trình duyệt khác (localStorage trống) vẫn mở bố cục đã chọn
    await s.page.click('label[for="layout-scroll"]');
    await s.page.waitForFunction(() => window.DoanAuth.state.user.layout === 'scroll');
    const cookies = await s.ctx.cookies();
    const other = await browser.newContext();
    await other.addCookies(cookies);
    await other.addInitScript(skipWelcome);
    const p2 = await other.newPage();
    await p2.goto(base + '/');
    await p2.waitForFunction(() => window.DoanAuth && window.DoanAuth.state.user);
    out.otherBrowser = await lay(p2);
    out.errors.push(...s.page.errors);
    const t = await registerUi(browser, 'r2@student.tdmu.edu.vn', 'tabs');
    out.tabs = { account: await me(t.page), page: await lay(t.page) };
    const n = await registerUi(browser, 'r3@student.tdmu.edu.vn', null);  // không đụng lựa chọn: mặc định thanh ngang
    out.untouched = { checkedBefore: n.checkedBefore, account: await me(n.page), page: await lay(n.page) };
  } else if (mode === 'grade') {
    for (const [name, viewport] of [['pc', { width: 1366, height: 860 }], ['phone', devices['Pixel 7'].viewport]]) {
      const { page } = await registerUi(browser, `g-${name}@student.tdmu.edu.vn`, 'tabs', viewport);
      const r = {};
      r.start = { g: await page.evaluate(() => document.documentElement.dataset.ltg), subs: await subs(page, '#lt-sub [data-sub]'),
        steps: await visible(page, '.steps-wrap'), runOld: await visible(page, '#btn-run'), run: await visible(page, '#lt-run') };
      await page.click('#btn-demo');  // tải đề: tự sang Bài làm
      await page.waitForFunction(() => document.documentElement.dataset.ltg === 'code');
      r.loaded = { subs: await subs(page, '#lt-sub [data-sub]'), brief: await page.textContent('#lt-brief'),
        editor: await visible(page, '#code-buggy'), problem: await visible(page, '#card-problem'),
        doneDe: await visible(page, '#lt-de .lt-done'), title: await page.textContent('#lt-title') };
      await page.click('#lt-kq');  // chưa chấm: khung trống
      r.empty = await visible(page, '#lt-empty');
      const pos = await page.$eval('#lt-run', (b) => getComputedStyle(b).position);
      await page.click('#lt-run');  // nút Kiểm tra luôn thấy; chấm xong tự sang Kết quả
      await page.waitForFunction(() => document.documentElement.dataset.ltg === 'kq' &&
        !document.getElementById('panel-results').hidden, null, { timeout: 120000 });
      await page.waitForTimeout(300);
      r.result = { pos, verdict: await page.textContent('#lt-verdict'), verdictOn: await visible(page, '#lt-verdict'),
        subs: await subs(page, '#lt-sub [data-sub]'),
        rtabs: await page.$$eval('#rtabs [data-tab]', (bs) => bs.filter((b) => !b.hidden).map((b) => b.textContent.trim())),
        oldTabs: await visible(page, '#rtabs'), verdictCard: await visible(page, '#verdict'), empty: await visible(page, '#lt-empty') };
      await page.click('#lt-sub [data-sub="tests"]');
      r.tests = { proto: await visible(page, '#icpc-protocol'), cx: await visible(page, '#cx-card'),
        selected: await page.$eval('#rtabs [data-tab="tests"]', (b) => b.getAttribute('aria-selected')) };
      await page.click('#lt-de');  // quay lại Đề bài: thấy nội dung đề
      r.back = { subs: await subs(page, '#lt-sub [data-sub]'), stmt: await visible(page, '#problem-view'),
        load: await visible(page, '#src-cf') };
      await page.click('#lt-sub [data-sub="samples"]');
      r.samples = { table: await visible(page, '#samples'), stmt: await visible(page, '#problem-view') };
      await page.click('#lt-sub [data-sub="load"]');
      r.load = await visible(page, '#src-cf');
      await page.click('label[for="layout-scroll"]');  // bố cục cũ: mọi phần trên một trang
      r.scroll = { steps: await visible(page, '.steps-wrap'), ltabs: await visible(page, '#ltabs'),
        problem: await visible(page, '#problem-view'), editor: await visible(page, '#code-buggy'), runOld: await visible(page, '#btn-run') };
      out[name] = r;
      out.errors.push(...page.errors);
    }
  } else {
    const ctx = await browser.newContext({ viewport: { width: 1366, height: 860 } });
    await ctx.addInitScript(skipWelcome);
    const page = await ctx.newPage();
    page.on('pageerror', (e) => out.errors.push(e.message));
    await page.goto(base + '/admin.html');
    await page.evaluate((email) => fetch('/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password: '12345678', consent: true }) }), adminEmail);
    // trang chấm với tài khoản Quản trị: Bài làm có thêm mục con Tùy chọn nâng cao
    await page.goto(base + '/');
    await page.waitForFunction(() => window.DoanAuth && window.DoanAuth.state.user);
    await page.click('#btn-demo');
    await page.waitForFunction(() => document.documentElement.dataset.ltg === 'code');
    const staffSubs = await subs(page, '#lt-sub [data-sub]');
    await page.click('#lt-sub [data-sub="opts"]');
    const opts = { subs: staffSubs, box: await visible(page, '#opts-box'), open: await page.$eval('#opts-box', (d) => d.open),
      editor: await visible(page, '#code-buggy') };
    await page.goto(base + '/admin.html');
    await page.waitForFunction(() => window.DoanAuth && window.DoanAuth.state.user);
    const pane = () => page.$$eval('.adm-pane', (ps) => ps.filter((p) => !p.hidden).map((p) => p.dataset.pane).join());
    const r = { layout: await lay(page), opts };
    const group = async (g) => { await page.click(`#adm-nav .adm-group[data-group="${g}"] > .adm-top`); return { pane: await pane(),
      subs: await subs(page, '#adm-subnav [data-sub-tab]'), menu: await page.isVisible(`#menu-${g}`) }; };
    r.home = { pane: await pane(), subnav: await visible(page, '#adm-subnav') };
    r.class = await group('class');
    await page.click('#adm-subnav [data-sub-tab="subs"]');
    r.subs = { pane: await pane(), subs: await subs(page, '#adm-subnav [data-sub-tab]') };
    r.content = await group('content');
    r.system = await group('system');
    r.classAgain = await group('class');  // nhớ mục con đã mở lần trước của nhóm
    await page.click('#layout-toggle label[for="layout-scroll"]');
    await page.waitForFunction(() => window.DoanAuth.state.user.layout === 'scroll');
    r.scroll = { subnav: await visible(page, '#adm-subnav'), account: await me(page) };
    await page.click('#adm-nav .adm-group[data-group="content"] > .adm-top');
    r.scroll.menu = await page.isVisible('#menu-content');
    await page.click('#menu-content [data-tab="knowledge"]');
    r.scroll.pane = await pane();
    // trang chấm cùng tài khoản: cũng cuộn dọc
    await page.goto(base + '/');
    await page.waitForFunction(() => window.DoanAuth && window.DoanAuth.state.user);
    r.gradePage = await lay(page);
    out.admin = r;
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(_have_playwright(), "cần node và gói playwright")
class LayoutUiTests(unittest.TestCase):
    ADMIN = "ad@tdmu.edu.vn"

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="doantn_layout_ui_"))
        cls.script = cls.tmp / "layout.js"
        cls.script.write_text(SCRIPT, encoding="utf-8")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        cls.base = f"http://127.0.0.1:{port}"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("TURSO_", "DEEPSEEK_", "DOANTN_SMTP"))}
        env.update({"DOANTN_AUTH": "1", "DOANTN_WORKER_MODE": "thread", "DOANTN_LLM_MODE": "off",
                    "DOANTN_ALLOW_UNSAFE_LOCAL": "1", "DOANTN_RATE_LIMIT": "0", "DOANTN_ADMIN_EMAILS": cls.ADMIN,
                    "DOANTN_TRUST_TDMU_EMAIL": "1",
                    "DOANTN_DATA_DIR": str(cls.tmp / "data"), "DOANTN_PACKAGES": str(cls.tmp / "packages"),
                    "DOANTN_TESTBANK_DIR": str(cls.tmp / "bank"), "DOANTN_REPORT_DIR": str(cls.tmp / "reports")})
        cls.server = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "serve_web.py"), str(port)], cwd=ROOT,
                                      env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(120):
            try:
                urllib.request.urlopen(cls.base + "/api/health", timeout=2)
                break
            except OSError:
                time.sleep(0.5)

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(30)
        shutil.rmtree(cls.tmp, True)

    def run_js(self, mode: str) -> dict:
        r = subprocess.run([NODE, str(self.script), self.base, self.ADMIN, mode], cwd=ROOT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=400, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        return out

    def test_register_choice_is_saved_and_the_header_toggle_changes_it(self):
        out = self.run_js("register")
        self.assertEqual(out["scroll"], {"shown": True, "checkedBefore": "tabs", "account": "scroll", "page": "scroll",
                                         "steps": True, "ltabs": False})
        self.assertEqual(out["toggled"], {"account": "tabs", "page": "tabs", "ltabs": True, "steps": False})
        self.assertEqual(out["otherBrowser"], "scroll")
        self.assertEqual(out["tabs"], {"account": "tabs", "page": "tabs"})
        self.assertEqual(out["untouched"], {"checkedBefore": "tabs", "account": "tabs", "page": "tabs"})

    def test_grading_page_two_rows(self):
        out = self.run_js("grade")
        for name in ("pc", "phone"):
            r = out[name]
            self.assertEqual(r["start"], {"g": "de", "subs": ["Tải đề*", "Nội dung đề", "Ví dụ"], "steps": False,
                                          "runOld": False, "run": True}, name)
            self.assertEqual(r["loaded"]["subs"], ["Code*"], name)  # sinh viên: không có Tùy chọn nâng cao
            self.assertIn("Watermelon", r["loaded"]["brief"])
            self.assertIn("Xem đề đầy đủ", r["loaded"]["brief"])
            self.assertEqual((r["loaded"]["editor"], r["loaded"]["problem"], r["loaded"]["doneDe"]), (True, False, True))
            self.assertIn("Watermelon", r["loaded"]["title"])
            self.assertTrue(r["empty"], name)
            res = r["result"]
            self.assertEqual(res["pos"], "fixed" if name == "phone" else "static", name)
            self.assertTrue(res["verdictOn"] and res["verdict"].strip(), name)
            self.assertNotIn("(", res["verdict"])  # chỉ mã kết quả, không kèm chữ cho trình đọc màn hình
            self.assertEqual([s.rstrip("*") for s in res["subs"]], res["rtabs"], name)  # hàng 2 = các tab Kết quả
            self.assertGreaterEqual(len(res["rtabs"]), 2)
            self.assertEqual((res["oldTabs"], res["verdictCard"], res["empty"]), (False, True, False), name)
            self.assertEqual(r["tests"], {"proto": True, "cx": False, "selected": "true"}, name)
            self.assertEqual(r["back"], {"subs": ["Tải đề", "Nội dung đề*", "Ví dụ"], "stmt": True, "load": False}, name)
            self.assertEqual(r["samples"], {"table": True, "stmt": False}, name)
            self.assertTrue(r["load"], name)
            self.assertEqual(r["scroll"], {"steps": True, "ltabs": False, "problem": True, "editor": True, "runOld": True},
                             name)

    def test_admin_parent_bar_and_sub_row(self):
        r = self.run_js("admin")["admin"]
        self.assertEqual(r["layout"], "tabs")
        self.assertEqual(r["opts"], {"subs": ["Code*", "Tùy chọn nâng cao"], "box": True, "open": True, "editor": False})
        self.assertEqual(r["home"], {"pane": "home", "subnav": False})  # Việc cần làm: không có mục con
        self.assertEqual(r["class"], {"pane": "progress", "menu": False, "subs": [
            "Tiến độ*", "Bài nộp", "Báo kết quả sai", "Hiệu quả học tập", "Quản lý lớp"]})
        self.assertEqual(r["subs"], {"pane": "subs", "subs": [
            "Tiến độ", "Bài nộp*", "Báo kết quả sai", "Hiệu quả học tập", "Quản lý lớp"]})
        self.assertEqual(r["content"], {"pane": "problems", "menu": False, "subs": ["Kho đề*", "Lộ trình học", "Kho ghi chú"]})
        self.assertEqual(r["system"], {"pane": "overview", "menu": False, "subs": [
            "Tổng quan*", "Tình trạng máy chủ", "Máy LLM", "Người dùng", "Nhật ký"]})
        self.assertEqual(r["classAgain"]["pane"], "subs")
        self.assertEqual(r["scroll"], {"subnav": False, "account": "scroll", "menu": True, "pane": "knowledge"})
        self.assertEqual(r["gradePage"], "scroll")


if __name__ == "__main__":
    unittest.main()
