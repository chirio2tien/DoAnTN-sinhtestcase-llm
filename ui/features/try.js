/* Tính năng 'try' — người học tự nghĩ input, chạy code ĐÃ NỘP qua POST /api/try.
   Kết quả đúng chỉ hiện khi người học ghi dự đoán trước và hệ thống có lời giải đã kiểm chứng (máy chủ quyết định).
   Lỗi hiện ngay dưới nút Chạy: 400 (input sai ràng buộc…), 404 (hết phiên), 409 (máy bận), 429 (hết lượt thử).
   Phần "Xem giá trị biến" (POST /api/watch, src/watch.py): chạy code đã nộp trên cùng ô Input, ghi giá trị vài biến mỗi
   lần chương trình tới một dòng; chung quỹ lượt với Chạy. Nút "Xem giá trị" ở tab Dòng nghi ngờ điền sẵn dòng. */
(function () {
  'use strict';

  const esc = (s) => Tram.escapeHtml(s);
  const attr = (s) => Tram.escapeAttr(s);
  const LIMIT = 20;
  const MAX_BYTES = 64 * 1024;
  const VERDICT = {
    AC: { label: 'Khớp kết quả đúng', tone: 'success', icon: '✓' },
    WA: { label: 'Khác kết quả đúng', tone: 'danger', icon: '✗' },
    RE: { label: 'Lỗi khi chạy', tone: 'danger', icon: '✗' },
    TLE: { label: 'Quá thời gian', tone: 'danger', icon: '✗' },
    RUN: { label: 'Đã chạy, chưa so', tone: 'info', icon: '•' }
  };

  const triesLeft = Object.create(null); // problemKey → số lượt còn lại (máy chủ đếm theo tên bài, chung mọi lượt nộp)
  let S = null;

  function norm(s) { return String(s ?? '').trim().split(/\s+/).filter(Boolean).join(' '); }
  function str(v) { return v == null || v === 'None' ? '' : String(v); }
  function bytes(s) { return new TextEncoder().encode(s).length; }
  function q(sel) { const el = Tram.slot('try'); return el ? el.querySelector(sel) : null; }

  function codeBlock(text, empty) {
    const t = String(text ?? '').replace(/\n+$/, '');
    const long = t.length > 240 || t.split('\n').length > 8 || t.split('\n').some((l) => l.length > 60);
    return `<pre class="code-block f-try-pre"${long ? ' tabindex="0"' : ''}>${t ? esc(t) : `<span class="muted">${esc(empty)}</span>`}</pre>`;
  }

  function badge(ok, yes, no) {
    return ok ? `<span class="badge badge-success"><span aria-hidden="true">✓</span> ${esc(yes)}</span>`
      : `<span class="badge badge-danger"><span aria-hidden="true">✗</span> ${esc(no)}</span>`;
  }

  function preview(s, n = 28) {
    const t = String(s ?? '').replace(/\s+/g, ' ').trim();
    return t.length > n ? `${t.slice(0, n - 1)}…` : t;
  }

  /** Input của phản ví dụ (bản đầy đủ nếu bị cắt trong view), hoặc test chính thức đầu tiên bị sai của DMOJ. */
  function cxSource(r) {
    const b0 = (r.bugs || [])[0];
    if (b0 && str(b0.input)) return { path: 'bugs.0.input', text: str(b0.input) };
    const d = r.dmoj && r.dmoj.first_fail_input;
    return d ? { path: 'dmoj.first_fail_input', text: str(d) } : null;
  }

  function isCompileError(r) {
    const b0 = (r.bugs || [])[0];
    return !!(r.compile_error || (r.icpc && r.icpc.verdict === 'CE') || (b0 && b0.kind === 'compile_error'));
  }

  function oracleReady(r) {
    const g = r.answer_gate || {};
    if (typeof g.solution_available === 'boolean') return g.solution_available;
    const o = r.oracle || {};
    return o.status ? o.status === 'verified' : !!o.verified;
  }

  /* ---------- khung ---------- */

  function render() {
    const el = Tram.slot('try');
    if (!el || !S) return;
    const ready = S.ready;
    const cx = S.cx;
    el.innerHTML = '<div class="f-try">' +
      '<p class="callout callout-warning small f-try-changed" id="f-try-changed" hidden>Đã sửa sau lượt chấm — đang chạy code đã nộp.</p>' +
      '<form id="f-try-form" class="f-try-form" novalidate>' +
      '<div class="field"><div class="f-try-labelrow"><label for="f-try-input">Input</label>' +
      (cx ? '<button type="button" class="btn btn-ghost btn-sm" id="f-try-use-cx">Dùng phản ví dụ</button>' : '') + '</div>' +
      '<textarea id="f-try-input" class="code-input" rows="5" spellcheck="false" autocomplete="off" placeholder="Đúng định dạng input của đề" ' +
      'title="Tối đa 64 KB; mỗi lần chạy tối đa 2 giây"></textarea></div>' +
      `<div class="field"><label for="f-try-pred">${ready ? 'Dự đoán output đúng' : 'Dự đoán output (tùy chọn)'}</label>` +
      '<textarea id="f-try-pred" class="code-input" rows="2" spellcheck="false" autocomplete="off" aria-describedby="f-try-pred-hint"></textarea>' +
      `<p class="hint" id="f-try-pred-hint">${ready ? 'Cần để xem kết quả đúng' : 'Chưa có kết quả đúng để so'}</p></div>` +
      '<div class="f-try-actions"><button type="submit" class="btn btn-primary" id="f-try-run">Chạy</button>' +
      '<span class="small muted" id="f-try-left"></span></div>' +
      '<div id="f-try-err" role="alert" class="f-try-err"></div>' +
      '</form>' +
      '<div id="f-try-out" class="f-try-out" hidden></div>' +
      '<div id="f-try-list" class="f-try-list" hidden></div>' +
      '<section class="f-watch" aria-labelledby="f-watch-h"><h4 class="f-try-head" id="f-watch-h">Xem giá trị biến</h4>' +
      '<p class="hint">Chọn một dòng và vài biến: hệ thống chạy code của bạn trên ô Input ở trên và ghi giá trị mỗi lần ' +
      'chương trình tới dòng đó, trước khi dòng chạy (tối đa 200 lần). Không cần tự chèn cout rồi nộp lại.</p>' +
      '<form id="f-watch-form" class="f-watch-form" novalidate>' +
      '<div class="field f-watch-line"><label for="f-watch-line">Dòng</label>' +
      '<input id="f-watch-line" type="number" min="1" step="1" inputmode="numeric" autocomplete="off"></div>' +
      '<div class="field f-watch-exprs"><label for="f-watch-exprs">Biến (tùy chọn)</label>' +
      '<input id="f-watch-exprs" type="text" maxlength="200" spellcheck="false" autocomplete="off" ' +
      'placeholder="vd: sum, a[i] · trống = tự chọn" aria-describedby="f-watch-hint"></div>' +
      '<button type="submit" class="btn btn-secondary" id="f-watch-run">Xem giá trị</button></form>' +
      '<p class="hint" id="f-watch-hint">Tối đa 4 biến, cách nhau bằng dấu phẩy: tên biến, phần tử a[i], thành viên p.first, ' +
      'v.size(); để trống thì hệ thống chọn các biến có trên dòng. Dòng đầu vòng lặp: ghi mỗi vòng; dòng khai báo hàm: ghi ' +
      'mỗi lần gọi.</p>' +
      '<div id="f-watch-err" role="alert" class="f-try-err"></div>' +
      '<div id="f-watch-out" class="f-watch-out" hidden></div></section>' +
      '</div>';
    q('#f-try-form').addEventListener('submit', onRun);
    const use = q('#f-try-use-cx');
    if (use) use.addEventListener('click', useCounterexample);
    ['#f-try-input', '#f-try-pred'].forEach((sel) => q(sel).addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); q('#f-try-form').requestSubmit(); }
    }));
    q('#f-try-input').addEventListener('input', () => q('#f-try-input').removeAttribute('aria-invalid'));
    q('#f-try-list').addEventListener('click', (e) => {
      const b = e.target.closest('[data-f-try-show]');
      if (b) showTry(Number(b.dataset.fTryShow), true);
    });
    q('#f-watch-form').addEventListener('submit', onWatch);
    if (S.watchLine) q('#f-watch-line').value = String(S.watchLine);
    syncChanged();
    syncLeft();
  }

  function syncChanged() {
    const n = q('#f-try-changed');
    if (n) n.hidden = !(Tram.state.lastRun && Tram.codeChangedSinceRun());
  }

  function syncLeft() {
    const el = q('#f-try-left');
    if (!el || !S) return;
    const left = triesLeft[S.key];
    const run = q('#f-try-run');
    if (left == null) el.textContent = `Tối đa ${LIMIT} lần`;
    else el.textContent = left > 0 ? `Còn ${left}/${LIMIT} lần` : 'Hết lượt thử';
    const off = S.expired || left === 0;
    // aria-disabled thay cho disabled: nút đang có focus mà bị disabled thì focus rơi về <body>
    if (run && !S.busy) run.setAttribute('aria-disabled', off ? 'true' : 'false');
  }

  function setErr(html) {
    const box = q('#f-try-err');
    if (!box) return;
    box.innerHTML = html ? `<div class="callout callout-danger small">${html}</div>` : '';
  }

  /* ---------- Dùng phản ví dụ ---------- */

  async function useCounterexample(ev, quiet) { // quiet: gọi từ Xem giá trị, không chuyển con trỏ sang ô dự đoán
    const btn = q('#f-try-use-cx');
    if (!S || !S.cx || btn.getAttribute('aria-disabled') === 'true') return;
    setErr('');
    let text = S.cx.text;
    const full = Tram.truncated(S.cx.path);
    if (full) {
      if (full > MAX_BYTES) {
        setErr(`Phản ví dụ dài ${esc(full.toLocaleString('vi-VN'))} ký tự, vượt 64 KB — hãy tự thu nhỏ.`);
        return;
      }
      btn.setAttribute('aria-disabled', 'true');
      try {
        const res = await fetch(Tram.fullUrl(S.cx.path));
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        text = await res.text();
      } catch (e) {
        setErr('Không tải được phản ví dụ đầy đủ — nộp lại bài rồi thử.');
        return;
      } finally {
        btn.setAttribute('aria-disabled', 'false');
      }
    }
    if (bytes(text) > MAX_BYTES) {
      setErr('Phản ví dụ vượt 64 KB — hãy tự thu nhỏ.');
      return;
    }
    q('#f-try-input').value = text;
    q('#f-try-input').removeAttribute('aria-invalid');
    if (quiet) return;
    const next = q('#f-try-pred');
    next.focus();
    Tram.announce('Đã chép phản ví dụ vào ô input. Ghi dự đoán rồi bấm Chạy.');
  }

  /* ---------- Chạy ---------- */

  function setBusy(on) {
    S.busy = on;
    const run = q('#f-try-run');
    const form = q('#f-try-form');
    if (form) form.setAttribute('aria-busy', on ? 'true' : 'false');
    if (run) { run.setAttribute('aria-disabled', on ? 'true' : 'false'); run.textContent = on ? 'Đang chạy…' : 'Chạy'; }
    if (!on) syncLeft();
  }

  async function onRun(e) {
    e.preventDefault();
    if (!S || S.busy || q('#f-try-run').getAttribute('aria-disabled') === 'true') return;
    const input = q('#f-try-input').value;
    const predicted = q('#f-try-pred').value;
    setErr('');
    if (!input.trim()) {
      setErr('Nhập input trước.');
      q('#f-try-input').setAttribute('aria-invalid', 'true');
      q('#f-try-input').focus();
      return;
    }
    if (bytes(input) > MAX_BYTES) {
      setErr('Input quá dài: tối đa 64 KB.');
      q('#f-try-input').setAttribute('aria-invalid', 'true');
      q('#f-try-input').focus();
      return;
    }
    const runId = S.run_id;
    setBusy(true);
    Tram.announce('Đang chạy code với input của bạn…');
    let d;
    try {
      d = await Tram.api('/api/try', { run_id: runId, input, predicted });
    } catch (err) {
      if (!S || S.run_id !== runId) return;
      setBusy(false);
      onError(err);
      return;
    }
    if (!S || S.run_id !== runId) return; // đã nộp lượt khác trong lúc chờ
    setBusy(false);
    if (typeof d.tries_left === 'number') triesLeft[S.key] = d.tries_left;
    S.tries.push({ input, predicted, d });
    syncLeft();
    showTry(S.tries.length - 1, true);
    renderList();
    const v = VERDICT[d.verdict] || VERDICT.RUN;
    Tram.announce(`Lần thử ${S.tries.length}: ${v.label}.`);
    // Kết quả đúng của chính phản ví dụ đã hiện ở đây (sau khi người học ghi dự đoán) → mở cổng cho đồng bộ.
    if (d.expected != null && !Tram.state.revealed && S.cx && norm(input) === norm(S.cx.text)) Tram.reveal();
  }

  function onError(err) {
    const st = err.status;
    const msg = err.message || 'Không chạy được.';
    const inp = q('#f-try-input');
    if (st === 429) {
      triesLeft[S.key] = 0;
      setErr(esc(msg));
    } else if (st === 409) {
      setErr('Máy chấm đang bận — thử lại sau vài giây.');
    } else if (st === 404) {
      S.expired = true;
      setErr(`${esc(msg)} — bấm Kiểm tra để nộp lại.`);
    } else if (st === 400 && /ràng buộc/i.test(msg)) {
      setErr(Tram.canTune() ? `${esc(msg)}. <button type="button" class="link-btn" data-open-constraints>Xem ràng buộc</button>` : esc(msg));
      inp.setAttribute('aria-invalid', 'true');
      inp.focus();
    } else if (st === 400 && /input/i.test(msg)) {
      setErr(esc(msg));
      inp.setAttribute('aria-invalid', 'true');
      inp.focus();
    } else {
      setErr(esc(msg));
    }
    syncLeft();
  }

  /* ---------- Kết quả ---------- */

  function showTry(i, focus) {
    const t = S && S.tries[i];
    const box = q('#f-try-out');
    if (!t || !box) return;
    const d = t.d;
    const u = d.user || {};
    const v = VERDICT[d.verdict] || VERDICT.RUN;
    const guess = norm(t.predicted) ? t.predicted : '';
    const hasExp = d.expected != null;
    let expCell;
    if (hasExp) expCell = codeBlock(d.expected, '(không in gì)');
    else if (!d.expected_available) expCell = '<div class="masked">Chưa có kết quả đúng để so</div>';
    else if (!guess) expCell = '<div class="masked">Đoán trước để xem</div>';
    else expCell = `<div class="masked">${esc(d.note || 'Không tính được kết quả đúng cho input này.')}</div>`;

    let predBadge = '';
    if (guess && d.predicted_match != null) predBadge = badge(d.predicted_match, 'đúng', 'sai');
    else if (guess && !hasExp && !u.timed_out) {
      predBadge = norm(guess) === norm(u.stdout)
        ? '<span class="badge badge-info">= trùng output code</span>' : '<span class="badge badge-info">≠ khác output code</span>';
    }
    const meta = [u.timed_out ? 'bị dừng sau 2 giây' : '', u.exit_code != null && u.exit_code !== 0 ? `mã thoát ${u.exit_code}` : ''].filter(Boolean).join(' · ');
    const cell = (title, b, inner) => `<div class="io-cell"><div class="io-cell-head"><h5>${esc(title)}</h5>${b}</div>${inner}</div>`;

    box.innerHTML = `<h4 class="f-try-head" id="f-try-out-h" tabindex="-1">Lần thử ${i + 1} ` +
      `<span class="badge badge-${v.tone}"><span aria-hidden="true">${v.icon}</span> ${esc(v.label)}</span></h4>` +
      `<details class="f-try-input-box"><summary>Input (${esc(t.input.length.toLocaleString('vi-VN'))} ký tự)</summary>${codeBlock(t.input, '(trống)')}</details>` +
      '<div class="io-grid">' +
      cell('Bạn in ra', '', codeBlock(u.stdout, '(không in gì)') + (meta ? `<p class="small muted">${esc(meta)}</p>` : '')) +
      cell('Kết quả đúng', '', expCell) +
      cell('Bạn dự đoán', predBadge, guess ? codeBlock(guess, '') : '<div class="masked">—</div>') +
      '</div>' +
      (str(u.stderr_tail).trim() ? `<details class="f-try-stderr"><summary>stderr</summary>${codeBlock(u.stderr_tail, '')}</details>` : '') +
      (d.note ? `<p class="small muted">${esc(d.note)}</p>` : '');
    box.hidden = false;
    if (focus) box.querySelector('#f-try-out-h').focus({ preventScroll: false });
  }

  function renderList() {
    const box = q('#f-try-list');
    if (!box || !S) return;
    if (S.tries.length < 2) { box.hidden = true; box.innerHTML = ''; return; }
    const rows = S.tries.map((t, i) => {
      const d = t.d;
      const v = VERDICT[d.verdict] || VERDICT.RUN;
      const pred = d.predicted_match == null ? (norm(t.predicted) ? 'chưa so' : '—') : d.predicted_match ? '✓ đúng' : '✗ sai';
      return `<tr><td>${i + 1}</td><td><code class="f-try-preview">${esc(preview(t.input))}</code></td>` +
        `<td><span class="badge badge-${v.tone}"><span aria-hidden="true">${v.icon}</span> ${esc(v.label)}</span></td>` +
        `<td>${esc(pred)}</td>` +
        `<td><button type="button" class="btn btn-ghost btn-sm" data-f-try-show="${i}" aria-label="Xem lần thử ${i + 1}">Xem</button></td></tr>`;
    }).reverse().join('');
    box.innerHTML = '<h4 class="f-try-head">Các lần thử</h4>' +
      '<div class="table-scroll" tabindex="0" role="region" aria-label="Các lần thử"><table class="table">' +
      '<thead><tr><th scope="col">#</th><th scope="col">Input</th><th scope="col">Kết quả</th><th scope="col">Dự đoán</th><th scope="col"><span class="visually-hidden">Thao tác</span></th></tr></thead>' +
      `<tbody>${rows}</tbody></table></div>`;
    box.hidden = false;
  }

  /* ---------- Xem giá trị biến ---------- */

  function setWatchErr(msg) {
    const box = q('#f-watch-err');
    if (box) box.innerHTML = msg ? `<div class="callout callout-danger small">${esc(msg)}</div>` : '';
  }

  async function onWatch(e) {
    e.preventDefault();
    const btn = q('#f-watch-run');
    if (!S || S.watchBusy || btn.getAttribute('aria-disabled') === 'true') return;
    setWatchErr('');
    const line = Number(q('#f-watch-line').value);
    if (!Number.isInteger(line) || line < 1) {
      setWatchErr('Nhập số dòng cần xem.');
      q('#f-watch-line').focus();
      return;
    }
    if (!q('#f-try-input').value.trim() && S.cx) await useCounterexample(null, true); // ô Input trống: phản ví dụ
    const input = q('#f-try-input').value;
    if (!input.trim()) {
      setWatchErr('Nhập input ở ô Input phía trên trước.');
      q('#f-try-input').focus();
      return;
    }
    const runId = S.run_id;
    S.watchBusy = true;
    btn.setAttribute('aria-disabled', 'true');
    btn.textContent = 'Đang chạy…';
    Tram.announce(`Đang chạy code và ghi giá trị ở dòng ${line}…`);
    let d = null;
    let err = null;
    try {
      d = await Tram.api('/api/watch', { run_id: runId, input, line, exprs: q('#f-watch-exprs').value });
    } catch (ex) {
      err = ex;
    }
    if (!S || S.run_id !== runId) return; // đã nộp lượt khác trong lúc chờ
    S.watchBusy = false;
    btn.setAttribute('aria-disabled', 'false');
    btn.textContent = 'Xem giá trị';
    if (err) {
      if (err.status === 429) triesLeft[S.key] = 0;
      if (err.status === 404) S.expired = true;
      setWatchErr(err.status === 409 ? 'Máy chấm đang bận — thử lại sau vài giây.' : err.message || 'Không chạy được.');
      syncLeft();
      return;
    }
    if (typeof d.tries_left === 'number') triesLeft[S.key] = d.tries_left;
    syncLeft();
    showWatch(d, input);
  }

  function showWatch(d, input) {
    const box = q('#f-watch-out');
    if (!box) return;
    const exprs = d.exprs || [];
    const hits = d.hits || [];
    const head = hits.length ? `Dòng ${d.at} · ${d.total.toLocaleString('vi-VN')} lần${d.complete ? '' : ' trở lên'}` : `Dòng ${d.at}`;
    const rows = hits.map((h, i) => `<tr><td class="num">${i + 1}</td>${h.map((v, j) => {
      const changed = i > 0 && hits[i - 1][j] !== v;
      return `<td${changed ? ' class="is-changed"' : ''}><code>${esc(v)}</code></td>`;
    }).join('')}</tr>`).join('');
    box.innerHTML = `<h5 class="f-watch-head" id="f-watch-out-h" tabindex="-1">${esc(head)}</h5>` +
      `<p class="small muted">${esc(d.where)} Input: <code class="f-try-preview">${esc(preview(input, 40))}</code></p>` +
      (d.note ? `<p class="small">${esc(d.note)}</p>` : '') +
      (hits.length ? '<div class="table-scroll f-watch-scroll" tabindex="0" role="region" aria-label="Giá trị các biến mỗi lần tới dòng">' +
        `<table class="table f-watch-table"><thead><tr><th scope="col" class="num">Lần</th>${exprs.map((x) =>
          `<th scope="col"><code>${esc(x)}</code></th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>` +
        '<p class="hint">Giá trị in đậm: khác lần ghi ngay trước.</p>' : '');
    box.hidden = false;
    box.querySelector('#f-watch-out-h').focus({ preventScroll: false });
    Tram.announce(hits.length ? `${head}.` : (d.note || `Không ghi được giá trị ở dòng ${d.at}.`));
  }

  /** Nút "Xem giá trị" ở tab Dòng nghi ngờ: mở tab Thử input, điền dòng, đặt con trỏ vào ô biến. */
  function watchLine(p) {
    const n = Number(p && p.line);
    if (!S || !Number.isInteger(n) || n < 1) return;
    S.watchLine = n;
    const el = q('#f-watch-line');
    if (!el) return;
    el.value = String(n);
    Tram.showPane(el);
    q('#f-watch-exprs').focus();
    Tram.announce(`Đã chọn dòng ${n}. Gõ biến cần xem (hoặc để trống) rồi bấm Xem giá trị.`);
  }

  /* ---------- hook ---------- */

  Tram.register('try', {
    onResult(ctx) {
      const r = (ctx && ctx.result) || {};
      if (isCompileError(r)) { S = null; return; } // code không biên dịch được thì không có gì để chạy
      const sus = Tram.suspiciousLine ? Tram.suspiciousLine(r) : null;
      S = { run_id: ctx.run_id, key: ctx.problemKey || '', ready: oracleReady(r), cx: cxSource(r),
        tries: [], busy: false, expired: false, watchBusy: false, watchLine: sus ? sus.line : null };
      render();
    },
    onReset() { S = null; }
  });
  Tram.on('code-change', syncChanged);
  Tram.on('watch-line', watchLine);
})();
