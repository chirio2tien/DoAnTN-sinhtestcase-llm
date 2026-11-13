# -*- coding: utf-8 -*-
"""Lớp học trên trình duyệt thật (Chromium qua Playwright của Node), máy chủ bật đăng nhập: giảng viên tạo lớp ở trang
Quản lý, sinh viên nhập mã ở trang chấm, giảng viên khác không thấy lớp. Tự bỏ qua khi thiếu node hoặc playwright."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

from tests.test_ui import NODE, ROOT, _have_playwright

SCRIPT = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const NAME = '<img src=x onerror="window.pwned=1">KTLT K23';
(async () => {
  const browser = await chromium.launch();
  const errors = [];
  const open = async (email, path, width) => {
    const ctx = await browser.newContext({ viewport: { width: width || 1280, height: 900 } });
    const page = await ctx.newPage();
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('dialog', (d) => d.accept());
    await page.goto(base + '/');
    const status = await page.evaluate(async (email) => (await fetch('/api/auth/register', { method: 'POST',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password: '12345678' }) })).status, email);
    if (status !== 200) throw new Error('register ' + email + ' ' + status);
    await page.goto(base + path);
    return page;
  };
  await (await open('ad@tdmu.edu.vn', '/')).close();  // người đầu tiên là Quản trị
  const gv = await open('gv1@tdmu.edu.vn', '/admin.html', 375);
  await gv.waitForSelector('#adm-tabs [data-tab="classes"]:not([hidden])');
  const tabs = await gv.evaluate(() => Array.from(document.querySelectorAll('#adm-tabs [data-tab]'))
    .filter((b) => !b.hidden).map((b) => b.dataset.tab));
  await gv.click('[data-tab="classes"]');
  await gv.fill('#cl-name', NAME);
  await gv.click('#cl-form button[type="submit"]');
  await gv.waitForSelector('.cl-code');
  const code = await gv.evaluate(() => document.querySelector('.cl-code').textContent);
  const created = await gv.evaluate(() => document.getElementById('cl-note').textContent);
  const wide = await gv.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

  const sv = await open('sv@student.tdmu.edu.vn', '/', 375);
  await sv.waitForSelector('#btn-classes');
  await sv.click('#btn-classes');
  await sv.fill('#cl-join-code', 'SAIMA1');
  await sv.click('#cl-join button[type="submit"]');
  await sv.waitForFunction(() => document.getElementById('cl-join-note').textContent.length > 0);
  const wrong = await sv.evaluate(() => document.getElementById('cl-join-note').textContent);
  await sv.fill('#cl-join-code', code.toLowerCase());
  await sv.click('#cl-join button[type="submit"]');
  await sv.waitForFunction(() => /Đã vào lớp/.test(document.getElementById('cl-join-note').textContent));
  const mine = await sv.evaluate(() => document.getElementById('cl-mine').textContent);
  const svWide = await sv.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  const svAdmin = await sv.evaluate(async () => (await fetch('/api/admin/classes')).status);

  await gv.reload();
  await gv.click('[data-tab="classes"]');
  await gv.waitForSelector('[data-cl="members"]');
  await gv.click('[data-cl="members"]');
  await gv.waitForSelector('.cl-members li');
  const members = await gv.evaluate(() => document.querySelector('.cl-members').textContent);
  const pwned = await gv.evaluate(() => window.pwned === 1 || document.querySelectorAll('#cl-list img').length > 0);
  await gv.click('[data-tab="subs"]');
  await gv.waitForFunction(() => document.getElementById('sub-class').options.length > 1);
  const options = await gv.evaluate(() => Array.from(document.getElementById('sub-class').options).map((o) => o.textContent));
  await gv.click('[data-tab="classes"]');
  await gv.click('[data-cl="new_code"]');
  await gv.waitForFunction((old) => document.querySelector('.cl-code').textContent !== old, code);
  const code2 = await gv.evaluate(() => document.querySelector('.cl-code').textContent);
  await gv.click('[data-cl="remove"]');
  await gv.waitForFunction(() => /Chưa có sinh viên/.test(document.querySelector('.cl-members').textContent));

  const gv2 = await open('gv2@tdmu.edu.vn', '/admin.html');
  await gv2.click('[data-tab="classes"]');
  await gv2.waitForFunction(() => document.getElementById('cl-list').textContent.length > 0);
  const other = await gv2.evaluate(() => document.getElementById('cl-list').textContent);

  await sv.click('#dlg-classes form[method="dialog"] button');
  await sv.click('#btn-classes');
  await sv.waitForFunction(() => /chưa vào lớp/.test(document.getElementById('cl-mine').textContent));
  console.log(JSON.stringify({ tabs, code, code2, created, wide, wrong, mine, svWide, svAdmin, members, pwned, options, other,
    errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(_have_playwright(), "cần node + playwright (Chromium)")
class ClassUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="doantn_ui_cls_"))
        cls.script = cls.tmp / "classes.js"
        cls.script.write_text(SCRIPT, encoding="utf-8")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        cls.base = f"http://127.0.0.1:{port}"
        keep = {k: v for k, v in os.environ.items() if not k.startswith(("TURSO_", "DOANTN_", "DEEPSEEK_"))}
        env = {**keep, "DOANTN_AUTH": "1", "DOANTN_WORKER_MODE": "thread", "DOANTN_LLM_MODE": "off",
               "DOANTN_DATA_DIR": str(cls.tmp / "data"), "DOANTN_PACKAGES": str(cls.tmp / "packages"),
               "DOANTN_TESTBANK_DIR": str(cls.tmp / "bank"), "DOANTN_RATE_LIMIT": "0"}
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

    def test_teacher_creates_class_student_joins_other_teacher_sees_nothing(self):
        r = subprocess.run([NODE, str(self.script), self.base], cwd=ROOT, capture_output=True, text=True, timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["tabs"], ["subs", "classes", "problems", "roadmap", "knowledge"])  # Giảng viên
        self.assertRegex(out["code"], r"^[A-HJ-NP-Z2-9]{6}$")
        self.assertIn(out["code"], out["created"])
        self.assertIn("không đúng", out["wrong"])
        self.assertIn("KTLT K23", out["mine"])
        self.assertIn("gv1@tdmu.edu.vn", out["mine"])
        self.assertEqual(out["svAdmin"], 403)
        self.assertIn("sv@student.tdmu.edu.vn", out["members"])
        self.assertFalse(out["pwned"])  # tên lớp có thẻ HTML hiện thành chữ
        self.assertEqual(out["options"][0], "Mọi lớp của tôi")
        self.assertIn("KTLT K23", out["options"][1])
        self.assertNotEqual(out["code2"], out["code"])
        self.assertIn("Chưa có lớp nào", out["other"])  # giảng viên khác không thấy lớp
        self.assertLessEqual(out["wide"], 0)  # 375px không tràn ngang
        self.assertLessEqual(out["svWide"], 0)


if __name__ == "__main__":
    unittest.main()
