/* Tính năng 'history' — lịch sử nộp bài trong trình duyệt (localStorage 'doantn.history.v1').
   Cấu trúc: {problemKey: {title, attempts:[{run_id, at, verdict, passed, total, kind, sanitizer_kind, suspect_lines,
   source (≤ 20 KB, null nếu dài hơn), language, predicted_correct, hint_levels}]}} — tối đa 30 lần mỗi bài.
   Hiển thị: dòng thời gian các lần nộp, "So sánh với lần trước" (diff theo dòng bằng LCS nhỏ, không thư viện) kèm nhận xét
   chỗ sửa có chạm vùng nghi ngờ lần trước không, "Sổ lỗi" đếm theo loại lỗi qua mọi bài, "Xóa lịch sử".
   Mọi truy cập localStorage nằm trong try/catch; bị chặn lưu trữ thì lịch sử chỉ sống trong bộ nhớ tới khi tải lại trang.
   Đã đăng nhập thì "Sổ lỗi" lấy từ máy chủ (GET /api/errorbook, src/learning.py): mọi bài đã nộp trên mọi máy, theo nhóm
   lỗi, kèm câu tự giải thích viết sau khi sửa được bài. */
(function () {
  'use strict';

  const KEY = 'doantn.history.v1';
  const MAX_ATTEMPTS = 30;
  const MAX_SOURCE_BYTES = 20 * 1024;
  const MAX_LCS_CELLS = 4e6;
  const CONTEXT = 2;
  const esc = (s) => Tram.escapeHtml(s);

  const VERDICT_VI = {
    AC: 'Đúng', 'AC?': 'Chưa đủ test để kết luận', WA: 'Sai kết quả', RE: 'Lỗi khi chạy', TLE: 'Quá thời gian',
    MLE: 'Vượt giới hạn bộ nhớ', CE: 'Lỗi biên dịch', JE: 'Chưa có kết quả đúng để so'
  };
  const ERROR_CODES = ['WA', 'RE', 'TLE', 'MLE', 'CE'];

  let storageOk = true;   // false khi trình duyệt chặn localStorage
  let saveFailed = false; // true khi ghi thất bại (hết dung lượng…)
  let DB = load();
  let cur = null;         // {key, run_id}
  let selected = -1;      // chỉ số lần nộp đang xem
  let confirming = false;
  let notice = '';
  let book = null;        // Sổ lỗi theo tài khoản (đăng nhập); null → sổ lỗi đếm trong trình duyệt này
  // Đăng nhập: các lần nộp bài đang mở lấy từ máy chủ (GET /api/submissions), gom theo cùng khóa với Sổ lỗi (mã đề
  // trong kho, không có thì tên đề), để "Lịch sử nộp", Sổ lỗi và hộp Lịch sử đếm như nhau (báo cáo 04/12, N1). Bản
  // trong trình duyệt chỉ bổ sung chi tiết (code, dòng nghi ngờ, dự đoán) cho lần nộp cùng mã. null → dùng bản trình duyệt.
  let server = null;      // {key, title, attempts}

  /* ---------------- lưu trữ ---------------- */

  function load() {
    let raw = null;
    try { raw = window.localStorage.getItem(KEY); } catch (e) { storageOk = false; return {}; }
    if (!raw) return {};
    try {
      const d = JSON.parse(raw);
      if (!d || typeof d !== 'object' || Array.isArray(d)) return {};
      Object.keys(d).forEach((k) => {
        const p = d[k];
        if (!p || typeof p !== 'object' || !Array.isArray(p.attempts)) delete d[k];
        else p.attempts = p.attempts.filter((a) => a && typeof a === 'object');
      });
      return d;
    } catch (e) {
      return {};
    }
  }

  function trySet(value) {
    try { window.localStorage.setItem(KEY, value); return true; } catch (e) { return false; }
  }

  function save() {
    if (!storageOk) return;
    if (trySet(JSON.stringify(DB))) { saveFailed = false; return; }
    // Hết dung lượng: bỏ mã nguồn của các lần cũ (giữ 2 lần gần nhất mỗi bài) rồi thử lại.
    Object.values(DB).forEach((p) => p.attempts.forEach((a, i) => {
      if (i < p.attempts.length - 2) a.source = null;
    }));
    saveFailed = !trySet(JSON.stringify(DB));
  }

  function clearAll() {
    DB = {};
    if (!storageOk) return;
    try { window.localStorage.removeItem(KEY); } catch (e) { saveFailed = true; }
  }

  /* ---------------- ghi một lần nộp ---------------- */

  function oracleStatus(r) {
    const o = r.oracle;
    if (!o) return 'none';
    return o.status || (o.verified ? 'verified' : 'unverified');
  }

  function verdictOf(r) {
    const b0 = (r.bugs || [])[0];
    const icpc = r.icpc || {};
    if (r.compile_error || icpc.verdict === 'CE' || (b0 && b0.kind === 'compile_error') || (r.scorecard && r.scorecard.verdict === 'CE')) return 'CE';
    if (b0) {
      const k = b0.kind;
      if (k === 'logic_mismatch') return 'WA';
      if (k === 'tle') return 'TLE';
      if (k === 'mle' || k === 'memory_limit') return 'MLE';
      if (k === 'no_expected') return 'JE';
      return 'RE';
    }
    if (oracleStatus(r) !== 'verified') return 'JE';
    if (r.confidence && r.confidence.enough === false) return 'AC?';
    return 'AC';
  }

  function suspectLines(r) {
    const out = new Set();
    const loc = r.localization;
    if (loc && typeof loc === 'object') {
      const tied = Array.isArray(loc.tied_lines) ? loc.tied_lines : [];
      if (tied.length && (loc.tie_size || tied.length) > 1) tied.forEach((n) => out.add(n));
      else if (loc.line != null) out.add(loc.line);
    }
    if (r.tle_profile && r.tle_profile.line != null) out.add(r.tle_profile.line);
    return [...out].map(Number).filter((n) => Number.isInteger(n) && n > 0).slice(0, 20);
  }

  function byteLen(s) {
    try { return new TextEncoder().encode(s).length; } catch (e) { return s.length * 3; }
  }

  function record(ctx) {
    const r = ctx.result || {};
    const key = ctx.problemKey || Tram.problemKey() || 'khong-ro';
    const b0 = (r.bugs || [])[0] || {};
    const san = (b0.sanitizer && typeof b0.sanitizer === 'object') ? b0.sanitizer : (r.localization && r.localization.sanitizer);
    const icpc = r.icpc || {};
    // đếm như thẻ kết quả và Lịch sử trên máy chủ (L02): theo bảng subtask khi có, không thì theo icpc
    const tc = (window.Tram && window.Tram.testCounts) ? window.Tram.testCounts(r) : null;
    const src = String(ctx.source || '');
    if (ctx.replay) {  // mở lại lượt chấm cũ: không phải lần nộp mới
      const list = (DB[key] && DB[key].attempts) || [];
      cur = { key, run_id: ctx.run_id || '', sid: ctx.submission_id || null };
      selected = list.findIndex((a) => a.run_id === cur.run_id);
      return;
    }
    const attempt = {
      run_id: ctx.run_id || '',
      sid: ctx.submission_id || null,
      at: new Date().toISOString(),
      verdict: verdictOf(r),
      passed: tc ? tc.ok : (Number.isFinite(icpc.tests_passed) ? icpc.tests_passed : null),
      total: tc ? tc.checked : (Number.isFinite(icpc.tests_total) ? icpc.tests_total : null),
      kind: b0.kind || null,
      sanitizer_kind: (san && typeof san === 'object' && san.kind) || null,
      suspect_lines: suspectLines(r),
      source: byteLen(src) <= MAX_SOURCE_BYTES ? src : null,
      language: ctx.language || 'cpp',
      predicted_correct: null,
      hint_levels: []
    };
    const title = (Tram.state.problem && Tram.state.problem.title) || r.problem || key;
    const p = DB[key] && Array.isArray(DB[key].attempts) ? DB[key] : (DB[key] = { title, attempts: [] });
    p.title = title;
    p.attempts.push(attempt);
    if (p.attempts.length > MAX_ATTEMPTS) p.attempts.splice(0, p.attempts.length - MAX_ATTEMPTS);
    save();
    cur = { key, run_id: attempt.run_id, sid: attempt.sid };
    selected = p.attempts.length - 1;
  }

  /** Khóa bài như máy chủ (src/learning.py _pairs): mã đề trong kho, không có thì tên đề lưu cùng bài nộp. */
  function serverKey(prob) {
    if (!prob) return '';
    return prob.package_id || String(prob.title || '').slice(0, 120) || 'Live';
  }

  async function loadServer() {
    const prob = Tram.state.problem;
    if (!loggedIn() || !prob) { server = null; return; }
    const key = serverKey(prob);
    let rows;
    try {
      rows = ((await Tram.api('/api/submissions')).submissions || []).filter((s) => (s.package || s.problem) === key);
    } catch (e) {
      server = null;  // máy chủ lỗi: vẫn còn bản trong trình duyệt
      refreshIfShown();
      return;
    }
    const local = new Map();
    Object.values(DB).forEach((p) => p.attempts.forEach((a) => { if (a.sid) local.set(a.sid, a); }));
    const attempts = rows.reverse().map((s) => ({
      ...(local.get(s.id) || {}), sid: s.id, at: new Date(s.ts * 1000).toISOString(), verdict: s.verdict || '?',
      passed: s.passed, total: s.total, language: s.language
    }));
    server = { key, title: prob.title || key, attempts };
    const i = attempts.findIndex((a) => cur && ((cur.sid && a.sid === cur.sid) || (cur.run_id && a.run_id === cur.run_id)));
    selected = i >= 0 ? i : attempts.length - 1;
    refreshIfShown();
  }

  /** Code của một lần nộp chưa có trong trình duyệt (nộp ở máy khác): lấy từ máy chủ để so với lần trước. */
  const fetching = new Set();
  function fetchSource(a) {
    if (!a || a.source != null || !a.sid || fetching.has(a.sid)) return;
    fetching.add(a.sid);
    Tram.api(`/api/submission?id=${encodeURIComponent(a.sid)}`)
      .then((d) => { a.source = (d.submission && d.submission.code) || ''; })
      .catch(() => { a.source_missing = true; })
      .finally(() => { fetching.delete(a.sid); refreshIfShown(); });
  }

  function attemptFor(payload) {
    const id = (payload && payload.run_id) || (Tram.state.lastRun && Tram.state.lastRun.run_id);
    if (!cur || !id || !DB[cur.key]) return null;
    return DB[cur.key].attempts.find((a) => a.run_id === id) || null;
  }

  /* ---------------- diff theo dòng (LCS) ---------------- */

  function splitLines(s) {
    return String(s || '').replace(/\r\n?/g, '\n').replace(/\n$/, '').split('\n').map((l) => l.replace(/\s+$/, ''));
  }

  /** → [{t:' '|'-'|'+', o, n, text}] hoặc null nếu quá lớn. o/n: số dòng cũ/mới (1-based). */
  function diffLines(a, b) {
    let p = 0;
    while (p < a.length && p < b.length && a[p] === b[p]) p++;
    let s = 0;
    while (s < a.length - p && s < b.length - p && a[a.length - 1 - s] === b[b.length - 1 - s]) s++;
    const A = a.slice(p, a.length - s), B = b.slice(p, b.length - s);
    const n = A.length, m = B.length;
    if ((n + 1) * (m + 1) > MAX_LCS_CELLS) return null;
    const W = m + 1;
    const L = new Uint32Array((n + 1) * W);
    for (let i = n - 1; i >= 0; i--) {
      for (let j = m - 1; j >= 0; j--) {
        L[i * W + j] = A[i] === B[j] ? L[(i + 1) * W + j + 1] + 1 : Math.max(L[(i + 1) * W + j], L[i * W + j + 1]);
      }
    }
    const out = [];
    for (let k = 0; k < p; k++) out.push({ t: ' ', o: k + 1, n: k + 1, text: a[k] });
    let i = 0, j = 0;
    while (i < n || j < m) {
      if (i < n && j < m && A[i] === B[j]) { out.push({ t: ' ', o: p + i + 1, n: p + j + 1, text: A[i] }); i++; j++; }
      else if (j < m && (i >= n || L[i * W + j + 1] >= L[(i + 1) * W + j])) { out.push({ t: '+', n: p + j + 1, text: B[j] }); j++; }
      else { out.push({ t: '-', o: p + i + 1, text: A[i] }); i++; }
    }
    for (let k = 0; k < s; k++) out.push({ t: ' ', o: a.length - s + k + 1, n: b.length - s + k + 1, text: a[a.length - s + k] });
    return out;
  }

  /** Dòng cũ bị sửa: dòng bị xóa/thay + dòng cũ kề chỗ chèn. */
  function touchedOld(ops, oldLen) {
    const exact = new Set(), near = new Set();
    let lastOld = 0;
    ops.forEach((op) => {
      if (op.t === '-') { exact.add(op.o); lastOld = op.o; }
      else if (op.t === ' ') lastOld = op.o;
      else {
        if (lastOld >= 1) near.add(lastOld);
        if (lastOld + 1 <= oldLen) near.add(lastOld + 1);
      }
    });
    return { exact, near };
  }

  /* ---------------- hiển thị ---------------- */

  function fmtWhen(iso) {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '';
    const t = d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
    const today = new Date().toDateString() === d.toDateString();
    return today ? t : `${t} ${d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' })}`;
  }

  const isBad = (v) => ERROR_CODES.includes(v);
  const icon = (v) => (v === 'AC' ? '✓' : isBad(v) ? '✗' : '!');
  const lineList = (arr) => arr.slice(0, 8).join(', ') + (arr.length > 8 ? '…' : '');

  const isCurrent = (a) => !!(cur && ((cur.run_id && a.run_id === cur.run_id) || (cur.sid && a.sid === cur.sid)));

  function timelineHtml(p) {
    const items = p.attempts.map((a, i) => {
      const v = String(a.verdict || '?');
      const isCur = isCurrent(a);
      return `<li><button type="button" class="chip f-history-chip tone-${isBad(v) ? 'bad' : v === 'AC' ? 'ok' : 'warn'}" data-hist-idx="${i}" aria-pressed="${i === selected}">` +
        `<span>Lần ${i + 1}</span><span class="f-history-v"><span aria-hidden="true">${icon(v)} </span>${esc(v)}</span>` +
        `<span class="f-history-when">${esc(fmtWhen(a.at))}</span>${isCur ? '<span class="f-history-cur">· hiện tại</span>' : ''}</button></li>`;
    }).join('');
    return `<ol class="f-history-timeline" aria-label="Các lần nộp bài này, cũ nhất trước">${items}</ol>`;
  }

  function detailHtml(a) {
    const v = String(a.verdict || '?');
    const tests = a.passed != null && a.total != null ? ` — qua ${esc(a.passed)}/${esc(a.total)} test` : '';
    const san = a.sanitizer_kind ? ` (${Tram.term(a.sanitizer_kind, a.sanitizer_kind)})` : '';
    const sus = Array.isArray(a.suspect_lines) && a.suspect_lines.length ? `dòng ${esc(lineList(a.suspect_lines))}` : 'không có';
    const pred = a.predicted_correct === true ? 'đúng' : a.predicted_correct === false ? 'chưa đúng'
      : a.predicted_skipped ? 'đã bỏ qua' : 'chưa đoán';
    const lv = Array.isArray(a.hint_levels) ? a.hint_levels : [];
    const hints = lv.length ? `bậc ${esc(lv.filter((n) => n <= 4).join(', ') || '—')}${lv.includes(5) ? ' · đã mở lời giải' : ''}` : 'chưa dùng';
    return `<dl class="kv f-history-detail">
      <dt>Kết quả</dt><dd>${Tram.term(v, v)} ${esc(VERDICT_VI[v] || '')}${san}${tests}</dd>
      <dt>Dòng nghi ngờ</dt><dd>${sus}</dd>
      <dt>Dự đoán output</dt><dd>${pred}</dd>
      <dt>Gợi ý đã mở</dt><dd>${hints}</dd>
      <dt>Ngôn ngữ</dt><dd>${Tram.langName(a.language)}</dd>
    </dl>`;
  }

  function diffListHtml(ops) {
    const keep = new Array(ops.length).fill(false);
    ops.forEach((op, i) => {
      if (op.t === ' ') return;
      for (let k = Math.max(0, i - CONTEXT); k <= Math.min(ops.length - 1, i + CONTEXT); k++) keep[k] = true;
    });
    let html = '', gap = 0, shown = 0;
    const flushGap = () => { if (gap) html += `<div class="f-history-gap">… ${gap} dòng không đổi</div>`; gap = 0; };
    for (let i = 0; i < ops.length; i++) {
      if (!keep[i]) { gap++; continue; }
      if (shown >= 200) { gap += ops.length - i; break; }
      flushGap();
      const op = ops[i];
      const cls = op.t === '+' ? 'is-add' : op.t === '-' ? 'is-del' : '';
      const sr = op.t === '+' ? 'thêm: ' : op.t === '-' ? 'xóa: ' : '';
      html += `<div class="f-history-dl ${cls}"><span class="f-history-ln" aria-hidden="true">${op.o || ''}</span>` +
        `<span class="f-history-ln" aria-hidden="true">${op.n || ''}</span>` +
        `<span class="f-history-sign" aria-hidden="true">${op.t === ' ' ? '' : op.t === '-' ? '−' : '+'}</span>` +
        `<span class="f-history-txt">${sr ? `<span class="visually-hidden">${sr}</span>` : ''}${esc(op.text) || ' '}</span></div>`;
      shown++;
    }
    flushGap();
    return html;
  }

  function compareHtml(p, idx) {
    const prev = p.attempts[idx - 1], now = p.attempts[idx];
    const head = `Lần ${idx}: ${esc(prev.verdict)} → lần ${idx + 1}: ${esc(now.verdict)}`;
    if ((prev.source == null && !prev.source_missing && prev.sid) || (now.source == null && !now.source_missing && now.sid)) {
      fetchSource(prev);
      fetchSource(now);
      return `<p class="small">${head} · <span class="muted">đang lấy code để so…</span></p>`;
    }
    if (prev.source == null || now.source == null) {
      return `<p class="small">${head} · <span class="muted" title="Một trong hai lần dài hơn 20 KB hoặc mã nguồn cũ đã bị bỏ">không so được code</span></p>`;
    }
    const a = splitLines(prev.source), b = splitLines(now.source);
    const ops = diffLines(a, b);
    if (!ops) return `<p class="small">${head} · <span class="muted">code quá dài để so</span></p>`;
    const add = ops.filter((o) => o.t === '+').length, del = ops.filter((o) => o.t === '-').length;
    if (!add && !del) {
      return `<p class="small">${head} · code giống hệt lần trước</p>`;
    }
    const sus = Array.isArray(prev.suspect_lines) ? prev.suspect_lines : [];
    const t = touchedOld(ops, a.length);
    let note = '';
    if (sus.length) {
      const hit = sus.filter((n) => t.exact.has(n));
      const nearHit = sus.filter((n) => !t.exact.has(n) && t.near.has(n));
      const tip = `title="Vùng nghi ngờ lần trước: dòng ${esc(lineList(sus))} (đánh số theo code cũ)"`;
      // "Đã sửa" chỉ khi lượt này tốt hơn: AC, hoặc đúng thêm test trên cùng bộ test (báo cáo 04/12, N4)
      const better = now.verdict === 'AC' || (now.total != null && now.total === prev.total && now.passed > prev.passed);
      const verb = better ? 'Đã sửa' : 'Đã thay đổi';
      if (hit.length) note = `<p class="small f-history-note${better ? ' is-ok' : ''}" ${tip}>${better ? '✓ ' : ''}${verb} dòng ${esc(lineList(hit))}, trong vùng nghi ngờ lần trước</p>`;
      else if (nearHit.length) note = `<p class="small f-history-note" ${tip}>${verb} sát vùng nghi ngờ lần trước (dòng ${esc(lineList(nearHit))})</p>`;
      else note = `<p class="small f-history-note is-warn" ${tip}>! Chỗ sửa không chạm vùng nghi ngờ lần trước (dòng ${esc(lineList(sus))})</p>`;
    }
    const isLatest = idx === p.attempts.length - 1;
    return `<p class="small">${head} · <span class="f-history-stat">+${add} −${del} dòng</span></p>
      ${note}
      <details class="f-history-diffbox"${isLatest ? ' open' : ''}>
        <summary>Thay đổi</summary>
        <div class="code-block f-history-diff" tabindex="0" role="region" aria-label="Thay đổi từ lần ${idx} sang lần ${idx + 1}"
             title="Cột trái: số dòng lần ${idx}; cột giữa: số dòng lần ${idx + 1}; − dòng xóa, + dòng thêm">${diffListHtml(ops)}</div>
      </details>`;
  }

  function logbookHtml() {
    const rows = new Map();
    let problems = 0, attempts = 0;
    Object.keys(DB).forEach((key) => {
      const p = DB[key];
      problems++;
      p.attempts.forEach((a) => {
        attempts++;
        const v = String(a.verdict || '');
        if (!isBad(v)) return;
        const sk = v === 'RE' && a.sanitizer_kind ? String(a.sanitizer_kind) : '';
        const id = `${v}|${sk}`;
        const row = rows.get(id) || { v, sk, count: 0, keys: new Set() };
        row.count++;
        row.keys.add(key);
        rows.set(id, row);
      });
    });
    if (attempts < 2) return '';   // một lần nộp: sổ lỗi chỉ lặp lại kết quả đang hiện
    const list = [...rows.values()].sort((x, y) => y.count - x.count || ERROR_CODES.indexOf(x.v) - ERROR_CODES.indexOf(y.v));
    const body = list.length
      ? `<div class="table-scroll" tabindex="0" role="region" aria-label="Sổ lỗi"><table class="table f-history-log">
          <caption class="visually-hidden">Số lần gặp từng loại lỗi trên mọi bài đã lưu</caption>
          <thead><tr><th scope="col">Loại lỗi</th><th scope="col">Số lần</th><th scope="col">Số bài</th></tr></thead>
          <tbody>${list.map((r) => `<tr><th scope="row">${Tram.term(r.v, r.v)} ${esc(VERDICT_VI[r.v] || '')}${r.sk ? ` · ${Tram.term(r.sk, r.sk)}` : ''}</th>` +
            `<td>${r.count}</td><td>${r.keys.size}</td></tr>`).join('')}</tbody></table></div>`
      : '<p class="small muted">Chưa có lỗi nào</p>';
    return `<h4 title="Mọi bài đã lưu trong trình duyệt này">Sổ lỗi <span class="muted small">· ${problems} bài, ${attempts} lần nộp</span></h4>${body}`;
  }

  function loggedIn() {
    const st = window.DoanAuth && window.DoanAuth.state;
    return !!(st && st.auth && st.user);
  }

  async function loadBook() {
    if (!loggedIn()) { book = null; return; }
    try {
      const d = await Tram.api('/api/errorbook');
      book = d.auth ? d : null;
    } catch (e) {
      book = null; // máy chủ lỗi: vẫn còn sổ lỗi của trình duyệt
    }
    refreshIfShown();
  }

  function bookHtml(b) {
    const head = `<h4 title="Mọi bài bạn đã nộp khi đăng nhập, trên mọi máy">Sổ lỗi của bạn <span class="muted small">· ` +
      `${b.trouble} bài từng sai, sửa được ${b.fixed}, ${b.reflected} câu tự giải thích</span></h4>`;
    if (!b.groups.length) return `${head}<p class="small muted">Chưa có bài nào từng sai.</p>`;
    const groups = b.groups.map((g, i) => {
      const fixed = g.problems.filter((x) => x.fixed).length;
      const items = g.problems.map((x) => `<li><strong>${esc(x.title)}</strong> · ` +
        `${x.fixed ? `AC sau ${x.tries} lần nộp` : `chưa AC, ${x.tries} lần nộp`}` +
        (x.reflection ? `<br><q class="f-book-q">${esc(x.reflection)}</q>`
          : x.fixed ? '<br><span class="muted small">Chưa ghi lại lần trước sai vì đâu.</span>' : '') + '</li>').join('');
      return `<details class="f-book-group"${i === 0 ? ' open' : ''}><summary><strong>${esc(g.label)}</strong> · ` +
        `${g.problems.length} bài, sửa được ${fixed}</summary>${g.tip ? `<p class="hint">${esc(g.tip)}</p>` : ''}` +
        `<ul class="f-book-list">${items}</ul></details>`;
    }).join('');
    return `${head}<div class="f-book">${groups}</div>`;
  }

  function clearHtml() {
    if (!Object.keys(DB).length) return '';
    if (!confirming) {
      // đăng nhập: các lần nộp trên máy chủ vẫn còn, nút chỉ xóa bản lưu trong trình duyệt này (N1)
      return `<div class="action-row f-history-actions"><button type="button" class="btn btn-sm" data-hist-clear>${server ? 'Xóa bản lưu trong trình duyệt' : 'Xóa lịch sử'}</button></div>`;
    }
    let n = 0;
    Object.values(DB).forEach((p) => { n += p.attempts.length; });
    return `<div class="callout callout-warning f-history-confirm" role="group" aria-labelledby="f-history-confirm-q">
      <p id="f-history-confirm-q" class="small">Xóa ${n} lần nộp (${Object.keys(DB).length} bài)? Không hoàn tác được.</p>
      <div class="callout-actions">
        <button type="button" class="btn btn-sm f-history-danger" data-hist-clear-yes>Xóa hẳn</button>
        <button type="button" class="btn btn-sm" data-hist-clear-no>Giữ lại</button>
      </div>
    </div>`;
  }

  function render() {
    const slot = Tram.slot('history');
    if (!slot) return;
    let html = '';
    if (!storageOk || saveFailed) {
      html += '<p class="callout callout-warning small">Trình duyệt chặn lưu — lịch sử mất khi tải lại trang.</p>';
    }
    if (notice) html += `<p class="callout callout-info small">${esc(notice)}</p>`;
    const p = server || (cur && DB[cur.key]);
    if (p && p.attempts.length) {
      if (selected < 0 || selected >= p.attempts.length) selected = p.attempts.length - 1;
      html += timelineHtml(p);
      const sel = p.attempts[selected];
      // Lần đang hiện trên trang thì không lặp lại chi tiết; lần đầu tiên thì không có gì để so
      if (!isCurrent(sel)) html += `<div class="f-history-sel"><h4>Lần ${selected + 1}</h4>${detailHtml(sel)}</div>`;
      if (selected >= 1) html += `<h4>So với lần trước</h4>${compareHtml(p, selected)}`;
    } else if (!notice) {
      html += '<p class="muted small">Chưa có lần nộp</p>';
    }
    html += book ? bookHtml(book) : logbookHtml();
    html += clearHtml();
    slot.innerHTML = `<div class="f-history">${html}</div>`;
  }

  function focusIn(sel) {
    const slot = Tram.slot('history');
    const el = slot && slot.querySelector(sel);
    if (el) el.focus();
  }

  function onClick(e) {
    const t = e.target;
    const chip = t.closest('[data-hist-idx]');
    if (chip) {
      selected = Number(chip.dataset.histIdx);
      render();
      focusIn(`[data-hist-idx="${selected}"]`);
      return;
    }
    if (t.closest('[data-hist-clear]')) { confirming = true; render(); focusIn('[data-hist-clear-no]'); return; }
    if (t.closest('[data-hist-clear-no]')) { confirming = false; render(); focusIn('[data-hist-clear]'); return; }
    if (t.closest('[data-hist-clear-yes]')) {
      confirming = false;
      clearAll();
      selected = -1;
      notice = 'Đã xóa lịch sử nộp bài.';
      render();
      Tram.announce(notice);
      const slot = Tram.slot('history');
      const first = slot && slot.querySelector('.f-history .callout-info');
      if (first) { first.setAttribute('tabindex', '-1'); first.focus(); }
    }
  }

  function refreshIfShown() {
    const slot = Tram.slot('history');
    if (slot && slot.firstElementChild && !confirming) render();
  }

  Tram.on('prediction', (payload) => {
    const a = attemptFor(payload);
    if (!a) return;
    const c = payload && payload.correct;
    a.predicted_correct = typeof c === 'boolean' ? c : null;
    a.predicted_skipped = typeof c !== 'boolean';
    save();
    refreshIfShown();
  });

  Tram.on('hint-used', (payload) => {
    const a = attemptFor(payload);
    const lv = Number(payload && payload.level);
    if (!a || !Number.isFinite(lv)) return;
    if (!Array.isArray(a.hint_levels)) a.hint_levels = [];
    if (!a.hint_levels.includes(lv)) a.hint_levels.push(lv);
    a.hint_levels.sort((x, y) => x - y);
    save();
    refreshIfShown();
  });

  Tram.on('reflected', loadBook);

  Tram.register('history', {
    onResult(ctx) {
      const slot = Tram.slot('history');
      if (!slot) return;
      if (!slot.dataset.histBound) {
        slot.addEventListener('click', onClick);
        slot.dataset.histBound = '1';
      }
      confirming = false;
      notice = '';
      record(ctx);
      server = null;
      render();
      loadBook();
      loadServer();
    },
    onReset() {
      confirming = false;
    }
  });
})();
