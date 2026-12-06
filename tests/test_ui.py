# -*- coding: utf-8 -*-
"""Trang chấm (ui/app.js) chạy trong Chromium thật qua Playwright của Node, trên scripts/serve_web.py. Tự bỏ qua khi
máy thiếu node hoặc gói playwright. /api/ingest/url và /api/run bị chặn ngay trong trình duyệt: test không ra mạng,
không chạy pipeline."""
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

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


# Đầu chung cho các script kiểm chức năng khác: thông báo hướng dẫn người mới (ui/welcome.js) là hộp modal hiện ngay khi
# vào trang chấm lần đầu, nên trang nào mở ra cũng đóng nó như người dùng bấm "Tự khám phá"; goTab mở một mục của trang
# Quản lý. Test của chính thông báo (WELCOME) không dùng đầu này. Trang mở ra dùng bố cục cuộn dọc (doantn.layout),
# trừ khi script tự chọn khác.
SKIP_WELCOME = r"""
const __pw = require('playwright');
const __skip = () => {
  // các test này viết cho bố cục cuộn dọc; bố cục thanh ngang (mặc định từ 06/12/2026) kiểm ở tests/test_layout.py
  try { if (!localStorage.getItem('doantn.layout')) localStorage.setItem('doantn.layout', 'scroll'); } catch (e) { /* about:blank */ }
  document.addEventListener('DOMContentLoaded', () => new MutationObserver(() => {
    const d = document.getElementById('dlg-welcome');
    if (d && d.open) d.close();
  }).observe(document.body, { childList: true }));
};
const __launch = __pw.chromium.launch.bind(__pw.chromium);
__pw.chromium.launch = async (...a) => {
  const b = await __launch(...a);
  const nc = b.newContext.bind(b);
  b.newContext = async (...o) => { const c = await nc(...o); await c.addInitScript(__skip); return c; };
  const np = b.newPage.bind(b);
  b.newPage = async (...o) => { const p = await np(...o); await p.addInitScript(__skip); return p; };
  return b;
};
// Trang Quản lý (thiết kế lại 29/11/2026): các mục nằm trong menu nhóm đóng sẵn; mở nhóm rồi bấm mục như người dùng.
const goTab = async (p, t) => {
  const item = p.locator(`#adm-nav [data-tab="${t}"]`);
  if (!(await item.isVisible())) await p.click(`#adm-nav .adm-group:has([data-tab="${t}"]) > .adm-top`);
  await item.click();
};
// Hộp xác nhận tự vẽ (ui/controls.js, 06/12/2026) thay window.confirm/prompt: bấm nút trong hộp như người dùng; trả chữ trong hộp.
const uiDialog = async (p, button = 'ok') => {
  await p.waitForSelector('.ui-dialog[open]');
  const text = await p.$eval('.ui-dialog[open]', (d) => d.textContent);
  await p.click(`.ui-dialog[open] .ui-dialog-${button}`);
  return text;
};
"""


