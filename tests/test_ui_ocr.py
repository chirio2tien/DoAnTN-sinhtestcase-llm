# -*- coding: utf-8 -*-
"""Quét ảnh đề (ui/ocr.js, Tesseract.js) trong Chromium thật: ảnh đề do chính trình duyệt dựng → chữ trong ô dán → đọc
được đề. Kiểm cả việc trang không gửi ảnh cho máy chủ hay ra Internet. Tự bỏ qua khi thiếu node hoặc playwright."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

from tests.test_ui import NODE, ROOT, SKIP_WELCOME, _have_playwright

SCRIPT = r"""
const fs = require('fs');
const { chromium } = require('playwright');
const [base, dir] = process.argv.slice(2);
const DE = `<body style="font:16px Arial;padding:20px;background:#fff;color:#000"><h2>Bài A. Tổng dãy số</h2>
<p>Cho dãy số nguyên a<sub>1</sub>, a<sub>2</sub>, ..., a<sub>n</sub>. Hãy tính tổng của dãy.</p><h3>Input</h3>
<p>Dòng đầu tiên chứa số nguyên dương n (1 ≤ n ≤ 2×10<sup>5</sup>).</p>
<p>Dòng thứ hai chứa n số nguyên, mỗi số không quá 10<sup>9</sup>.</p><h3>Output</h3><p>In ra tổng của dãy.</p>
<h3>Ví dụ</h3><p>Input</p><pre>5\n3 1 4 1 5</pre><p>Output</p><pre>14</pre>`;
(async () => {
  const browser = await chromium.launch();
  const ve = await browser.newPage({ viewport: { width: 760, height: 500 }, deviceScaleFactor: 2 });
  await ve.setContent(DE);
  await ve.screenshot({ path: dir + '/de.png', fullPage: true });
  fs.writeFileSync(dir + '/hong.png', 'khong phai anh');
  const page = await browser.newPage();
  const errors = [], posts = [], outside = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('request', (r) => {
    if (r.method() === 'POST') posts.push(new URL(r.url()).pathname);
    if (!/^(blob|data):/.test(r.url()) && !r.url().startsWith(base)) outside.push(r.url());
  });
  await page.goto(base + '/');
  await page.click('label[for="src-cf-radio"]');
  await page.click('#paste-box > summary');
  const idle = () => page.waitForFunction(() => !document.getElementById('btn-ocr').disabled, null, { timeout: 90000 });
  const before = posts.length;
  await page.setInputFiles('#ocr-files', dir + '/de.png');
  await idle();
  const out = { text: await page.inputValue('#problem-paste'), status: await page.innerText('#ingest-status'),
    posts: posts.slice(before) };
  if (process.env.OCR_SHOT) await page.locator('#paste-box').screenshot({ path: process.env.OCR_SHOT });
  await page.click('#btn-paste');
  await page.waitForFunction(() => window.Tram.state.problem);
  out.problem = await page.evaluate(() => window.Tram.state.problem);
  // dán ảnh (Ctrl+V)
  await page.evaluate(async (b64) => {
    const box = document.getElementById('problem-paste');
    document.getElementById('paste-box').open = true;
    box.value = '';
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const dt = new DataTransfer();
    dt.items.add(new File([bytes], 'image.png', { type: 'image/png' }));
    box.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
  }, fs.readFileSync(dir + '/de.png').toString('base64'));
  await idle();
  out.pasted = await page.inputValue('#problem-paste');
  await page.setInputFiles('#ocr-files', dir + '/hong.png');
  await idle();
  out.bad = await page.innerText('#ingest-error');
  out.kept = await page.inputValue('#problem-paste') === out.pasted;
  out.errors = errors;
  out.outside = outside;
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(_have_playwright(), "cần node và gói playwright")
class OcrTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="doantn_ocr_")
        cls.addClassCleanup(cls.tmp.cleanup)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        env = {**os.environ, "DOANTN_LLM_MODE": "off", "DOANTN_AUTH": "0", "DOANTN_DATA_DIR": cls.tmp.name,
               "TURSO_DATABASE_URL": "", "TURSO_AUTH_TOKEN": ""}
        srv = subprocess.Popen([sys.executable, "scripts/serve_web.py", str(port)], cwd=ROOT, env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.addClassCleanup(srv.wait)
        cls.addClassCleanup(srv.terminate)
        base = f"http://127.0.0.1:{port}"
        for _ in range(100):
            try:
                urllib.request.urlopen(base + "/api/health", timeout=2)
                break
            except OSError:
                time.sleep(0.2)
        res = subprocess.run([NODE, "-e", SKIP_WELCOME + SCRIPT, "-", base, cls.tmp.name],
                             cwd=ROOT, capture_output=True, text=True, timeout=240)
        if res.returncode:
            raise AssertionError(res.stderr)
        cls.out = json.loads(res.stdout.strip().splitlines()[-1])

    def test_exponents_compare_signs_and_sample_spacing(self):
        """Tesseract đọc thẳng ảnh này ra '2x109' và '31415'; ui/ocr.js phải giữ số mũ và dấu cách."""
        for text in (self.out["text"], self.out["pasted"]):
            self.assertRegex(text, r"1 <= n <= 2x10\^5")
            self.assertIn("10^9", text)
            self.assertIn("a_1, a_2", text)
            self.assertIn("\n3 1 4 1 5\n", text)

    def test_scanned_text_is_usable_as_problem(self):
        p = self.out["problem"]
        self.assertEqual([(s["input"].split(), s["output"].split()) for s in p["samples"]],
                         [(["5", "3", "1", "4", "1", "5"], ["14"])])
        self.assertIn("200000", p["constraints_yaml"])

    def test_image_stays_in_browser(self):
        self.assertEqual(self.out["posts"], [])
        self.assertEqual(self.out["outside"], [])
        self.assertEqual(self.out["errors"], [])

    def test_broken_file_keeps_text(self):
        self.assertIn("Không mở được", self.out["bad"])
        self.assertTrue(self.out["kept"])


if __name__ == "__main__":
    unittest.main()
