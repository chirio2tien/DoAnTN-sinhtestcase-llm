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

from tests.test_ui import GRID, GUESS, NODE, ROOT, SKIP_WELCOME, _have_playwright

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
    page.on('dialog', (d) => { errors.push(`hộp thoại trình duyệt: ${d.message()}`); d.dismiss(); });
    await page.goto(base + '/');
    const status = await page.evaluate(async (email) => (await fetch('/api/auth/register', { method: 'POST',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ consent: true, email, password: '12345678' }) })).status, email);
    if (status !== 200) throw new Error('register ' + email + ' ' + status);
    await page.goto(base + path);
    return page;
  };
  await (await open('ad@tdmu.edu.vn', '/')).close();  // người đầu tiên là Quản trị
  const gv = await open('gv1@tdmu.edu.vn', '/quan-ly', 375);
  await gv.waitForSelector('#adm-nav svg.ic');  // menu đã dựng xong theo quyền
  const tabs = await gv.evaluate(() => Array.from(document.querySelectorAll('#adm-nav [data-tab]'))
    .filter((b) => !b.closest('li').hidden && !b.closest('.adm-group').hidden).map((b) => b.dataset.tab));
  await goTab(gv, 'classes');
  const desc = await gv.evaluate(() => document.getElementById('adm-desc').textContent);
  await gv.fill('#cl-name', NAME);
  await gv.click('#cl-form button[type="submit"]');
  await gv.waitForSelector('.cl-code');
  const code = await gv.evaluate(() => document.querySelector('.cl-code').textContent);
  const created = await gv.evaluate(() => document.getElementById('cl-note').textContent);
  const wide = await gv.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  // bộ đề lớp: thêm đề từ kho, đặt hạn, gõ ghi chú, thêm thao tác khác (chữ đang gõ không mất), lưu
  await gv.click('[data-cl="set"]');
  await gv.waitForSelector('.cl-set .cp-add option[value="dem_o_tuong"]', { state: 'attached' });
  const setEmpty = await gv.evaluate(() => document.querySelector('.cl-probs').textContent);
  await gv.click('[data-cl="p-add"]');
  const pickFirst = await gv.evaluate(() => document.getElementById('cl-note').textContent);
  await gv.selectOption('.cl-set .cp-add', 'dem_o_tuong');
  await gv.click('[data-cl="p-add"]');
  await gv.waitForSelector('.cl-prob .cp-due');
  await gv.fill('.cl-prob .cp-due', '2030-05-20');
  await gv.fill('.cl-prob .cp-note', 'Làm trước buổi 3');
  const addLeft = await gv.evaluate(() => document.querySelectorAll('.cl-set .cp-add option').length);
  await gv.click('[data-cl="p-save"]');
  await gv.waitForFunction(() => /Đã lưu bộ đề lớp/.test(document.getElementById('cl-note').textContent));
  const saved = await gv.evaluate(async () => { const id = document.querySelector('[data-cl="set"]').dataset.id;
    return (await (await fetch('/api/classes/problems?id=' + id)).json()).problems; });
  const setHead = await gv.evaluate(() => document.querySelector('.cl-head').textContent);
  const setWide = await gv.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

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
  // sinh viên: mục Bộ đề hiện bộ đề lớp vừa vào (đề làm tiếp, hạn, ghi chú); nút Lộ trình trên header
  await sv.click('#dlg-classes form[method="dialog"] button');
  await sv.waitForFunction(() => document.getElementById('pkg-set').options.length > 1);
  const svSet = await sv.evaluate(() => ({ opts: Array.from(document.getElementById('pkg-set').options).map((o) => o.textContent),
    list: document.getElementById('pkg-list').textContent, hidden: document.getElementById('pkg-set-row').hidden,
    club: !document.getElementById('src-club').hidden }));
  await sv.click('#btn-roadmap-top');
  await sv.waitForSelector('#dlg-roadmap[open] .rm-next');
  const svRoad = await sv.evaluate(() => document.getElementById('roadmap-body').textContent);
  await sv.click('#dlg-roadmap .rm-next');
  await sv.waitForFunction(() => /Đếm ô/.test(document.getElementById('problem-title').textContent));
  const svOpened = await sv.evaluate(() => document.getElementById('run-target').textContent);
  await sv.selectOption('#pkg-set', '');
  const svBank = await sv.evaluate(() => document.getElementById('pkg-list').textContent);
  await sv.click('#btn-classes');
  await sv.waitForSelector('#dlg-classes[open]');

  await gv.reload();
  await goTab(gv, 'classes');
  await gv.waitForSelector('[data-cl="members"]');
  await gv.click('[data-cl="members"]');
  await gv.waitForSelector('.cl-members li');
  const members = await gv.evaluate(() => document.querySelector('.cl-members').textContent);
  const pwned = await gv.evaluate(() => window.pwned === 1 || document.querySelectorAll('#cl-list img').length > 0);
  await goTab(gv, 'subs');
  await gv.waitForFunction(() => document.getElementById('f-class').options.length > 1);
  const options = await gv.evaluate(() => Array.from(document.getElementById('f-class').options).map((o) => o.textContent));
  await goTab(gv, 'classes');
  await gv.click('[data-cl="new_code"]');
  await uiDialog(gv);
  await gv.waitForFunction((old) => document.querySelector('.cl-code').textContent !== old, code);
  const code2 = await gv.evaluate(() => document.querySelector('.cl-code').textContent);
  await gv.click('[data-cl="remove"]');
  await uiDialog(gv);
  await gv.waitForFunction(() => /Chưa có sinh viên/.test(document.querySelector('.cl-members').textContent));

  const gv2 = await open('gv2@tdmu.edu.vn', '/admin.html');
  await goTab(gv2, 'classes');
  await gv2.waitForFunction(() => document.getElementById('cl-list').textContent.length > 0);
  const other = await gv2.evaluate(() => document.getElementById('cl-list').textContent);

  await sv.click('#dlg-classes form[method="dialog"] button');
  await sv.click('#btn-classes');
  await sv.waitForFunction(() => /chưa vào lớp/.test(document.getElementById('cl-mine').textContent));
  await gv.click('[data-cl="delete"]');
  await uiDialog(gv);
  await gv.waitForFunction(() => /Chưa có lớp nào/.test(document.getElementById('cl-list').textContent));
  const afterDelete = await gv.evaluate(async () => (await (await fetch('/api/admin/classes')).json()).classes.length);
  console.log(JSON.stringify({ tabs, code, code2, created, wide, wrong, mine, svWide, svAdmin, members, pwned, options, other,
    setEmpty, pickFirst, addLeft, saved, setHead, setWide, afterDelete, svSet, svRoad, svOpened, svBank, desc, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Kho ghi chú theo lớp: giảng viên chỉ đọc kho chung, chọn lớp, chép ghi chú gợi ý từ lỗi lớp hay mắc, lưu.
CLASS_NOTES = r"""
const { chromium } = require('playwright');
const [base, email] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 375, height: 800 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(async (email) => { await fetch('/api/auth/login', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password: '12345678' }) }); }, email);
  await page.goto(base + '/admin.html');
  await goTab(page, 'knowledge');
  await page.waitForSelector('#kb-notes .rm-edit');
  const global = await page.evaluate(() => ({ state: document.getElementById('kb-state').textContent,
    save: !document.getElementById('kb-save').hidden, disabled: document.querySelector('#kb-notes fieldset').disabled }));
  await page.selectOption('#kb-scope', { index: 1 });
  await page.waitForSelector('[data-kb-take]');
  const sug = await page.evaluate(() => document.getElementById('kb-suggest').textContent);
  await page.click('[data-kb-take]');
  await page.fill('#kb-t-1', 'Tràn số: lớp mình hay quên long long');
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  await page.click('#kb-save');
  await page.waitForFunction(() => /Đã lưu/.test(document.getElementById('kb-note').textContent));
  const cls = await page.evaluate(() => ({ state: document.getElementById('kb-state').textContent,
    reset: document.getElementById('kb-reset').hidden, sug: document.getElementById('kb-suggest').textContent }));
  console.log(JSON.stringify({ global, sug, cls, wide, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Tổng quan theo khoảng + vai trò, Nhật ký lọc theo từng cột (màn 375px).
FILTERS = r"""
const { chromium } = require('playwright');
const [base, email] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 375, height: 800 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(async (email) => { await fetch('/api/auth/login', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password: '12345678' }) }); }, email);
  await page.goto(base + '/quan-ly');
  await goTab(page, 'overview');
  await page.waitForFunction(() => /Số liệu dưới đây/.test(document.getElementById('ov-note').textContent));
  await page.selectOption('#ov-span', '7');
  await page.selectOption('#ov-role', 'student');
  await page.waitForFunction(() => /sinh viên/.test(document.getElementById('ov-note').textContent));
  const ov = await page.evaluate(() => ({ note: document.getElementById('ov-note').textContent,
    tiles: document.getElementById('ov-tiles').textContent, probs: document.getElementById('ov-probs').textContent,
    verdicts: document.getElementById('ov-verdicts').textContent }));
  await page.selectOption('#ov-span', 'custom');
  const customShown = await page.evaluate(() => !document.getElementById('ov-custom').hidden);
  const ovWide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  await goTab(page, 'activity');
  await page.waitForFunction(() => /việc khớp/.test(document.getElementById('act-sum').textContent));
  await page.fill('#act-email', 'flsv@');
  await page.waitForFunction(() => /^1 việc khớp/.test(document.getElementById('act-sum').textContent));
  const act = await page.evaluate(() => ({ sum: document.getElementById('act-sum').textContent,
    rows: document.getElementById('act-rows').textContent,
    opts: Array.from(document.getElementById('act-action').options).map((o) => o.textContent) }));
  await page.fill('#act-email', '');
  await page.selectOption('#act-action', 'ask');
  await page.waitForFunction(() => Array.from(document.querySelectorAll('#act-rows tr')).every((tr) => /Hỏi đáp/.test(tr.textContent)));
  const onlyAsk = await page.evaluate(() => document.getElementById('act-action').value);
  await page.click('#act-form button[type="reset"]');
  await page.waitForFunction(() => document.querySelectorAll('#act-rows tr').length >= 2 && !document.getElementById('act-action').value);
  const actWide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  console.log(JSON.stringify({ ov, customShown, ovWide, act, onlyAsk, actWide, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Đề dán không ghi được cận của n: trang chấm báo đang dùng cận mặc định (góp ý 17/11/2026, bài 2232B nhận n ≤ 30).
ASSUMED = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 375, height: 800 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(async () => { await fetch('/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ consent: true, email: 'asv@student.tdmu.edu.vn', password: '12345678' }) }); });
  await page.goto(base + '/');
  const paste = async (text) => {
    await page.click('#paste-box summary');
    await page.fill('#problem-paste', text);
    await page.click('#btn-paste');
    await page.waitForFunction(() => document.getElementById('problem-title').textContent.length > 0
      && document.getElementById('code-constraints').value.length > 0);
  };
  await paste('Bài A\n\nCho dãy gồm n số. In tổng.\n\nInput\nDòng đầu là n. Dòng sau là n số.\n\nOutput\nTổng.\n\nExamples\nInput\n3\n1 2 3\nOutput\n6\n');
  const warn = await page.evaluate(() => ({ hidden: document.getElementById('constraints-assumed').hidden,
    text: document.getElementById('constraints-assumed').textContent, open: document.getElementById('opts-box').open }));
  const optsHidden = await page.evaluate(() => document.getElementById('opts-box').hidden);
  // giảng viên: thấy Tùy chọn nâng cao, cảnh báo chỉ cách sửa, mục tự mở
  await page.evaluate(async () => { await fetch('/api/auth/logout', { method: 'POST' });
    await fetch('/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ consent: true, email: 'agv@tdmu.edu.vn', password: '12345678' }) }); });
  await page.goto(base + '/');
  await paste('Bài A\n\nCho dãy gồm n số. In tổng.\n\nInput\nDòng đầu là n. Dòng sau là n số.\n\nOutput\nTổng.\n\nExamples\nInput\n3\n1 2 3\nOutput\n6\n');
  await page.waitForFunction(() => !document.getElementById('opts-box').hidden);
  const staff = await page.evaluate(() => ({ text: document.getElementById('constraints-assumed').textContent,
    open: document.getElementById('opts-box').open }));
  await page.fill('#code-constraints', 'structure: single_int\ninput_format:\n- {name: n, type: int, min: 1, max: 200000}\n');
  const fixed = await page.evaluate(() => document.getElementById('constraints-assumed').hidden);
  console.log(JSON.stringify({ warn, optsHidden, staff, fixed, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Bảng "Tất cả test" gom theo subtask, có test subtask 3, 4 (result.stress_tests); nút "Tải bộ test" chỉ lấy test.
PROTO = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 375, height: 900 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const row = (id, inp, group) => ({ id, name: `test-${id}`, verdict: 'AC', stdin: inp, stdout: '1', expected: '1',
    stdin_full: inp, stdout_full: '1', expected_full: '1', group });
  const big = '1\n200000\n' + '7 '.repeat(50) + '\n';
  const result = { problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: false, answer_gate: { unlocked: false },
    icpc: { verdict: 'AC', tests_passed: 3, tests_total: 3, protocol: [row(1, '1 1\n.\n', 'sample'), row(2, '2 2\n..\n..\n', 'small'),
      row(3, '3 3\n...\n...\n...\n', 'small')] },
    stress_tests: [{ input: big, kind: 'ok', user: '9', brute: '9', tier: 'max', time_ms: 40 },
      { input: '30 30\n', kind: 'runtime_ok_unchecked', user: '5', brute: null, tier: 'large', time_ms: 3 }],
    subtasks: { score: 70, score_known: false, subtasks: [
      { id: 1, group: 'sample', limit: 'ví dụ', tests: 1, ok: 1, status: 'ok', points: 10, earned: 10 },
      { id: 2, group: 'small', limit: 'n ≤ 30', tests: 2, ok: 2, status: 'ok', points: 30, earned: 30 },
      { id: 3, group: 'large', limit: 'n ≤ 300', tests: 1, ok: 0, unchecked: 1, status: 'unchecked', points: 30, earned: null },
      { id: 4, group: 'max', limit: 'n = 200.000', tests: 1, ok: 1, status: 'ok', points: 30, earned: 30 }] },
    bugs: [], tests: [] };
  await page.route('**/api/run', (r) => r.fulfill(json({ ok: true, run_id: 'pr1', result })));
  let kitUrl = null;
  await page.route('**/api/kit?*', (r) => { kitUrl = r.request().url(); r.fulfill({ status: 204, body: '' }); });
  await page.goto(base + '/');
  await page.evaluate(async () => { await fetch('/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ consent: true, email: 'pr@student.tdmu.edu.vn', password: '12345678' }) }); });
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', 'int main() { return 0; }\n');
  await page.click('#btn-run');
  await page.waitForSelector('#panel-results:not([hidden])');
  await page.click('[data-tab="tests"]');
  await page.waitForSelector('.proto-grp-btn');
  const heads = await page.$$eval('.proto-grp-btn', (bs) => bs.map((b) => [b.dataset.grp, b.getAttribute('aria-expanded'), b.textContent]));
  const visibleBefore = await page.$$eval('#icpc-tbody tr.row-main', (t) => t.filter((x) => !x.hidden).length);
  await page.click('.proto-grp-btn[data-grp="max"]');
  const maxRow = await page.$eval('#icpc-tbody tr.row-main[data-grp="max"]', (t) => ({ hidden: t.hidden, text: t.textContent }));
  await page.click('#icpc-tbody tr.row-main[data-grp="max"] [data-proto]');
  const detail = await page.$eval('#icpc-tbody tr.row-detail:not([hidden])', (t) => t.textContent);
  const onlyHidden = await page.$eval('#proto-only-fail', (c) => c.closest('label').hidden);
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  const kitLabel = await page.$eval('#btn-kit', (b) => b.textContent);
  await page.click('#btn-kit');
  await page.waitForTimeout(300);
  console.log(JSON.stringify({ heads, visibleBefore, maxRow, detail, onlyHidden, wide, kitLabel, kitUrl, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Dòng nghi ngờ khi mọi test đều sai (✓ 0): không tô cả chương trình "đồng hạng", chỉ tô dòng in khớp phần in thừa.
NOPASS = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
const CODE = 'int main(){int n;cin>>n;long long s=0;\nfor(int i=0;i<n;i++){int x;cin>>x;s+=x;\nif(i==0){cout<<x<<" ";}\n}\ncout<<s;}\n';
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 375, height: 900 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const result = { problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: false, answer_gate: { unlocked: true },
    icpc: { verdict: 'WA', tests_passed: 0, tests_total: 1, protocol: [{ id: 1, name: 'test-1', verdict: 'WA', stdin: '2\n1 1',
      stdout: '1 2', expected: '2', stdin_full: '2\n1 1\n', stdout_full: '1 2', expected_full: '2' }] },
    bugs: [{ input: '2\n1 1\n', kind: 'logic_mismatch', user: '1 2', brute: '2', line: 3 }], tests: [],
    localization: { method: 'sbfl-ochiai', line: 1, tie_size: 5, tied_lines: [1, 2, 3, 4, 5], failed_total: 9, passed_total: 0,
      ranking_full: [[1, 1], [2, 1], [3, 1], [4, 1], [5, 1]], spectrum: [[1, 9, 0], [2, 9, 0], [3, 9, 0], [4, 9, 0], [5, 9, 0]],
      ranking: [], output_check: { tests: 9, extra: 9, missing: 0, same_count: false,
        suspects: [{ line: 3, code: 'if(i==0)', k: 1, matched: 9 }],
        example: { input: '2\n1 1\n', user: '1 2', expected: '2', extra: [{ pos: 1, value: '1' }] } } } };
  await page.route('**/api/run', (r) => r.fulfill(json({ ok: true, run_id: 'np1', result })));
  await page.goto(base + '/');
  await page.evaluate(async () => { await fetch('/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ consent: true, email: 'np@student.tdmu.edu.vn', password: '12345678' }) }); });
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', CODE);
  await page.click('#btn-run');
  await page.waitForSelector('#panel-results:not([hidden])');
  await page.click('[data-tab="heat"]');
  await page.waitForSelector('.f-heatmap-sum');
  const sum = await page.$$eval('.f-heatmap-sum', (x) => x.map((e) => e.textContent).join(' | '));
  const tied = await page.$$eval('.badge', (b) => b.filter((x) => /đồng hạng/.test(x.textContent)).length);
  const marked = await page.$$eval('.badge', (b) => b.filter((x) => /khớp phần in thừa/.test(x.textContent)).length);
  console.log(JSON.stringify({ sum, tied, marked, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Báo cáo 03/12 (L11): Watermelon, dòng 6 (cin >> w) và dòng 8 (if … cout) cùng Ochiai 0,25; máy chủ đã phá hòa theo nhánh
# (tie_size 1, dòng 8 đứng đầu) nhưng trang gắn "cao nhất" cho mọi dòng có điểm bằng điểm lớn nhất. In JSON: dòng có nhãn
# "cao nhất", chú thích số lần thỏa / không thỏa.
TIE = NOPASS.replace("np@student.tdmu.edu.vn", "tie@student.tdmu.edu.vn").replace(
    "const CODE = 'int main(){int n;cin>>n;long long s=0;\\nfor(int i=0;i<n;i++){int x;cin>>x;s+=x;\\nif(i==0){cout<<x<<\" \";}\\n}\\ncout<<s;}\\n';",
    "const CODE = '#include <iostream>\\nusing namespace std;\\n\\nint main() {\\n    int w;\\n    cin >> w;\\n\\n"
    "    if (w % 2 == 0) cout << \"YES\";\\n    else cout << \"NO\";\\n    return 0;\\n}\\n';",
).replace(
    "localization: { method: 'sbfl-ochiai', line: 1, tie_size: 5, tied_lines: [1, 2, 3, 4, 5], failed_total: 9, passed_total: 0,\n"
    "      ranking_full: [[1, 1], [2, 1], [3, 1], [4, 1], [5, 1]], spectrum: [[1, 9, 0], [2, 9, 0], [3, 9, 0], [4, 9, 0], [5, 9, 0]],\n"
    "      ranking: [], output_check: { tests: 9, extra: 9, missing: 0, same_count: false,\n"
    "        suspects: [{ line: 3, code: 'if(i==0)', k: 1, matched: 9 }],\n"
    "        example: { input: '2\\n1 1\\n', user: '1 2', expected: '2', extra: [{ pos: 1, value: '1' }] } } } };",
    "coverage_llvm: { branches: [{ line: 8, true_count: 11, false_count: 10 }] },\n"
    "    localization: { method: 'sbfl-ochiai', line: 8, tie_size: 1, tied_lines: [8], failed_total: 1, passed_total: 15,\n"
    "      ranking_full: [[8, 0.25], [5, 0.25], [6, 0.25], [10, 0.25], [4, 0.25], [9, 0]],\n"
    "      spectrum: [[8, 1, 15], [5, 1, 15], [6, 1, 15], [10, 1, 15], [4, 1, 15], [9, 0, 9]], ranking: [] } };",
).replace(
    "  const marked = await page.$$eval('.badge', (b) => b.filter((x) => /khớp phần in thừa/.test(x.textContent)).length);\n"
    "  console.log(JSON.stringify({ sum, tied, marked, errors }));",
    "  const top = await page.$$eval('.badge', (b) => b.filter((x) => x.textContent === 'cao nhất')\n"
    "    .map((x) => { let n = x; while (n && !(n.previousElementSibling && n.previousElementSibling.dataset.line)) n = n.parentElement;\n"
    "      return n ? n.previousElementSibling.dataset.line : null; }));\n"
    "  const legend = await page.$eval('.f-heatmap-legend', (e) => e.textContent);\n"
    "  console.log(JSON.stringify({ sum, tied, top, legend, errors }));",
)

# Báo cáo 03/12 (L15): Quản trị và Giảng viên cũng phải "Đoán trước để xem" mới thấy kết quả đúng và câu trả lời trợ
# giảng. Tham số thứ hai: email đăng ký (…@tdmu.edu.vn là Giảng viên). In JSON: có ô đoán không, số lần gọi /api/reveal,
# ô Kết quả đúng có hiện đáp án không.
STAFF_GUESS = GUESS.replace("const [base] = process.argv.slice(2);", "const [base, email] = process.argv.slice(2);").replace(
    "  await page.goto(base + '/');\n  await page.click('label[for=\"src-club-radio\"]');",
    "  await page.goto(base + '/');\n"
    "  await page.evaluate(async (email) => { await fetch('/api/auth/register', { method: 'POST',\n"
    "    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ consent: true, email, password: '12345678' }) }); },\n"
    "  email);\n"
    "  await page.goto(base + '/');\n  await page.click('label[for=\"src-club-radio\"]');",
).replace(
    "  await page.waitForSelector('#f-predict-out');\n",
    "  await page.waitForSelector('#panel-results:not([hidden])');\n  await page.waitForTimeout(800);\n"
    "  const form = !!(await page.$('#f-predict-out'));\n"
    "  const shownNow = await page.evaluate((s) => document.getElementById('cx-card').innerText.includes(s), SECRET);\n"
    "  console.log(JSON.stringify({ form, reveals, shown: shownNow, errors }));\n"
    "  await browser.close();\n  return;\n",
)

# Tab Đồ thị sau một lượt chấm thật: chỉ còn Mạng test (đã bỏ "CFG + đường đi"), vẽ được, không lỗi JS.
GRAPH = r"""
const { chromium } = require('playwright');
const fs = require('fs');
const [base, stmt, code] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(async () => { await fetch('/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ consent: true, email: 'gr@student.tdmu.edu.vn', password: '12345678' }) }); });
  await page.goto(base + '/');
  await page.click('label[for="src-cf-radio"]');
  await page.click('#paste-box summary');
  await page.fill('#problem-paste', fs.readFileSync(stmt, 'utf8'));
  await page.click('#btn-paste');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent.length > 0);
  await page.fill('#code-buggy', fs.readFileSync(code, 'utf8'));
  await page.click('#btn-run');
  await page.waitForSelector('#panel-results:not([hidden])', { timeout: 240000 });
  await page.click('[data-tab="graph"]');
  await page.waitForFunction(() => document.querySelectorAll('#tg-clusters .tg-cluster').length > 0);
  await page.waitForTimeout(800);
  const out = await page.evaluate(() => ({ cfgButton: !!document.getElementById('tg-view-cfg'),
    clusters: document.querySelectorAll('#tg-clusters .tg-cluster').length,
    drawn: !!document.querySelector('#cfg3d canvas') || !!document.querySelector('.cfg3d-fallback'),
    legend: document.getElementById('tg-legend').textContent, note: document.getElementById('cfg-note').textContent,
    what: Array.from(document.querySelectorAll('#tg-clusters .tg-cluster')).map((c) => {
      const w = c.querySelector('.tg-cluster-what');
      return [c.querySelector('.tg-cluster-name').textContent, w ? w.textContent : ''];
    }) }));
  await page.click('#tg-clusters [data-tg-test]');
  const panel = await page.evaluate(() => document.getElementById('cfg-panel').textContent);
  console.log(JSON.stringify({ ...out, panel, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Lịch sử → Mở code: lượt chấm còn lưu trên máy chủ thì mở lại cả kết quả (GET /api/run), hỏi đáp tiếp được.
HISTORY = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const json = (body, status) => ({ status: status || 200, contentType: 'application/json', body: JSON.stringify(body) });
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(async () => { await fetch('/api/auth/register', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ consent: true, email: 'ls@student.tdmu.edu.vn', password: '12345678' }) }); });
  // icpc chỉ đếm 3 test (ví dụ + test nhỏ), 2 test lớn chạy riêng (stress_tests); bảng subtask đếm cả 5 (báo cáo
  // kiểm thử 03/12/2026, L02: tiêu đề "test 2/3" mà ô số liệu "4/5 test đúng")
  const row = (id, v, inp, out, exp) => ({ id, name: 'test-' + id, verdict: v, stdin: inp, stdout: out, stdin_full: inp,
    stdout_full: out, expected: exp, expected_full: exp });
  const result = { problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: false, answer_gate: { unlocked: false },
    icpc: { verdict: 'PARTIAL', tests_passed: 2, tests_total: 3, protocol: [row(1, 'AC', '1', '0', '0'),
      row(2, 'WA', '5', '17', '4'), row(3, 'AC', '2', '1', '1')] },
    stress_tests: [{ input: '90', user: '9', brute: '9', kind: 'ok', tier: 'large' }, { input: '99', user: '9', brute: '9', kind: 'ok', tier: 'large' }],
    subtasks: { score: 50, score_known: true, subtasks: [{ group: 'small', tests: 3, ok: 2, fail: 1, unchecked: 0, points: 50, earned: 0, status: 'fail' },
      { group: 'large', tests: 2, ok: 2, fail: 0, unchecked: 0, points: 50, earned: 50, status: 'ok' }] },
    bugs: [{ input: '5\n', kind: 'logic_mismatch', user: '17', brute: '4', line: 1 }], tests: [] };
  const sub = (id, run) => ({ id, ts: Date.now() / 1000, email: 'ls@student.tdmu.edu.vn', problem: 'Đếm ô tường',
    package: 'dem_o_tuong', language: 'cpp', verdict: 'WA', passed: 0, total: 1, code: 'int main() { return ' + id + '; }\n',
    summary: { run_id: run } });
  let asked = null;
  await page.route('**/api/submissions', (r) => r.fulfill(json({ ok: true, submissions: [sub(2, 'het-han'), sub(1, 'con-luu')] })));
  await page.route('**/api/submission?id=*', (r) => { const id = Number(new URL(r.request().url()).searchParams.get('id'));
    r.fulfill(json({ ok: true, submission: sub(id, id === 1 ? 'con-luu' : 'het-han') })); });
  await page.route('**/api/run?run_id=*', (r) => { const run = new URL(r.request().url()).searchParams.get('run_id');
    r.fulfill(run === 'con-luu' ? json({ ok: true, run_id: run, result }) : json({ ok: false, error: 'không còn lưu' }, 404)); });
  await page.route('**/api/ask', (r) => { asked = JSON.parse(r.request().postData()).run_id;
    r.fulfill(json({ ok: true, intent: 'why_wrong', answer: 'Dòng 1 sai.', llm: false, evidence: null, focus_lines: [], notes: [] })); });
  await page.goto(base + '/');
  const openSub = async (id) => {
    await page.click('#btn-history');
    await page.waitForSelector(`#history-rows [data-sid="${id}"] button`);
    await page.click(`#history-rows [data-sid="${id}"] button`);
    if (id !== 1) { await page.waitForSelector('#dlg-confirm[open]'); await page.click('#dlg-confirm-ok'); }  // thay code đang có
    await page.waitForFunction((id) => document.getElementById('code-buggy').value.includes('return ' + id), id);
  };
  await page.waitForSelector('#btn-history');
  await openSub(1);
  await page.waitForFunction(() => !document.getElementById('panel-results').hidden);
  const verdict = await page.evaluate(() => document.getElementById('verdict-title').textContent);
  const stats = await page.evaluate(() => Array.from(document.querySelectorAll('#verdict .stats li')).map((li) => li.textContent));
  const runId = await page.evaluate(() => window.Tram.state.lastRun.run_id);
  await page.evaluate(() => { document.getElementById('chat-text').value = 'tại sao sai';
    document.getElementById('chat-form').requestSubmit(); });
  await page.waitForFunction(() => /Dòng 1 sai/.test(document.getElementById('chat-box').textContent));
  await openSub(2);
  await page.waitForTimeout(500);
  const expired = await page.evaluate(() => ({ hidden: document.getElementById('panel-results').hidden,
    code: document.getElementById('code-buggy').value, note: document.getElementById('sub-history').textContent }));
  console.log(JSON.stringify({ verdict, stats, runId, asked, expired, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Báo cáo 04/12 (N1): "Lịch sử nộp" liệt kê 5 lượt Watermelon, hộp Lịch sử của máy chủ 4, Sổ lỗi "3 lần nộp". Máy chủ có
# 3 bài nộp Đếm ô tường của tài khoản này; trình duyệt còn 5 lần nộp cùng đề của tài khoản khác. Lượt chấm (giả lập) là
# bài nộp số 3; sau đó mở lại bài đó từ Lịch sử. In JSON: số lần trên dòng thời gian, Sổ lỗi, số lần trong trình duyệt.
HISTORY_SAME = r"""
const { chromium } = require('playwright');
const [base, email, sid] = process.argv.slice(2);
const json = (body, status) => ({ status: status || 200, contentType: 'application/json', body: JSON.stringify(body) });
const result = { problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: false, answer_gate: { unlocked: false },
  icpc: { verdict: 'WA', tests_passed: 0, tests_total: 1, protocol: [] }, localization: { line: 1 },
  bugs: [{ input: '5\n', kind: 'logic_mismatch', user: '17', brute: '4', line: 1 }], tests: [] };
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('**/api/run', (r) => r.fulfill(json({ ok: true, run_id: 'r3', submission_id: Number(sid), result })));
  await page.route('**/api/run?run_id=*', (r) => r.fulfill(json({ ok: true, run_id: 'r3', result })));
  await page.goto(base + '/');
  await page.evaluate(async (email) => { await fetch('/api/auth/login', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password: '12345678' }) }); }, email);
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.evaluate(() => {  // 5 lần nộp của tài khoản khác dùng chung trình duyệt
    const at = new Date(Date.now() - 86400e3).toISOString();
    const attempts = [1, 2, 3, 4, 5].map((i) => ({ run_id: 'khac' + i, at, verdict: 'WA', passed: 0, total: 1, source: 'x' }));
    localStorage.setItem('doantn.history.v1', JSON.stringify({ [window.Tram.problemKey()]: { title: 'Đếm ô tường', attempts } }));
  });
  await page.reload();
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', 'int main() { return 3; }\n');
  await page.click('#btn-run');
  const state = async () => {
    await page.waitForFunction(() => /Sổ lỗi của bạn/.test(document.querySelector('[data-slot="history"]').textContent));
    await page.waitForTimeout(800);
    return page.evaluate(() => ({ chips: document.querySelectorAll('[data-hist-idx]').length,
      book: document.querySelector('.f-book-list li').textContent,
      current: document.querySelector('[data-hist-idx] .f-history-cur') ? document.querySelector('[data-hist-idx][aria-pressed="true"]').textContent : '',
      local: Object.values(JSON.parse(localStorage.getItem('doantn.history.v1'))).reduce((n, p) => n + p.attempts.length, 0) }));
  };
  const after = await state();
  await page.click('#btn-history');
  await page.waitForSelector(`#history-rows [data-sid="${sid}"] button`);
  const dialog = await page.$$eval('#history-rows [data-sid]', (r) => r.length);
  await page.click(`#history-rows [data-sid="${sid}"] button`);
  await page.waitForTimeout(500);
  if (await page.$('#dlg-confirm[open]')) await page.click('#dlg-confirm-ok');
  await page.waitForTimeout(500);
  const reopened = await state();
  console.log(JSON.stringify({ after, dialog, reopened, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# Báo cáo 03/12 (L16): Lịch sử › Mở code bài Cake Leveling (đề Codeforces, lượt chấm hết hạn) chỉ thay code, đề vẫn là
# đề đang mở; bấm Kiểm tra là chấm code Cake Leveling theo đề khác. Tham số thứ hai: "url" (bài nộp lưu link đề) hoặc
# "none". In JSON: tên đề sau khi mở, lỗi khi bấm Kiểm tra, số lần gửi /api/run.
HISTORY_CF = r"""
const { chromium } = require('playwright');
const [base, mode] = process.argv.slice(2);
const json = (body, status = 200) => ({ status, contentType: 'application/json', body: JSON.stringify(body) });
const URL_CF = 'https://codeforces.com/problemset/problem/2232/B';
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(async (email) => { await fetch('/api/auth/register', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ consent: true, email, password: '12345678' }) }); },
  `hcf-${mode}@student.tdmu.edu.vn`);
  const sub = { id: 7, ts: Date.now() / 1000, email: 'x', problem: 'Cake Leveling', package: null, language: 'cpp',
    verdict: 'WA', passed: 0, total: 1, code: 'int main() { return 7; }\n',
    summary: mode === 'url' ? { run_id: 'het-han', url: URL_CF } : { run_id: 'het-han' } };
  let runs = 0;
  await page.route('**/api/submissions', (r) => r.fulfill(json({ ok: true, submissions: [sub] })));
  await page.route('**/api/submission?id=*', (r) => r.fulfill(json({ ok: true, submission: sub })));
  await page.route('**/api/run?run_id=*', (r) => r.fulfill(json({ ok: false, error: 'không còn lưu' }, 404)));
  await page.route('**/api/run', (r) => { runs++; r.fulfill(json({ ok: false, error: 'không được gửi' }, 400)); });
  await page.route('**/api/ingest/url', (r) => r.fulfill(json({ ok: true, problem: { title: 'Cake Leveling',
    statement: 'Cho n chiếc bánh.', samples: [{ input: '1', output: '1' }], source_url: URL_CF } })));
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.click('#btn-history');
  await page.waitForSelector('#history-rows [data-sid="7"] button');
  await page.click('#history-rows [data-sid="7"] button');
  await page.waitForFunction(() => document.getElementById('code-buggy').value.includes('return 7'));
  await page.waitForTimeout(800);
  const title = await page.evaluate(() => document.getElementById('problem-title').textContent);
  await page.click('#btn-run');
  await page.waitForTimeout(500);
  const error = await page.evaluate(() => { const e = document.getElementById('run-error'); return e.hidden ? '' : e.textContent; });
  console.log(JSON.stringify({ title, error, runs, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Tab Tiến độ: giảng viên thấy nhóm lỗi của lớp, danh sách cần hỗ trợ, bảng sinh viên × bài; bấm ô mở bài nộp.
PROGRESS = r"""
const { chromium } = require('playwright');
const [base, gvEmail] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 375, height: 800 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  const login = await page.evaluate(async (email) => (await fetch('/api/auth/login', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password: '12345678' }) })).status, gvEmail);
  await page.goto(base + '/admin.html');
  // trang mở đầu: Việc cần làm (bạn kẹt, bạn chưa nộp), bấm Mở bài nộp ngay trên thẻ
  await page.waitForSelector('#home-todo .todo');
  const home = await page.evaluate(() => ({
    cards: Array.from(document.querySelectorAll('#home-todo .todo')).map((c) => c.innerText.replace(/\s+/g, ' ')),
    done: (document.querySelector('.todo-done') || {}).textContent || '', badge: document.getElementById('nav-todo').textContent,
    solved: document.getElementById('home-solved').innerText.replace(/\s+/g, ' '),
    wide: document.documentElement.scrollWidth - window.innerWidth,
    injected: window.pwned === 1 || document.querySelectorAll('[data-pane="home"] img').length }));
  await page.click('#home-todo [data-sub]');
  await page.waitForSelector('#dlg-sub[open]');
  const homeSub = await page.evaluate(() => document.getElementById('dlg-sub-meta').textContent);
  await page.click('#dlg-sub form button');
  await goTab(page, 'progress');
  await page.waitForSelector('#pg-rows .pg-btn');
  const groups = await page.evaluate(() => Object.fromEntries(Array.from(document.querySelectorAll('#pg-groups li'))
    .map((li) => [li.dataset.group, li.querySelector('.stat-num').textContent])));
  const need = await page.evaluate(() => document.getElementById('pg-need').textContent);
  const head = await page.evaluate(() => Array.from(document.querySelectorAll('#pg-head th')).map((th) => th.textContent));
  const cells = await page.evaluate(() => Array.from(document.querySelectorAll('#pg-rows tr')).map((tr) =>
    [tr.querySelector('.pg-name').textContent, ...Array.from(tr.querySelectorAll('td')).map((td) => {
      const b = td.querySelector('.pg-btn');
      return b ? `${b.dataset.status}:${b.textContent.trim()}|${b.getAttribute('aria-label')}` : `none:${td.textContent.trim()}`;
    })]));
  const lasts = await page.evaluate(() => Array.from(document.querySelectorAll('#pg-rows .pg-who small')).map((s) => s.textContent));
  const injected = await page.evaluate(() => window.pwned === 1 || document.querySelectorAll('#pg-rows img, #pg-need img, #pg-head img').length);
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  const csv = await page.evaluate(() => document.getElementById('pg-csv').getAttribute('href'));
  await page.click('#pg-rows .pg-btn[data-status="stuck"]');  // ô mở thẻ chi tiết, nút trong thẻ mở bài nộp
  await page.waitForSelector('#pg-pop:not([hidden])');
  const pop = await page.evaluate(() => document.getElementById('pg-pop').innerText.replace(/\s+/g, ' '));
  const popWide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  await page.click('#pg-pop [data-sub]');
  await page.waitForSelector('#dlg-sub[open]');
  const opened = await page.evaluate(() => document.getElementById('dlg-sub-meta').textContent);
  await page.click('#dlg-sub form button');
  // trang một sinh viên: bấm tên trong lưới, gửi nhận xét (gắn vào bài đang kẹt), quay lại Tiến độ
  await page.click('#pg-rows [data-student="pga@student.tdmu.edu.vn"]');
  await page.waitForSelector('#stu-timeline li');
  const stu = await page.evaluate(() => ({ name: document.getElementById('stu-name').textContent,
    flag: document.getElementById('stu-flag').textContent, kpis: document.getElementById('stu-kpis').innerText.replace(/\s+/g, ' '),
    steps: document.querySelectorAll('#stu-timeline li').length, cells: document.querySelectorAll('#stu-cells .pg-cell').length,
    target: document.getElementById('stu-cm-for').textContent, nav: document.querySelector('#adm-nav [aria-current="page"]').dataset.tab,
    wide: document.documentElement.scrollWidth - window.innerWidth,
    injected: window.pwned === 1 || document.querySelectorAll('[data-pane="student"] img').length }));
  await page.fill('#stu-cm-text', 'Thử tay n = 1 trước khi nộp');
  await page.click('#stu-cm-form button[type="submit"]');
  await page.waitForFunction(() => /Đã gửi/.test(document.getElementById('stu-cm-note').textContent));
  stu.comments = await page.evaluate(async () => {
    const sid = document.querySelector('#stu-cells .pg-cell[data-sub]').dataset.sub;
    return (await (await fetch(`/api/submission?id=${sid}`)).json()).comments.map((c) => c.text);
  });
  await page.click('[data-pane="student"] [data-go="progress"]');
  await page.waitForSelector('#pg-rows .pg-btn');
  // mở bạn khác mà máy chủ từ chối (403): trang không được giữ tên, dòng thời gian và ô nhận xét của bạn trước,
  // nếu không nhận xét gõ vào sẽ gửi cho bạn trước
  await page.route('**/api/admin/student?*', (r) => r.fulfill({ status: 403, contentType: 'application/json',
    body: JSON.stringify({ ok: false, error: 'Sinh viên này không thuộc lớp của bạn' }) }));
  await page.click('#pg-rows [data-student="pgb@student.tdmu.edu.vn"]');
  await page.waitForSelector('#adm-denied:not([hidden])');
  const denied = await page.evaluate(() => ({ msg: document.getElementById('adm-denied').textContent,
    form: document.getElementById('stu-cm-form').hidden, name: document.getElementById('stu-name').textContent,
    flag: document.getElementById('stu-flag').hidden, steps: document.querySelectorAll('#stu-timeline li').length,
    pane: document.querySelector('[data-pane="student"]').innerText }));
  denied.sent = await page.evaluate(async () => {  // gửi lén qua form ẩn: bị chặn, không gọi API
    let posted = 0;
    const real = window.fetch;
    window.fetch = (u, o) => { if (/comments/.test(u)) posted += 1; return real(u, o); };
    document.getElementById('stu-cm-text').value = 'Nhận xét cho bạn khác';
    document.getElementById('stu-cm-form').requestSubmit();
    await new Promise((r) => setTimeout(r, 300));
    window.fetch = real;
    return [posted, document.getElementById('stu-cm-note').textContent];
  });
  await page.evaluate(() => { document.getElementById('stu-cm-text').value = ''; });
  await page.unroute('**/api/admin/student?*');
  await page.click('[data-pane="student"] [data-go="progress"]');
  await page.waitForSelector('#pg-rows .pg-btn');
  // phản hồi về muộn: mở pga (máy chủ trả chậm 1,5 s), quay lại, mở ngay pgb. Phản hồi của pga về sau không được vẽ
  // đè lên trang pgb; nếu vẽ đè, nhận xét gõ vào trang "pgb" sẽ gửi vào bài của pga
  await page.route('**/api/admin/student?*pga*', async (r) => { await new Promise((ok) => setTimeout(ok, 1500)); await r.continue(); });
  await page.click('#pg-rows [data-student="pga@student.tdmu.edu.vn"]');
  await page.click('[data-pane="student"] [data-go="progress"]');
  await page.click('#pg-rows [data-student="pgb@student.tdmu.edu.vn"]');
  await page.waitForFunction(() => /pgb@/.test(document.getElementById('stu-meta').textContent));
  await page.waitForTimeout(2000);  // phản hồi của pga đã về
  const late = await page.evaluate(() => ({ meta: document.getElementById('stu-meta').textContent,
    flag: document.getElementById('stu-flag').hidden, steps: document.querySelectorAll('#stu-timeline .stu-dot').length }));
  await page.unroute('**/api/admin/student?*pga*');
  await page.click('[data-pane="student"] [data-go="progress"]');
  await page.waitForSelector('#pg-rows .pg-btn');
  await page.selectOption('#f-class', { index: 1 });
  await page.waitForFunction(() => /class=/.test(document.getElementById('pg-csv').getAttribute('href')));
  const csvClass = await page.evaluate(async () => { const r = await fetch(document.getElementById('pg-csv').getAttribute('href'));
    return [r.status, r.headers.get('content-type'), (await r.text()).split('\n')[0]]; });
  await page.selectOption('#f-span', 'custom');
  await page.fill('#f-from', '2000-01-01');
  await page.fill('#f-to', '2000-01-31');
  await page.dispatchEvent('#f-to', 'change');
  await page.waitForFunction(() => /to=2000-01-31/.test(document.getElementById('pg-csv').getAttribute('href')));
  await page.waitForFunction(() => !document.querySelector('#pg-rows .pg-btn'));
  const old = await page.evaluate(() => document.getElementById('pg-csv').getAttribute('href'));
  const win = await page.evaluate(() => ({ lasts: Array.from(document.querySelectorAll('#pg-rows .pg-who small')).map((s) => s.textContent),
    cells: Array.from(document.querySelectorAll('#pg-rows td')).map((td) => td.textContent.trim()),
    need: document.getElementById('pg-need').textContent }));
  const dueHead = head.join('|');
  console.log(JSON.stringify({ login, groups, need, head, cells, lasts, injected, wide, csv, opened, csvClass, old, win, dueHead, home,
    homeSub, pop, popWide, stu, denied, late, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Đánh giá câu trả lời trợ giảng (src/learning.py): sinh viên mở lượt chấm từ Lịch sử, hỏi, bấm "Có ích" rồi đổi sang
# "Không" kèm lý do; giảng viên xem tab Hiệu quả. In JSON.
LEARNING = r"""
const { chromium } = require('playwright');
const [base, sid] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const errors = [];
  const open = async (email, width) => {
    const ctx = await browser.newContext({ viewport: { width, height: 900 } });
    const page = await ctx.newPage();
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(base + '/');
    await page.evaluate(async (email) => { await fetch('/api/auth/login', { method: 'POST',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password: '12345678' }) }); }, email);
    return page;
  };
  const sv = await open('lra@student.tdmu.edu.vn', 375);
  await sv.goto(base + '/');
  await sv.waitForSelector('#btn-history');
  await sv.click('#btn-history');
  await sv.waitForSelector(`#history-rows [data-sid="${sid}"] button`);
  await sv.click(`#history-rows [data-sid="${sid}"] button`);
  await sv.waitForFunction(() => !document.getElementById('panel-results').hidden);
  await sv.click('#rtabs [data-tab="learn"]');
  // máy chủ thử không có LLM; nút "có giúp không" chỉ hiện ở câu LLM viết, loại chính, đủ dài (ui/app.js worthVote):
  // giữ answer_id thật của máy chủ, chỉ đổi cờ llm và nối cho đủ dài
  await sv.route('**/api/ask', async (r) => { const res = await r.fetch(); const j = await res.json();
    await r.fulfill({ response: res, json: { ...j, llm: true, answer: `${j.answer}\n\n${'Giải thích thêm. '.repeat(25)}` } }); });
  await sv.evaluate(() => { document.getElementById('chat-text').value = '<img src=x onerror="window.pwned=1"> tại sao sai';
    document.getElementById('chat-form').requestSubmit(); });
  await sv.waitForSelector('#chat-box .qa-vote');
  const why0 = await sv.evaluate(() => document.querySelector('.qa-vote .qa-why').hidden);
  await sv.click('.qa-vote [data-vote="1"]');
  await sv.waitForFunction(() => /Cảm ơn/.test(document.querySelector('.qa-vote-note').textContent));
  const helpful = await sv.evaluate(() => [document.querySelector('[data-vote="1"]').getAttribute('aria-pressed'),
    document.querySelector('.qa-why').hidden]);
  await sv.click('.qa-vote [data-vote="0"]');
  await sv.waitForSelector('.qa-why:not([hidden])');
  const askWhy = await sv.evaluate(() => document.querySelector('.qa-vote-note').textContent);
  await sv.click('.qa-vote [data-why="unclear"]');
  await sv.waitForFunction(() => /Đã ghi lý do/.test(document.querySelector('.qa-vote-note').textContent));
  const voted = await sv.evaluate(() => ({ note: document.querySelector('.qa-vote-note').textContent,
    no: document.querySelector('[data-vote="0"]').getAttribute('aria-pressed'),
    yes: document.querySelector('[data-vote="1"]').getAttribute('aria-pressed'),
    why: Array.from(document.querySelectorAll('[data-why][aria-pressed="true"]')).map((b) => b.dataset.why) }));
  await sv.click('.qa-vote [data-vote="0"]');  // bấm lại "Không": giữ lý do đã chọn
  await sv.waitForTimeout(300);
  const kept = await sv.evaluate(() => Array.from(document.querySelectorAll('[data-why][aria-pressed="true"]'))
    .map((b) => b.dataset.why));
  const svWide = await sv.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

  const gv = await open('lrgv@tdmu.edu.vn', 375);
  await gv.goto(base + '/quan-ly');
  await goTab(gv, 'learning');
  await gv.waitForSelector('#lr-tiles li');
  await gv.waitForSelector('#lr-bad fieldset');
  const desc = await gv.evaluate(() => document.getElementById('lr-title').textContent);
  const tiles = await gv.evaluate(() => Array.from(document.querySelectorAll('#lr-tiles li'))
    .map((li) => li.innerText.replace(/\s+/g, ' ').trim()));
  const groups = await gv.evaluate(() => document.getElementById('lr-groups').textContent.replace(/\s+/g, ' ').trim());  // trong mục gập
  const help = await gv.evaluate(() => document.getElementById('lr-help').innerText.replace(/\s+/g, ' ').trim());
  const bars = await gv.evaluate(() => Array.from(document.querySelectorAll('#lr-bars .lr-bar')).map((b) => b.getAttribute('aria-label')).join(' | '));
  const qa = await gv.evaluate(() => document.getElementById('lr-qa').textContent);
  const bad = await gv.evaluate(() => document.getElementById('lr-bad').textContent.replace(/\s+/g, ' ').trim());
  const pwned = await gv.evaluate(() => window.pwned === 1 || document.querySelectorAll('#lr-bad img').length > 0);
  const gvWide = await gv.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  await gv.selectOption('#f-class', { index: 1 });
  await gv.waitForFunction(() => /class=/.test(document.getElementById('lr-csv').getAttribute('href')));
  const csv = await gv.evaluate(async () => { const r = await fetch(document.getElementById('lr-csv').getAttribute('href'));
    return [r.status, (await r.text()).split('\n').slice(0, 2)]; });
  await gv.selectOption('#f-span', 'custom');
  await gv.fill('#f-from', '2000-01-01');
  await gv.fill('#f-to', '2000-01-31');
  await gv.dispatchEvent('#f-to', 'change');
  await gv.waitForFunction(() => /Chưa có bài nộp/.test(document.getElementById('lr-note').textContent));
  const empty = await gv.evaluate(() => [document.getElementById('lr-groups').textContent,
    document.getElementById('lr-bad').textContent]);
  console.log(JSON.stringify({ why0, helpful, askWhy, voted, kept, svWide, desc, tiles, groups, help, bars, qa, bad, pwned, gvWide,
    csv, empty, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Xem giá trị biến (src/watch.py, POST /api/watch thật, g++ của máy): mở lượt chấm từ Lịch sử, tab Thử input điền sẵn
# dòng nghi ngờ; ô Input trống thì dùng phản ví dụ; nút "Xem giá trị" ở tab Dòng nghi ngờ chọn dòng khác. In JSON.
WATCH = r"""
const { chromium } = require('playwright');
const [base, sid] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const errors = [];
  const page = await browser.newPage({ viewport: { width: 375, height: 900 } });
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(async () => { await fetch('/api/auth/login', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: 'wsv@student.tdmu.edu.vn', password: '12345678' }) }); });
  await page.goto(base + '/');
  await page.waitForSelector('#btn-history');
  await page.click('#btn-history');
  await page.waitForSelector(`#history-rows [data-sid="${sid}"] button`);
  await page.click(`#history-rows [data-sid="${sid}"] button`);
  await page.waitForFunction(() => !document.getElementById('panel-results').hidden);
  await page.click('#rtabs [data-tab="try"]');
  await page.waitForSelector('#f-watch-form');
  const prefilled = await page.evaluate(() => document.getElementById('f-watch-line').value);
  await page.click('#f-watch-run');
  await page.waitForSelector('.f-watch-table');
  const first = await page.evaluate(() => ({
    head: document.querySelector('.f-watch-head').textContent,
    cols: Array.from(document.querySelectorAll('.f-watch-table th')).map((th) => th.textContent),
    rows: Array.from(document.querySelectorAll('.f-watch-table tbody tr')).map((tr) => Array.from(tr.cells).map((td) => td.textContent)),
    changed: Array.from(document.querySelectorAll('.f-watch-table td.is-changed')).map((td) => td.textContent),
    input: document.getElementById('f-try-input').value,
    left: document.getElementById('f-try-left').textContent,
    where: document.querySelector('.f-watch-out').textContent }));
  await page.fill('#f-watch-line', '4');  // dòng đầu vòng for: ghi đầu thân mỗi vòng (x khai báo trong thân: chưa có)
  await page.fill('#f-watch-exprs', 's, i');
  await page.click('#f-watch-run');
  await page.waitForFunction(() => /Dòng 4/.test(document.querySelector('.f-watch-head').textContent));
  const second = await page.evaluate(() => ({
    cols: Array.from(document.querySelectorAll('.f-watch-table th')).map((th) => th.textContent),
    rows: Array.from(document.querySelectorAll('.f-watch-table tbody tr')).map((tr) => Array.from(tr.cells).map((td) => td.textContent)),
    where: document.querySelector('.f-watch-out').textContent }));
  await page.click('#rtabs [data-tab="heat"]');
  await page.waitForSelector('[data-f-heatmap-watch]');
  const watchButtons = await page.$$eval('[data-f-heatmap-watch]', (b) => b.map((x) => x.dataset.fHeatmapWatch));
  await page.click('[data-f-heatmap-watch="5"]');
  await page.waitForFunction(() => document.activeElement && document.activeElement.id === 'f-watch-exprs');
  const jumped = await page.evaluate(() => ({ line: document.getElementById('f-watch-line').value,
    tab: document.querySelector('#rtabs [aria-selected="true"]').dataset.tab }));
  await page.fill('#f-watch-line', '1');
  await page.fill('#f-watch-exprs', '');
  await page.click('#f-watch-run');
  await page.waitForFunction(() => document.getElementById('f-watch-err').textContent.length > 0);
  const err = await page.evaluate(() => document.getElementById('f-watch-err').textContent);
  await page.fill('#f-watch-line', '5');
  await page.fill('#f-watch-exprs', 'x; system("ls")');
  await page.click('#f-watch-run');
  await page.waitForFunction(() => /Không xem được/.test(document.getElementById('f-watch-err').textContent));
  const refused = await page.evaluate(() => document.getElementById('f-watch-err').textContent);
  const left = await page.evaluate(() => document.getElementById('f-try-left').textContent);
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  console.log(JSON.stringify({ prefilled, first, watchButtons, jumped, second, err, refused, left, wide, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Tự giải thích sau khi sửa (src/learning.py): /api/run giả lập trả AC kèm reflect (bài nộp AC thật trong database);
# sinh viên viết một câu, Sổ lỗi của bạn (tab Tất cả test) có câu đó; giảng viên đọc ở tab Hiệu quả và hộp bài nộp. In JSON.
REFLECT = r"""
const { chromium } = require('playwright');
const [base, sid] = process.argv.slice(2);
const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
(async () => {
  const browser = await chromium.launch();
  const errors = [];
  const open = async (email, width) => {
    const ctx = await browser.newContext({ viewport: { width, height: 900 } });
    const page = await ctx.newPage();
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(base + '/');
    await page.evaluate(async (email) => { await fetch('/api/auth/login', { method: 'POST',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password: '12345678' }) }); }, email);
    return page;
  };
  const sv = await open('rfa@student.tdmu.edu.vn', 375);
  const result = { problem: 'Đếm ô tường', package: 'dem_o_tuong', withheld: false, answer_gate: { unlocked: true },
    icpc: { verdict: 'AC', tests_passed: 1, tests_total: 1, protocol: [] }, bugs: [], tests: [] };
  await sv.route('**/api/run', (r) => r.fulfill(json({ ok: true, run_id: 'rf1', submission_id: Number(sid), result,
    reflect: { sid: Number(sid), group: 'tran_so', label: 'Tràn số nguyên', tries: 3 } })));
  await sv.goto(base + '/');
  await sv.click('label[for="src-club-radio"]');
  await sv.click('[data-pkg="dem_o_tuong"]');
  await sv.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await sv.fill('#code-buggy', 'int main() { return 0; }');
  await sv.click('#btn-run');
  await sv.waitForSelector('#reflect-box:not([hidden])');
  const lead = await sv.evaluate(() => document.getElementById('reflect-lead').textContent);
  await sv.click('#reflect-box button[type="submit"]');
  const short = await sv.evaluate(() => document.getElementById('reflect-note').textContent);
  await sv.fill('#reflect-text', '<img src=x onerror="window.pwned=1"> Tổng vượt int khi n lớn, đổi sang long long');
  await sv.click('#reflect-box button[type="submit"]');
  await sv.waitForFunction(() => /Đã lưu/.test(document.getElementById('reflect-note').textContent));
  const saved = await sv.evaluate(() => document.getElementById('reflect-note').textContent);
  await sv.click('#rtabs [data-tab="tests"]');
  await sv.waitForFunction(() => /Sổ lỗi của bạn/.test(document.querySelector('[data-slot="history"]').textContent)
    && /long long/.test(document.querySelector('[data-slot="history"]').textContent));
  const book = await sv.evaluate(() => document.querySelector('.f-book').innerText.replace(/\s+/g, ' '));
  const bookHead = await sv.evaluate(() => Array.from(document.querySelectorAll('[data-slot="history"] h4')).map((h) => h.textContent).join(' | '));
  const svPwned = await sv.evaluate(() => window.pwned === 1 || document.querySelectorAll('.f-book img').length > 0);
  await sv.click('#reflect-skip');
  const hidden = await sv.evaluate(() => document.getElementById('reflect-box').hidden);
  const svWide = await sv.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

  const gv = await open('rfgv@tdmu.edu.vn', 1200);
  await gv.goto(base + '/quan-ly');
  await goTab(gv, 'learning');
  await gv.waitForSelector('#lr-refl blockquote');
  const refl = await gv.evaluate(() => document.getElementById('lr-refl').innerText.replace(/\s+/g, ' '));
  const tiles = await gv.evaluate(() => Array.from(document.querySelectorAll('#lr-tiles li')).map((li) => li.innerText.replace(/\s+/g, ' ')));
  await gv.click('#lr-refl [data-lr-sub]');
  await gv.waitForSelector('#dlg-sub[open]');
  const dialog = await gv.evaluate(() => document.getElementById('dlg-sub-reflect').textContent);
  const gvPwned = await gv.evaluate(() => window.pwned === 1 || document.querySelectorAll('#lr-refl img, #dlg-sub img').length > 0);
  console.log(JSON.stringify({ lead, short, saved, book, bookHead, svPwned, hidden, svWide, refl, tiles, dialog, gvPwned, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Nhận xét bài nộp (src/comments.py): giảng viên viết ở hộp bài nộp (tab Bài nộp); sinh viên thấy số nhận xét mới trên
# nút Lịch sử, nhãn trong danh sách, mở bài thì nhận xét hiện trên ô code và thành đã đọc. In JSON.
COMMENT = r"""
const { chromium } = require('playwright');
const [base, sid] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const errors = [];
  const open = async (email, width, path) => {
    const ctx = await browser.newContext({ viewport: { width, height: 900 } });
    const page = await ctx.newPage();
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('dialog', (d) => { errors.push(`hộp thoại trình duyệt: ${d.message()}`); d.dismiss(); });
    await page.goto(base + '/');
    await page.evaluate(async (email) => { await fetch('/api/auth/login', { method: 'POST',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password: '12345678' }) }); }, email);
    await page.goto(base + path);
    return page;
  };
  const gv = await open('cmgv@tdmu.edu.vn', 1200, '/quan-ly');
  await goTab(gv, 'subs');
  await gv.waitForSelector(`#sub-rows tr[data-sid="${sid}"] .sub-open`);
  await gv.click(`#sub-rows tr[data-sid="${sid}"] .sub-open`);
  await gv.waitForSelector('#dlg-sub[open]');
  const empty = await gv.evaluate(() => document.getElementById('dlg-sub-comments').textContent);
  await gv.click('#dlg-sub-cm-form button[type="submit"]');
  const needText = await gv.evaluate(() => document.getElementById('dlg-sub-cm-note').textContent);
  await gv.fill('#dlg-sub-cm-text', '<img src=x onerror="window.pwned=1"> Em xét thiếu n = 1.\nThử tay 3 input nhỏ nhất.');
  await gv.click('#dlg-sub-cm-form button[type="submit"]');
  await gv.waitForFunction(() => /Đã gửi/.test(document.getElementById('dlg-sub-cm-note').textContent));
  const listed = await gv.evaluate(() => document.getElementById('dlg-sub-comments').innerText);
  await gv.fill('#dlg-sub-cm-text', 'Nhận xét thứ hai sẽ bị xóa');
  await gv.click('#dlg-sub-cm-form button[type="submit"]');
  await gv.waitForFunction(() => document.querySelectorAll('#dlg-sub-comments [data-cm-del]').length === 2);
  await gv.click('#dlg-sub-comments li:last-child [data-cm-del]');
  await uiDialog(gv);
  await gv.waitForFunction(() => /Đã xóa/.test(document.getElementById('dlg-sub-cm-note').textContent));
  const afterDelete = await gv.evaluate(() => document.querySelectorAll('#dlg-sub-comments [data-cm-del]').length);
  const gvPwned = await gv.evaluate(() => window.pwned === 1 || document.querySelectorAll('#dlg-sub-comments img').length > 0);

  const sv = await open('cma@student.tdmu.edu.vn', 375, '/');
  await sv.waitForFunction(() => /1/.test(document.getElementById('btn-history').textContent));
  const badge = await sv.evaluate(() => [document.getElementById('btn-history').textContent,
    document.getElementById('btn-history').getAttribute('aria-label')]);
  await sv.click('#btn-history');
  await sv.waitForSelector(`#history-rows [data-sid="${sid}"]`);
  const row = await sv.evaluate((sid) => document.querySelector(`#history-rows [data-sid="${sid}"]`).textContent.replace(/\s+/g, ' '), sid);
  await sv.click(`#history-rows [data-sid="${sid}"] button`);
  await sv.waitForSelector('#sub-comments:not([hidden])');
  const shown = await sv.evaluate(() => document.getElementById('sub-comments').innerText);
  const svPwned = await sv.evaluate(() => window.pwned === 1 || document.querySelectorAll('#sub-comments img').length > 0);
  await sv.waitForFunction(() => document.getElementById('btn-history').textContent.trim() === 'Lịch sử');
  await sv.click('#btn-history');
  await sv.waitForSelector(`#history-rows [data-sid="${sid}"]`);
  const rowSeen = await sv.evaluate((sid) => document.querySelector(`#history-rows [data-sid="${sid}"]`).textContent.replace(/\s+/g, ' '), sid);
  const svWide = await sv.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  console.log(JSON.stringify({ empty, needText, listed, afterDelete, gvPwned, badge, row, shown, svPwned, rowSeen, svWide, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Báo kết quả sai: sinh viên mở lượt chấm từ Lịch sử, bấm "Báo kết quả sai"; giảng viên kết luận ở tab Báo sai.
REPORT = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const errors = [];
  const open = async (email, width) => {
    const ctx = await browser.newContext({ viewport: { width, height: 900 } });
    const page = await ctx.newPage();
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(base + '/');
    await page.evaluate(async (email) => { await fetch('/api/auth/login', { method: 'POST',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password: '12345678' }) }); }, email);
    return page;
  };
  const sv = await open('rpa@student.tdmu.edu.vn', 375);
  const openRun = async () => {
    await sv.goto(base + '/');
    await sv.waitForSelector('#btn-history');
    await sv.click('#btn-history');
    await sv.waitForSelector('#history-rows [data-sid] button');
    await sv.click('#history-rows [data-sid] button');
    await sv.waitForFunction(() => !document.getElementById('panel-results').hidden);
    await sv.waitForSelector('#report-state:not([hidden]), #btn-report:not([hidden])');
  };
  await openRun();
  await sv.click('#btn-report');
  await sv.click('#report-form button[type="submit"]');
  await sv.waitForFunction(() => document.getElementById('report-note').textContent.length > 0);
  const tooShort = await sv.evaluate(() => document.getElementById('report-note').textContent);
  await sv.fill('#report-reason', '<img src=x onerror="window.pwned=1"> đề cho in đáp án bất kỳ');
  await sv.click('#report-form button[type="submit"]');
  await sv.waitForFunction(() => !document.getElementById('report-state').hidden);
  const sent = await sv.evaluate(() => [document.getElementById('report-state').textContent,
    document.getElementById('btn-report').textContent, document.getElementById('dlg-report').open]);
  const svWide = await sv.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

  const gv = await open('rpgv@tdmu.edu.vn', 375);
  await gv.goto(base + '/admin.html');
  await goTab(gv, 'reports');
  await gv.waitForSelector('#rp-list [data-rid]');
  const card = await gv.evaluate(() => document.querySelector('#rp-list [data-rid]').textContent);
  const counts = await gv.evaluate(() => document.getElementById('rp-counts').textContent);
  const pwned = await gv.evaluate(() => window.pwned === 1 || document.querySelectorAll('#rp-list img').length > 0);
  const gvWide = await gv.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  await gv.fill('#rp-list .rp-n', 'oracle sai, cảm ơn em');
  await gv.click('[data-rp="wrong"]');
  await gv.waitForFunction(() => /Đã lưu/.test(document.getElementById('rp-note').textContent));
  const resolved = await gv.evaluate(() => [document.getElementById('rp-note').textContent,
    document.querySelector('#rp-list legend').textContent]);

  // /api/health trả về sau trạng thái báo (máy chủ bận): lần cập nhật nút thứ hai từng hiện lại nút "Báo kết quả sai"
  // cạnh kết luận của giảng viên
  await sv.route('**/api/status', async (r) => { await new Promise((ok) => setTimeout(ok, 1500)); await r.continue(); });
  await openRun();
  await sv.waitForTimeout(2500);
  const after = await sv.evaluate(() => [document.getElementById('report-state').textContent,
    document.getElementById('btn-report').hidden]);
  console.log(JSON.stringify({ tooShort, sent, svWide, card, counts, pwned, gvWide, resolved, after, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# AC chỉ nhờ bộ test thường (answer_gate.needs_llm): không báo như đã chắc đúng, không hiện nút So sánh lời giải,
# có nút chạy Sinh test khó (LLM) ngay trong thẻ kết luận.
NEEDS_LLM = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 375, height: 900 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(async () => { await fetch('/api/auth/register', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ consent: true, email: 'nl@student.tdmu.edu.vn', password: '12345678' }) }); });
  const result = (needs) => ({ problem: 'Đếm ô tường', withheld: false, oracle: { verified: true },
    answer_gate: { unlocked: !needs, solution_available: true, ...(needs ? { needs_llm: true, llm_available: true } : {}) },
    confidence: { checked_tests: 20, enough: true },
    subtasks: { score: 40, score_known: false, subtasks: [{ id: 1, tests: 1, ok: 1, fail: 0, unchecked: 0 },
      { id: 2, tests: 35, ok: 35, fail: 0, unchecked: 0 }, { id: 3, tests: 21, ok: 0, fail: 0, unchecked: 21 },
      { id: 4, tests: 2, ok: 0, fail: 0, unchecked: 2 }] },
    icpc: { verdict: 'AC', tests_passed: 24, tests_total: 24, protocol: [{ id: 1, name: 'test-1', verdict: 'AC', stdin: '1 1\n.', stdout: '0' }] },
    bugs: [], tests: [], llm_tests: needs ? { requested: false, active: false, note: '', stage: null }
      : { requested: true, active: true, note: 'LLM đọc đề rồi đọc code, chưa tìm ra test sai.', stage: 2 } });
  const payloads = [];
  await page.route('**/api/status', (r) => r.fulfill(json({ ok: true, llm: { available: true }, sandbox: { mode: 'docker' }, auth: true })));
  await page.route('**/api/run', (r) => { const p = JSON.parse(r.request().postData()); payloads.push(p);
    r.fulfill(json({ ok: true, run_id: 'nl' + payloads.length, result: result(!p.llm_tests) })); });
  await page.goto(base + '/');
  await page.click('label[for="src-club-radio"]');
  await page.click('[data-pkg="dem_o_tuong"]');
  await page.waitForFunction(() => document.getElementById('problem-title').textContent === 'Đếm ô tường');
  await page.fill('#code-buggy', 'int main() { return 0; }\n');
  await page.click('#btn-run');
  await page.waitForSelector('#needs-llm');
  const first = await page.evaluate(() => ({ title: document.getElementById('verdict-title').textContent,
    sub: document.getElementById('verdict-sub').textContent, tone: document.getElementById('verdict').dataset.tone,
    compare: document.getElementById('btn-compare').hidden, box: document.getElementById('needs-llm').textContent,
    dupHidden: document.getElementById('btn-run-llm').hidden,
    stats: Array.from(document.querySelectorAll('#verdict-body .stats li')).map((li) => li.textContent) }));
  await page.click('#needs-llm [data-run-llm]');
  await page.waitForFunction(() => !document.getElementById('needs-llm'));
  const second = await page.evaluate(() => ({ title: document.getElementById('verdict-title').textContent,
    tone: document.getElementById('verdict').dataset.tone, compare: document.getElementById('btn-compare').hidden }));
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  console.log(JSON.stringify({ first, second, llm: payloads.map((p) => !!p.llm_tests), wide, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Chính sách dữ liệu: trang đọc được khi chưa đăng nhập; đăng ký phải đánh dấu đồng ý; tài khoản cũ thấy lời nhắc;
# tắt gửi code cho LLM, xóa tài khoản.
PRIVACY = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const errors = [];
  const ctx = await browser.newContext({ viewport: { width: 375, height: 900 } });
  const page = await ctx.newPage();
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('dialog', (d) => { errors.push(`hộp thoại trình duyệt: ${d.message()}`); d.dismiss(); });
  await page.goto(base + '/privacy.html');
  await page.waitForFunction(() => window.DoanAuth && window.DoanAuth.state.auth !== undefined);
  await page.waitForTimeout(300);
  // nơi lưu dữ liệu theo máy chủ đang chạy (báo cáo kiểm thử 03/12/2026, L04); máy chủ test dùng SQLite
  await page.waitForFunction(() => /SQLite|Turso/.test((document.getElementById('pv-store') || {}).textContent || ''));
  const anon = await page.evaluate(() => ({ dialog: !!(document.getElementById('dlg-auth') || {}).open,
    login: !document.getElementById('pv-login').hidden, mine: !document.getElementById('pv-mine').hidden,
    text: document.querySelector('.privacy-text').textContent }));
  const anonWide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

  await page.goto(base + '/');
  await page.waitForSelector('#dlg-auth[open]');
  await page.click('#dlg-auth [data-mode="register"]');
  const consentShown = await page.isVisible('#auth-consent-field');
  await page.fill('#auth-email', 'pv@student.tdmu.edu.vn');
  await page.fill('#auth-password', '12345678');
  await page.click('#auth-submit');
  await page.waitForFunction(() => !document.getElementById('auth-error').hidden);
  const noTick = await page.evaluate(() => document.getElementById('auth-error').textContent);
  await page.check('#auth-consent');
  await Promise.all([page.waitForNavigation(), page.click('#auth-submit')]);
  await page.waitForSelector('#user-box:not([hidden])');
  const barAfterRegister = await page.evaluate(() => !!document.getElementById('consent-bar'));

  const old = await (await browser.newContext({ viewport: { width: 375, height: 900 } })).newPage();
  old.on('pageerror', (e) => errors.push(e.message));
  await old.goto(base + '/');
  await old.evaluate(async () => { await fetch('/api/auth/login', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: 'cu@student.tdmu.edu.vn', password: '12345678' }) }); });
  await old.goto(base + '/');
  await old.waitForSelector('#consent-bar');
  const bar = await old.evaluate(() => document.getElementById('consent-bar').textContent);
  await old.click('#consent-ok');
  await old.waitForFunction(() => !document.getElementById('consent-bar'));
  await old.reload();
  await old.waitForSelector('#user-box:not([hidden])');
  const barAfterOk = await old.evaluate(() => !!document.getElementById('consent-bar'));

  await page.click('#user-box a[href="privacy.html"]');
  await page.waitForSelector('#pv-mine:not([hidden])');
  await page.check('#pv-private');
  await page.waitForFunction(() => /Đã tắt/.test(document.getElementById('pv-private-note').textContent));
  const priv = await page.evaluate(async () => (await (await fetch('/api/auth/me')).json()).user.llm_private);
  const exp = await page.evaluate(async () => (await fetch('/api/me/export')).status);
  const mineWide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  const mineText = await page.evaluate(() => document.getElementById('pv-mine').textContent);
  const me = await page.evaluate(async () => (await (await fetch('/api/auth/me')).json()).user.email);
  console.log(JSON.stringify({ anon, anonWide, consentShown, noTick, barAfterRegister, bar, barAfterOk, priv, exp, mineWide,
    mineText, me, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# Thông báo hướng dẫn người mới (ui/welcome.js): sinh viên đăng ký → hộp hiện ngay trên trang chấm (không phải trang
# riêng), 4 bước, không có phần giảng viên; "Thử ngay với ví dụ mẫu" tải đề mẫu; tải lại trang (hay máy khác) không hiện
# lại; nút Hướng dẫn mở lại; bấm một bước thì cuộn tới phần đó. Giảng viên thấy thêm phần quản lý. In JSON.
WELCOME = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
async function register(browser, email, name, viewport) {
  const ctx = await browser.newContext({ viewport });
  const page = await ctx.newPage();
  page.errors = [];
  page.on('pageerror', (e) => page.errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(async ([email, name]) => fetch('/api/auth/register', { method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ consent: true, email, password: '12345678', name }) }), [email, name]);
  await page.goto(base + '/');
  await page.waitForSelector('#dlg-welcome[open]', { timeout: 15000 });
  return page;
}
(async () => {
  const browser = await chromium.launch();
  const sv = await register(browser, 'moi@student.tdmu.edu.vn', 'Phạm Thị Mới', { width: 1200, height: 900 });
  const text = await sv.$eval('#dlg-welcome', (d) => d.innerText);
  const steps = await sv.$$eval('#dlg-welcome [data-welcome-step]', (b) => b.length);
  await sv.click('[data-welcome="demo"]');
  await sv.waitForFunction(() => document.getElementById('problem-title').textContent.includes('Watermelon'));
  const closed = await sv.$eval('#dlg-welcome', (d) => !d.open);
  await sv.waitForTimeout(300);
  await sv.reload();
  await sv.waitForSelector('#btn-welcome:not([hidden])');
  await sv.waitForTimeout(800);
  const again = await sv.evaluate(() => !!document.querySelector('#dlg-welcome[open]'));
  const other = await browser.newContext({ viewport: { width: 375, height: 760 } });
  const op = await other.newPage();
  await op.goto(base + '/');
  await op.evaluate(async () => fetch('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email: 'moi@student.tdmu.edu.vn', password: '12345678' }) }));
  await op.goto(base + '/');
  await op.waitForSelector('#btn-welcome:not([hidden])');
  await op.waitForTimeout(800);
  const otherMachine = await op.evaluate(() => !!document.querySelector('#dlg-welcome[open]'));
  await sv.click('#btn-welcome');
  await sv.waitForSelector('#dlg-welcome[open]');
  await sv.click('[data-welcome-step="1"]');
  await sv.waitForTimeout(400);
  const flashed = await sv.$eval('#card-code', (e) => e.classList.contains('welcome-flash'));
  const gv = await register(browser, 'gvmoi@tdmu.edu.vn', 'Lê Văn Thầy', { width: 375, height: 760 });
  const gvText = await gv.$eval('#dlg-welcome', (d) => d.innerText);
  const top = await gv.$eval('#dlg-welcome', (d) => d.scrollTop);
  const wide = await gv.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  console.log(JSON.stringify({ text, steps, closed, again, otherMachine, flashed, gvText, top, wide,
    errors: [...sv.errors, ...gv.errors] }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# Lưu lượng chấm bài (tab Tổng quan của trang Quản lý): ô số, cột theo giờ, rê chuột ra số của giờ đó, bảng số liệu,
# đổi sang 7 ngày, cảnh báo, màn hẹp. Số liệu do test ghi sẵn vào bảng traffic. In JSON.
# Xóa đề đang nằm trong lộ trình học: hộp xác nhận nói rõ (báo cáo kiểm thử 03/12/2026, L05). Bấm Hủy: không xóa.
DELETE_RM = r"""
const { chromium } = require('playwright');
const [base, email] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(async (email) => fetch('/api/auth/login', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password: '12345678' }) }), email);
  const saved = await page.evaluate(async () => (await fetch('/api/admin/roadmap', { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ topics: [
      { title: 'Lưới ô vuông', note: '', problems: ['dem_o_tuong'], skills: [] }] }) })).status);
  await page.goto(base + '/admin.html');
  await goTab(page, 'problems');
  await page.waitForSelector('#pb-rows tr[data-id="dem_o_tuong"] .pb-del');
  await page.click('#pb-rows tr[data-id="dem_o_tuong"] .pb-del');
  const asked = await uiDialog(page, 'cancel');
  await page.waitForTimeout(500);
  const still = await page.evaluate(async () => (await (await fetch('/api/problems')).json()).problems.some((p) => p.id === 'dem_o_tuong'));
  console.log(JSON.stringify({ saved, asked, still, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

TRAFFIC = r"""
const { chromium } = require('playwright');
const [base, email] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const out = {};
  for (const width of [1200, 375]) {
    const page = await browser.newPage({ viewport: { width, height: 900 } });
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(base + '/');
    await page.evaluate(async (email) => fetch('/api/auth/login', { method: 'POST',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password: '12345678' }) }), email);
    await page.goto(base + '/admin.html');
    await goTab(page, 'overview');
    await page.waitForSelector('#tf-chart svg');
    const r = { errors };
    r.tiles = await page.$eval('#tf-tiles', (e) => e.innerText);
    r.warn = await page.$eval('#tf-warn', (e) => e.innerText);
    r.bars = await page.$$eval('#tf-chart .tf-bar', (b) => b.filter((x) => x.getAttribute('d')).length);
    r.slots = await page.$$eval('#tf-chart .tf-hit', (b) => b.length);
    const busiest = await page.$$eval('#tf-chart .tf-hit', (b) => {
      let best = 0, at = 0;
      b.forEach((x, i) => { const n = Number((x.getAttribute('aria-label').match(/(\d+) lượt/) || [0, 0])[1]); if (n > best) { best = n; at = i; } });
      return at;
    });
    await page.hover(`#tf-chart .tf-hit[data-i="${busiest}"]`);
    r.tip = await page.$eval('#tf-tip', (e) => (e.hidden ? '' : e.innerText));
    await page.click('#tf-table').catch(() => {});
    await page.click('#tf-unit');
    r.rows = await page.$$eval('#tf-table tbody tr', (t) => t.length);
    r.csv = await page.$eval('#tf-csv', (a) => a.getAttribute('href'));
    await page.click('label[for="tf-d7"]');
    await page.waitForFunction(() => document.getElementById('tf-cap').textContent.includes('ngày'));
    r.cap7 = await page.$eval('#tf-cap', (e) => e.textContent);
    r.csv7 = await page.$eval('#tf-csv', (a) => a.getAttribute('href'));
    r.wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    out[width] = r;
    await page.close();
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# Duyệt giảng viên: tài khoản @tdmu.edu.vn chưa xác minh (không SMTP) chờ duyệt; Quản trị thấy nhãn, bấm Duyệt. In JSON.
APPROVE = r"""
const { chromium } = require('playwright');
const [base, admin] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(async (email) => fetch('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password: '12345678' }) }), admin);
  await page.goto(base + '/admin.html');
  await goTab(page, 'users');
  await page.waitForSelector('tr[data-email="cho.duyet@tdmu.edu.vn"] .usr-approve');
  const count = await page.$eval('#usr-count', (e) => e.textContent);
  const first = await page.$eval('#usr-rows tr', (tr) => tr.dataset.email);
  await page.click('tr[data-email="cho.duyet@tdmu.edu.vn"] .usr-approve');
  await page.waitForFunction(() => !document.querySelector('tr[data-email="cho.duyet@tdmu.edu.vn"] .usr-approve'));
  const role = await page.$eval('tr[data-email="cho.duyet@tdmu.edu.vn"] .usr-role', (s) => s.value);
  console.log(JSON.stringify({ count, first, role, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# Báo cáo 03/12 (L18): Quản lý › Việc cần làm lúc mới mở là các ô trống, không biết đang tải hay không có gì. Trả
# /api/admin/todo chậm 1,5 giây; in JSON trạng thái các ô lúc đang chờ và sau khi tải xong (giảng viên mới, chưa có lớp).
TODO_LOAD = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(async () => fetch('/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ consent: true, email: 'todo.cho@tdmu.edu.vn', password: '12345678' }) }));
  await page.route('**/api/admin/todo*', async (r) => { await new Promise((ok) => setTimeout(ok, 1500)); await r.continue(); });
  await page.goto(base + '/admin.html');
  const boxes = ['home-todo', 'home-act', 'home-solved', 'home-due', 'home-groups'];
  const state = () => page.evaluate((ids) => ({
    busy: document.querySelector('[data-pane="home"]').getAttribute('aria-busy'),
    blank: ids.filter((id) => !document.getElementById(id).innerHTML.trim()),
    due: document.getElementById('home-due').textContent.trim() }), boxes);
  await page.waitForTimeout(700);
  const waiting = await state();
  await page.waitForFunction(() => document.querySelector('[data-pane="home"]').getAttribute('aria-busy') !== 'true'
    && document.getElementById('home-hi').textContent.startsWith('Chào'), null, { timeout: 10000 });
  const loaded = await state();
  console.log(JSON.stringify({ waiting, loaded, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# Báo cáo 03/12 (L20): ở cửa sổ rộng khoảng 1150 px, bảng Bài nộp gần đây bị cắt mất cột Kết quả và Điểm (cột email
# chiếm hơn 200 px). In JSON: mép phải khung bảng, mép phải từng cột, tên người nộp và title của ô.
SUBS_WIDE = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1150, height: 800 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(async () => fetch('/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ consent: true, email: 'subs.rong@tdmu.edu.vn', password: '12345678' }) }));
  const sub = { id: 3, ts: Date.now() / 1000, email: 'nguyenvanbinh2026@student.tdmu.edu.vn', problem: 'Domino', language: 'cpp',
    verdict: 'WA', passed: 3, total: 7, score: 40 };
  await page.route('**/api/admin/submissions*', (r) => r.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ ok: true, submissions: [sub], problems: [{ problem: 'Domino', n: 1, solved: 0, people: 1 }] }) }));
  await page.goto(base + '/admin.html');
  await goTab(page, 'subs');
  await page.waitForSelector('#sub-rows tr[data-sid="3"]');
  const m = await page.evaluate(() => {
    const wrap = document.querySelector('.sub-table').closest('.table-scroll').getBoundingClientRect().right;
    const cols = [...document.querySelectorAll('.sub-table th')].map((t) => Math.round(t.getBoundingClientRect().right));
    const who = document.querySelector('#sub-rows .sub-who');
    return { wrap: Math.round(wrap), cols, who: who.textContent.trim(), title: who.parentElement.getAttribute('title') };
  });
  console.log(JSON.stringify({ ...m, errors }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


# Đầu trang chấm thiết kế lại 05/12/2026 theo trang Quản lý: hàng tài khoản (có biểu tượng) tách khỏi hàng điều hướng;
# bộ đề lớp chỉ tô đỏ bài chưa nộp mà đã quá hạn. /api/classes giả lập ba bài: chưa nộp quá hạn, đã nộp quá hạn, còn hạn.
HEADER_NAV = r"""
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  const out = {};
  for (const width of [1440, 390]) {
    const page = await browser.newPage({ viewport: { width, height: 860 } });
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    const now = Date.now() / 1000;
    const study = [{ id: 7, name: 'Thử hạn', solved: 0, next: null, problems: [
      { id: 'dem_o_tuong', title: 'Chưa nộp quá hạn', status: 'new', due: now - 86400 },
      { id: 'b2', title: 'Đã nộp quá hạn', status: 'tried', due: now - 86400 },
      { id: 'b3', title: 'Còn hạn', status: 'new', due: now + 86400 }] }];
    await page.route('**/api/classes', (r) => r.fulfill({ status: 200, contentType: 'application/json',
      body: JSON.stringify({ ok: true, study, classes: [] }) }));
    await page.goto(base + '/');
    await page.evaluate(async (w) => fetch('/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ consent: true, email: `dau.trang${w}@student.tdmu.edu.vn`, password: '12345678' }) }), width);
    await page.goto(base + '/');
    await page.waitForSelector('#btn-history:not([hidden])');
    await page.waitForSelector('#pkg-list .pkg-item');
    out[width] = await page.evaluate(() => {
      const box = document.getElementById('user-box');
      const nav = document.querySelector('.top-nav');
      const vis = (id) => { const b = document.getElementById(id); return !!b && !b.hidden && b.getClientRects().length > 0; };
      return {
        account: [...box.querySelectorAll('a, button')].map((b) => b.textContent.trim()),
        accountIcons: box.querySelectorAll('svg.ic').length,
        navInBox: !!box.querySelector('#btn-classes, #btn-history, #btn-roadmap-top'),
        navVisible: ['btn-classes', 'btn-roadmap-top', 'btn-history'].map(vis),
        navInNav: ['btn-classes', 'btn-roadmap-top', 'btn-history', 'btn-welcome', 'btn-glossary', 'status-chip', 'theme-toggle']
          .every((id) => nav.contains(document.getElementById(id))),
        navIcons: nav.querySelectorAll('svg.ic').length,
        themeNames: [...document.querySelectorAll('#theme-toggle label')].map((l) => l.textContent.trim()),
        metas: [...document.querySelectorAll('#pkg-list .pkg-item')].map((b) => {
          const m = b.querySelector('.pkg-meta');
          return [m.classList.contains('is-late'), m.textContent];
        }),
        wide: document.documentElement.scrollWidth - window.innerWidth,
      };
    });
    out[width].errors = errors;
    await page.close();
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""

# Kho đề: Quản trị sửa thông tin đề có sẵn (chủ đề, độ khó, kho); giảng viên khác thấy "chỉ người đăng sửa"; lọc
# "Kho riêng của tôi". In JSON.
BANK = r"""
const { chromium } = require('playwright');
const [base, admin, staff] = process.argv.slice(2);
async function open(browser, email) {
  const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
  page.errors = [];
  page.on('pageerror', (e) => page.errors.push(e.message));
  await page.goto(base + '/');
  await page.evaluate(async (email) => fetch('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password: '12345678' }) }), email);
  await page.goto(base + '/admin.html');
  await goTab(page, 'problems');
  await page.waitForSelector('#pb-rows tr[data-id="dem_o_tuong"]');
  return page;
}
(async () => {
  const browser = await chromium.launch();
  const ad = await open(browser, admin);
  await ad.click('#pb-rows tr[data-id="dem_o_tuong"] .pb-edit');
  await ad.waitForSelector('#dlg-pb[open]');
  await ad.fill('#pbm-topic', 'Lưới');
  await ad.selectOption('#pbm-diff', '2');
  await ad.fill('#pbm-desc', 'Đếm ô trên lưới');
  await ad.click('#pbm-form button[type="submit"]');
  await ad.waitForFunction(() => document.querySelector('#pb-rows tr[data-id="dem_o_tuong"]').textContent.includes('Đếm ô trên lưới'));
  const adRow = await ad.$eval('#pb-rows tr[data-id="dem_o_tuong"]', (tr) => tr.textContent.replace(/\s+/g, ' '));
  const gv = await open(browser, staff);
  const gvRow = await gv.$eval('#pb-rows tr[data-id="dem_o_tuong"]', (tr) => tr.textContent.replace(/\s+/g, ' '));
  await gv.selectOption('#pb-filter', 'mine');
  const mine = await gv.$eval('#pb-rows', (t) => t.textContent.replace(/\s+/g, ' ').trim());
  console.log(JSON.stringify({ adRow, gvRow, mine, errors: [...ad.errors, ...gv.errors] }));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(_have_playwright(), "cần node + playwright (Chromium)")
class ClassUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="doantn_ui_cls_"))
        cls.script = cls.tmp / "classes.js"
        cls.script.write_text(SKIP_WELCOME + SCRIPT, encoding="utf-8")
        cls.progress = cls.tmp / "progress.js"
        cls.progress.write_text(SKIP_WELCOME + PROGRESS, encoding="utf-8")
        cls.report = cls.tmp / "report.js"
        cls.report.write_text(SKIP_WELCOME + REPORT, encoding="utf-8")
        cls.needs_llm = cls.tmp / "needs_llm.js"
        cls.needs_llm.write_text(SKIP_WELCOME + NEEDS_LLM, encoding="utf-8")
        cls.privacy = cls.tmp / "privacy.js"
        cls.privacy.write_text(SKIP_WELCOME + PRIVACY, encoding="utf-8")
        cls.bank = cls.tmp / "bank.js"
        cls.bank.write_text(SKIP_WELCOME + BANK, encoding="utf-8")
        cls.approve = cls.tmp / "approve.js"
        cls.approve.write_text(SKIP_WELCOME + APPROVE, encoding="utf-8")
        cls.traffic = cls.tmp / "traffic.js"
        cls.traffic.write_text(SKIP_WELCOME + TRAFFIC, encoding="utf-8")
        cls.delete_rm = cls.tmp / "delete_rm.js"
        cls.delete_rm.write_text(SKIP_WELCOME + DELETE_RM, encoding="utf-8")
        cls.welcome = cls.tmp / "welcome.js"
        cls.welcome.write_text(WELCOME, encoding="utf-8")
        cls.graph = cls.tmp / "graph.js"
        cls.graph.write_text(SKIP_WELCOME + GRAPH, encoding="utf-8")
        cls.nopass = cls.tmp / "nopass.js"
        cls.nopass.write_text(SKIP_WELCOME + NOPASS, encoding="utf-8")
        cls.staff_guess = cls.tmp / "staff_guess.js"
        cls.staff_guess.write_text(SKIP_WELCOME + STAFF_GUESS, encoding="utf-8")
        cls.tie = cls.tmp / "tie.js"
        cls.tie.write_text(SKIP_WELCOME + TIE, encoding="utf-8")
        cls.proto = cls.tmp / "proto.js"
        cls.proto.write_text(SKIP_WELCOME + PROTO, encoding="utf-8")
        cls.assumed = cls.tmp / "assumed.js"
        cls.assumed.write_text(SKIP_WELCOME + ASSUMED, encoding="utf-8")
        cls.filters = cls.tmp / "filters.js"
        cls.filters.write_text(SKIP_WELCOME + FILTERS, encoding="utf-8")
        cls.class_notes = cls.tmp / "class_notes.js"
        cls.class_notes.write_text(SKIP_WELCOME + CLASS_NOTES, encoding="utf-8")
        cls.comment = cls.tmp / "comment.js"
        cls.comment.write_text(SKIP_WELCOME + COMMENT, encoding="utf-8")
        cls.reflect = cls.tmp / "reflect.js"
        cls.reflect.write_text(SKIP_WELCOME + REFLECT, encoding="utf-8")
        cls.watch = cls.tmp / "watch.js"
        cls.watch.write_text(SKIP_WELCOME + WATCH, encoding="utf-8")
        cls.learning = cls.tmp / "learning.js"
        cls.learning.write_text(SKIP_WELCOME + LEARNING, encoding="utf-8")
        cls.history = cls.tmp / "history.js"
        cls.history.write_text(SKIP_WELCOME + HISTORY, encoding="utf-8")
        cls.history_cf = cls.tmp / "history_cf.js"
        cls.todo_load = cls.tmp / "todo_load.js"
        cls.subs_wide = cls.tmp / "subs_wide.js"
        cls.subs_wide.write_text(SKIP_WELCOME + SUBS_WIDE, encoding="utf-8")
        cls.todo_load.write_text(SKIP_WELCOME + TODO_LOAD, encoding="utf-8")
        cls.history_cf.write_text(SKIP_WELCOME + HISTORY_CF, encoding="utf-8")
        cls.header_nav = cls.tmp / "header_nav.js"
        cls.header_nav.write_text(SKIP_WELCOME + HEADER_NAV, encoding="utf-8")
        cls.history_same = cls.tmp / "history_same.js"
        cls.history_same.write_text(SKIP_WELCOME + HISTORY_SAME, encoding="utf-8")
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
        keep = {k: v for k, v in os.environ.items() if not k.startswith(("TURSO_", "DOANTN_", "DEEPSEEK_"))}
        env = {**keep, "DOANTN_AUTH": "1", "DOANTN_WORKER_MODE": "thread", "DOANTN_LLM_MODE": "off",
               "DOANTN_TRUST_TDMU_EMAIL": "1",  # các kịch bản dựng sẵn tài khoản giảng viên @tdmu.edu.vn
               "DOANTN_DATA_DIR": str(cls.tmp / "data"), "DOANTN_PACKAGES": str(cls.tmp / "packages"),
               "DOANTN_TESTBANK_DIR": str(cls.tmp / "bank"), "DOANTN_RATE_LIMIT": "0",
               "DOANTN_ALLOW_UNSAFE_LOCAL": "1"}  # code của test: chạy cả trên máy không dựng được lồng (L01)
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

    def test_header_groups_account_and_navigation_and_only_unsubmitted_overdue_is_red(self):
        """Góp ý 05/12/2026: đầu trang chấm rối (13 nút cùng kiểu, hai hàng). Nay hàng trên chỉ có tài khoản, hàng điều
        hướng có biểu tượng; bộ đề chỉ tô đỏ bài chưa nộp mà đã quá hạn."""
        r = subprocess.run([NODE, str(self.header_nav), self.base], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        for width, o in out.items():
            with self.subTest(width=width):
                self.assertEqual(o["errors"], [])
                self.assertEqual(o["account"], ["Dữ liệu của tôi", "Đăng xuất"])
                self.assertEqual(o["accountIcons"], 2)
                self.assertFalse(o["navInBox"])
                self.assertEqual(o["navVisible"], [True, True, True])
                self.assertTrue(o["navInNav"])
                self.assertGreaterEqual(o["navIcons"], 8)  # 5 nút điều hướng (2 nút ẩn vẫn có hình), Trình bày, 3 nút giao diện
                self.assertEqual(o["themeNames"], ["Sáng", "Tối", "Tự động"])  # tên cho trình đọc màn hình
                late = [m[0] for m in o["metas"]]
                self.assertEqual(late, [True, False, False])
                self.assertIn("(đã qua)", o["metas"][1][1])  # đã nộp quá hạn: vẫn ghi, chỉ không tô đỏ
                self.assertNotIn("(đã qua)", o["metas"][2][1])
                self.assertLessEqual(o["wide"], 0)

    def test_problem_bank_tab(self):
        from unittest import mock

        from src import auth

        env = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "", "TURSO_DATABASE_URL": "",
               "DOANTN_TRUST_TDMU_EMAIL": "1"}
        with mock.patch.dict(os.environ, env):
            for e in ("bkad@tdmu.edu.vn", "bkgv@tdmu.edu.vn"):
                try:
                    auth.register(e, "12345678")
                except auth.AuthError:
                    pass
            with auth._db() as con:
                con.execute("UPDATE users SET role = 'admin' WHERE email = 'bkad@tdmu.edu.vn'")
                con.execute("UPDATE users SET role = 'staff' WHERE email = 'bkgv@tdmu.edu.vn'")
        r = subprocess.run([NODE, str(self.bank), self.base, "bkad@tdmu.edu.vn", "bkgv@tdmu.edu.vn"], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        for part in ("Đếm ô trên lưới", "Kho chung", "bộ đề có sẵn", "Lưới", "★★", "Sửa thông tin"):
            self.assertIn(part, out["adRow"])
        self.assertIn("chỉ người đăng sửa", out["gvRow"])  # đề có sẵn: chỉ Quản trị sửa
        self.assertNotIn("Xóa", out["gvRow"])
        self.assertEqual(out["mine"], "Không có đề nào.")

    def test_todo_page_shows_loading_then_empty_states(self):
        r = subprocess.run([NODE, str(self.todo_load), self.base], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertEqual((out["waiting"]["busy"], out["waiting"]["blank"]), ("true", []))  # khung chờ, không ô trống
        self.assertEqual(out["loaded"]["blank"], [])
        self.assertIn("Chưa có hạn nộp nào", out["loaded"]["due"])

    def test_recent_submissions_fit_at_1150px(self):
        r = subprocess.run([NODE, str(self.subs_wide), self.base], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertLessEqual(max(out["cols"]), out["wrap"], out)  # đủ 6 cột trong khung, không phải cuộn mới thấy
        self.assertEqual((out["who"], out["title"]), ("nguyenvanbinh2026", "nguyenvanbinh2026@student.tdmu.edu.vn"))

    def test_admin_approves_a_pending_staff_account(self):
        from unittest import mock

        from src import auth

        env = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "", "TURSO_DATABASE_URL": "",
               "DOANTN_TRUST_TDMU_EMAIL": "1"}
        with mock.patch.dict(os.environ, env):
            try:
                auth.register("apad@tdmu.edu.vn", "12345678")
            except auth.AuthError:
                pass
            with auth._db() as con:
                con.execute("UPDATE users SET role = 'admin' WHERE email = 'apad@tdmu.edu.vn'")
            with mock.patch.dict(os.environ, {"DOANTN_TRUST_TDMU_EMAIL": ""}):  # máy chủ không có SMTP
                self.assertTrue(auth.register("cho.duyet@tdmu.edu.vn", "12345678")["staff_request"])
        r = subprocess.run([NODE, str(self.approve), self.base, "apad@tdmu.edu.vn"], cwd=ROOT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertIn("1 chờ duyệt Giảng viên", out["count"])
        self.assertEqual(out["first"], "cho.duyet@tdmu.edu.vn")  # người chờ duyệt lên đầu danh sách
        self.assertEqual(out["role"], "staff")

    def test_deleting_a_roadmap_problem_warns(self):
        from unittest import mock

        from src import auth

        env = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "", "TURSO_DATABASE_URL": "",
               "DOANTN_TRUST_TDMU_EMAIL": "1"}
        with mock.patch.dict(os.environ, env):
            try:
                auth.register("rmad@tdmu.edu.vn", "12345678")
            except auth.AuthError:
                pass
            with auth._db() as con:
                con.execute("UPDATE users SET role = 'admin' WHERE email = 'rmad@tdmu.edu.vn'")
        r = subprocess.run([NODE, str(self.delete_rm), self.base, "rmad@tdmu.edu.vn"], cwd=ROOT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual((out["errors"], out["saved"], out["still"]), ([], 200, True))  # bấm Hủy: đề còn nguyên
        self.assertIn("lộ trình học", out["asked"])
        self.assertIn("Lưới ô vuông", out["asked"])

    def test_traffic_section_on_the_admin_overview(self):
        """Quản trị xem lưu lượng: 3 giờ có lượt chấm (2, 5, 1 lượt), một lần máy đầy và chờ p95 > 120 giây → cảnh báo."""
        import time as _time
        from unittest import mock

        from src import auth, traffic

        env = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "",
               "TURSO_DATABASE_URL": "", "DOANTN_TRUST_TDMU_EMAIL": "1"}
        now = _time.time()
        with mock.patch.dict(os.environ, env):
            try:
                auth.register("tfad@tdmu.edu.vn", "12345678")
            except auth.AuthError:
                pass
            with auth._db() as con:
                con.execute("UPDATE users SET role = 'admin' WHERE email = 'tfad@tdmu.edu.vn'")
                con.execute("DELETE FROM traffic")
            for hours_ago, n in ((5, 2), (2, 5), (0, 1)):
                anchor = now - hours_ago * 3600
                for k in range(n):
                    # các lượt của một giờ phải cùng khung giờ: chạy lúc 17:01 thì lùi 30 giây mỗi lượt từ 15:01 rơi sang
                    # khung 14:00 thành 4 cột (gặp khi chạy cả bộ test lúc 17:01, 19/11/2026) → không lùi quá đầu khung
                    ts = max(traffic._floor(anchor, "hour"), anchor - k * 30)
                    traffic.record("run", ts=ts, wait_ms=(k + 1) * 60_000,
                                   serve_ms=20_000, total_ms=(k + 1) * 60_000 + 20_000, queue=k, workers=4)
            traffic.record("busy", ts=now - 2 * 3600, total_ms=5, queue=44, workers=4)
        r = subprocess.run([NODE, str(self.traffic), self.base, "tfad@tdmu.edu.vn"], cwd=ROOT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        for width, v in out.items():
            with self.subTest(width=width):
                self.assertEqual(v["errors"], [])
                self.assertIn("8\nlượt chấm", v["tiles"])
                self.assertIn("1\nlần máy đầy (503)", v["tiles"])
                self.assertIn("44\nhàng đợi dài nhất", v["tiles"])
                self.assertIn("Chờ p95", v["warn"])
                self.assertIn("1 lần máy đầy", v["warn"])
                self.assertEqual((v["bars"], v["rows"]), (3, 3))
                self.assertGreaterEqual(v["slots"], 24)
                self.assertIn("5 lượt chấm", v["tip"])
                self.assertIn("chờ p50", v["tip"])
                self.assertIn("1 lần máy đầy", v["tip"])
                self.assertEqual((v["csv"], v["csv7"]), ("/api/admin/traffic.csv?days=1", "/api/admin/traffic.csv?days=7"))
                self.assertEqual(v["cap7"], "Lượt chấm mỗi ngày")
                self.assertLessEqual(v["wide"], 0)

    def test_welcome_announcement_on_the_judging_page(self):
        r = subprocess.run([NODE, str(self.welcome), self.base], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["steps"], 4)
        for part in ("Chào bạn, Mới!", "Chọn đề", "Dán code, bấm Kiểm tra", "Đọc phản ví dụ", "Hỏi trợ giảng",
                     "không giải hộ"):
            self.assertIn(part, out["text"])
        self.assertNotIn("Dành cho giảng viên", out["text"])
        self.assertTrue(out["closed"])  # ví dụ mẫu: đóng thông báo, tải đề 4A
        self.assertFalse(out["again"])  # tải lại trang: không hiện lại
        self.assertFalse(out["otherMachine"])  # đăng nhập ở máy khác: không hiện lại
        self.assertTrue(out["flashed"])  # bấm bước 02: cuộn tới phần code, nháy viền
        self.assertIn("Dành cho giảng viên", out["gvText"])
        self.assertIn("Lớp học", out["gvText"])
        self.assertEqual(out["top"], 0)  # màn hẹp: mở ra ở phần đầu hộp
        self.assertLessEqual(out["wide"], 0)

    def test_teacher_creates_class_student_joins_other_teacher_sees_nothing(self):
        r = subprocess.run([NODE, str(self.script), self.base], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["tabs"], ["home", "progress", "subs", "reports", "learning", "classes", "problems",
                                       "roadmap", "knowledge"])  # Giảng viên: không có nhóm Hệ thống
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
        self.assertIn("Chưa giao đề nào", out["setEmpty"])
        self.assertIn("Chọn một đề", out["pickFirst"])
        self.assertEqual(out["addLeft"], 1)  # đề đã thêm không còn trong danh sách thêm
        self.assertEqual([(p["id"], p["note"]) for p in out["saved"]], [("dem_o_tuong", "Làm trước buổi 3")])
        import datetime
        self.assertEqual(datetime.datetime.fromtimestamp(out["saved"][0]["due"]).strftime("%Y-%m-%d %H:%M"), "2030-05-20 23:59")
        self.assertIn("1 đề", out["setHead"])
        self.assertLessEqual(out["setWide"], 0)
        self.assertEqual(out["afterDelete"], 0)
        st = out["svSet"]
        self.assertEqual((st["hidden"], st["club"]), (False, True))
        self.assertIn("KTLT K23 · 0/1 đề AC", st["opts"][0])
        self.assertEqual(st["opts"][-1], "Kho đề chung")
        for part in ("1. Đếm ô", "làm tiếp", "chưa nộp", "hạn 20/5/2030", "Làm trước buổi 3"):
            self.assertIn(part, st["list"])
        self.assertIn("Bộ đề lớp của bạn", out["svRoad"])
        self.assertIn("Làm tiếp: Đếm ô", out["svRoad"])
        self.assertIn("Lộ trình chung", out["svRoad"])
        self.assertIn("Bộ đề lớp", out["svOpened"])
        self.assertNotIn("làm tiếp", out["svBank"])  # kho đề chung: không có thứ tự lớp
        self.assertIn("giao bộ đề lớp", out["desc"])  # mỗi tab có một dòng nói tab để làm gì


    def test_graph_tab_is_test_network_only(self):
        """Góp ý 19/11/2026: bỏ "CFG + đường đi". Chấm thật p008 (code sai) rồi mở tab Đồ thị."""
        bench = ROOT / "benchmarks" / "p008_advantage"
        r = subprocess.run([NODE, str(self.graph), self.base, str(bench / "problem.md"), str(bench / "buggy.cpp")],
                           cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])  # trước bản này: "nodeLines is not defined" khi lỡ xóa hàm dùng chung
        self.assertFalse(out["cfgButton"])
        self.assertGreater(out["clusters"], 0)
        self.assertTrue(out["drawn"])
        self.assertIn("Mỗi điểm tròn là một test", out["note"])
        self.assertNotIn("vòng lặp", out["legend"])  # chú giải CFG (khối, điều kiện, vòng lặp) đã bỏ
        self.assertIn("Test #", out["panel"])
        # mỗi đường đi nói nó làm gì (góp ý 19/11/2026): phía rẽ ở điều kiện / vòng lặp, hoặc dòng chạy thêm / bỏ qua
        paths = [(name, what) for name, what in out["what"] if name.startswith("Đường đi")]
        self.assertGreater(len(paths), 1)
        for name, what in paths:
            self.assertRegex(what, r"dòng \d+", name)
        self.assertEqual(len({w for _, w in paths}), len(paths), paths)  # mô tả các đường khác nhau

    def test_suspect_lines_when_every_test_fails(self):
        r = subprocess.run([NODE, str(self.nopass), self.base], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertIn("Mọi test đều sai", out["sum"])
        self.assertIn("in thừa", out["sum"])
        self.assertIn("thừa 1 (giá trị thứ 1)", out["sum"])
        self.assertNotIn("chưa tách được dòng lỗi", out["sum"])  # không liệt kê cả nhóm đồng hạng
        self.assertEqual((out["tied"], out["marked"]), (0, 1))

    def test_staff_see_the_result_without_guessing(self):
        self.assertIn("const form =", STAFF_GUESS)
        out = {}
        for who, email in (("staff", "sggv@tdmu.edu.vn"), ("student", "sgsv@student.tdmu.edu.vn")):
            r = subprocess.run([NODE, str(self.staff_guess), self.base, email], cwd=ROOT, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=180)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            out[who] = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["staff"], {"form": False, "reveals": 1, "shown": True, "errors": []})
        self.assertEqual(out["student"], {"form": True, "reveals": 0, "shown": False, "errors": []})

    def test_only_the_tie_broken_line_is_marked_top(self):
        self.assertNotEqual(TIE, NOPASS)
        r = subprocess.run([NODE, str(self.tie), self.base], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertIn("Nghi ngờ nhất: dòng 8", out["sum"])
        self.assertEqual(out["top"], ["8"])
        self.assertIn("mọi lần chạy, kể cả test lớn", out["legend"])  # khác số test của Ochiai (✗ 1 · ✓ 15 test)

    def test_tests_grouped_by_subtask_with_big_tests_and_tests_only_download(self):
        r = subprocess.run([NODE, str(self.proto), self.base], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertEqual([h[0] for h in out["heads"]], ["sample", "small", "large", "max"])
        self.assertEqual([h[1] for h in out["heads"]], ["true", "false", "false", "false"])  # không test sai: mở nhóm đầu
        self.assertIn("1 chưa so được", out["heads"][2][2])
        self.assertEqual(out["visibleBefore"], 1)  # nhóm thu gọn: bảng ngắn
        self.assertFalse(out["maxRow"]["hidden"])  # test cỡ tối đa (subtask 4) xem được
        self.assertIn("200000", out["detail"])
        self.assertTrue(out["onlyHidden"])
        self.assertLessEqual(out["wide"], 0)
        self.assertEqual(out["kitLabel"], "Tải bộ test")
        self.assertIn("only=tests", out["kitUrl"] or "")

    def test_default_bounds_are_flagged_on_the_judging_page(self):
        r = subprocess.run([NODE, str(self.assumed), self.base], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertFalse(out["warn"]["hidden"])
        self.assertIn("đang dùng mặc định n ≤", out["warn"]["text"])
        # sinh viên (góp ý 19/11/2026): không thấy Tùy chọn nâng cao, cảnh báo không bảo mở mục đó
        self.assertTrue(out["optsHidden"])
        self.assertNotIn("Tùy chọn nâng cao", out["warn"]["text"])
        self.assertFalse(out["warn"]["open"])
        self.assertIn("Tùy chọn nâng cao", out["staff"]["text"])  # giảng viên: chỉ cách sửa, mục mở sẵn
        self.assertTrue(out["staff"]["open"])
        self.assertTrue(out["fixed"])  # sửa ràng buộc (bỏ dòng #) thì hết cảnh báo

    def test_overview_and_activity_filters(self):
        from unittest import mock

        from src import auth

        env = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "", "TURSO_DATABASE_URL": "",
               "DOANTN_TRUST_TDMU_EMAIL": "1"}
        with mock.patch.dict(os.environ, env):
            for e in ("flad@tdmu.edu.vn", "flsv@student.tdmu.edu.vn"):
                try:
                    auth.register(e, "12345678")
                except auth.AuthError:
                    pass
            with auth._db() as con:
                con.execute("UPDATE users SET role = 'admin' WHERE email = 'flad@tdmu.edu.vn'")
            auth.log_activity("flsv@student.tdmu.edu.vn", "ask", "<img src=x onerror=alert(1)> sao sai", 80, 1500)
            auth.save_submission("flsv@student.tdmu.edu.vn", problem="Bài lọc", code="x", verdict="WA")
        r = subprocess.run([NODE, str(self.filters), self.base, "flad@tdmu.edu.vn"], cwd=ROOT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertIn("(sinh viên)", out["ov"]["note"])
        self.assertIn("Bài lọc", out["ov"]["probs"])
        self.assertIn("WA", out["ov"]["verdicts"])
        self.assertIn("bài nộp", out["ov"]["tiles"])
        self.assertTrue(out["customShown"])
        self.assertIn("1 việc khớp", out["act"]["sum"])
        self.assertIn("80 token", out["act"]["sum"])
        self.assertIn("<img", out["act"]["rows"])  # chi tiết có thẻ HTML hiện thành chữ
        self.assertEqual(out["act"]["opts"], ["Mọi việc", "Hỏi đáp (1)"])  # chỉ việc có dữ liệu, kèm số dòng
        self.assertEqual(out["onlyAsk"], "ask")
        self.assertLessEqual(max(out["ovWide"], out["actWide"]), 0)

    def test_class_notes_from_the_errors_of_the_class(self):
        from unittest import mock

        from src import auth, classroom
        from src.explainer import knowledge

        env = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "", "TURSO_DATABASE_URL": "",
               "DOANTN_TRUST_TDMU_EMAIL": "1", "DOANTN_PACKAGES": str(self.tmp / "packages")}
        with mock.patch.dict(os.environ, env):
            for e in ("knad@tdmu.edu.vn", "kngv@tdmu.edu.vn", "kna@student.tdmu.edu.vn"):
                try:
                    auth.register(e, "12345678")
                except auth.AuthError:
                    pass
            with auth._db() as con:
                con.execute("UPDATE users SET role = 'staff' WHERE email = 'kngv@tdmu.edu.vn'")
            gv = auth.login("kngv@tdmu.edu.vn", "12345678")[1]
            k = classroom.create(gv, "Lớp ghi chú")
            classroom.join("kna@student.tdmu.edu.vn", k["code"])
            classroom.set_problems(gv, k["id"], [{"id": "dem_o_tuong"}])
            auth.save_submission("kna@student.tdmu.edu.vn", problem="Đếm ô tường", package="dem_o_tuong", code="x",
                                 verdict="RE", summary={"error": "tran_so"})
        r = subprocess.run([NODE, str(self.class_notes), self.base, "kngv@tdmu.edu.vn"], cwd=ROOT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertIn("Chỉ Quản trị sửa kho chung", out["global"]["state"])
        self.assertEqual((out["global"]["save"], out["global"]["disabled"]), (False, True))
        self.assertIn("Tràn số nguyên", out["sug"])
        self.assertIn("1/30", out["cls"]["state"])
        self.assertTrue(out["cls"]["reset"])  # lớp không có "Dùng kho mặc định"
        self.assertNotIn("Tràn số nguyên", out["cls"]["sug"])  # đã có ghi chú cho nhóm này: hết gợi ý
        self.assertLessEqual(out["wide"], 0)
        with mock.patch.dict(os.environ, env):
            self.assertEqual(knowledge.load_class(k["id"])[0]["title"], "Tràn số: lớp mình hay quên long long")

    def test_history_timeline_errorbook_and_dialog_count_the_same_submissions(self):
        from unittest import mock

        from src import auth

        env = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "", "TURSO_DATABASE_URL": "",
               "DOANTN_TRUST_TDMU_EMAIL": "1", "DOANTN_PACKAGES": str(self.tmp / "packages")}
        email = "n1hist@student.tdmu.edu.vn"
        with mock.patch.dict(os.environ, env):
            auth.register(email, "12345678")
            sids = [auth.save_submission(email, problem="Đếm ô tường", package="dem_o_tuong", verdict="WA", passed=0,
                                         total=1, code=f"int main() {{ return {i}; }}\n",
                                         summary={"run_id": f"r{i}", "error": "sai_bien"}) for i in (1, 2, 3)]
        r = subprocess.run([NODE, str(self.history_same), self.base, email, str(sids[-1])], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["dialog"], 3)  # hộp Lịch sử của máy chủ
        for k in ("after", "reopened"):
            self.assertEqual(out[k]["chips"], 3, k)  # dòng thời gian: đúng 3 bài nộp của tài khoản này
            self.assertIn("3 lần nộp", out[k]["book"], k)
            self.assertIn("Lần 3", out[k]["current"], k)
        self.assertEqual(out["after"]["local"], 6)  # 5 lần của người khác + lượt vừa chấm
        self.assertEqual(out["reopened"]["local"], 6)  # mở lại từ Lịch sử không thêm lần nộp

    def test_reopened_code_is_not_judged_against_another_problem(self):
        out = {}
        for mode in ("url", "none"):
            r = subprocess.run([NODE, str(self.history_cf), self.base, mode], cwd=ROOT, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=180)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            out[mode] = json.loads(r.stdout.strip().splitlines()[-1])
            self.assertEqual(out[mode]["errors"], [], mode)
        self.assertEqual(out["url"]["title"], "Cake Leveling")  # nạp lại đề từ link đã lưu
        self.assertEqual(out["url"]["runs"], 1)  # đề khớp: được chấm
        self.assertEqual((out["none"]["title"], out["none"]["runs"]), ("Đếm ô tường", 0))
        self.assertIn("Cake Leveling", out["none"]["error"])

    def test_history_reopens_a_stored_run_with_its_result(self):
        r = subprocess.run([NODE, str(self.history), self.base], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertIn("Sai kết quả", out["verdict"])  # kết quả lượt chấm cũ hiện lại, không phải nộp lại
        # một cách đếm cho tiêu đề và ô số liệu: 5 test (3 của icpc + 2 test lớn), test sai là test 2 (L02)
        self.assertEqual(out["verdict"], "Sai kết quả ở test 2 trên 5 test")
        self.assertEqual(out["stats"][:2], ["4/5test đúng", "5test đã chạy"])
        self.assertEqual((out["runId"], out["asked"]), ("con-luu", "con-luu"))  # hỏi đáp tiếp trên đúng lượt đó
        self.assertTrue(out["expired"]["hidden"])  # lượt hết hạn lưu: chỉ nạp code, không hiện kết quả cũ của bài khác
        self.assertIn("return 2", out["expired"]["code"])
        # bài nộp vừa nộp mà không mở lại được: không đổ cho hạn 7 ngày (báo cáo kiểm thử 03/12/2026, L03)
        self.assertIn("không lưu lại được", out["expired"]["note"])
        self.assertNotIn("7 ngày", out["expired"]["note"])


    def test_progress_tab(self):
        """Dữ liệu ghi thẳng vào database của máy chủ thử (cùng thư mục dữ liệu), rồi xem bằng trình duyệt."""
        from unittest import mock

        from src import auth, classroom

        env = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "",
               "TURSO_DATABASE_URL": "", "DOANTN_TRUST_TDMU_EMAIL": "1",
               "DOANTN_PACKAGES": str(self.tmp / "packages")}
        with mock.patch.dict(os.environ, env):
            auth.register("pgad@tdmu.edu.vn", "12345678")
            gv = auth.register("pggv@tdmu.edu.vn", "12345678")
            k = classroom.create(gv, "Lớp tiến độ")
            for email, name in (("pga@student.tdmu.edu.vn", '<img src=x onerror="window.pwned=1">An'),
                                ("pgb@student.tdmu.edu.vn", "")):
                auth.register(email, "12345678", name)
                classroom.join(email, k["code"])
            classroom.set_problems(gv, k["id"], [{"id": "dem_o_tuong", "due": 1_900_000_000}])
            for _ in range(5):
                auth.save_submission("pga@student.tdmu.edu.vn", problem="Đếm ô tường", code="// kẹt", package="dem_o_tuong",
                                     verdict="TLE", summary={"error": "tle", "hint": 2})
            # tự luyện ngoài bộ đề lớp: giảng viên không thấy (góp ý 17/11/2026)
            auth.save_submission("pga@student.tdmu.edu.vn", problem="<img src=x onerror=alert(1)>", code="x", verdict="AC")
        r = subprocess.run([NODE, str(self.progress), self.base, "pggv@tdmu.edu.vn"], cwd=ROOT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual((out["errors"], out["login"]), ([], 200))
        home = out["home"]  # Việc cần làm: chỉ hai việc có số, các việc bằng 0 gom vào dòng "Không có việc"
        self.assertEqual((len(home["cards"]), home["badge"]), (2, "2"))
        self.assertIn("Bạn đang kẹt", home["cards"][0])
        for part in ("Đếm ô tường", "5 lần", "đã mở gợi ý 2", "<img"):  # tên có thẻ HTML hiện thành chữ
            self.assertIn(part, home["cards"][0])
        self.assertIn("Lâu không thấy nộp bài", home["cards"][1])
        self.assertIn("chưa nộp bài nào", home["cards"][1])
        self.assertIn("Báo kết quả sai", home["done"])
        self.assertIn("Đếm ô tường 0/2", home["solved"])
        self.assertEqual((home["wide"] <= 0, home["injected"]), (True, 0))
        self.assertIn("pga@student.tdmu.edu.vn", out["homeSub"])
        self.assertEqual((out["groups"]["tle"], out["groups"]["tran_so"]), ("1", "0"))
        self.assertIn("kẹt", out["need"])
        self.assertIn("Đếm ô tường", out["need"])
        self.assertIn("chưa nộp bài nào", out["need"])  # pgb
        self.assertEqual(out["head"][0], "Sinh viên")
        self.assertTrue(out["head"][1].startswith("Đếm ô tường"))
        self.assertIn("hạn", out["head"][1])  # hạn theo dõi hiện dưới tên đề
        self.assertIn("0/2 AC", out["head"][1])  # số bạn đã AC bài này
        self.assertEqual(len(out["head"]), 2)
        # lưới (cách A): ô 5 lần chưa AC là "kẹt", hiện số lần và bậc gợi ý; nhãn đọc được bằng trình đọc màn hình
        status, label = out["cells"][0][1].split("|")
        self.assertEqual(status, "stuck:5G2")
        self.assertIn("Chưa AC, 5 lần nộp, lỗi gần nhất: Quá thời gian, gợi ý bậc 2", label)
        self.assertEqual(out["cells"][1][1:], ["none:Chưa nộp"])  # pgb chưa nộp
        self.assertEqual(out["lasts"][1], "chưa nộp")  # không lọc ngày: pgb đúng là chưa nộp bài nào
        self.assertIn("Chưa AC sau 5 lần nộp (đang kẹt)", out["pop"])
        self.assertIn("Đã mở gợi ý tới bậc 2", out["pop"])
        self.assertLessEqual(out["popWide"], 0)
        stu = out["stu"]  # trang một sinh viên
        self.assertIn("<img", stu["name"])  # tên có thẻ HTML hiện thành chữ
        self.assertEqual((stu["injected"], stu["nav"], stu["steps"], stu["cells"]), (0, "progress", 5, 1))
        self.assertIn("Đang kẹt ở Đếm ô tường", stu["flag"])
        self.assertIn("0/1 bài đã AC 5 lần nộp", stu["kpis"])
        self.assertIn("G2 gợi ý cao nhất đã mở", stu["kpis"])
        self.assertIn("Gắn vào bài đang kẹt: Đếm ô tường", stu["target"])
        self.assertEqual(stu["comments"], ["Thử tay n = 1 trước khi nộp"])
        self.assertLessEqual(stu["wide"], 0)
        # phản hồi của pga về muộn sau khi đã mở pgb: trang vẫn là của pgb (chưa nộp bài, không cờ kẹt)
        late = out["late"]
        self.assertIn("pgb@student.tdmu.edu.vn", late["meta"])
        self.assertNotIn("pga@", late["meta"])
        self.assertEqual((late["flag"], late["steps"]), (True, 0))
        # máy chủ từ chối bạn thứ hai: báo lỗi, không còn tên, dòng thời gian, cờ kẹt và ô nhận xét của pga
        denied = out["denied"]
        self.assertIn("không thuộc lớp của bạn", denied["msg"])
        self.assertEqual((denied["form"], denied["flag"], denied["steps"]), (True, True, 0))
        self.assertNotIn("An", denied["name"])
        self.assertNotIn("Đếm ô tường", denied["pane"])
        self.assertEqual(denied["sent"][0], 0)
        self.assertIn("chưa gửi được nhận xét", denied["sent"][1])
        self.assertIn("from=2000-01-01", out["old"])
        # lọc một khoảng không có bài nộp: không ghi "chưa nộp" (đã nộp trước đó), ghi "không nộp trong khoảng này"
        win = out["win"]
        self.assertEqual(win["lasts"], ["không nộp trong khoảng này"] * 2)
        self.assertEqual(win["cells"], ["Không nộp trong khoảng này"] * 2)
        self.assertIn("không nộp trong khoảng này", win["need"])
        self.assertNotIn("chưa nộp", win["need"].lower())
        self.assertIn("<img", out["cells"][0][0])  # tên có thẻ HTML hiện thành chữ
        self.assertFalse(out["injected"])
        self.assertLessEqual(out["wide"], 0)
        self.assertEqual(out["csv"], "/api/admin/progress.csv")
        self.assertIn("pga@student.tdmu.edu.vn", out["opened"])
        self.assertEqual((out["csvClass"][0], "text/csv" in out["csvClass"][1]), (200, True))
        self.assertIn("Email,Họ tên", out["csvClass"][2])


    def test_report_wrong_result_flow(self):
        """Lượt chấm, bài nộp và kho test ghi thẳng vào thư mục dữ liệu của máy chủ thử; còn lại làm bằng trình duyệt."""
        from unittest import mock

        from src import auth, classroom, runstore, testbank

        sv, key, bad = "rpa@student.tdmu.edu.vn", "f" * 32, "5\n"
        result = {"run_id": "rp-run-1", "problem": "Đếm ô tường", "package": "dem_o_tuong", "answer_gate": {"unlocked": False},
                  "test_bank": {"key": key}, "oracle": {"verified": True}, "tests": [],
                  "icpc": {"verdict": "WA", "tests_passed": 0, "tests_total": 1, "protocol": [
                      {"id": 1, "name": "test-1", "verdict": "WA", "stdin": "5", "stdout": "17", "stdin_full": "5",
                       "stdout_full": "17", "expected": "4", "expected_full": "4"}]},
                  "bugs": [{"input": bad, "kind": "logic_mismatch", "user": "17", "brute": "4", "line": 1}]}
        env = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "",
               "TURSO_DATABASE_URL": "", "DOANTN_TRUST_TDMU_EMAIL": "1",
               "DOANTN_PACKAGES": str(self.tmp / "packages"), "DOANTN_TESTBANK_DIR": str(self.tmp / "bank")}
        with mock.patch.dict(os.environ, env):
            auth.register("rpad@tdmu.edu.vn", "12345678")
            gv = auth.register("rpgv@tdmu.edu.vn", "12345678")
            auth.register(sv, "12345678")
            classroom.join(sv, classroom.create(gv, "Lớp báo sai")["code"])
            sid = auth.save_submission(sv, problem="Đếm ô tường", code="int main() { return 0; }\n", package="dem_o_tuong",
                                       verdict="WA", summary={"run_id": "rp-run-1", "error": "sai_ket_qua"})
            entry = {"result": result, "source": "int main() { return 0; }\n", "language": "cpp", "oracle_code": None,
                     "oracle_runtime": None, "oracle_verified": False, "constraints_yaml": "", "title": "Đếm ô tường",
                     "checker": None, "statement": "", "samples": []}
            self.assertTrue(runstore.save("rp-run-1", sv, entry))
            runstore.set_state("rp-run-1", {"revealed": True, "sid": sid})
            bank = testbank.Bank(key)
            bank.add_killer(bad)
            bank.save()
        r = subprocess.run([NODE, str(self.report), self.base], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertIn("ít nhất 5", out["tooShort"])
        self.assertEqual((out["sent"][1], out["sent"][2]), ("Sửa báo cáo", False))
        self.assertIn("chờ giảng viên xem", out["sent"][0])
        for part in ("rpa@student.tdmu.edu.vn", "đề cho in đáp án bất kỳ", "<img src=x", "17", "chờ xem"):
            self.assertIn(part, out["card"])
        self.assertFalse(out["pwned"])
        self.assertIn("1 chờ xem", out["counts"])
        self.assertIn("Test đã bị loại khỏi kho test", out["resolved"][0])
        self.assertIn("máy chấm sai", out["resolved"][1])
        self.assertIn("Giảng viên xác nhận: máy chấm sai", out["after"][0])
        self.assertIn("oracle sai, cảm ơn em", out["after"][0])
        self.assertTrue(out["after"][1])  # đã có kết luận: không báo lại
        self.assertLessEqual(max(out["svWide"], out["gvWide"]), 0)
        with mock.patch.dict(os.environ, env):
            self.assertEqual(testbank.Bank(key).killers(), [])


    def test_answer_feedback_and_learning_tab(self):
        """Lượt chấm và bài nộp ghi thẳng vào thư mục dữ liệu của máy chủ thử; hỏi, đánh giá, xem số liệu bằng trình
        duyệt."""
        from unittest import mock

        from src import auth, classroom, runstore

        sv = "lra@student.tdmu.edu.vn"
        result = {"run_id": "lr-run-1", "problem": "Đếm ô tường", "package": "dem_o_tuong",
                  "answer_gate": {"unlocked": False}, "oracle": {"verified": True}, "tests": [],
                  "icpc": {"verdict": "WA", "tests_passed": 0, "tests_total": 1, "protocol": [
                      {"id": 1, "name": "test-1", "verdict": "WA", "stdin": "5", "stdout": "17", "stdin_full": "5",
                       "stdout_full": "17", "expected": "4", "expected_full": "4"}]},
                  "bugs": [{"input": "5\n", "kind": "logic_mismatch", "user": "17", "brute": "4", "line": 1}]}
        env = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "",
               "TURSO_DATABASE_URL": "", "DOANTN_TRUST_TDMU_EMAIL": "1",
               "DOANTN_PACKAGES": str(self.tmp / "packages")}
        with mock.patch.dict(os.environ, env):
            auth.register("lrad@tdmu.edu.vn", "12345678")
            gv = auth.register("lrgv@tdmu.edu.vn", "12345678")
            auth.register(sv, "12345678")
            k = classroom.create(gv, "Lớp hiệu quả")
            classroom.join(sv, k["code"])
            classroom.set_problems(gv, k["id"], [{"id": "dem_o_tuong"}])
            sid = auth.save_submission(sv, problem="Đếm ô tường", code="int main() { return 0; }\n",
                                       package="dem_o_tuong", verdict="WA",
                                       summary={"run_id": "lr-run-1", "error": "sai_ket_qua", "hint": 1})
            auth.save_submission(sv, problem="Đếm ô tường", code="int main() { return 1; }\n", package="dem_o_tuong",
                                 verdict="AC", summary={})
            entry = {"result": result, "source": "int main() { return 0; }\n", "language": "cpp", "oracle_code": None,
                     "oracle_runtime": None, "oracle_verified": False, "constraints_yaml": "", "title": "Đếm ô tường",
                     "checker": None, "statement": "", "samples": []}
            self.assertTrue(runstore.save("lr-run-1", sv, entry))
            runstore.set_state("lr-run-1", {"revealed": True, "sid": sid})
        r = subprocess.run([NODE, str(self.learning), self.base, str(sid)], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertTrue(out["why0"])  # lý do chỉ hiện sau khi bấm "Không"
        self.assertEqual(out["helpful"], ["true", True])
        self.assertIn("Chọn lý do", out["askWhy"])
        self.assertEqual((out["voted"]["no"], out["voted"]["yes"], out["voted"]["why"]), ("true", "false", ["unclear"]))
        self.assertEqual(out["kept"], ["unclear"])
        self.assertEqual(out["desc"], "Hiệu quả học tập")
        # bốn số chính viết thành câu, kèm mẫu số (thiết kế lại 29/11/2026)
        tiles = " | ".join(out["tiles"])
        self.assertIn("100% cặp từng sai đã tự sửa được, không xem lời giải (1/1)", tiles)
        self.assertIn("2 lần nộp tới AC (trung vị) từ lần sai đầu tới AC: 0 phút", tiles)
        self.assertIn("0% câu trả lời trợ giảng được đánh giá Có ích (0/1) 1 câu bị đánh dấu Không", tiles)
        self.assertIn("Sai kết quả: 1 tự sửa, 0 sửa sau khi xem lời giải, 0 chưa sửa, trên 1 cặp", out["bars"])
        self.assertIn("Sai kết quả", out["groups"])
        self.assertIn("Mở gợi ý bậc 1–4 1 1 (100%)", out["help"])
        self.assertIn("1 câu trả lời, 1 câu được đánh giá", out["qa"])
        self.assertIn("Khó hiểu: 1", out["qa"])
        for part in ("Đếm ô tường", "<img src=x", "tại sao sai", "Khó hiểu"):
            self.assertIn(part, out["bad"])
        self.assertNotIn(sv, out["bad"])  # danh sách không kèm người hỏi
        self.assertFalse(out["pwned"])
        self.assertLessEqual(max(out["svWide"], out["gvWide"]), 0)
        self.assertEqual(out["csv"][0], 200)
        self.assertIn(sv, out["csv"][1][1])
        self.assertIn("Chưa có dữ liệu", out["empty"][0])
        self.assertIn("Chưa có câu nào", out["empty"][1])
        with mock.patch.dict(os.environ, env):
            with auth._db() as con:
                row = con.execute("SELECT helpful, reason, sid FROM qa_answers WHERE email = ?", (sv,)).fetchone()
        self.assertEqual((row["helpful"], row["reason"], row["sid"]), (0, "unclear", sid))

    def test_teacher_comment_reaches_the_student(self):
        from unittest import mock

        from src import auth, classroom

        sv = "cma@student.tdmu.edu.vn"
        env = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "",
               "TURSO_DATABASE_URL": "", "DOANTN_TRUST_TDMU_EMAIL": "1",
               "DOANTN_PACKAGES": str(self.tmp / "packages")}
        with mock.patch.dict(os.environ, env):
            auth.register("cmad@tdmu.edu.vn", "12345678")
            gv = auth.register("cmgv@tdmu.edu.vn", "12345678")
            auth.register(sv, "12345678")
            k = classroom.create(gv, "Lớp nhận xét")
            classroom.join(sv, k["code"])
            classroom.set_problems(gv, k["id"], [{"id": "dem_o_tuong"}])
            sid = auth.save_submission(sv, problem="Đếm ô tường", package="dem_o_tuong", code="int main() { return 1; }\n",
                                       verdict="WA", summary={"error": "sai_ket_qua"})
        r = subprocess.run([NODE, str(self.comment), self.base, str(sid)], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertIn("Chưa có nhận xét", out["empty"])
        self.assertIn("Viết nhận xét", out["needText"])
        self.assertIn("<img src=x", out["listed"])
        self.assertIn("Thử tay 3 input nhỏ nhất.", out["listed"])
        self.assertEqual(out["afterDelete"], 1)
        self.assertFalse(out["gvPwned"] or out["svPwned"])
        self.assertEqual(out["badge"], ["Lịch sử 1", "Lịch sử, 1 nhận xét mới của giảng viên"])
        self.assertIn("1 nhận xét mới", out["row"])
        self.assertIn("Nhận xét của giảng viên", out["shown"])
        self.assertIn("mới", out["shown"])
        self.assertIn("Em xét thiếu n = 1.\nThử tay 3 input nhỏ nhất.", out["shown"])  # giữ xuống dòng
        self.assertIn("1 nhận xét", out["rowSeen"])
        self.assertNotIn("mới", out["rowSeen"])
        self.assertLessEqual(out["svWide"], 0)

    def test_reflection_after_fixing_and_errorbook(self):
        """Bài nộp WA, WA rồi AC ghi thẳng vào database của máy chủ thử; trang nhận reflect từ /api/run giả lập."""
        from unittest import mock

        from src import auth, classroom

        sv = "rfa@student.tdmu.edu.vn"
        env = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "",
               "TURSO_DATABASE_URL": "", "DOANTN_TRUST_TDMU_EMAIL": "1",
               "DOANTN_PACKAGES": str(self.tmp / "packages")}
        with mock.patch.dict(os.environ, env):
            auth.register("rfad@tdmu.edu.vn", "12345678")
            gv = auth.register("rfgv@tdmu.edu.vn", "12345678")
            auth.register(sv, "12345678")
            k = classroom.create(gv, "Lớp tự giải thích")
            classroom.join(sv, k["code"])
            classroom.set_problems(gv, k["id"], [{"id": "dem_o_tuong"}])
            for _ in range(2):
                auth.save_submission(sv, problem="Đếm ô tường", package="dem_o_tuong", code="// sai", verdict="RE",
                                     summary={"error": "tran_so"})
            sid = auth.save_submission(sv, problem="Đếm ô tường", package="dem_o_tuong", code="// đúng", verdict="AC",
                                       summary={})
        r = subprocess.run([NODE, str(self.reflect), self.base, str(sid)], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertIn("sửa được lỗi tràn số nguyên sau 3 lần nộp", out["lead"])
        self.assertIn("ít nhất", out["short"])
        self.assertIn("Đã lưu", out["saved"])
        self.assertIn("Sổ lỗi của bạn", out["bookHead"])
        self.assertIn("1 bài từng sai, sửa được 1, 1 câu tự giải thích", out["bookHead"])
        for part in ("Tràn số nguyên", "Đếm ô tường", "AC sau 3 lần nộp", "<img src=x", "long long"):
            self.assertIn(part, out["book"])
        self.assertTrue(out["hidden"])  # Bỏ qua: ẩn hộp
        self.assertFalse(out["svPwned"] or out["gvPwned"])
        self.assertLessEqual(out["svWide"], 0)
        self.assertIn(sv, out["refl"])
        self.assertIn("long long", out["refl"])
        self.assertIn("1 câu tự giải thích sau khi sửa được bài 100% số cặp đã sửa được (1/1)", out["tiles"])
        self.assertIn("long long", out["dialog"])

    @unittest.skipUnless(shutil.which("g++"), "cần g++")
    def test_watch_values_on_the_try_tab(self):
        """Lượt chấm thật lưu sẵn (code in thừa giá trị đầu tiên); /api/watch biên dịch và chạy bằng g++ của máy."""
        from unittest import mock

        from src import auth, runstore

        sv = "wsv@student.tdmu.edu.vn"
        code = ('#include <bits/stdc++.h>\nusing namespace std;\nint main(){int n;cin>>n;long long s=0;\n'
                'for(int i=0;i<n;i++){int x;cin>>x;s+=x;\nif(i==0){cout<<x<<" ";}\n}\ncout<<s;}\n')
        # Lịch sử chỉ mở lại kết quả với đề trong kho đề: bài nộp gắn gói dem_o_tuong, code là của bài khác cũng được
        result = {"run_id": "w-run-1", "problem": "Đếm ô tường", "package": "dem_o_tuong", "answer_gate": {"unlocked": True},
                  "withheld": False,
                  "oracle": {"verified": False}, "tests": [],
                  "icpc": {"verdict": "WA", "tests_passed": 0, "tests_total": 1, "protocol": [
                      {"id": 1, "name": "test-1", "verdict": "WA", "stdin": "3\n4 5 6", "stdout": "4 15",
                       "expected": "15", "stdin_full": "3\n4 5 6\n", "stdout_full": "4 15", "expected_full": "15"}]},
                  "bugs": [{"input": "3\n4 5 6\n", "kind": "logic_mismatch", "user": "4 15", "brute": "15", "line": 5}],
                  "localization": {"method": "sbfl-ochiai", "line": 3, "tie_size": 5, "tied_lines": [3, 4, 5, 6, 7],
                                   "failed_total": 9, "passed_total": 0, "flat": True,
                                   "ranking_full": [[3, 1], [4, 1], [5, 1], [6, 1], [7, 1]],
                                   "spectrum": [[3, 9, 0], [4, 9, 0], [5, 9, 0], [6, 9, 0], [7, 9, 0]], "ranking": [],
                                   "output_check": {"tests": 9, "extra": 9, "missing": 0, "same_count": False,
                                                    "suspects": [{"line": 5, "code": "if(i==0)", "k": 1, "matched": 9}]}}}
        env = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "",
               "TURSO_DATABASE_URL": "", "DOANTN_TRUST_TDMU_EMAIL": "1"}
        with mock.patch.dict(os.environ, env):
            auth.register(sv, "12345678")
            sid = auth.save_submission(sv, problem="Đếm ô tường", package="dem_o_tuong", code=code, verdict="WA",
                                       summary={"run_id": "w-run-1", "error": "sai_ket_qua"})
            entry = {"result": result, "source": code, "language": "cpp", "oracle_code": None, "oracle_runtime": None,
                     "oracle_verified": False, "constraints_yaml": "", "title": "Đếm ô tường", "checker": None,
                     "statement": "", "samples": []}
            self.assertTrue(runstore.save("w-run-1", sv, entry))
            runstore.set_state("w-run-1", {"revealed": True, "sid": sid})
        r = subprocess.run([NODE, str(self.watch), self.base, str(sid)], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=240)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["prefilled"], "5")  # dòng output_check chỉ ra
        first = out["first"]
        self.assertEqual(first["input"], "3\n4 5 6\n")  # ô Input trống: dùng phản ví dụ
        self.assertEqual(first["head"], "Dòng 5 · 3 lần")
        self.assertEqual(first["cols"], ["Lần", "i", "x"])
        self.assertEqual(first["rows"], [["1", "0", "4"], ["2", "1", "5"], ["3", "2", "6"]])
        self.assertEqual(first["changed"], ["1", "5", "2", "6"])  # ô khác lần trước
        self.assertIn("trước khi dòng đó chạy", first["where"])
        self.assertIn("Còn 19/20", first["left"])  # chung quỹ lượt với Chạy
        self.assertIn("5", out["watchButtons"])  # dòng output chỉ ra có nút Xem giá trị
        self.assertEqual(out["jumped"], {"line": "5", "tab": "try"})  # đang ở dòng 4: nút đổi sang 5, mở tab Thử input
        self.assertEqual(out["second"]["cols"], ["Lần", "s", "i"])
        self.assertEqual(out["second"]["rows"], [["1", "0", "0"], ["2", "4", "1"], ["3", "9", "2"]])
        self.assertIn("mỗi vòng", out["second"]["where"])
        self.assertIn("Dòng 1 không có câu lệnh", out["err"])  # dòng #include
        self.assertIn("Không xem được", out["refused"])
        self.assertIn("Còn 18/20", out["left"])  # lượt lỗi không tính
        self.assertLessEqual(out["wide"], 0)

    def test_ac_without_llm_tests_is_not_shown_as_settled(self):
        r = subprocess.run([NODE, str(self.needs_llm), self.base], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        f, s = out["first"], out["second"]
        # số đếm như bảng subtask (người dùng: "33/33 test đúng · 53 tự sinh · 32 đã so" khó hiểu)
        self.assertEqual((f["title"], f["tone"], f["compare"]), ("Đúng cả 36 test có đáp án", "info", True))
        self.assertIn("Chưa chạy test do LLM sinh", f["sub"])
        self.assertIn("23 test chưa có đáp án để so", f["sub"])
        self.assertEqual(f["stats"][:3], ["36/36test đúng", "59test đã chạy", "23chưa so được"])
        self.assertTrue(f["dupHidden"])  # khung nhắc đã có nút Sinh test khó (LLM): không thêm nút thứ hai
        self.assertIn("Lời giải tham chiếu chỉ mở sau bước này", f["box"])
        self.assertEqual(out["llm"], [False, True])  # nút trong thẻ kết luận chấm lại với test LLM
        self.assertEqual((s["title"], s["tone"], s["compare"]), ("Đúng cả 36 test có đáp án", "success", False))
        self.assertLessEqual(out["wide"], 0)


    def test_privacy_page_consent_and_delete(self):
        from unittest import mock

        from src import auth

        env = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "",
               "TURSO_DATABASE_URL": "", "DOANTN_TRUST_TDMU_EMAIL": "1"}
        with mock.patch.dict(os.environ, env):
            auth.register("cu@student.tdmu.edu.vn", "12345678")  # tài khoản tạo trước khi có chính sách
        r = subprocess.run([NODE, str(self.privacy), self.base], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        self.assertEqual((out["anon"]["dialog"], out["anon"]["login"], out["anon"]["mine"]), (False, True, False))
        for part in ("365 ngày", "90 ngày", "7 ngày", "Giảng viên của lớp", "Không gửi", "Nơi lưu dữ liệu",
                     "trên chính máy chủ này (SQLite)", "Phiên bản ngày 03/12/2026"):
            self.assertIn(part, out["anon"]["text"])
        self.assertTrue(out["consentShown"])
        self.assertIn("đánh dấu đồng ý", out["noTick"])
        self.assertFalse(out["barAfterRegister"])  # đăng ký có đánh dấu: không nhắc lại
        self.assertIn("Dữ liệu của bạn", out["bar"])
        self.assertFalse(out["barAfterOk"])
        self.assertTrue(out["priv"])
        self.assertEqual(out["exp"], 404)  # bỏ tự tải dữ liệu và tự xóa tài khoản (người dùng yêu cầu)
        self.assertNotIn("Xóa tài khoản", out["mineText"])
        self.assertNotIn("Tải dữ liệu", out["mineText"])
        self.assertEqual(out["me"], "pv@student.tdmu.edu.vn")
        self.assertLessEqual(max(out["anonWide"], out["mineWide"]), 0)


if __name__ == "__main__":
    unittest.main()