def _have_playwright() -> bool:
    if not NODE:
        return False
    try:
        return subprocess.run([NODE, "-e", "require('playwright')"], cwd=ROOT, capture_output=True,
                              timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


GRID = """# Đếm ô tường

Cho lưới n × m gồm ký tự '.' và '#'. Đếm số ô '#'.

## Input
Dòng đầu chứa n, m (1 ≤ n, m ≤ 15). n dòng sau, mỗi dòng m ký tự '.' hoặc '#'.

## Output
In ra số ô '#'.

## Samples

### Sample 1
Input:
```
1 1
.
```
Output:
```
0
```
"""

CF_231A = {"title": "231A — Team", "statement": "# 231A — Team\n\n## Input\nThe first line contains n.\n",
           "samples": [{"input": "3\n1 1 0\n1 1 1\n1 0 0\n", "output": "2\n"}], "constraints_yaml": "",
           "source_url": "https://codeforces.com/contest/231/problem/A"}

# Chọn đề CLB → chuyển sang Codeforces → Tải đề 231A (lỗi hoặc được) → dán code → Kiểm tra. In JSON: trạng thái sau
# khi tải, payload thật sự gửi tới /api/run (null nếu trang không gửi), thông báo ở ô lỗi chấm.
SCRIPT = r"""
const { chromium } = require('playwright');
const [base, mode, cf] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('**/api/ingest/url', (route) => route.fulfill(mode === 'ok'
    ? { status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, problem: JSON.parse(cf) }) }
    : { status: 400, contentType: 'application/json',
        body: JSON.stringify({ ok: false, error: 'Không kết nối được Codeforces: 403 Forbidden' }) }));
  let payload = null;
  await page.route('**/api/run', (route) => {
    payload = JSON.parse(route.request().postData() || '{}');
    route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ ok: false, error: 'chặn trong test' }) });
  });
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.click('label[for="src-cf-radio"]');
  await page.fill('#cf-url', 'https://codeforces.com/contest/231/problem/A');
  await page.click('#btn-fetch');
  await page.waitForFunction(() => !document.getElementById('btn-fetch').disabled);
  const target = await page.$('#run-target');
  const after = await page.evaluate(() => ({
    problem_view_hidden: document.getElementById('problem-view').hidden,
    title: document.getElementById('problem-title').textContent,
    error: document.getElementById('ingest-error').hidden ? '' : document.getElementById('ingest-error').innerText,
    pkg_note_hidden: document.getElementById('reference-pkg-note').hidden,
  }));
  after.run_target = target ? await target.evaluate((el) => el.hidden ? '' : el.innerText) : null;
  await page.fill('#code-buggy', 'int main() { return 0; }\n');
  await page.click('#btn-run');
  await page.waitForFunction(() => !document.getElementById('run-error').hidden);
  const runError = await page.evaluate(() => document.getElementById('run-error').innerText);
  console.log(JSON.stringify({ after, payload, run_error: runError, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Hai cuộc đua giữa tải đề và chấm. load: bấm Kiểm tra khi đề 231A còn đang tải (máy chủ chờ Codeforces tới 20 giây).
# run: đang chấm đề CLB thì tải xong đề 231A, rồi lượt chấm cũ mới trả về. In JSON: mọi payload gửi tới /api/run,
# thông báo ở ô lỗi chấm sau lần bấm đầu, ô kết quả có hiện không.
RACE = r"""
const { chromium } = require('playwright');
const [base, mode, cf] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  let openFetch, openRun;
  const fetchGate = new Promise((r) => { openFetch = r; });
  const runGate = new Promise((r) => { openRun = r; });
  await page.route('**/api/ingest/url', async (route) => {
    if (mode === 'load') await fetchGate;
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, problem: JSON.parse(cf) }) });
  });
  const payloads = [];
  await page.route('**/api/run', async (route) => {
    payloads.push(JSON.parse(route.request().postData() || '{}'));
    if (mode === 'run' && payloads.length === 1) {
      await runGate;
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, run_id: 'r1', result: {} }) });
    } else {
      route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ ok: false, error: 'chặn trong test' }) });
    }
  });
  const runError = () => page.evaluate(() => document.getElementById('run-error').hidden ? '' : document.getElementById('run-error').innerText);
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', 'int main() { return 0; }\n');
  if (mode === 'run') {
    await page.click('#btn-run');     // bấm khi còn ở tab Bộ đề CLB: lượt chấm đề CLB bị giữ ở máy chủ
    for (let i = 0; i < 100 && !payloads.length; i++) await page.waitForTimeout(50);
  }
  await page.click('label[for="src-cf-radio"]');
  await page.fill('#cf-url', 'https://codeforces.com/contest/231/problem/A');
  let first = '';
  if (mode === 'load') {
    await page.click('#btn-fetch');   // phản hồi bị giữ: đề mới chưa về
    await page.click('#btn-run');
    await page.waitForFunction(() => !document.getElementById('run-error').hidden);
    first = await runError();
    openFetch();
  } else {
    await page.click('#btn-fetch');
  }
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === '231A — Team');
  if (mode === 'run') {
    openRun();
    await page.waitForFunction(() => document.getElementById('run-busy').hidden);  // lượt chấm cũ đã trả về
    await page.waitForTimeout(300);
    first = await runError();
  }
  const resultsShown = await page.evaluate(() => !document.getElementById('panel-results').hidden);
  console.log(JSON.stringify({ payloads, first, results_shown: resultsShown, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Dán link 231A vào ô nhưng không bấm Tải đề, trong khi bài CLB lưới còn mở, rồi bấm Kiểm tra. Sau đó bấm nút trong ô
# báo để tải 231A và chấm lại. In JSON: thông báo lần bấm đầu, số payload gửi đi trước khi tải, mọi payload.
TYPED = r"""
const { chromium } = require('playwright');
const [base, mode, cf] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('**/api/ingest/url', (route) => route.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ ok: true, problem: JSON.parse(cf) }) }));
  const payloads = [];
  await page.route('**/api/run', (route) => {
    payloads.push(JSON.parse(route.request().postData() || '{}'));
    route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ ok: false, error: 'chặn trong test' }) });
  });
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', 'int main() { return 0; }\n');
  await page.click('label[for="src-cf-radio"]');
  await page.fill('#cf-url', 'https://codeforces.com/contest/231/problem/A');
  const runError = () => page.evaluate(() => document.getElementById('run-error').hidden ? '' : document.getElementById('run-error').innerText);
  await page.click('#btn-run');
  for (let i = 0; i < 100 && !payloads.length && !(await runError()); i++) await page.waitForTimeout(50);
  const first = await runError();
  const sentBefore = payloads.length;
  const action = sentBefore ? null : await page.$('#run-error [data-run-action="0"]');
  if (action) {
    await action.click();
    await page.waitForFunction(() => document.getElementById('problem-title').textContent === '231A — Team');
    await page.click('#btn-run');
    for (let i = 0; i < 100 && payloads.length === sentBefore; i++) await page.waitForTimeout(50);
  }
  console.log(JSON.stringify({ first, sent_before: sentBefore, payloads, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Đoán trước rồi mới xem: lượt chấm (giả lập) giữ kết quả đúng ở máy chủ. In JSON: trang trước khi đoán có chứa kết
# quả đúng không (DOM + dữ liệu JS), số lần gọi /api/reveal, nhận xét sau khi đoán, ô "Kết quả đúng" sau đó.
GUESS = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const SECRET = '424242';
const test = (ok, extra) => ({ id: 1, input: '5\n', ok: false, kind: 'logic_mismatch', user: '17', ...extra });
const result = (open) => ({
  problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: !open, answer_gate: { unlocked: false },
  icpc: { verdict: 'WA', tests_passed: 0, tests_total: 1,
    protocol: [{ id: 1, name: 'test-1', verdict: 'WA', stdin: '5', stdout: '17', stdin_full: '5', stdout_full: '17',
      expected: open ? SECRET : null, expected_full: open ? SECRET : null, expected_hidden: !open }] },
  bugs: [{ input: '5\n', kind: 'logic_mismatch', user: '17', brute: open ? SECRET : null, expected_hidden: !open, line: 1 }],
  tests: [test(false, { brute: open ? SECRET : null, expected_hidden: !open })],
  explanation: open ? `Đáp án là ${SECRET}` : null
});
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  let reveals = 0;
  await page.route('**/api/run', (route) => route.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ ok: true, run_id: 'r1', result: result(false) }) }));
  await page.route('**/api/reveal', (route) => { reveals++; route.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ ok: true, result: result(true) }) }); });
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', 'int main() { return 0; }\n');
  await page.click('#btn-run');
  await page.waitForSelector('#f-predict-out');
  const judged = await page.evaluate(() => { const el = document.getElementById('verdict-problem');
    return el && !el.hidden ? el.innerText : null; });
  const before = await page.evaluate((s) => document.documentElement.outerHTML.includes(s) ||
    JSON.stringify(window.Tram.state.lastRun.result).includes(s), SECRET);
  const revealsBefore = reveals;
  await page.fill('#f-predict-out', SECRET);
  await page.click('.f-predict button[type="submit"]');
  await page.waitForSelector('.f-predict-result');
  const verdict = await page.evaluate(() => document.querySelector('.f-predict-result').innerText);
  const shown = await page.evaluate((s) => document.getElementById('cx-card').innerText.includes(s), SECRET);
  console.log(JSON.stringify({ before, reveals_before: revealsBefore, reveals, verdict, shown, judged, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Máy chủ đầy: /api/run trả 503 (busy) hai lần rồi chấm được. Đồng hồ giả của Playwright thay 2 × 10 giây chờ. In JSON:
# số lượt gửi, dòng báo trong lúc chờ, ô lỗi có hiện không, kết quả cuối có hiện không.
BUSY = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const result = { problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: true, answer_gate: { unlocked: false },
  icpc: { verdict: 'WA', tests_passed: 0, tests_total: 1, protocol: [{ id: 1, name: 'test-1', verdict: 'WA', stdin: '5',
    stdout: '17', stdin_full: '5', stdout_full: '17', expected: null, expected_full: null, expected_hidden: true }] },
  bugs: [{ input: '5\n', kind: 'logic_mismatch', user: '17', brute: null, expected_hidden: true, line: 1 }],
  tests: [{ id: 1, input: '5\n', ok: false, kind: 'logic_mismatch', user: '17', brute: null, expected_hidden: true }],
  explanation: null };
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.clock.install();
  const payloads = [];
  let held = null;
  await page.route('**/api/run/progress*', (route) => route.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ ok: true, progress: null, queue: { position: 3, eta_s: 75 } }) }));
  await page.route('**/api/run', (route) => {
    payloads.push(JSON.parse(route.request().postData() || '{}'));
    if (payloads.length === 3) {
      held = route;  // lượt thứ ba vào hàng đợi: trả kết quả sau khi đọc dòng "thứ 3 trong hàng"
    } else if (payloads.length < 3) {
      route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ ok: false, busy: true,
        error: 'Máy chủ đang đầy', jobs: { running: 4, waiting: 40 } }) });
    } else {
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, run_id: 'r1', result }) });
    }
  });
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', 'int main() { return 0; }\n');
  await page.click('#btn-run');
  await page.waitForFunction(() => document.getElementById('run-step').textContent.includes('tự gửi lại'));
  const waiting = await page.evaluate(() => document.getElementById('run-step').textContent);
  const errorShown = await page.evaluate(() => !document.getElementById('run-error').hidden);
  for (let i = 0; i < 3 && payloads.length < 3; i++) await page.clock.runFor(10500);
  await page.clock.runFor(4500);
  await page.waitForFunction(() => document.getElementById('run-step').textContent.includes('trong hàng'));
  const queued = await page.evaluate(() => document.getElementById('run-step').textContent);
  held.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, run_id: 'r1', result }) });
  await page.waitForSelector('#f-predict-out');
  console.log(JSON.stringify({ sent: payloads.length, waiting, queued, error_shown: errorShown,
    same_id: new Set(payloads.map((p) => p.progress_id)).size === 1, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Thông báo hướng dẫn người mới khi tắt đăng nhập: nhớ "đã xem" trong localStorage của trình duyệt. In JSON.
# Thanh trạng thái (báo cáo kiểm thử 03/12/2026, L01): không có Docker thì không được báo "Sẵn sàng" chấm xanh
STATUS = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.waitForFunction(() => document.getElementById('status-chip').dataset.state !== 'checking');
  const chip = await page.$eval('#status-chip', (c) => ({ state: c.dataset.state, text: c.innerText.replace(/\s+/g, ' '),
    detail: document.getElementById('status-detail').textContent, title: c.title }));
  const health = await page.evaluate(async () => (await (await fetch('/api/health')).json()));
  console.log(JSON.stringify({ chip, mode: health.sandbox.mode, dmoj: health.judge.dmoj, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# ▲/▼ trong bảng bài nộp (báo cáo kiểm thử 03/12/2026, L08): chỉ so số test đúng trong bộ test cố định của đề, khi hai
# lần chấm cùng phiên bản bộ test; tổng số test khác nhau (test theo hằng số trong code) không làm mất so sánh
TREND = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.waitForFunction(() => window.DoanAuth && window.DoanAuth.subRows);
  const trend = await page.evaluate(() => {
    const sub = (id, total, suite) => ({ id, problem: 'P', email: 'a', verdict: 'WA', passed: 1, total,
      summary: suite ? { suite } : {} });
    const rows = (list) => { const t = document.createElement('tbody'); t.innerHTML = DoanAuth.subRows(list);
      return [...t.querySelectorAll('tr')].map((r) => (r.querySelector('.trend') || {}).textContent || ''); };
    return {
      same: rows([sub(2, 25, { version: 'v1', passed: 20, checked: 21 }),
        sub(1, 21, { version: 'v1', passed: 18, checked: 21 })]),
      other: rows([sub(2, 21, { version: 'v2', passed: 21, checked: 22 }),
        sub(1, 21, { version: 'v1', passed: 18, checked: 21 })]),
      old: rows([{ ...sub(2, 21), passed: 15 }, sub(1, 21)]),
      // B10 (04/12): AC 48/48, rồi bấm Sinh test khó: vòng LLM thêm 19 test và lộ lỗi
      llm: rows([{ ...sub(2, 67, { version: 'v1', passed: 48, checked: 48, llm_tests: 19 }), passed: 64 },
        { ...sub(1, 48, { version: 'v1', passed: 48, checked: 48, llm_tests: 0 }), verdict: 'AC', passed: 48 }]),
    };
  });
  console.log(JSON.stringify({ trend, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

WELCOME_ANON = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.waitForSelector('#dlg-welcome[open]');
  const staff = await page.$eval('#dlg-welcome', (d) => d.innerText.includes('Dành cho giảng viên'));
  const text = await page.$eval('#dlg-welcome', (d) => d.innerText.replace(/\s+/g, ' '));
  await page.keyboard.press('Escape');  // Esc cũng tính là đã xem
  await page.waitForFunction(() => !document.getElementById('dlg-welcome').open);
  await page.waitForFunction(() => localStorage.getItem('doantn.welcome') !== null, null, { timeout: 3000 }).catch(() => {});
  const stored = await page.evaluate(() => localStorage.getItem('doantn.welcome'));
  await page.reload();
  await page.waitForSelector('#btn-welcome:not([hidden])');
  await page.waitForTimeout(500);
  const again = await page.evaluate(() => !!document.querySelector('#dlg-welcome[open]'));
  console.log(JSON.stringify({ staff, stored, again, text, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Báo cáo 03/12 (L14): Watermelon (một đáp án) vẫn hiện "Nhiều đáp án đúng: bộ kiểm tra đã xác nhận output sai" và dòng
# "Nhiều đáp án đúng: khác chữ chưa chắc sai" hai lần: oracle.checker bật mỗi khi LLM viết được checker, kể cả đề một đáp
# án. Tham số thứ hai = "judge": đề có trình chấm riêng (result.checker). In JSON: số lần mỗi câu xuất hiện sau khi đoán.
# Báo cáo 03/12 (L17): đề dán tay bằng tiếng Việt vẫn hiện trong tab "Tiếng Anh". Đề ngắn chỉ có vài chữ có dấu, và
# nhiều dấu (á, à, ã, ó, í, ú…) không được đếm. In JSON: thanh tab có hiện không, lang của phần đề, nhãn tab gốc.
STMT_LANG = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  const out = {};
  for (const [name, text] of [
    ['vi', 'Tổng hai số\n\nCho hai số nguyên a và b. Hãy in ra tổng của chúng.\n\nInput\na b\n\nOutput\nTổng.\n\nExamples\nInput\n1 2\nOutput\n3\n'],
    ['en', 'Sum\n\nGiven two integers a and b, print their sum.\n\nInput\na b\n\nOutput\nThe sum.\n\nExamples\nInput\n1 2\nOutput\n3\n']]) {
    await page.evaluate(() => { document.getElementById('problem-title').textContent = ''; });
    await page.evaluate(() => { document.getElementById('paste-box').open = true; });
    await page.fill('#problem-paste', text);
    await page.click('#btn-paste');
    await page.waitForFunction(() => document.getElementById('problem-title').textContent.length > 0);
    out[name] = await page.evaluate(() => ({ tabs: !document.querySelector('.stmt-tabs').hidden,
      lang: document.getElementById('problem-body').getAttribute('lang'), orig: document.getElementById('tab-en').textContent }));
  }
  console.log(JSON.stringify({ ...out, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Báo cáo 03/12 (L21): ô Model ở Quản lý › Máy LLM là ô nhập tự do, không có nút thử; gõ sai tên model làm hỏng mọi
# lượt chấm. API máy LLM giả qua page.route. In JSON: số gợi ý model, kết quả bấm Lưu với tên sai, nút Thử, Lưu tên đúng.
LLM_PICK = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 800 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const saved = [], limits = [];
  await page.route('**/api/admin/llm', (r) => {
    if (r.request().method() === 'GET') {
      return r.fulfill(json({ ok: true, mode: 'live', custom: false, providers: [{ name: 'deepseek', model: 'deepseek-flash',
        host: 'api.deepseek.com', enabled: true, inflight: 0, cooldown_s: 0, calls: 0, errors: 0, tokens: 0 }],
        limits: { daily_tokens: 2000000, user_daily_tokens: 200000, saved: [] } }));
    }
    const b = r.request().postDataJSON();
    if (b.action === 'limits') {
      limits.push(b);
      return r.fulfill(json({ ok: true, limits: { daily_tokens: b.daily_tokens, user_daily_tokens: b.user_daily_tokens } }));
    }
    if (b.action === 'test') {
      return r.fulfill(json({ ok: true, result: b.model === 'deepseek-chatt' ? { ok: false, model: b.model, error: 'Model Not Exist' }
        : { ok: true, model: b.model, ms: 420 } }));
    }
    saved.push(b.models.deepseek);
    return r.fulfill(json({ ok: true, config: { enabled: b.enabled, models: b.models } }));
  });
  await page.route('**/api/admin/llm/models*', (r) => r.fulfill(json({ ok: true, models: ['deepseek-flash', 'deepseek-reasoner'] })));
  await page.goto(base + '/admin.html');
  await goTab(page, 'llm');
  const input = 'tr[data-name="deepseek"] .llm-model';
  await page.waitForSelector(input);
  await page.focus(input);
  await page.waitForFunction(() => document.querySelectorAll('#llm-models-deepseek option').length === 2);
  await page.fill(input, 'deepseek-chatt');
  await page.click('#llm-save');
  await page.waitForFunction(() => /Model Not Exist/.test(document.getElementById('llm-note').textContent));
  const refused = { saved: saved.length, note: await page.$eval('#llm-note', (e) => e.textContent) };
  await page.fill(input, 'deepseek-reasoner');
  await page.click('tr[data-name="deepseek"] .llm-test');
  await page.waitForFunction(() => /được/.test(document.querySelector('tr[data-name="deepseek"] .llm-check').textContent));
  const check = await page.$eval('tr[data-name="deepseek"] .llm-check', (e) => e.textContent.trim());
  await page.click('#llm-save');
  await page.waitForFunction(() => /Đã lưu/.test(document.getElementById('llm-note').textContent));
  // hạn mức token (05/12/2026): hai ô điền sẵn giá trị đang dùng, Lưu hạn mức gửi số nguyên
  const shown = [await page.inputValue('#lim-daily'), await page.inputValue('#lim-user')];
  await page.fill('#lim-daily', '3000000');
  await page.fill('#lim-user', '500');
  await page.click('#lim-save');
  await page.waitForFunction(() => /Đã lưu/.test(document.getElementById('lim-note').textContent));
  const limNote = await page.$eval('#lim-note', (e) => e.textContent);
  console.log(JSON.stringify({ refused, check, saved, shown, limits, limNote, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# 05/12/2026: Quản lý › Tình trạng máy chủ. Khối Công khai là đúng /api/health qua Caddy ({ok}); bảng key
# chỉ có 4 ký tự cuối; Gọi thử dùng POST /api/admin/health (giả qua page.route, không gọi máy LLM nào).
SERVER_TAB = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 800 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('**/api/admin/health', async (r) => {
    if (r.request().method() === 'POST') return r.fulfill(json({ ok: true, result: { ok: true, models: 3, ms: 250 } }));
    const d = await (await r.fetch()).json();
    d.keys = d.keys.map((k) => (k.name === 'deepseek' ? { ...k, set: true, tail: 'WXYZ', model: 'deepseek-flash',
      enabled: true, tokens_today: 1234 } : { ...k, set: false, tail: '' }));
    return r.fulfill(json(d));
  });
  await page.goto(base + '/quan-ly');
  await goTab(page, 'server');
  await page.waitForSelector('#sv-keys tr .sv-ping');
  await page.click('tr[data-name="deepseek"] .sv-ping');
  await page.waitForFunction(() => /được/.test(document.querySelector('tr[data-name="deepseek"] .sv-ping-out').textContent));
  console.log(JSON.stringify({
    pub: await page.$$eval('#sv-public dt', (d) => d.map((e) => e.textContent)),
    pubText: await page.$eval('#sv-public', (e) => e.textContent),
    priv: await page.$$eval('#sv-private dt', (d) => d.map((e) => e.textContent)),
    rows: await page.$$eval('#sv-keys tr', (r) => r.length),
    buttons: await page.$$eval('#sv-keys .sv-ping', (b) => b.length),
    key: await page.$eval('tr[data-name="deepseek"]', (e) => e.innerText),
    ping: await page.$eval('tr[data-name="deepseek"] .sv-ping-out', (e) => e.textContent), errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

MULTI = GUESS.replace("const [base] = process.argv.slice(2);", "const [base, mode] = process.argv.slice(2);").replace(
    "  explanation: open ? `Đáp án là ${SECRET}` : null\n});",
    "  explanation: open ? `Đáp án là ${SECRET}` : null, oracle: { verified: true, checker: true },\n"
    "  checker: mode === 'judge' ? { mode: 'unordered', label: 'các dòng theo thứ tự tùy ý' } : null\n});",
).replace(
    "  console.log(JSON.stringify({ before, reveals_before: revealsBefore, reveals, verdict, shown, judged, errors }));",
    "  const text = await page.evaluate(() => document.body.innerText);\n"
    "  const count = (s) => text.split(s).length - 1;\n"
    "  console.log(JSON.stringify({ confirmed: count('bộ kiểm tra đã xác nhận output sai'),\n"
    "    differ: count('khác chữ chưa chắc sai'), errors }));",
)

# Lộ trình học: giảng viên lưu lộ trình (POST /api/admin/roadmap; tắt đăng nhập thì máy chính được quyền), sinh viên mở
# "Lộ trình học" ở tab Bộ đề CLB rồi bấm một bài. In JSON: chữ trong hộp thoại, đề đang mở sau khi bấm.
ROADMAP = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  const saved = await page.evaluate(async () => (await fetch('/api/admin/roadmap', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ topics: [
      { title: 'Lưới', note: 'Đếm theo hàng', problems: ['dem_o_tuong', 'p002_elephant'], skills: ['bien_mang'] }] }) })).status);
  await page.click('label[for="src-club-radio"]');
  await page.click('#btn-roadmap');
  await page.waitForSelector('.rm-list');
  const text = await page.evaluate(() => document.getElementById('roadmap-body').innerText);
  const missing = await page.evaluate(() => document.querySelectorAll('.rm-prob.is-missing').length);
  await page.click('[data-rm-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  const open = await page.evaluate(() => document.getElementById('dlg-roadmap').open);
  console.log(JSON.stringify({ saved, text, missing, open, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# Kho ghi chú (RAG hỏi đáp): khung hỏi đáp hiện ghi chú đã tra (tên ghi chú có thẻ HTML phải hiện thành chữ), giảng viên
# sửa kho ở tab "Kho ghi chú" của trang Quản lý (tắt đăng nhập: máy chính được quyền), màn hình 375px không tràn ngang.
KNOWLEDGE = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 375, height: 800 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const result = { problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: false, answer_gate: { unlocked: false },
    icpc: { verdict: 'WA', tests_passed: 0, tests_total: 1, protocol: [{ id: 1, name: 'test-1', verdict: 'WA', stdin: '5',
      stdout: '17', stdin_full: '5', stdout_full: '17', expected: '4', expected_full: '4' }] },
    bugs: [{ input: '5\n', kind: 'logic_mismatch', user: '17', brute: '4', line: 1 }], tests: [] };
  const hidden = { ...result, withheld: true, icpc: { ...result.icpc, protocol: [{ ...result.icpc.protocol[0], expected: null,
    expected_full: null, expected_hidden: true }] }, bugs: [{ ...result.bugs[0], brute: null, expected_hidden: true }] };
  await page.route('**/api/run', (r) => r.fulfill(json({ ok: true, run_id: 'r1', result: hidden })));
  await page.route('**/api/reveal', (r) => r.fulfill(json({ ok: true, result })));
  await page.route('**/api/ask', (r) => r.fulfill(json({ ok: true, intent: 'why_wrong', answer: 'Dòng 1 sai.', llm: false,
    evidence: { verdict: 'WA' }, focus_lines: [], notes: [{ id: 'x', title: '<img src=x onerror=alert(1)>Biên', body: 'Nội dung <b>ghi chú</b>.' }],
    trace: [{ step: 'Phân loại ý định', ms: 1.2, intent: 'why_wrong' },
      { step: 'Gọi LLM', ms: 812.4, used: true, model: 'm', tokens: 40, system_parts: ['qa.system', 'qa.locked'],
        prompt: 'LOẠI CÂU HỎI: why_wrong', raw: '<script>window.pwned = 1</script>Dòng 1 sai.' }] })));
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', 'int main() { return 0; }\n');
  await page.click('#btn-run');
  await page.waitForSelector('#f-predict-out');
  await page.fill('#f-predict-out', '4');
  await page.click('.f-predict button[type="submit"]');
  await page.waitForSelector('.f-predict-result');
  await page.evaluate(() => { document.getElementById('chat-text').value = 'tại sao sai';
    document.getElementById('chat-form').requestSubmit(); });
  await page.waitForSelector('.chat-refs summary', { state: 'attached' });
  const trace = await page.evaluate(() => { const el = document.querySelector('.chat-trace');
    return el && { summary: el.querySelector('summary').textContent, text: el.textContent, steps: el.querySelectorAll('ol > li').length,
      pwned: window.pwned === 1, scripts: el.querySelectorAll('script').length }; });
  const json_shown = await page.evaluate(() => document.getElementById('chat-box').textContent.includes('Bằng chứng'));
  const refs = await page.evaluate(() => ({ summary: document.querySelector('.chat-refs summary').textContent,
    body: document.querySelector('.chat-refs').textContent, imgs: document.querySelectorAll('.chat-refs img, .chat-refs b').length }));

  await page.goto(base + '/admin.html');
  await goTab(page, 'knowledge');
  await page.waitForSelector('#kb-notes .rm-edit');
  const count = await page.evaluate(() => document.querySelectorAll('#kb-notes .rm-edit').length);
  await page.fill('#kb-t-1', 'Tràn số (bản CLB)');
  await page.click('#kb-add');
  const n = count + 1;
  await page.fill(`#kb-t-${n}`, 'Ghi chú mới');
  await page.fill(`#kb-b-${n}`, 'Nội dung mới.');
  await page.check(`#kb-notes .rm-edit:nth-of-type(${n}) .kb-g[value="tle"]`);
  await page.selectOption(`#kb-l-${n}`, 'python');
  await page.click('[data-act="del"][data-i="1"]');
  await page.click('#kb-notes [data-act="down"][data-i="0"]');
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  await page.click('#kb-save');
  await page.waitForFunction(() => /Đã lưu|lỗi|cần/.test(document.getElementById('kb-note').textContent));
  const note = await page.evaluate(() => document.getElementById('kb-note').textContent);
  const saved = await page.evaluate(async () => (await (await fetch('/api/admin/knowledge')).json()));
  await page.click('#kb-reset');
  await uiDialog(page);
  await page.waitForFunction(() => /mặc định/.test(document.getElementById('kb-note').textContent));
  const after = await page.evaluate(async () => (await (await fetch('/api/admin/knowledge')).json()).custom);
  console.log(JSON.stringify({ refs, trace, json_shown, count, wide, note, after, errors,
    titles: saved.notes.map((x) => x.title), last: saved.notes[saved.notes.length - 1], custom: saved.custom }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# Báo cáo 04/12 (N3): test quá thời gian ghi "Bạn in ra: tle" như thể code in chữ "tle". Lượt chấm giả lập: test 1 quá
# thời gian chưa in gì, test 2 quá thời gian sau khi in "1 2". In JSON: ô "Bạn in ra" ở bảng và phần chi tiết hai test.
TLE_ROW = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const row = (id, out) => ({ id, name: `test-${id}`, verdict: 'TLE', stdin: '5', stdout: out, stdin_full: '5\n',
  stdout_full: out, expected: '3', expected_full: '3', message: 'tle' });
const result = { problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: false, answer_gate: { unlocked: false },
  icpc: { verdict: 'TLE', tests_passed: 0, tests_total: 2, time_limit_ms: 1000, protocol: [row(1, ''), row(2, '1 2')] },
  bugs: [{ input: '5\n', kind: 'tle', user: '', brute: '3' }],
  tests: [{ id: 1, input: '5\n', ok: false, kind: 'tle', user: '', brute: '3' },
          { id: 2, input: '5\n', ok: false, kind: 'tle', user: '1 2', brute: '3' }], explanation: null };
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('**/api/run', (route) => route.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ ok: true, run_id: 'r1', result }) }));
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', 'int main() { while (1); }\n');
  await page.click('#btn-run');
  await page.waitForSelector('#icpc-tbody .row-main', { state: 'attached' });
  await page.click('[data-tab="tests"]');
  const cells = await page.$$eval('#icpc-tbody .row-main td[data-label="Bạn in ra"]', (els) => els.map((e) => e.innerText.trim()));
  const details = [];
  for (const i of [0, 1]) {
    await page.locator('#icpc-tbody .row-main [data-proto]').nth(i).click();
    details.push(await page.locator('#icpc-tbody .row-detail').nth(i).locator('.proto-detail > div').nth(1).innerText());
  }
  const body = await page.evaluate(() => document.getElementById('icpc-tbody').innerText);
  console.log(JSON.stringify({ cells, details, says_tle: /\btle\b/.test(body), errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# Báo cáo 04/12 (N4): "So với lần trước" ghi "✓ Đã sửa dòng 5" dù lượt mới vẫn WA. Ba lượt chấm giả, đều đổi dòng 2 (dòng
# nghi ngờ): lượt 2 vẫn 3/5 test đúng, lượt 3 lên 4/5. In JSON: nhận xét so sánh sau lượt 2 và lượt 3.
FIX_NOTE = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const result = (passed) => ({ problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: false, answer_gate: { unlocked: false },
  icpc: { verdict: 'WA', tests_passed: passed, tests_total: 5, protocol: [] }, localization: { line: 2 },
  bugs: [{ input: '5\n', kind: 'logic_mismatch', user: '17', brute: '3', line: 2 }],
  tests: [{ id: 1, input: '5\n', ok: false, kind: 'logic_mismatch', user: '17', brute: '3' }], explanation: null });
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const passed = [3, 3, 4];
  let n = 0;
  await page.route('**/api/run', (route) => route.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ ok: true, run_id: `r${n + 1}`, result: result(passed[n++]) }) }));
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  const notes = [];
  for (const x of [1, 2, 3]) {
    await page.fill('#code-buggy', `int main() {\n  int x = ${x};\n  return 0;\n}\n`);
    await page.click('#btn-run');
    await page.waitForFunction((k) => document.querySelectorAll('.f-history-chip, [data-hist-idx]').length >= k, x);
    if (x > 1) notes.push(await page.$eval('.f-history-note', (e) => ({ text: e.textContent.trim(), ok: e.classList.contains('is-ok') })));
  }
  console.log(JSON.stringify({ notes, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# Báo cáo 04/12 (N2): bấm "Làm tiếp: 1547B" ở Lộ trình, đề đổi mà khung Kết quả vẫn là lượt Watermelon. Chấm (giả lập)
# Đếm ô tường, tải 231A, rồi mở lại Đếm ô tường. In JSON: khung Kết quả sau mỗi lần đổi đề (hiện, mờ, dòng ghi chú).
STALE = r"""
const { chromium } = require('playwright');
const [base, mode, cf] = process.argv.slice(2);
const result = { problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: false, answer_gate: { unlocked: false },
  icpc: { verdict: 'WA', tests_passed: 0, tests_total: 1, protocol: [] },
  bugs: [{ input: '5\n', kind: 'logic_mismatch', user: '17', brute: '4', line: 1 }], tests: [], explanation: null };
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('**/api/ingest/url', (route) => route.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ ok: true, problem: JSON.parse(cf) }) }));
  await page.route('**/api/run', (route) => route.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ ok: true, run_id: 'r1', result }) }));
  const panel = () => page.evaluate(() => { const p = document.getElementById('panel-results'), n = document.getElementById('results-stale');
    return { shown: !p.hidden, stale: p.classList.contains('is-stale'), note: n.hidden ? '' : n.textContent }; });
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', 'int main() { return 0; }\n');
  await page.click('#btn-run');
  await page.waitForFunction(() => !document.getElementById('panel-results').hidden);
  const judged = await panel();
  await page.click('label[for="src-cf-radio"]');
  await page.fill('#cf-url', 'https://codeforces.com/contest/231/problem/A');
  await page.click('#btn-fetch');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === '231A — Team');
  const other = await panel();
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  const back = await panel();
  console.log(JSON.stringify({ judged, other, back, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# Báo cáo 04/12 (L02 lần 2): 1547B ghi "0/39 test đúng" cạnh "49 test đã chạy" và tiêu đề "test 1 trên 49 test": hai mẫu
# số khác nhau khi có test chưa có đáp án. Lượt chấm giả lập: 5 test chạy, 1 test so được (sai), 4 test chưa có đáp án.
COUNTS = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const row = (id, v) => ({ id, name: `test-${id}`, verdict: v, stdin: String(id), stdout: '1', stdin_full: String(id),
  stdout_full: '1', expected: v === 'WA' ? '2' : null, expected_full: v === 'WA' ? '2' : null });
const result = { problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: false, answer_gate: { unlocked: false },
  icpc: { verdict: 'WA', tests_passed: 0, tests_total: 5, protocol: [row(1, 'WA'), row(2, 'JE'), row(3, 'JE'), row(4, 'JE'), row(5, 'JE')] },
  subtasks: { score: 0, score_known: false, subtasks: [{ group: 'small', tests: 5, ok: 0, fail: 1, unchecked: 4, points: 100, earned: 0, status: 'fail' }] },
  bugs: [{ input: '1\n', kind: 'logic_mismatch', user: '1', brute: '2', line: 1 }], tests: [], explanation: null };
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('**/api/run', (route) => route.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ ok: true, run_id: 'r1', result }) }));
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', 'int main() { return 0; }\n');
  await page.click('#btn-run');
  await page.waitForFunction(() => !document.getElementById('panel-results').hidden);
  const title = await page.evaluate(() => document.getElementById('verdict-title').textContent);
  const stats = await page.evaluate(() => Array.from(document.querySelectorAll('#verdict .stats li')).map((li) => li.textContent));
  console.log(JSON.stringify({ title, stats, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# Báo cáo 04/12 (L07): đề mẫu Watermelon (nút "Ví dụ mẫu") không có dòng giới hạn nên máy chấm dùng 2 giây · 256 MB,
# trong khi Thuật ngữ lấy chính Watermelon làm ví dụ "1 giây". Đề mẫu nay ghi giới hạn như đề tải từ Codeforces.
DEMO_LIMITS = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  let sent = null;
  await page.route('**/api/run', (route) => { sent = route.request().postDataJSON(); route.abort(); });
  await page.goto(base + '/');
  await page.click('label[for="src-cf-radio"]');
  await page.click('#btn-demo');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent.includes('Watermelon'));
  const shown = await page.evaluate(() => ({ hidden: document.getElementById('prob-limits').hidden,
    text: document.getElementById('prob-limits').textContent }));
  const body = await page.textContent('#problem-body');
  await page.click('#btn-run');
  for (let i = 0; i < 50 && !sent; i++) await page.waitForTimeout(100);
  const statement = sent && sent.problem ? sent.problem.statement : null;
  console.log(JSON.stringify({ shown, body, statement, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Thử theo tên đề tài 04/12: ràng buộc trích từ đề không hiện ở đâu ngoài "Tùy chọn nâng cao", nên trích sai cận dưới
# (0 ≤ n thành 1) không ai thấy. Dòng "Ràng buộc đang dùng" dưới đề; nút Sửa mở ô ràng buộc.
CONSTRAINTS_LINE = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(() => { document.getElementById('paste-box').open = true; });
  await page.fill('#problem-paste', 'Đếm chữ số\n\nCho số nguyên n (0 ≤ n ≤ 10^18). In số chữ số của n.\n\nInput\nn\n\nOutput\nSố chữ số.\n\nExamples\nInput\n0\nOutput\n1\n');
  await page.click('#btn-paste');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent.length > 0);
  const line = await page.evaluate(() => { const el = document.getElementById('prob-constraints');
    return { hidden: el.hidden, text: el.textContent.replace(/\s+/g, ' ').trim() }; });
  await page.evaluate(() => { document.getElementById('opts-box').open = false; });
  await page.click('#prob-constraints-edit');
  const opened = await page.evaluate(() => document.getElementById('opts-box').open &&
    document.activeElement === document.getElementById('code-constraints'));
  await page.fill('#code-constraints', 'input_format:\n- name: n\n  type: int\n  min: 5\n  max: 2000000\n');
  await page.dispatchEvent('#code-constraints', 'input');
  const edited = await page.evaluate(() => document.getElementById('prob-constraints').textContent.replace(/\s+/g, ' ').trim());
  console.log(JSON.stringify({ line, opened, edited, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Báo cáo "thử theo tên đề tài" 04/12, lỗi 3: (a) nhóm subtask đã sai thì test còn lại không chạy (skipped) mà vẫn đếm vào
# "test đã chạy" (16/17 test đúng cạnh 24 test đã chạy); (b) "test trước lỗi" đếm theo thứ tự chạy (test lớn chạy trước
# vòng LLM) nên ghi 41 khi tiêu đề "Sai kết quả ở test 41". Lượt giả lập: 3 test nhỏ đúng, test LLM 4 sai; test lớn:
# 1 đúng, 1 quá thời gian, 1 bỏ qua.
COUNTS_SKIP = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const row = (id, v) => ({ id, name: `test-${id}`, verdict: v, stdin: String(id), stdout: '1', stdin_full: String(id),
  stdout_full: '1', expected: v === 'WA' ? '2' : '1', expected_full: v === 'WA' ? '2' : '1' });
const big = (i, kind) => ({ input: `9${i}\n`, kind, user: '1', brute: '1', tier: 'large', time_ms: 5 });
const result = { problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: false, answer_gate: { unlocked: false },
  icpc: { verdict: 'WA', tests_passed: 3, tests_total: 4, protocol: [row(1, 'AC'), row(2, 'AC'), row(3, 'AC'), row(4, 'WA')] },
  stress_tests: [big(1, 'ok'), big(2, 'tle'), big(3, 'skipped')],
  subtasks: { score: 0, score_known: true, subtasks: [
    { group: 'small', tests: 4, ok: 3, fail: 1, unchecked: 0, skipped: 0, points: 50, earned: 0, status: 'fail' },
    { group: 'large', tests: 3, ok: 1, fail: 1, unchecked: 0, skipped: 1, points: 50, earned: 0, status: 'fail' }] },
  first_bug: { stage: 'large', kind: 'tle', tests_executed_before: 4, seconds: 3 },
  bugs: [{ input: '4\n', kind: 'logic_mismatch', user: '1', brute: '2', line: 1 }, { input: '92\n', kind: 'tle', user: '', brute: '1' }],
  tests: [], explanation: null };
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('**/api/run', (route) => route.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ ok: true, run_id: 'r1', result }) }));
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', 'int main() { return 0; }\n');
  await page.click('#btn-run');
  await page.waitForFunction(() => !document.getElementById('panel-results').hidden);
  const title = await page.evaluate(() => document.getElementById('verdict-title').textContent);
  const stats = await page.evaluate(() => Array.from(document.querySelectorAll('#verdict .stats li')).map((li) => li.textContent));
  console.log(JSON.stringify({ title, stats, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Báo cáo "thử theo tên đề tài" 04/12, lỗi 4: lượt AC chưa chạy test LLM có khung "chưa nên coi là đúng" với nút Sinh test
# khó (LLM); nút cùng tên ở thanh hành động bị ẩn, mà chữ "Đang chạy LLM… m:ss" chỉ cập nhật trên nút ẩn đó, nên khung
# Kết quả đứng yên khoảng 2 phút. Lượt LLM giả lập trả kết quả sau 5 giây; tiến độ máy chủ đang ở bước LLM.
LLM_PROGRESS = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const row = (id) => ({ id, name: `test-${id}`, verdict: 'AC', stdin: String(id), stdout: '1', stdin_full: String(id),
  stdout_full: '1', expected: '1', expected_full: '1' });
const result = { problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: false, answer_gate: { unlocked: false, needs_llm: true }, oracle: { verified: true },
  icpc: { verdict: 'AC', tests_passed: 2, tests_total: 2, protocol: [row(1), row(2)] }, bugs: [], tests: [], explanation: null };
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('**/api/status', async (route) => {
    try {  // trang hỏi lại health định kỳ: lần hỏi lúc đóng trình duyệt không được làm hỏng script
      const h = await (await route.fetch()).json();
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ...h, llm: { ...(h.llm || {}), available: true } }) });
    } catch (e) { /* trình duyệt đã đóng */ }
  });
  let calls = 0;
  await page.route('**/api/run', async (route) => {
    calls += 1;
    if (calls > 1) await new Promise((r) => setTimeout(r, 5000));
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, run_id: `r${calls}`, result }) });
  });
  await page.route('**/api/run/progress*', (route) => route.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ ok: true, progress: { done: ['ingest', 'static', 'generation', 'oracle', 'compile', 'small', 'large', 'boundary', 'coverage'] } }) }));
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', 'int main() { return 0; }\n');
  await page.click('#btn-run');
  await page.waitForSelector('#needs-llm [data-run-llm]');
  const before = await page.isVisible('#llm-progress');
  await page.click('#needs-llm [data-run-llm]');
  await page.waitForFunction(() => document.getElementById('llm-progress').textContent.includes('Bước đang làm'), null,
    { timeout: 4500 });  // kết quả LLM giả lập về sau 5 giây
  const during = await page.evaluate(() => {
    const p = document.getElementById('llm-progress');
    const b = document.querySelector('#needs-llm [data-run-llm]');
    return { shown: !!p && !p.hidden && p.closest('#panel-results') !== null, text: p ? p.textContent : '',
      button: b ? b.textContent : null, disabled: b ? b.disabled : null };
  });
  await page.waitForFunction(() => document.getElementById('llm-progress').hidden, null, { timeout: 10000 });
  console.log(JSON.stringify({ before, during, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# B14/B15 (05/12/2026): người nộp hết hạn mức token LLM trong ngày → lượt chấm JE. Trang phải nói phần đã kiểm được và
# lý do (hết 200.000 token), không nói code sai: thẻ "Test chưa so được", không có câu "sai ở test tự sinh", chip không
# hỏi "Vì sao sai?".
JE_QUOTA = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const row = (id, v) => ({ id, name: `test-${id}`, verdict: v, stdin: '1 0', stdout: '0', stdin_full: '1 0',
  stdout_full: '0', expected: v === 'AC' ? '0' : '', expected_full: v === 'AC' ? '0' : '' });
const result = { problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: false, answer_gate: { unlocked: false },
  oracle: { status: 'unverified', verified: false, why: 'llm_user_budget', why_detail: '200000' },
  icpc: { verdict: 'JE', tests_passed: 2, tests_total: 20,
    protocol: Array.from({ length: 20 }, (_, i) => row(i + 1, i < 2 ? 'AC' : 'JE')) },
  subtasks: { score: 0, score_known: false, subtasks: [
    { group: 'sample', tests: 2, ok: 2, fail: 0, unchecked: 0, skipped: 0, points: 0, earned: 0, status: 'ok' },
    { group: 'small', tests: 18, ok: 0, fail: 0, unchecked: 18, skipped: 0, points: 100, earned: 0, status: 'unchecked' }] },
  bugs: [{ input: '1 0\n', kind: 'no_expected', user: '0', brute: null }], tests: [], explanation: null };
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('**/api/run', (route) => route.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ ok: true, run_id: 'r1', result }) }));
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', 'int main() { return 0; }\n');
  await page.click('#btn-run');
  await page.waitForFunction(() => !document.getElementById('panel-results').hidden);
  const out = await page.evaluate(() => ({
    title: document.getElementById('verdict-title').textContent,
    je: document.getElementById('verdict-je').innerText.replace(/\s+/g, ' ').trim(),
    tab: document.querySelector('[data-tab="cx"]').textContent,
    cxTitle: document.getElementById('cx-title').textContent,
    cx: document.getElementById('cx-body').innerText,
    chips: Array.from(document.querySelectorAll('#chat-chips .chip')).map((c) => c.textContent) }));
  console.log(JSON.stringify({ ...out, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Chuẩn bị đề khi tải đề (05/12/2026). /api/prepare bị chặn trong trình duyệt: lần đầu đề chưa chuẩn bị, bắt đầu gõ code
# thì xin chuẩn bị, máy chủ báo đang chuẩn bị rồi xong; mở lại cùng đề thì báo sẵn sàng ngay. In JSON: dòng trạng thái
# ở từng bước và cờ start của các yêu cầu đã gửi.
PREP = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const starts = [];
  let done = false;
  await page.route('**/api/prepare', (route) => {
    const body = JSON.parse(route.request().postData() || '{}');
    starts.push(!!body.start);
    const state = done ? 'ready' : body.start ? 'preparing' : 'idle';
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, state }) });
  });
  const line = () => page.evaluate(() => {
    const el = document.getElementById('problem-prep');
    return el.hidden ? '' : el.innerText;
  });
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.waitForTimeout(500);
  const loaded = await line();
  await page.fill('#code-buggy', 'int main() { return 0; }\n');
  await page.waitForFunction(() => document.getElementById('problem-prep').innerText === 'Đang chuẩn bị test…');
  const typing = await line();
  done = true;
  await page.waitForFunction(() => document.getElementById('problem-prep').innerText === 'Test đã sẵn sàng');
  const ready = await line();
  const before = starts.length;
  await page.reload();
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-prep').innerText === 'Test đã sẵn sàng');
  console.log(JSON.stringify({ loaded, typing, ready, starts: starts.slice(0, before), again: await line(), errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(_have_playwright(), "cần node + playwright (Chromium)")
class ProblemSwitchTests(unittest.TestCase):
    """Chọn đề CLB rồi tải đề Codeforces: trước đây tải lỗi thì đề CLB vẫn mở và nút Kiểm tra chấm code theo đề CLB,
    người học nhận WA trên input của một bài khác mà không biết."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="doantn_ui_"))
        pkg = cls.tmp / "packages" / "dem_o_tuong"
        pkg.mkdir(parents=True)
        (pkg / "problem.md").write_text(GRID, encoding="utf-8")
        (pkg / "1.in").write_text("1 1\n.\n", encoding="utf-8")
        (pkg / "1.out").write_text("0\n", encoding="utf-8")
        (pkg / "init.yml").write_text("test_cases:\n- in: 1.in\n  out: 1.out\n  points: 1\n", encoding="utf-8")
        cls.script = cls.tmp / "switch.js"
        cls.script.write_text(SKIP_WELCOME + SCRIPT, encoding="utf-8")
        cls.race = cls.tmp / "race.js"
        cls.race.write_text(SKIP_WELCOME + RACE, encoding="utf-8")
        cls.guess = cls.tmp / "guess.js"
        cls.guess.write_text(SKIP_WELCOME + GUESS, encoding="utf-8")
        cls.stmt_lang = cls.tmp / "stmt_lang.js"
        cls.stmt_lang.write_text(SKIP_WELCOME + STMT_LANG, encoding="utf-8")
        cls.llm_pick = cls.tmp / "llm_pick.js"
        cls.llm_pick.write_text(SKIP_WELCOME + LLM_PICK, encoding="utf-8")
        cls.server_tab = cls.tmp / "server_tab.js"
        cls.server_tab.write_text(SKIP_WELCOME + SERVER_TAB, encoding="utf-8")
        cls.multi = cls.tmp / "multi.js"
        cls.multi.write_text(SKIP_WELCOME + MULTI, encoding="utf-8")
        cls.typed = cls.tmp / "typed.js"
        cls.typed.write_text(SKIP_WELCOME + TYPED, encoding="utf-8")
        cls.roadmap = cls.tmp / "roadmap.js"
        cls.roadmap.write_text(SKIP_WELCOME + ROADMAP, encoding="utf-8")
        cls.welcome = cls.tmp / "welcome.js"
        cls.welcome.write_text(WELCOME_ANON, encoding="utf-8")
        cls.status = cls.tmp / "status.js"
        cls.status.write_text(SKIP_WELCOME + STATUS, encoding="utf-8")
        cls.trend = cls.tmp / "trend.js"
        cls.trend.write_text(SKIP_WELCOME + TREND, encoding="utf-8")
        cls.busy = cls.tmp / "busy.js"
        cls.busy.write_text(SKIP_WELCOME + BUSY, encoding="utf-8")
        cls.knowledge = cls.tmp / "knowledge.js"
        cls.knowledge.write_text(SKIP_WELCOME + KNOWLEDGE, encoding="utf-8")
        cls.tle_row = cls.tmp / "tle_row.js"
        cls.tle_row.write_text(SKIP_WELCOME + TLE_ROW, encoding="utf-8")
        cls.fix_note = cls.tmp / "fix_note.js"
        cls.fix_note.write_text(SKIP_WELCOME + FIX_NOTE, encoding="utf-8")
        cls.stale = cls.tmp / "stale.js"
        cls.stale.write_text(SKIP_WELCOME + STALE, encoding="utf-8")
        cls.counts = cls.tmp / "counts.js"
        cls.counts.write_text(SKIP_WELCOME + COUNTS, encoding="utf-8")
        cls.demo_limits = cls.tmp / "demo_limits.js"
        cls.demo_limits.write_text(SKIP_WELCOME + DEMO_LIMITS, encoding="utf-8")
        cls.constraints_line = cls.tmp / "constraints_line.js"
        cls.constraints_line.write_text(SKIP_WELCOME + CONSTRAINTS_LINE, encoding="utf-8")
        cls.counts_skip = cls.tmp / "counts_skip.js"
        cls.counts_skip.write_text(SKIP_WELCOME + COUNTS_SKIP, encoding="utf-8")
        cls.llm_progress = cls.tmp / "llm_progress.js"
        cls.llm_progress.write_text(SKIP_WELCOME + LLM_PROGRESS, encoding="utf-8")
        cls.je_quota = cls.tmp / "je_quota.js"
        cls.je_quota.write_text(SKIP_WELCOME + JE_QUOTA, encoding="utf-8")
        cls.prep = cls.tmp / "prep.js"
        cls.prep.write_text(SKIP_WELCOME + PREP, encoding="utf-8")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        cls.base = f"http://127.0.0.1:{port}"
        env = {**os.environ, "DOANTN_AUTH": "0", "DOANTN_WORKER_MODE": "thread", "DOANTN_LLM_MODE": "off",
               "DOANTN_ALLOW_UNSAFE_LOCAL": "1",  # code của test: chạy cả trên máy không dựng được lồng (L01)
               "DOANTN_DATA_DIR": str(cls.tmp / "data"), "DOANTN_PACKAGES": str(cls.tmp / "packages"),
               "DOANTN_TESTBANK_DIR": str(cls.tmp / "bank")}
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

    def switch(self, mode: str, script: Path | None = None) -> dict:
        r = subprocess.run([NODE, str(script or self.script), self.base, mode, json.dumps(CF_231A, ensure_ascii=False)],
                           cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        return out

    def test_pasted_vietnamese_statement_is_not_labelled_english(self):
        out = self.switch("", self.stmt_lang)
        self.assertEqual((out["vi"]["tabs"], out["vi"]["lang"]), (False, "vi"))  # đề tiếng Việt: không có tab dịch
        self.assertEqual((out["en"]["tabs"], out["en"]["lang"], out["en"]["orig"]), (True, "en", "Bản gốc"))

    def test_timed_out_test_says_it_was_stopped(self):
        out = self.switch("", self.tle_row)
        self.assertEqual(out["cells"], ["(dừng sau 1 giây, chưa in gì)", "1 2"])
        self.assertEqual([" ".join(d.split()) for d in out["details"]],
                         ["Bạn in ra (dừng sau 1 giây, chưa in gì)", "Bạn in ra 1 2 (dừng sau 1 giây)"])
        self.assertFalse(out["says_tle"])

    def test_changed_suspect_line_is_called_fixed_only_when_more_tests_pass(self):
        out = self.switch("", self.fix_note)
        self.assertEqual(out["notes"], [
            {"text": "Đã thay đổi dòng 2, trong vùng nghi ngờ lần trước", "ok": False},  # vẫn 3/5: chưa sửa được
            {"text": "✓ Đã sửa dòng 2, trong vùng nghi ngờ lần trước", "ok": True}])   # 3/5 → 4/5

    def test_result_of_another_problem_is_dimmed_and_named(self):
        out = self.switch("", self.stale)
        self.assertEqual(out["judged"], {"shown": True, "stale": False, "note": ""})
        self.assertEqual(out["other"], {"shown": True, "stale": True,
                                        "note": "Kết quả của đề Đếm ô tường, bấm Kiểm tra để chấm đề đang mở."})
        self.assertEqual(out["back"], {"shown": True, "stale": False, "note": ""})  # quay lại đúng đề: hết mờ

    def test_title_has_no_second_denominator_when_some_tests_have_no_answer(self):
        out = self.switch("", self.counts)
        self.assertEqual(out["title"], "Sai kết quả ở test 1")  # không ghi "trên 5 test" cạnh "0/1 test đúng"
        self.assertEqual(out["stats"][:3], ["0/1test đúng", "5test đã chạy", "4chưa so được"])

    def test_problem_is_prepared_once_code_typing_starts_and_known_at_once_next_time(self):
        out = self.switch("", self.prep)
        self.assertEqual(out["loaded"], "")  # chưa chuẩn bị, chưa gõ code: không xin máy chủ làm gì
        self.assertEqual((out["typing"], out["ready"], out["again"]),
                         ("Đang chuẩn bị test…", "Test đã sẵn sàng", "Test đã sẵn sàng"))
        first = out["starts"].index(True)
        self.assertNotIn(True, out["starts"][:first])
        self.assertGreaterEqual(first, 1)  # hỏi trạng thái ngay khi tải đề, trước khi xin chuẩn bị

    def test_je_from_spent_quota_says_what_was_checked_and_does_not_blame_the_code(self):
        out = self.switch("", self.je_quota)
        self.assertEqual(out["title"], "Chưa có kết quả đúng để so")
        self.assertIn("Đã kiểm được: 20 test chạy xong, không lỗi runtime, không quá thời gian.", out["je"])
        self.assertIn("Bạn đã dùng hết 200.000 token LLM của hôm nay", out["je"])
        self.assertEqual((out["tab"], out["cxTitle"]), ("Test chưa so được", "Test chưa so được"))
        self.assertNotIn("sai ở test tự sinh", out["cx"])
        self.assertIn("chưa kết luận được output này đúng hay sai", out["cx"])
        self.assertNotIn("Vì sao sai?", out["chips"])
        self.assertIn("Vì sao chưa có kết quả?", out["chips"])

    def test_demo_problem_states_the_limits_it_is_judged_with(self):
        from src.problem_ingest.ingest import parse_limits
        out = self.switch("", self.demo_limits)
        self.assertEqual(out["shown"], {"hidden": False, "text": "Giới hạn mỗi test: 1 giây · 64 MB"})
        self.assertEqual(parse_limits(out["statement"]), {"time_limit_s": 1.0, "memory_limit_mb": 64})
        # dòng gốc "Time: … · Memory: …" không hiện lần nữa trong thân đề (báo cáo 04/12, lỗi 5)
        self.assertNotIn("megabytes", out["body"])
        self.assertIn("Pete and his friend", out["body"])

    def test_constraints_in_use_are_shown_under_the_statement(self):
        out = self.switch("", self.constraints_line)
        self.assertEqual(out["line"], {"hidden": False, "text": "Ràng buộc đang dùng để sinh test: n từ 0 đến 10^18 Sửa"})
        self.assertTrue(out["opened"])
        self.assertEqual(out["edited"], "Ràng buộc đang dùng để sinh test: n từ 5 đến 2.000.000 Sửa")

    def test_skipped_tests_are_not_counted_as_run_and_tests_before_bug_match_the_title(self):
        out = self.switch("", self.counts_skip)
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["title"], "Sai kết quả ở test 4 trên 6 test")
        self.assertEqual(out["stats"][:3], ["4/6test đúng", "6test đã chạy", "1chưa chạy"])
        self.assertIn("3test trước lỗi", out["stats"])  # test 4 sai thì trước nó là 3 test, như tiêu đề

    def test_hard_llm_tests_show_progress_in_the_results_panel(self):
        out = self.switch("", self.llm_progress)
        self.assertEqual(out["errors"], [])
        self.assertFalse(out["before"])
        d = out["during"]
        self.assertTrue(d["shown"])
        self.assertRegex(d["text"], r"^Đang chạy LLM… \d giây · Bước đang làm: LLM sinh test khó$")
        self.assertRegex(d["button"], r"^Đang chạy LLM… \d giây$")
        self.assertTrue(d["disabled"])

    def test_llm_model_is_picked_and_checked_before_saving(self):
        out = self.switch("", self.llm_pick)
        self.assertEqual(out["refused"]["saved"], 0)  # tên model sai: không lưu
        self.assertIn("deepseek-chatt", out["refused"]["note"])
        self.assertIn("deepseek-reasoner", out["check"])
        self.assertEqual(out["saved"], ["deepseek-reasoner"])
        self.assertEqual(out["shown"], ["2000000", "200000"])
        self.assertEqual(out["limits"], [{"action": "limits", "daily_tokens": 3000000, "user_daily_tokens": 500}])
        self.assertIn("mỗi người 500 token/ngày", out["limNote"])

    def test_server_status_tab_shows_both_tiers_and_pings_a_key(self):
        out = self.switch("", self.server_tab)
        self.assertEqual(out["pub"], ["ok"])  # đúng bản người ngoài thấy qua Caddy (báo cáo 05/12/2026, P1)
        self.assertNotIn("deepseek", out["pubText"])
        self.assertTrue({"Sandbox", "DMOJ", "Công cụ"} <= set(out["priv"]))
        self.assertEqual((out["rows"], out["buttons"]), (7, 1))  # 7 biến key, chỉ key đã đặt có nút Gọi thử
        self.assertIn("…WXYZ", out["key"])
        self.assertIn("deepseek-flash", out["key"])
        self.assertEqual(out["ping"], "được, 3 model (250 ms)")
        self.assertEqual(out["errors"], [])

    def test_multi_answer_note_only_for_a_problem_judge(self):
        self.assertNotIn("count('khác chữ", GUESS)
        self.assertIn("count('khác chữ", MULTI)
        self.assertEqual(self.switch("llm", self.multi), {"confirmed": 0, "differ": 0, "errors": []})
        self.assertEqual(self.switch("judge", self.multi), {"confirmed": 0, "differ": 1, "errors": []})

    def test_failed_codeforces_load_does_not_judge_the_old_club_problem(self):
        out = self.switch("fail")
        self.assertIn("Codeforces", out["after"]["error"])
        self.assertTrue(out["after"]["problem_view_hidden"], out["after"])  # đề CLB cũ không còn mở
        self.assertIn("“Đếm ô tường” đang mở đã được đóng", out["after"]["error"])
        self.assertTrue(out["after"]["pkg_note_hidden"])  # không còn ghi "Đề CLB đã có lời giải tham chiếu"
        self.assertIsNone(out["payload"], out["payload"])  # không gửi đi chấm theo đề CLB
        self.assertIn("Chưa có đề", out["run_error"])

    def test_loaded_codeforces_problem_is_the_one_judged(self):
        out = self.switch("ok")
        self.assertIn("231A — Team", out["after"]["run_target"] or "")  # cạnh nút Kiểm tra ghi đề sẽ chấm
        self.assertNotIn("package", out["payload"])
        self.assertEqual(out["payload"]["problem"]["title"], "231A — Team")

    def test_expected_output_arrives_only_after_the_guess(self):
        out = self.switch("guess", self.guess)
        self.assertFalse(out["before"])  # F12 (DOM, dữ liệu JS) chưa thấy kết quả đúng khi còn "Đoán trước để xem"
        self.assertEqual((out["reveals_before"], out["reveals"]), (0, 1))
        self.assertIn("Bạn đoán đúng", out["verdict"])  # chấm câu đoán bằng kết quả lấy về sau khi đoán
        self.assertTrue(out["shown"])

    def test_run_clicked_while_a_problem_loads_waits_for_it(self):
        out = self.switch("load", self.race)
        self.assertEqual(out["payloads"], [], out["payloads"])  # không gửi đề CLB đi chấm khi 231A còn đang tải
        self.assertIn("Đang tải đề", out["first"])

    def test_result_of_the_previous_problem_is_not_shown_under_the_new_one(self):
        out = self.switch("run", self.race)
        self.assertEqual(out["payloads"][0].get("package"), "dem_o_tuong")  # lượt chấm bắt đầu khi đề CLB đang mở
        self.assertFalse(out["results_shown"])  # trả về sau khi đã sang 231A: không hiện dưới tên 231A
        self.assertIn("Đề đã đổi trong lúc chấm", out["first"])

    def test_link_typed_but_not_loaded_is_not_judged_as_the_open_problem(self):
        """Người dùng báo lần ba: vẫn thấy test `1 1` / `.` (test của bài CLB lưu trong kho) khi nộp 231A. Dán link vào
        ô mà chưa bấm Tải đề thì nút Kiểm tra chấm bài CLB đang mở."""
        out = self.switch("typed", self.typed)
        self.assertEqual(out["sent_before"], 0, out["payloads"])  # bài CLB không bị gửi đi chấm thay cho 231A
        self.assertIn("231A", out["first"])
        self.assertIn("Đếm ô tường", out["first"])
        self.assertEqual(len(out["payloads"]), 1)  # bấm nút trong ô báo: tải 231A rồi chấm đúng đề đó
        self.assertNotIn("package", out["payloads"][0])
        self.assertEqual(out["payloads"][0]["problem"]["title"], "231A — Team")

    def test_result_card_names_the_problem_the_server_judged(self):
        out = self.switch("guess", self.guess)
        self.assertIn("Đếm ô tường", out["judged"] or "")
        self.assertIn("Kho đề", out["judged"] or "")


    def test_trend_compares_the_same_test_suite_only(self):
        """L08: ▲/▼ theo số test đúng trong bộ test của đề cùng phiên bản (tổng 25 và 21 vẫn so được); khác phiên bản
        thì không hiện; bài nộp cũ chưa có phiên bản vẫn so khi cùng tổng như trước."""
        t = self.switch("trend", self.trend)["trend"]
        self.assertEqual(t["same"], ["▲2 trên 21 test chung", ""])  # mẫu số của phép so (04/12)
        self.assertEqual(t["other"], ["", ""])
        self.assertEqual(t["old"], ["▲14", ""])
        # B10 (04/12): lượt AC rồi lượt lộ lỗi nhờ LLM không được trông như tiến bộ
        self.assertEqual(t["llm"], ["lộ lỗi sau vòng LLM (thêm 19 test)", ""])

    def test_status_chip_names_the_judge_in_use(self):
        """Không có Docker / DMOJ: chấm vàng "Máy chấm nội bộ" (lồng namespace) hoặc đỏ (chạy thẳng), không phải
        "Sẵn sàng" chấm xanh như trước (báo cáo kiểm thử 03/12/2026, L01)."""
        out = self.switch("status", self.status)
        chip = out["chip"]
        if out["mode"] == "docker" and out["dmoj"]:
            self.assertEqual(chip["state"], "ok")
        elif out["mode"] == "local":
            self.assertEqual(chip["state"], "unsafe")
            self.assertIn("không cách ly", chip["text"])
        else:
            self.assertEqual(chip["state"], "fallback")
            self.assertIn("Máy chấm nội bộ", chip["text"])
            self.assertNotIn("Sẵn sàng", chip["text"])
        if not out["dmoj"]:
            self.assertIn("chưa có DMOJ", chip["detail"] + chip["title"])

    def test_welcome_without_login_is_remembered_by_the_browser(self):
        out = self.switch("welcome", self.welcome)
        self.assertEqual((out["staff"], out["stored"], out["again"]), (False, "1", False))
        # Báo cáo 03/12 (L13): hướng dẫn ghi "Trợ giảng không đưa lời giải" trong khi Gợi ý có bậc LG xem lời giải
        self.assertNotIn("không đưa lời giải", out["text"])
        self.assertIn("lời giải chỉ mở ở bậc cuối (LG), sau 4 gợi ý", out["text"])
        staff = (ROOT / "ui" / "welcome.js").read_text(encoding="utf-8")
        self.assertNotIn("sinh viên không xem được lời giải", staff)  # lời giải của Bộ đề CLB mở khi bài đã AC

    def test_full_server_resends_by_itself(self):
        """Thử tải 40 sinh viên: 27 người gặp 503, mỗi lần phải tự bấm "Nộp lại". Trang giờ tự gửi lại sau 10 giây, ghi
        số bài đang chấm/chờ và thời gian đếm ngược, không hiện ô lỗi."""
        out = self.switch("busy", self.busy)
        self.assertEqual(out["sent"], 3)
        self.assertIn("4 bài đang chấm, 40 bài chờ", out["waiting"])
        self.assertIn("tự gửi lại sau 10 giây (lần 1/29)", out["waiting"])
        self.assertFalse(out["error_shown"])
        self.assertTrue(out["same_id"])
        self.assertIn("thứ 3 trong hàng, ước tính 1 phút 15 giây", out["queued"])  # GET /api/run/progress → queue

    def test_roadmap_dialog_opens_a_problem(self):
        out = self.switch("roadmap", self.roadmap)
        self.assertEqual(out["saved"], 200)
        self.assertIn("Lưới", out["text"])
        self.assertIn("Đếm theo hàng", out["text"])
        self.assertIn("tắt đăng nhập", out["text"])  # không đăng nhập: không có tiến độ, trang nói rõ
        self.assertEqual(out["missing"], 1)  # bài chưa có trong Bộ đề CLB: không bấm được
        # tên đề thay mã thô, nói rõ chưa có trong kho và cách thêm (báo cáo kiểm thử 03/12/2026, L05)
        self.assertIn("617A — Elephant", out["text"])
        self.assertNotIn("p002_elephant", out["text"])
        self.assertIn("1 bài chưa có trong kho", out["text"])
        self.assertIn("Tạo bộ đề mẫu", out["text"])
        self.assertFalse(out["open"])  # bấm bài: đóng hộp thoại, mở đề đó

    def test_chat_shows_retrieved_notes_and_staff_edit_the_library(self):
        out = self.switch("knowledge", self.knowledge)
        self.assertIn("Tham khảo: <img src=x onerror=alert(1)>Biên", out["refs"]["summary"])  # hiện thành chữ
        self.assertIn("Nội dung <b>ghi chú</b>.", out["refs"]["body"])
        self.assertEqual(out["refs"]["imgs"], 0)
        # người dùng góp ý: vết xử lý và bằng chứng JSON làm khung trợ giảng rối → không hiện, kể cả khi máy chủ gửi
        self.assertIsNone(out["trace"])
        self.assertFalse(out["json_shown"])
        self.assertEqual(out["count"], 20)
        self.assertLessEqual(out["wide"], 0)  # 375px: không tràn ngang
        self.assertIn("Đã lưu 20 ghi chú", out["note"])  # 20 + 1 mới − 1 xóa
        self.assertTrue(out["custom"])
        self.assertEqual(out["titles"][:2], ["Dịch bit vượt độ rộng kiểu", "Tràn số (bản CLB)"])  # ↓ đổi chỗ 1 và 2
        self.assertNotIn("Đếm cặp, đếm đoạn con vượt int", out["titles"])  # ghi chú thứ hai đã xóa
        self.assertEqual((out["last"]["title"], out["last"]["groups"], out["last"]["lang"]),
                         ("Ghi chú mới", ["tle"], "python"))
        self.assertFalse(out["after"])  # Dùng kho mặc định


if __name__ == "__main__":
    unittest.main()
