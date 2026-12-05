/* Tính năng 'predict' — đoán trước rồi mới xem (predict-then-observe), nằm trong thẻ Phản ví dụ.
   - WA (logic_mismatch có kết quả đúng): người học gõ output đúng cho phản ví dụ → so sau khi chuẩn hóa khoảng trắng
     → nhận xét → Tram.reveal() (lõi mới hiện "Kết quả đúng").
   - Lỗi khi chạy có sanitizer: chọn loại lỗi (chỉ số ngoài mảng / tràn số / chia 0 / đệ quy sâu / khác) → so với sanitizer.
   - TLE: đoán thời gian chạy ở n lớn nhất → so với complexity.predicted_seconds.
   - Không có gì để đoán (AC, CE, no_expected, thiếu dữ liệu) → không vẽ gì.
   Phát sự kiện 'prediction' {correct: true|false|null, skipped, kind, run_id}. */
(function () {
  'use strict';

  const esc = (s) => Tram.escapeHtml(s);
  const SHORT = 80; // dự đoán/đáp án ngắn hơn mức này thì nhắc lại ngay trong nhận xét

  /* Lớp lỗi khi chạy: nhãn cho người học + câu hỏi gợi mở sau khi biết đáp án (không phải cách sửa). */
  const CLASSES = [
    { id: 'oob', label: 'Chỉ số ngoài mảng', ask: (l) => `Với input này, chỉ số lớn nhất mà ${l} truy cập là bao nhiêu, còn mảng có bao nhiêu phần tử?` },
    { id: 'overflow', label: 'Tràn số nguyên', ask: (l) => `Giá trị lớn nhất mà phép tính ở ${l} có thể đạt là bao nhiêu, kiểu dữ liệu đang dùng chứa được tới đâu?` },
    { id: 'div0', label: 'Chia cho 0', ask: (l) => `Với input nào thì số chia ở ${l} bằng 0?` },
    { id: 'recursion', label: 'Đệ quy quá sâu', ask: () => 'Với input này hàm đệ quy gọi lồng nhau bao nhiêu tầng, và điều kiện dừng có bao giờ đúng không?' },
    { id: 'other', label: 'Lỗi khác', ask: () => '' }
  ];
  const KIND_CLASS = {
    'stack-buffer-overflow': 'oob', 'heap-buffer-overflow': 'oob', 'global-buffer-overflow': 'oob',
    'out-of-bounds-index': 'oob', 'dynamic-stack-buffer-overflow': 'oob', 'stack-buffer-underflow': 'oob',
    'signed-integer-overflow': 'overflow',
    'division-by-zero': 'div0', 'integer-divide-by-zero': 'div0',
    'stack-overflow': 'recursion',
    IndexError: 'oob', ZeroDivisionError: 'div0', RecursionError: 'recursion'
  };
  const KIND_VI = {
    'stack-buffer-overflow': 'đọc/ghi ngoài mảng cục bộ', 'heap-buffer-overflow': 'đọc/ghi ngoài mảng cấp phát động',
    'global-buffer-overflow': 'đọc/ghi ngoài mảng toàn cục', 'out-of-bounds-index': 'chỉ số ngoài mảng',
    'signed-integer-overflow': 'tràn số nguyên có dấu', 'division-by-zero': 'chia cho 0',
    'integer-divide-by-zero': 'chia cho 0', 'stack-overflow': 'tràn stack (thường do đệ quy quá sâu)',
    IndexError: 'chỉ số ngoài list', ZeroDivisionError: 'chia cho 0', RecursionError: 'đệ quy quá sâu'
  };

  /* Thời gian chạy ở n lớn nhất: 4 mức trên thang log10 (lg = log10 giây đại diện). Gần đúng khi cùng bậc độ lớn
     (lệch ≤ 0,6 bậc); xem thêm điều kiện cùng phía với giới hạn thời gian trong gradeTime. */
  const TIMES = [
    { id: 't0', label: 'Dưới 0,1 giây', lg: -1 },
    { id: 't1', label: 'Khoảng 1 giây', lg: 0 },
    { id: 't2', label: 'Khoảng 10 giây', lg: 1 },
    { id: 't3', label: 'Trên 100 giây', lg: 2 }
  ];

  let S = null; // trạng thái của lượt chấm hiện tại

  function norm(s) {
    return String(s ?? '').trim().split(/\s+/).filter(Boolean).join(' ');
  }

  function num(x, d) {
    return Number(x).toLocaleString('vi-VN', { maximumFractionDigits: d });
  }

  function secs(v) {
    if (v == null || !Number.isFinite(Number(v))) return '—';
    v = Number(v);
    if (v < 1) return `${num(v * 1000, v < 0.01 ? 1 : 0)} ms`;
    return `${num(v, v < 10 ? 2 : 1)} giây`;
  }

  function str(v) { return v == null || v === 'None' ? '' : String(v); }

  function sanitizerOf(r) {
    const b0 = (r.bugs || [])[0] || {};
    const s = (b0.sanitizer && typeof b0.sanitizer === 'object') ? b0.sanitizer : (r.localization && r.localization.sanitizer);
    return s && typeof s === 'object' ? s : null;
  }

  function timeFits(id, p) {
    const lg = Math.log10(Math.max(Number(p), 1e-6));
    const t = TIMES.find((x) => x.id === id);
    if (id === 't0' && lg <= -1) return true;
    if (id === 't3' && lg >= 2) return true;
    return Math.abs(lg - t.lg) <= 0.6;
  }

  /** Chọn kiểu câu đoán cho lượt chấm; null = không có gì để đoán. */
  function modeFor(r) {
    const b0 = (r.bugs || [])[0];
    if (!b0) return null;
    // kết quả đúng có thể đang ở máy chủ (expected_hidden): lấy về khi người học đã ghi dự đoán (onSubmit)
    if (b0.kind === 'logic_mismatch') return str(b0.brute) !== '' || b0.expected_hidden ? { kind: 'output', expected: str(b0.brute), user: str(b0.user) } : null;
    if (b0.kind === 'tle') {
      const cx = r.complexity || {};
      if (cx.predicted_seconds == null || cx.max_n == null) return null;
      return { kind: 'runtime', cx };
    }
    if (['memory_error', 'undefined_behavior', 'runtime_error'].includes(b0.kind)) {
      const san = sanitizerOf(r);
      if (!san || !san.kind) return null; // không biết lỗi thật là gì thì không có đáp án để so
      return { kind: 'failure-class', san, answer: KIND_CLASS[san.kind] || 'other' };
    }
    return null;
  }

  function slot() { return Tram.slot('predict'); }

  // chỉ đề có trình chấm riêng (result.checker); oracle.checker bật cả với đề một đáp án khi LLM viết được checker (L14)
  function multiNote(r) {
    return r.checker && r.checker.mode && r.checker.mode !== 'exact'
      ? '<p class="small f-predict-note">Nhiều đáp án đúng: khác chữ chưa chắc sai.</p>'
      : '';
  }

  function actions(checkLabel) {
    return '<div class="action-row">' +
      `<button type="submit" class="btn btn-primary">${esc(checkLabel)}</button>` +
      '<button type="button" class="btn btn-ghost" data-f-predict-skip aria-label="Bỏ qua, xem luôn">Bỏ qua</button></div>';
  }

  function optionList(name, opts) {
    return '<ul class="f-predict-options" role="list">' + opts.map((o) =>
      `<li><label class="f-predict-opt"><input type="radio" name="${name}" value="${o.id}"> <span>${esc(o.label)}</span></label></li>`).join('') + '</ul>';
  }

  /* ---------- vẽ câu hỏi ---------- */

  function renderAsk() {
    const el = slot();
    if (!el || !S) return;
    const r = S.result;
    let body = '';
    if (S.mode.kind === 'output') {
      body = '<h4 class="f-predict-title" id="f-predict-h">Đoán trước khi xem</h4>' +
        '<form class="f-predict-form" id="f-predict-form" novalidate>' +
        '<div class="field"><label for="f-predict-out">Output đúng là…</label>' +
        '<textarea id="f-predict-out" class="code-input" rows="3" spellcheck="false" autocomplete="off" placeholder="Tính tay theo đề, không nhìn code" ' +
        'title="Khoảng trắng và xuống dòng thừa không tính" aria-describedby="f-predict-err"></textarea></div>' +
        '<p id="f-predict-err" class="f-predict-err small" role="alert"></p>' +
        actions('Kiểm tra') + '</form>' + multiNote(r);
    } else if (S.mode.kind === 'failure-class') {
      body = '<h4 class="f-predict-title" id="f-predict-h">Đoán loại lỗi</h4>' +
        '<form class="f-predict-form" id="f-predict-form" novalidate>' +
        '<fieldset class="f-predict-fieldset" aria-describedby="f-predict-err"><legend>Vì sao chương trình dừng?</legend>' +
        optionList('f-predict-class', CLASSES) + '</fieldset>' +
        '<p id="f-predict-err" class="f-predict-err small" role="alert"></p>' +
        actions('Kiểm tra') + '</form>';
    } else {
      const cx = S.mode.cx;
      body = '<h4 class="f-predict-title" id="f-predict-h">Đoán thời gian chạy</h4>' +
        '<form class="f-predict-form" id="f-predict-form" novalidate>' +
        `<fieldset class="f-predict-fieldset" aria-describedby="f-predict-err"><legend>Chạy bao lâu khi ${esc(cx.size_var || 'n')} = ${esc(num(cx.max_n, 0))}?</legend>` +
        `<p class="hint">Giới hạn ${esc(secs(cx.time_limit_s || 2))} · ~10⁸ phép tính/giây</p>` +
        optionList('f-predict-time', TIMES) + '</fieldset>' +
        '<p id="f-predict-err" class="f-predict-err small" role="alert"></p>' +
        actions('Kiểm tra') + '</form>';
    }
    el.innerHTML = `<div class="f-predict">${body}</div>`;
    el.querySelector('#f-predict-form').addEventListener('submit', onSubmit);
    el.querySelector('[data-f-predict-skip]').addEventListener('click', onSkip);
    const ta = el.querySelector('#f-predict-out');
    if (ta) {
      ta.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); ta.form.requestSubmit(); }
      });
      ta.addEventListener('input', () => { ta.removeAttribute('aria-invalid'); el.querySelector('#f-predict-err').textContent = ''; });
    }
  }

  /* ---------- chấm dự đoán ---------- */

  function showErr(msg, focusSel) {
    const el = slot();
    el.querySelector('#f-predict-err').textContent = msg;
    const f = el.querySelector(focusSel);
    if (f) { f.setAttribute('aria-invalid', 'true'); f.focus(); }
  }

  function onSubmit(e) {
    e.preventDefault();
    if (!S || S.done) return;
    const el = slot();
    const m = S.mode;
    if (m.kind === 'output') {
      const guess = el.querySelector('#f-predict-out').value;
      if (!norm(guess)) { showErr('Ghi dự đoán trước (hoặc bấm Bỏ qua).', '#f-predict-out'); return; }
      const st = S;
      st.grading = true;  // onReveal không coi lần mở này là "mở từ nơi khác"
      Tram.reveal().then((ok) => {
        st.grading = false;
        if (S !== st || st.done) return;
        if (!ok) { showErr('Không lấy được kết quả đúng từ máy chủ — bấm lại để thử.', '#f-predict-out'); return; }
        st.mode.expected = str((((Tram.state.lastRun || {}).result || {}).bugs || [{}])[0].brute);
        finish(gradeOutput(guess));
      });
    } else {
      const name = m.kind === 'failure-class' ? 'f-predict-class' : 'f-predict-time';
      const picked = el.querySelector(`input[name="${name}"]:checked`);
      if (!picked) { showErr('Chọn một phương án trước.', `input[name="${name}"]`); return; }
      finish(m.kind === 'failure-class' ? gradeClass(picked.value) : gradeTime(picked.value));
    }
  }

  function inlineVal(s) {
    const t = norm(s);
    return t.length <= SHORT ? `<code>${esc(t)}</code>` : '';
  }

  function gradeOutput(guess) {
    const { expected, user } = S.mode;
    const g = norm(guess), x = norm(expected), u = norm(user);
    const exact = g === x;
    const caseOnly = !exact && g.toLowerCase() === x.toLowerCase();
    const correct = exact || caseOnly;
    const xs = inlineVal(expected);
    const us = inlineVal(user);
    let tone, head, html;
    const ans = xs || 'ở ô Kết quả đúng';
    if (correct) {
      tone = 'success'; head = 'Bạn đoán đúng';
      html = `<p>Code in ${us || 'output khác'}: lỗi nằm ở cách code tính${caseOnly ? ' (chỉ khác chữ hoa/thường)' : ''}.</p>`;
    } else if (g === u) {
      tone = 'warning'; head = 'Trùng output của code';
      html = `<p>Đáp án ${ans}. Đọc lại đề cho trường hợp này.</p>`;
    } else {
      tone = 'warning'; head = 'Chưa khớp';
      html = `<p>Đáp án ${ans}. Tính lại tay theo đề.</p>`;
    }
    return { correct, tone, head, html, say: `${head}.` };
  }

  function gradeClass(pick) {
    const { san, answer } = S.mode;
    const correct = pick === answer;
    const ans = CLASSES.find((c) => c.id === answer);
    const where = san.line ? `dòng ${san.line}` : 'chỗ bị báo lỗi';
    const kindVi = KIND_VI[san.kind] ? ` — ${KIND_VI[san.kind]}` : '';
    const ask = ans.ask(where);
    const html = `<p><strong>${esc(san.kind)}</strong>${esc(kindVi)} · nhóm “${esc(ans.label.toLowerCase())}”${san.line ? ` · dòng ${esc(san.line)}` : ''}</p>` +
      (ask ? `<p>${esc(ask)}</p>` : '') +
      (san.line ? `<p><button type="button" class="link-btn" data-open-line="${Tram.escapeAttr(san.line)}" aria-label="Mở dòng ${Tram.escapeAttr(san.line)} trong bài làm">Mở dòng ${esc(san.line)}</button></p>` : '');
    return { correct, tone: correct ? 'success' : 'warning', head: correct ? 'Bạn đoán đúng loại lỗi' : 'Chưa đúng loại lỗi', html,
      say: correct ? 'Bạn đoán đúng loại lỗi.' : `Chưa đúng: lỗi thuộc nhóm ${ans.label.toLowerCase()}.` };
  }

  function gradeTime(pick) {
    const { cx } = S.mode;
    const mine = TIMES.find((t) => t.id === pick);
    const tl = Number(cx.time_limit_s) || 2;
    // phải cùng bậc độ lớn VÀ cùng phía với giới hạn thời gian (nghĩ "kịp" trong khi thực tế "quá" là hiểu sai chính)
    const sameSide = (Math.pow(10, mine.lg) <= tl) === (Number(cx.predicted_seconds) <= tl);
    const near = timeFits(pick, cx.predicted_seconds);
    const correct = near && sameSide;
    const why = correct ? ''
      : !sameSide ? (Math.pow(10, mine.lg) <= tl ? 'Mức bạn chọn kịp giới hạn, code thực tế thì không.' : 'Mức bạn chọn vượt giới hạn, code thực tế thì kịp.')
      : 'Lệch xa so với ước lượng.';
    const ratio = Number(cx.predicted_seconds) / tl;
    const rough = cx.r2 != null && Number(cx.r2) < 0.9 ? ' (ước lượng thô)' : '';
    const html = `<p>Ước lượng ở ${esc(cx.size_var || 'n')} = ${esc(num(cx.max_n, 0))}: <strong>${esc(secs(cx.predicted_seconds))}</strong>${esc(rough)}` +
      `${ratio >= 1.05 ? ` · gấp ~${esc(num(ratio, ratio < 10 ? 1 : 0))} lần giới hạn ${esc(secs(tl))}` : ` · giới hạn ${esc(secs(tl))}`}</p>` +
      (why ? `<p>${esc(why)}</p>` : '');
    return { correct, tone: correct ? 'success' : 'warning', head: correct ? 'Bạn ước lượng đúng mức' : 'Chưa đúng mức', html,
      say: correct ? 'Bạn ước lượng đúng mức thời gian.' : `Chưa đúng: code chạy khoảng ${secs(cx.predicted_seconds)}.` };
  }

  /* ---------- kết thúc: nhận xét + mở cổng ---------- */

  function finish(g) {
    S.done = true;
    S.outcome = g;
    renderOutcome(true);
    Tram.emit('prediction', { correct: g.correct, skipped: false, kind: S.mode.kind, run_id: S.run_id });
    Tram.reveal();
    Tram.announce(g.say);
  }

  function onSkip() {
    if (!S || S.done) return;
    S.done = true;
    S.outcome = { skipped: true };
    renderOutcome(true);
    Tram.emit('prediction', { correct: null, skipped: true, kind: S.mode.kind, run_id: S.run_id });
    Tram.reveal();
    Tram.announce('Đã bỏ qua phần đoán, ô Kết quả đúng đã mở.');
  }

  function renderOutcome(focus) {
    const el = slot();
    if (!el || !S) return;
    const g = S.outcome || {};
    let html;
    if (g.skipped || g.external) {
      html = `<p class="f-predict-result small muted" tabindex="-1">${g.external ? 'Bạn đã mở ô Kết quả đúng nên phần đoán được bỏ qua' : 'Đã bỏ qua phần đoán'}</p>`;
    } else {
      html = `<div class="callout callout-${g.tone} f-predict-result" tabindex="-1">` +
        `<h4 class="f-predict-title"><span aria-hidden="true">${g.correct ? '✓' : '!'}</span> ${esc(g.head)}</h4>${g.html}</div>` +
        (S.mode.kind === 'output' ? multiNote(S.result) : '');
    }
    el.innerHTML = `<div class="f-predict">${html}</div>`;
    if (focus) el.querySelector('.f-predict-result').focus({ preventScroll: false });
  }

  /* ---------- hook ---------- */

  Tram.register('predict', {
    onResult(ctx) {
      const r = (ctx && ctx.result) || {};
      const mode = modeFor(r);
      S = mode ? { run_id: ctx.run_id, result: r, mode, done: false, outcome: null } : null;
      if (!S) { Tram.reveal(); return; } // không có gì để đoán: lõi đã để revealed = true, gọi lại cho chắc
      renderAsk();
    },
    onReveal() {
      // cổng được mở từ nơi khác (vd. phần "Thử input" đã cho xem kết quả đúng của chính input này)
      if (S && !S.done && !S.grading) {
        S.done = true;
        S.outcome = { external: true };
        renderOutcome(false);
      }
    },
    onReset() {
      S = null;
    }
  });
})();
