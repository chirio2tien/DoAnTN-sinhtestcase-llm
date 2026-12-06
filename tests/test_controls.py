"""Hộp thoại, danh sách chọn và ô ngày tự vẽ (ui/controls.js, 06/12/2026) thay cho đồ của trình duyệt.

Một máy chủ thật (DOANTN_AUTH=1), một tài khoản Quản trị, Playwright. Kiểm: không hộp thoại nào của trình duyệt bật lên;
đổi tên lớp qua hộp nhập trong trang; Esc ở hộp xóa lớp không xóa; chọn ngày bằng chuột, gõ tay và bàn phím đều lưu
yyyy-mm-dd; bộ lọc lớp đổi bằng danh sách tự vẽ; gán .value bằng code thì nút cập nhật; nút "Sửa" ràng buộc ở bố cục
thanh ngang mở đúng ô; hộp hỏi trước khi chèn khung mẫu trình chấm.
"""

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

from tests.test_ui import GRID, NODE, ROOT, SKIP_WELCOME, _have_playwright

SCRIPT = r"""
const [base, admin] = process.argv.slice(2);
(async () => {
  const browser = await __pw.chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const out = { errors: [] };
  let native = 0;
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('dialog', (d) => { native++; d.dismiss(); });
  const plain = () => page.evaluate(() => Array.from(document.querySelectorAll('select, input[type="date"]'))
    .filter((e) => !e._ui).map((e) => e.id || e.className));
  await page.goto(base + '/admin.html');
  await page.evaluate(async (email) => {
    await fetch('/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password: '12345678', consent: true }) });
  }, admin);
  await page.goto(base + '/admin.html');
  await page.waitForFunction(() => window.DoanAuth && window.DoanAuth.state.user);
  await goTab(page, 'classes');
  await page.fill('#cl-name', 'Lớp A');
  await page.click('#cl-form button[type="submit"]');
  await page.waitForSelector('.cl-code');

  // hộp nhập: giá trị cũ điền sẵn, Enter là Đổi tên
  await page.click('[data-cl="rename"]');
  await page.waitForSelector('.ui-dialog[open]');
  out.rename = await page.$eval('.ui-dialog[open]', (d) => ({ title: d.querySelector('.dialog-title').textContent,
    value: d.querySelector('.ui-dialog-input').value, focus: document.activeElement === d.querySelector('.ui-dialog-input') }));
  await page.fill('.ui-dialog-input', 'Lớp B');
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => !document.querySelector('.ui-dialog'));
  await page.waitForFunction(() => /Lớp B/.test(document.getElementById('cl-list').textContent));
  out.renamed = await page.evaluate(async () => (await (await fetch('/api/admin/classes')).json()).classes.map((c) => c.name));

  // hộp xóa: nút đỏ, con trỏ đứng ở Hủy, Esc là Hủy
  await page.click('[data-cl="delete"]');
  await page.waitForSelector('.ui-dialog[open]');
  out.del = await page.$eval('.ui-dialog[open]', (d) => ({ title: d.querySelector('.dialog-title').textContent,
    danger: d.querySelector('.ui-dialog-ok').classList.contains('btn-danger'),
    cancelFocused: document.activeElement === d.querySelector('.ui-dialog-cancel') }));
  await page.keyboard.press('Escape');
  await page.waitForFunction(() => !document.querySelector('.ui-dialog'));
  out.afterEsc = await page.evaluate(async () => (await (await fetch('/api/admin/classes')).json()).classes.length);

  // danh sách chọn đề: bấm nút, bấm dòng trong danh sách
  await page.click('[data-cl="set"]');
  await page.waitForSelector('.cl-set .cp-add option[value="dem_o_tuong"]', { state: 'attached' });
  const idx = await page.$eval('.cl-set .cp-add', (s) => Array.from(s.options).findIndex((o) => o.value === 'dem_o_tuong'));
  await page.click('.cl-set .cp-add + .ui-select');
  await page.waitForSelector('.ui-list');
  out.list = await page.$eval('.ui-list', (l) => ({ role: l.getAttribute('role'), checked: l.querySelectorAll('[aria-selected="true"] .ic').length }));
  await page.click(`.ui-list [data-i="${idx}"]`);
  out.picked = await page.$eval('.cl-set .cp-add', (s) => s.value);
  await page.click('[data-cl="p-add"]');
  await page.waitForSelector('.cl-prob .ui-date');

  // lịch bằng chuột: tháng sau, ngày 15
  await page.click('.cl-prob .ui-date-btn');
  await page.waitForSelector('.ui-cal');
  out.calHead = await page.$eval('.ui-cal', (c) => Array.from(c.querySelectorAll('th')).map((t) => t.textContent).join(' '));
  await page.click('.ui-cal [data-m="1"]');
  await page.click('.ui-cal .ui-day:not(.is-out) >> text="15"');
  const now = new Date();
  const next = new Date(now.getFullYear(), now.getMonth() + 1, 15);
  out.mouseWant = `${next.getFullYear()}-${String(next.getMonth() + 1).padStart(2, '0')}-15`;
  out.mouse = await page.$eval('.cl-prob .cp-due', (i) => i.value);
  out.mouseText = await page.$eval('.cl-prob .ui-date-text', (i) => i.value);
  out.calClosed = !(await page.$('.ui-cal'));
  // gõ tay dd/mm/yyyy
  await page.fill('.cl-prob .ui-date-text', '7/5/2030');
  await page.keyboard.press('Tab');
  out.typed = await page.$eval('.cl-prob .cp-due', (i) => i.value);
  // bàn phím: Enter mở lịch tại ngày đang chọn, → sang ngày sau, Enter chọn
  await page.focus('.cl-prob .ui-date-btn');
  await page.keyboard.press('Enter');
  await page.waitForSelector('.ui-cal');
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('Enter');
  out.keyboard = await page.$eval('.cl-prob .cp-due', (i) => i.value);
  // ngày không có thật: báo đỏ, giữ giá trị cũ
  await page.fill('.cl-prob .ui-date-text', '31/02/2030');
  await page.keyboard.press('Tab');
  out.bad = await page.$eval('.cl-prob .ui-date', (w) => ({ bad: w.classList.contains('is-bad'),
    value: w.previousElementSibling.value }));
  await page.fill('.cl-prob .ui-date-text', '8/5/2030');
  await page.keyboard.press('Tab');
  await page.click('[data-cl="p-save"]');
  await page.waitForFunction(() => /Đã lưu bộ đề lớp/.test(document.getElementById('cl-note').textContent));
  out.saved = await page.evaluate(async () => {
    const id = document.querySelector('[data-cl="set"]').dataset.id;
    const p = (await (await fetch('/api/classes/problems?id=' + id)).json()).problems[0];
    const d = new Date(p.due * 1000);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  });

  // bộ lọc lớp ở Tiến độ: mở bằng chuột, ↓ rồi Enter
  await goTab(page, 'progress');
  await page.waitForFunction(() => document.getElementById('f-class').options.length > 1);
  await page.waitForFunction(() => /lộ trình chung/.test(document.getElementById('pg-sum').textContent));
  await page.click('#f-class + .ui-select');
  await page.waitForSelector('.ui-list');
  out.expanded = await page.$eval('#f-class + .ui-select', (b) => b.getAttribute('aria-expanded'));
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => /trong bộ đề/.test(document.getElementById('pg-sum').textContent));
  out.filter = await page.evaluate(() => ({ value: document.getElementById('f-class').value,
    text: document.querySelector('#f-class + .ui-select').textContent.trim(), sum: document.getElementById('pg-sum').textContent,
    closed: !document.querySelector('.ui-list'), focus: document.activeElement === document.querySelector('#f-class + .ui-select') }));
  // khoảng thời gian chỉ bằng bàn phím: ↓ mở, ↓ xuống "7 ngày qua", Enter
  await page.focus('#f-span + .ui-select');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  out.span = await page.$eval('#f-span', (s) => s.value);
  // gõ chữ đầu khi danh sách đóng: chọn luôn như <select>
  await page.keyboard.press('t');
  out.typeahead = await page.evaluate(() => ({ value: document.getElementById('f-span').value,
    custom: !document.getElementById('f-custom').hidden, from: !!document.querySelector('#f-from + .ui-date') }));
  // code gán .value: nút đổi theo
  out.programmatic = await page.evaluate(() => { document.getElementById('f-span').value = '30';
    return document.querySelector('#f-span + .ui-select').textContent.trim(); });
  out.plainAdmin = await plain();

  // trang chấm, bố cục thanh ngang: nút "Sửa" ràng buộc
  await page.evaluate(() => localStorage.setItem('doantn.layout', 'tabs'));
  await page.goto(base + '/');
  await page.waitForFunction(() => window.DoanAuth && window.DoanAuth.state.user);
  out.plainGrade = await plain();
  await page.click('#btn-demo');
  await page.waitForFunction(() => document.documentElement.dataset.ltg === 'code');
  await page.click('#lt-de');
  await page.click('#prob-constraints-edit');
  out.edit = await page.evaluate(() => ({ g: document.documentElement.dataset.ltg, s: document.documentElement.dataset.lts,
    focus: document.activeElement.id }));
  out.editVisible = await page.isVisible('#code-constraints');
  // trình chấm tự viết: chọn bằng danh sách tự vẽ, hỏi trước khi thay code đang có
  await page.click('#checker-mode + .ui-select');
  await page.click('.ui-list .ui-opt >> text="Trình chấm tự viết (C++ / Python)"');
  await page.fill('#checker-code', '// code của tôi');
  await page.click('#checker-template');
  out.tplAsk = await uiDialog(page, 'cancel');
  out.tplKept = await page.$eval('#checker-code', (t) => t.value);
  await page.click('#checker-template');
  await uiDialog(page);
  await page.waitForFunction(() => document.getElementById('checker-code').value !== '// code của tôi');
  out.tplReplaced = await page.$eval('#checker-code', (t) => t.value !== '// code của tôi' && t.value.length > 20);
  out.native = native;
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(_have_playwright(), "cần node và gói playwright")
class ControlsUiTests(unittest.TestCase):
    ADMIN = "ad@tdmu.edu.vn"

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="doantn_controls_"))
        cls.script = cls.tmp / "controls.js"
        cls.script.write_text(SKIP_WELCOME + SCRIPT, encoding="utf-8")
        pkg = cls.tmp / "packages" / "dem_o_tuong"
        pkg.mkdir(parents=True)
        (pkg / "problem.md").write_text(GRID, encoding="utf-8")
        (pkg / "1.in").write_text("1 1\n.\n", encoding="utf-8")
        (pkg / "1.out").write_text("0\n", encoding="utf-8")
        (pkg / "init.yml").write_text("test_cases:\n- in: 1.in\n  out: 1.out\n  points: 1\n", encoding="utf-8")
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
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_dialogs_selects_and_dates_are_in_page_and_keep_native_values(self):
        r = subprocess.run([NODE, str(self.script), self.base, self.ADMIN], cwd=ROOT, capture_output=True, text=True,
                           timeout=240, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["native"], 0)  # không còn hộp "… says" của trình duyệt
        self.assertEqual(out["rename"], {"title": "Tên mới của lớp", "value": "Lớp A", "focus": True})
        self.assertEqual(out["renamed"], ["Lớp B"])
        self.assertEqual(out["del"], {"title": "Xóa hẳn lớp “Lớp B”?", "danger": True, "cancelFocused": True})
        self.assertEqual(out["afterEsc"], 1)
        self.assertEqual(out["list"], {"role": "listbox", "checked": 1})
        self.assertEqual(out["picked"], "dem_o_tuong")
        self.assertEqual(out["calHead"], "T2 T3 T4 T5 T6 T7 CN")
        self.assertEqual(out["mouse"], out["mouseWant"])  # giá trị gửi máy chủ vẫn yyyy-mm-dd
        y, m, d = out["mouseWant"].split("-")
        self.assertEqual(out["mouseText"], f"{d}/{m}/{y}")  # người dùng thấy dd/mm/yyyy
        self.assertTrue(out["calClosed"])
        self.assertEqual(out["typed"], "2030-05-07")
        self.assertEqual(out["keyboard"], "2030-05-08")
        self.assertEqual(out["bad"], {"bad": True, "value": "2030-05-08"})
        self.assertEqual(out["saved"], "2030-05-08")
        self.assertEqual(out["expanded"], "true")
        self.assertEqual(out["filter"]["text"], "Lớp B")
        self.assertNotEqual(out["filter"]["value"], "")
        self.assertIn("trong bộ đề", out["filter"]["sum"])  # bộ lọc thật sự đổi
        self.assertTrue(out["filter"]["closed"] and out["filter"]["focus"])
        self.assertEqual(out["span"], "7")
        self.assertEqual(out["typeahead"], {"value": "custom", "custom": True, "from": True})
        self.assertEqual(out["programmatic"], "30 ngày qua")
        self.assertEqual(out["plainAdmin"], [])
        self.assertEqual(out["plainGrade"], [])
        self.assertEqual(out["edit"], {"g": "code", "s": "opts", "focus": "code-constraints"})
        self.assertTrue(out["editVisible"])
        self.assertIn("khung mẫu", out["tplAsk"])
        self.assertEqual(out["tplKept"], "// code của tôi")
        self.assertTrue(out["tplReplaced"])


if __name__ == "__main__":
    unittest.main()
