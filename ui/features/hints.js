/* Tính năng 'hints' — thang gợi ý 4 bậc qua /api/hint, rồi lời giải tham chiếu (bậc 5) sau hộp xác nhận.
   Trước bậc 2–4 và trước lời giải, người học phải viết giả thuyết "Mình nghĩ lỗi là…" (≥ 15 ký tự); giả thuyết
   lưu theo run_id trong localStorage và phát sự kiện 'hypothesis' để lịch sử hỏi đáp có nó.
   Lượt chấm không có lỗi (AC): không vẽ gì — lõi đã có nút "So sánh với lời giải tham chiếu" ở thẻ kết luận.
   Lời giải chỉ được tải về (và chỉ xuất hiện trong DOM) sau khi người học xác nhận. */
(function () {
  'use strict';
  const T = window.Tram;
  if (!T) return;

  const MAX = 4;
  const MIN_HYP = 15;
  const STORE_KEY = 'doantn.hints.v1';
  const KEEP_RUNS = 30;
  const esc = T.escapeHtml;

  let st = null; // trạng thái của lượt chấm hiện tại

  /* ---------- localStorage: giả thuyết theo run_id ---------- */

  function loadAll() {
    try {
      const v = JSON.parse(localStorage.getItem(STORE_KEY) || '{}');
      return v && typeof v === 'object' ? v : {};
    } catch (e) { return {}; }
  }
  function loadHyp(runId) {
    const v = loadAll()[runId];
    return v && typeof v.text === 'string' ? v.text : '';
  }
  function saveHyp(runId, text) {
    try {
      const all = loadAll();
      all[runId] = { text, at: Date.now() };
      const ids = Object.keys(all).sort((a, b) => (all[b].at || 0) - (all[a].at || 0));
      ids.slice(KEEP_RUNS).forEach((id) => { delete all[id]; });
      localStorage.setItem(STORE_KEY, JSON.stringify(all));
    } catch (e) { /* bộ nhớ trình duyệt bị chặn: vẫn dùng được trong phiên */ }
  }

  /* ---------- định dạng văn bản gợi ý: dòng, gạch đầu dòng "- ", `code` ---------- */

  function inline(s) {
    return esc(s).replace(/`([^`]+)`/g, '<code>$1</code>');
  }
  function fmt(text) {
    let html = '';
    let list = [];
    const flush = () => { if (list.length) { html += `<ul>${list.map((li) => `<li>${inline(li)}</li>`).join('')}</ul>`; list = []; } };
    String(text || '').split('\n').forEach((raw) => {
      const line = raw.trim();
      if (!line) { flush(); return; }
      if (/^[-•]\s+/.test(line)) { list.push(line.replace(/^[-•]\s+/, '')); return; }
      flush();
      html += `<p>${inline(line)}</p>`;
    });
    flush();
    return html;
  }

  function codeBlock(text) {
    const t = String(text ?? '');
    const scroll = t.length > 240 || t.split('\n').length > 8;
    return `<pre class="code-block"${scroll ? ' tabindex="0" aria-label="Code lời giải tham chiếu"' : ''}>${esc(t)}</pre>`;
  }

  /* ---------- dựng thẻ ---------- */

  function $(id) { return document.getElementById(id); }

  function hasBug(r) {
    const icpc = r.icpc || {};
    return (r.bugs || []).length > 0 || !!r.compile_error || icpc.verdict === 'CE';
  }

  function render(slot) {
    const gate = st.gate;
    const src = gate.solution_source ? `Nguồn lời giải: ${gate.solution_source}.` : '';
    slot.innerHTML =
      '<div class="f-hints">' +
        '<p class="f-hints-intro">Bí thì mở từng bậc một. Gợi ý chỉ dựa trên những gì code của bạn đã chạy — ' +
        'không chứa code sửa, không chứa kết quả đúng.</p>' +
        '<div class="f-hints-progress">' +
          `<ol class="f-hints-steps" aria-hidden="true">${[1, 2, 3, 4].map((n) => `<li data-n="${n}"><span>${n}</span></li>`).join('')}` +
            '<li data-n="5" class="f-hints-step-sol"><span>LG</span></li></ol>' +
          '<p id="f-hints-count" class="f-hints-count"></p>' +
        '</div>' +
        '<ol id="f-hints-list" class="f-hints-list"></ol>' +
        '<div id="f-hints-hyp" class="f-hints-hyp field" hidden>' +
          '<label for="f-hints-hyp-text">Mình nghĩ lỗi là…</label>' +
          `<p id="f-hints-hyp-help" class="hint">Viết giả thuyết của bạn (ít nhất ${MIN_HYP} ký tự) trước khi mở bậc tiếp theo. ` +
            'Giả thuyết được ghi vào phần hỏi đáp để trợ giảng biết bạn đang nghĩ gì.</p>' +
          '<textarea id="f-hints-hyp-text" rows="3" aria-describedby="f-hints-hyp-help f-hints-hyp-len" ' +
            'placeholder="Viết bằng lời của bạn: dòng nào, với input nào, vì sao…"></textarea>' +
          '<p id="f-hints-hyp-len" class="f-hints-len small muted"></p>' +
        '</div>' +
        '<div class="f-hints-actions">' +
          '<button type="button" id="f-hints-next" class="btn btn-secondary"></button>' +
          '<button type="button" id="f-hints-sol" class="btn btn-ghost" hidden>Xem lời giải tham chiếu…</button>' +
        '</div>' +
        `<p id="f-hints-src" class="small muted" hidden>${esc(src)}</p>` +
        '<div id="f-hints-err" class="f-hints-err" role="alert"></div>' +
        '<div id="f-hints-solution" class="f-hints-solution" hidden></div>' +
      '</div>';

    const ta = $('f-hints-hyp-text');
    ta.value = st.hyp;
    ta.addEventListener('input', () => {
      st.hyp = ta.value;
      saveHyp(st.runId, st.hyp);
      updateLen();
      if (hypOk()) clearErr();
    });
    $('f-hints-next').addEventListener('click', onNext);
    $('f-hints-sol').addEventListener('click', onSolution);
    update();
  }

  function hypOk() { return st.hyp.trim().length >= MIN_HYP; }

  function updateLen() {
    const n = st.hyp.trim().length;
    $('f-hints-hyp-len').textContent = n >= MIN_HYP ? `${n} ký tự — đủ để mở bậc tiếp theo.` : `${n}/${MIN_HYP} ký tự tối thiểu.`;
  }

  function update() {
    const k = st.level;
    const count = $('f-hints-count');
    count.textContent = `Đã dùng ${k}/${MAX} gợi ý${st.solutionShown ? ' · đã mở lời giải' : ''}`;
    document.querySelectorAll('.f-hints-steps li').forEach((li) => {
      const n = Number(li.dataset.n);
      li.classList.toggle('is-done', n <= k || (n === 5 && st.solutionShown));
      li.classList.toggle('is-next', !st.solutionShown && n === k + 1);
    });
    const next = $('f-hints-next');
    next.hidden = k >= MAX;
    next.textContent = k === 0 ? `Xem gợi ý 1/${MAX}` : `Xem gợi ý ${k + 1}/${MAX}`;
    next.disabled = st.busy;
    next.setAttribute('aria-busy', String(st.busy));
    const sol = $('f-hints-sol');
    sol.hidden = k < MAX || st.solutionShown;
    sol.disabled = st.busy;
    sol.textContent = st.gate.solution_available === false ? 'Mở khóa hỏi đáp đầy đủ…' : 'Xem lời giải tham chiếu…';
    $('f-hints-src').hidden = sol.hidden || !st.gate.solution_source;
    // ô giả thuyết: hiện khi bậc tiếp theo (2–4 hoặc lời giải) cần nó
    $('f-hints-hyp').hidden = k < 1 || st.solutionShown;
    updateLen();
  }

  function setErr(msg) {
    $('f-hints-err').innerHTML = msg ? `<p class="callout callout-danger">${esc(msg)}</p>` : '';
  }
  function clearErr() { setErr(''); }

  function needHyp(what) {
    if (hypOk()) return false;
    setErr(`Viết giả thuyết “Mình nghĩ lỗi là…” (ít nhất ${MIN_HYP} ký tự) trước khi ${what}.`);
    $('f-hints-hyp-text').focus();
    return true;
  }

  function emitHyp(level) {
    const text = st.hyp.trim();
    if (!text || text === st.lastEmitted) return;
    st.lastEmitted = text;
    T.emit('hypothesis', { text, run_id: st.runId, level });
  }

  function errorText(e) {
    if (e && e.status === 404) return `${e.message}. Máy chủ chỉ giữ các lượt chấm gần nhất, hoặc vừa khởi động lại.`;
    return e && e.message ? e.message : 'Không tải được gợi ý.';
  }

  async function onNext() {
    if (!st || st.busy || st.level >= MAX) return;
    const want = st.level + 1;
    if (want >= 2 && needHyp(`mở gợi ý ${want}/${MAX}`)) return;
    clearErr();
    const runId = st.runId;
    st.busy = true;
    update();
    try {
      const d = await T.api('/api/hint', { run_id: runId, level: want });
      if (!st || st.runId !== runId) return;
      if (want >= 2) emitHyp(want);
      const hints = Array.isArray(d.hints) ? d.hints : [];
      const prev = st.level;
      st.level = Math.min(MAX, Number(d.level) || want);
      if (d.solution_available != null) st.gate.solution_available = d.solution_available;
      $('f-hints-list').innerHTML = hints.slice(0, st.level).map((h, i) => {
        const n = h.level || i + 1;
        return `<li class="f-hints-item"><h4 id="f-hints-h${n}" class="f-hints-title" tabindex="-1">` +
          `<span class="f-hints-num">Gợi ý ${n}/${MAX}</span> ${esc(h.title || '')}</h4>` +
          `<div class="f-hints-text">${fmt(h.text)}</div></li>`;
      }).join('');
      for (let n = prev + 1; n <= st.level; n += 1) T.emit('hint-used', { level: n, run_id: runId });
      st.busy = false;
      update();
      const h = $(`f-hints-h${st.level}`);
      if (h) h.focus();
      T.announce(`Đã mở gợi ý ${st.level}/${MAX}.`);
    } catch (e) {
      if (!st || st.runId !== runId) return;
      st.busy = false;
      update();
      setErr(errorText(e));
    }
  }

  function confirmSolution() {
    const dlg = $('dlg-confirm');
    const noSol = st.gate.solution_available === false;
    const title = noSol ? 'Mở khóa hỏi đáp đầy đủ?' : 'Xem lời giải tham chiếu?';
    const text = (noSol
      ? 'Chưa có lời giải tham chiếu đã kiểm chứng cho đề này, nên không có code để xem. '
      : `Bạn đã dùng ${st.level}/${MAX} gợi ý. Mở lời giải sẽ hiện toàn bộ code tham chiếu (${st.gate.solution_source || 'không rõ nguồn'}). `) +
      'Thao tác này cũng mở khóa phần hỏi đáp: trợ giảng sẽ được phép đưa code sửa đầy đủ. ' +
      'Nếu còn muốn tự tìm lỗi, hãy chạy tay thêm một lần với phản ví dụ trước.';
    const ok = noSol ? 'Mở khóa hỏi đáp' : 'Xem lời giải';
    const cancel = 'Để mình thử tiếp';
    const back = document.activeElement;
    if (!dlg || typeof dlg.showModal !== 'function' || dlg.open) return Promise.resolve(window.confirm(`${title}\n\n${text}`));
    $('dlg-confirm-title').textContent = title;
    $('dlg-confirm-text').textContent = text;
    $('dlg-confirm-ok').textContent = ok;
    $('dlg-confirm-cancel').textContent = cancel;
    dlg.returnValue = '';
    return new Promise((resolve) => {
      dlg.addEventListener('close', () => {
        if (back && back.isConnected && typeof back.focus === 'function') back.focus();
        resolve(dlg.returnValue === 'ok');
      }, { once: true });
      dlg.showModal();
      $('dlg-confirm-cancel').focus();
    });
  }

  async function onSolution() {
    if (!st || st.busy || st.solutionShown) return;
    if (needHyp('mở lời giải')) return;
    clearErr();
    const runId = st.runId;
    const yes = await confirmSolution();
    if (!yes || !st || st.runId !== runId) return;
    emitHyp(5);
    st.busy = true;
    update();
    try {
      const d = await T.api('/api/hint', { run_id: runId, want_solution: true, level: MAX });
      if (!st || st.runId !== runId) return;
      st.busy = false;
      st.solutionShown = true;
      const box = $('f-hints-solution');
      const source = d.solution_source || st.gate.solution_source || 'không rõ';
      const unlocked = d.unlocked ? '<p class="small">Hỏi đáp đã mở khóa: từ giờ trợ giảng có thể đưa code sửa đầy đủ.</p>' : '';
      if (d.solution) {
        box.innerHTML = '<h4 id="f-hints-sol-h" class="f-hints-title" tabindex="-1">Lời giải tham chiếu</h4>' +
          `<p class="small muted">Nguồn: ${esc(source)}. So với bài của bạn: cách xử lý trường hợp biên và độ phức tạp.</p>` +
          unlocked + codeBlock(d.solution);
      } else {
        box.innerHTML = '<h4 id="f-hints-sol-h" class="f-hints-title" tabindex="-1">Lời giải tham chiếu</h4>' +
          `<p class="callout callout-info">${esc(d.reason || 'Chưa có lời giải tham chiếu đã kiểm chứng cho đề này.')}</p>` + unlocked;
      }
      box.hidden = false;
      T.emit('hint-used', { level: 5, run_id: runId });
      update();
      $('f-hints-sol-h').focus();
      T.announce(d.solution ? 'Đã mở lời giải tham chiếu.' : 'Chưa có lời giải tham chiếu; hỏi đáp đã mở khóa.');
    } catch (e) {
      if (!st || st.runId !== runId) return;
      st.busy = false;
      update();
      setErr(errorText(e));
    }
  }

  T.register('hints', {
    onResult(ctx) {
      st = null;
      const slot = T.slot('hints');
      if (!slot) return;
      const r = (ctx && ctx.result) || {};
      if (!hasBug(r)) { slot.innerHTML = ''; return; } // AC: lõi đã có nút so sánh với lời giải tham chiếu
      const gate = r.answer_gate || {};
      st = {
        runId: ctx.run_id,
        gate: { solution_available: gate.solution_available, solution_source: gate.solution_source || '' },
        level: 0,
        hyp: loadHyp(ctx.run_id),
        lastEmitted: '',
        busy: false,
        solutionShown: false
      };
      render(slot);
    },
    onReset() { st = null; }
  });
})();
