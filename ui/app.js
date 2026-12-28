/* Trạm kiểm thử thuật toán — lõi giao diện.
   Định nghĩa window.Tram (hook cho ui/features/*.js), nạp đề, editor, nộp bài (/api/run), các thẻ kết quả,
   hỏi đáp (/api/ask), đồ thị kiểm thử 3D (three.js tải lười) và phần phân tích nâng cao.
   Mọi chuỗi từ máy chủ / người dùng / LLM đều đi qua escapeHtml trước khi vào innerHTML. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const scrollBehavior = reducedMotion ? 'auto' : 'smooth';
  const EDITOR_LINE_PX = 22;

  /* ================================================================ tiện ích */

  function storeGet(key) {
    try { return window.localStorage.getItem(key); } catch (e) { return null; }
  }
  function storeSet(key, value) {
    try { window.localStorage.setItem(key, value); } catch (e) { /* storage bị chặn: bỏ qua */ }
  }

  function escapeHtml(s) {
    return String(s ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }
  const escapeAttr = escapeHtml;

  function fnv1a(str) {
    let h = 0x811c9dc5;
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 0x01000193) >>> 0;
    }
    return h.toString(16).padStart(8, '0');
  }

  function fmtInt(n) {
    return Number(n).toLocaleString('vi-VN');
  }

  function fmtSeconds(s) {
    if (s == null || Number.isNaN(Number(s))) return '—';
    const v = Number(s);
    const num = (x, d) => x.toLocaleString('vi-VN', { maximumFractionDigits: d });
    if (v < 0.01) return `${num(v * 1000, 1)} ms`;
    if (v < 1) return `${Math.round(v * 1000)} ms`;
    return `${num(v, v < 10 ? 2 : 1)} giây`;
  }

  function isBlank(s) { return !String(s ?? '').trim(); }
  function str(v) { return v == null || v === 'None' ? '' : String(v); }

  function debounce(fn, ms) {
    let t = 0;
    return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
  }

  /* Markdown tối giản → HTML an toàn: mọi đoạn văn bản được escape trước, chỉ thêm thẻ của chính renderer. */
  function inlineMd(text) {
    let s = escapeHtml(text);
    s = s.replace(/`([^`]+)`/g, (_, c) => `<code>${c}</code>`);
    s = s.replace(/\${1,3}([^$]+?)\${1,3}/g, (_, m) => `<span class="math">${m}</span>`);
    s = s.replace(/\*\*([^*]+)\*\*/g, (_, b) => `<strong>${b}</strong>`);
    return s;
  }

  function renderMd(src, opts = {}) {
    const lines = String(src || '').replace(/\r\n?/g, '\n').split('\n');
    const baseLevel = opts.baseLevel || 4;
    let html = '';
    let para = [];
    let list = null;
    let skipLevel = 0;
    let firstHeading = true;
    const flushPara = () => {
      if (para.length) html += `<p>${para.map(inlineMd).join(opts.keepBreaks ? '<br>' : ' ')}</p>`;
      para = [];
    };
    const flushList = () => {
      if (list) html += `<${list.type}>${list.items.map((t) => `<li>${inlineMd(t)}</li>`).join('')}</${list.type}>`;
      list = null;
    };
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (/^\s*```/.test(line)) {
        flushPara(); flushList();
        const buf = [];
        i++;
        while (i < lines.length && !/^\s*```/.test(lines[i])) { buf.push(lines[i]); i++; }
        if (!skipLevel) html += `<pre class="code-block wrap"><code>${escapeHtml(buf.join('\n'))}</code></pre>`;
        continue;
      }
      const h = line.match(/^(#{1,6})\s+(.*)$/);
      if (h) {
        flushPara(); flushList();
        const lvl = h[1].length;
        if (skipLevel && lvl > skipLevel) continue;
        skipLevel = 0;
        const text = h[2].trim();
        if (opts.dropSamples && /^(samples?|examples?|ví dụ|vi du)\b/i.test(text)) { skipLevel = lvl; continue; }
        if (opts.dropTitle && firstHeading && lvl === 1) { firstHeading = false; continue; }
        firstHeading = false;
        const tag = `h${Math.min(6, baseLevel + Math.max(0, lvl - 2))}`;
        html += `<${tag}>${inlineMd(text)}</${tag}>`;
        continue;
      }
      if (skipLevel) continue;
      const li = line.match(/^\s*(?:[-*•]|(\d+)[.)])\s+(.*)$/);
      if (li) {
        flushPara();
        const type = li[1] ? 'ol' : 'ul';
        if (!list || list.type !== type) { flushList(); list = { type, items: [] }; }
        list.items.push(li[2]);
        continue;
      }
      if (!line.trim()) { flushPara(); flushList(); continue; }
      flushList();
      para.push(line.trim());
    }
    flushPara(); flushList();
    return html;
  }

  /* ================================================================ window.Tram */

  const listeners = Object.create(null);
  const features = Object.create(null);
  const HOOKS = { result: 'onResult', reset: 'onReset', reveal: 'onReveal', problem: 'onProblem' };

  function safeCall(fn, arg, where) {
    try { return fn(arg); } catch (e) { console.error(`[Tram] lỗi trong ${where}:`, e); return undefined; }
  }

  async function api(path, body) {
    const opt = body === undefined
      ? { method: 'GET' }
      : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    let res;
    try {
      res = await fetch(path, opt);
    } catch (e) {
      const err = new Error('Không kết nối được máy chủ — kiểm tra scripts/serve_web.py còn chạy.');
      err.status = 0;
      throw err;
    }
    const ct = res.headers.get('content-type') || '';
    let data;
    if (ct.includes('json')) data = await res.json().catch(() => ({}));
    else data = { text: await res.text().catch(() => '') };
    if (res.status === 401 && data.auth && window.DoanAuth) window.DoanAuth.show(); // phiên hết hạn → khung đăng nhập
    if (!res.ok || data.ok === false) {
      const err = new Error(data.error || (res.status === 404 ? 'Máy chủ chưa hỗ trợ chức năng này' : `Máy chủ trả lỗi HTTP ${res.status}`));
      err.status = res.status;
      err.hint = data.hint;
      err.data = data;
      throw err;
    }
    return data;
  }

  const LANG_NAMES = { cpp: 'C++', python: 'Python', pypy: 'PyPy' };
  // Python: "<module>" = phần code ngoài mọi hàm, không thêm ()
  const fnLabel = (name) => (name === '<module>' ? 'ngoài hàm' : `${name}()`);

  const Tram = {
    version: 1,
    state: { problem: null, language: 'cpp', revealed: true, lastRun: null },
    /** Số test của lượt chấm, một cách đếm cho mọi chỗ (thẻ kết quả, Lịch sử): xem testCounts. */
    testCounts: (r) => testCounts(r),
    register(name, impl) {
      features[name] = impl || {};
      return features[name];
    },
    on(event, fn) {
      (listeners[event] = listeners[event] || []).push(fn);
      return () => { listeners[event] = (listeners[event] || []).filter((f) => f !== fn); };
    },
    emit(event, payload) {
      (listeners[event] || []).slice().forEach((fn) => safeCall(fn, payload, `on('${event}')`));
      const hook = HOOKS[event];
      if (hook) {
        Object.keys(features).forEach((name) => {
          const f = features[name];
          if (f && typeof f[hook] === 'function') safeCall((p) => f[hook](p), payload, `${name}.${hook}`);
        });
      }
    },
    api,
    slot(name) {
      return document.querySelector(`[data-slot="${CSS.escape(String(name))}"]`);
    },
    escapeHtml,
    escapeAttr,
    term(key, label) {
      return escapeHtml(label ?? key);
    },
    announce,
    selectEditorLine,
    codeChangedSinceRun,
    problemKey,
    truncated(path) {
      const list = Tram.state.lastRun?.result?.truncated;
      if (!Array.isArray(list)) return 0;
      const hit = list.find((t) => t && t.path === path);
      return hit ? (hit.chars || 0) : 0;
    },
    fullUrl(path) {
      const id = Tram.state.lastRun?.run_id || '';
      return `/api/full?run_id=${encodeURIComponent(id)}&path=${encodeURIComponent(path)}`;
    },
    ask(question) { showPane($('card-learn')); sendQuestion(question); },
    showPane,
    suspiciousLine,
    reveal,
    langName(l) { return LANG_NAMES[l] || 'C++'; },
    canTune
  };
  window.Tram = Tram;

  function announce(msg) {
    const el = $('live');
    if (!el) return;
    el.textContent = '';
    setTimeout(() => { el.textContent = String(msg || ''); }, 60);
  }

  /* ================================================================ theme + chế độ trình bày */

  function applyTheme(t) {
    const v = ['light', 'dark'].includes(t) ? t : 'system';
    document.documentElement.setAttribute('data-theme', v);
    storeSet('doantn.theme', v);
    const radio = $(`theme-${v}`);
    if (radio) radio.checked = true;
    tgRetheme();
  }

  function initTheme() {
    const saved = storeGet('doantn.theme') || 'system';
    const radio = $(`theme-${['light', 'dark'].includes(saved) ? saved : 'system'}`);
    if (radio) radio.checked = true;
    document.querySelectorAll('input[name="theme"]').forEach((r) => {
      r.addEventListener('change', () => { if (r.checked) applyTheme(r.value); });
    });
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener?.('change', () => tgRetheme());
  }

  function initPresent() {
    const btn = $('btn-present');
    btn.addEventListener('click', () => {
      const on = btn.getAttribute('aria-pressed') !== 'true';
      btn.setAttribute('aria-pressed', String(on));
      document.documentElement.classList.toggle('present', on);
      if (on) {
        announce('Đã bật chế độ trình bày: chữ lớn hơn.');
      } else {
        announce('Đã tắt chế độ trình bày.');
      }
    });
  }

  /* ================================================================ trạng thái máy chủ */

  let HEALTH = null;

  async function refreshHealth() {
    const chip = $('status-chip');
    const text = $('status-text');
    try {
      HEALTH = await api('/api/status');
    } catch (e) {
      HEALTH = null;
      if (e.status === 401) {  // chưa đăng nhập: khung đăng nhập đang hiện, không phải mất kết nối
        chip.dataset.state = 'busy';
        text.textContent = 'Chưa đăng nhập';
        chip.title = '';
        updateLlmButton();
        return;
      }
      chip.dataset.state = 'down';
      text.textContent = 'Mất kết nối máy chủ';
      chip.title = 'Chạy: python scripts/serve_web.py';
      updateLlmButton();
      return;
    }
    const sb = HEALTH.sandbox || {};
    const llm = HEALTH.llm || {};
    const dmoj = !!(HEALTH.judge || {}).dmoj;
    // báo cáo kiểm thử 03/12/2026 (L01): chấm xanh "Sẵn sàng" chỉ khi có Docker và DMOJ; máy chấm dự phòng (lồng
    // namespace, hoặc thiếu DMOJ) chấm vàng; chạy thẳng trên máy chủ không cách ly chấm đỏ
    const sandbox = { docker: 'trong Docker', jail: 'trong lồng cách ly của máy chủ (không có Docker)',
      local: 'trực tiếp trên máy chủ, không cách ly' }[sb.mode] || 'trực tiếp trên máy chủ, không cách ly';
    const judge = sb.mode === 'local' ? 'unsafe' : sb.mode === 'docker' && dmoj ? 'ok' : 'fallback';
    // L01 (04/12): máy chủ từ chối chạy code khi không cách ly được (trừ DOANTN_ALLOW_UNSAFE_LOCAL=1)
    const label = sb.refused ? 'Không chấm được: chưa cách ly'
      : { ok: 'Sẵn sàng', fallback: 'Máy chấm nội bộ', unsafe: 'Máy chấm không cách ly' }[judge];
    const assist = llm.available ? 'LLM bật' : 'LLM tắt';
    chip.dataset.state = HEALTH.busy ? 'busy' : judge;
    text.textContent = `${HEALTH.busy ? 'Đang bận' : label} · ${assist}`;
    $('status-detail').textContent = (sb.refused ? '. Máy chủ không có Docker và không dựng được lồng cách ly, nên tạm không chạy code.'
      : `. Chạy code ${sandbox}.`) +
      (dmoj ? '' : ' Máy chủ chưa có DMOJ: kết quả của máy chấm nội bộ, chưa đối chiếu với máy chấm DMOJ.');
    chip.title = `Chạy code ${sandbox}${dmoj ? ' · DMOJ: có' : ' · chưa có DMOJ'}`;
    updateLlmButton();
  }

  /* ================================================================ các bước */

  function setStep(current) {
    document.querySelectorAll('#steps .step').forEach((li) => {
      const n = Number(li.dataset.step);
      const st = li.querySelector('.step-state');
      li.classList.toggle('done', n < current);
      if (n === current) {
        li.setAttribute('aria-current', 'step');
        if (st) st.textContent = ' (đang làm)';
      } else {
        li.removeAttribute('aria-current');
        if (st) st.textContent = n < current ? ' (xong)' : '';
      }
    });
  }

  /* ================================================================ dialog xác nhận */

  function confirmDialog({ title, text, ok, cancel }) {
    const dlg = $('dlg-confirm');
    const back = document.activeElement;
    if (!dlg || typeof dlg.showModal !== 'function') return Promise.resolve(window.confirm(text));
    $('dlg-confirm-title').textContent = title;
    $('dlg-confirm-text').textContent = text;
    $('dlg-confirm-ok').textContent = ok;
    $('dlg-confirm-cancel').textContent = cancel;
    dlg.returnValue = '';
    return new Promise((resolve) => {
      dlg.addEventListener('close', () => {
        if (back && typeof back.focus === 'function') back.focus();
        resolve(dlg.returnValue === 'ok');
      }, { once: true });
      dlg.showModal();
      $('dlg-confirm-cancel').focus();
    });
  }

  /* ================================================================ đề bài */

  const DEMO = {
    title: '4A — Watermelon',
    url: 'https://codeforces.com/problemset/problem/4/A',
    statement: [
      'Time: 1 second · Memory: 64 megabytes',  // như đề tải từ Codeforces; máy chấm đọc giới hạn ở dòng này (L07)
      '',
      'One hot summer day Pete and his friend Billy decided to buy a watermelon.',
      'They chose the biggest and the ripest one, and then weighed it. The scales',
      'showed w kilos. They want to divide the watermelon so that each of them gets',
      'a positive even number of kilos.',
      '',
      '## Input',
      'The only line contains an integer w (1 ≤ w ≤ 100).',
      '',
      '## Output',
      'Print YES if they can divide, otherwise NO.'
    ].join('\n'),
    samples: [{ input: '8\n', output: 'YES\n' }, { input: '7\n', output: 'NO\n' }],
    limits: { time_limit_s: 1, memory_limit_mb: 64 },
    constraints_yaml: 'input_format:\n  - name: w\n    type: int\n    min: 1\n    max: 100\n',
    code: [
      '#include <iostream>',
      'using namespace std;',
      '',
      'int main() {',
      '    int w;',
      '    cin >> w;',
      '',
      '    if (w % 2 == 0) cout << "YES\\n";',
      '    else cout << "NO\\n";',
      '    return 0;',
      '}',
      ''
    ].join('\n')
  };

  const VI_CHARS = /[áàảãạăắằẳẵặâấầẩẫậđéèẻẽẹêếềểễệíìỉĩịóòỏõọôốồổỗộơớờởỡợúùủũụưứừửữựýỳỷỹỵ]/gi;
  let stmtLang = 'orig';
  let PKGS = null;
  let SETS = [];  // bộ đề các lớp mình tham gia, kèm trạng thái của mình (GET /api/classes → study)

  function problemKey(p = Tram.state.problem) {
    if (!p) return '';
    const norm = (s) => String(s || '').replace(/\r\n?/g, '\n').split('\n').map((l) => l.trim().replace(/\s+/g, ' ')).join('\n').trim();
    const title = String(p.title || '').normalize('NFC').toLowerCase().replace(/\s+/g, ' ').trim();
    const samples = JSON.stringify((p.samples || []).map((s) => [norm(s.input), norm(s.output)]));
    return `${title}#${fnv1a(samples)}`;
  }

  function isEmptyConstraints(y) {
    const t = String(y || '').trim();
    return !t || /^input_format:\s*\[\s*\]\s*$/.test(t);
  }

  function cfProblemId(url) {
    const m = String(url || '').match(/codeforces\.com\/(?:problemset\/problem|contest|gym)\/(\d+)\/(?:problem\/)?([A-Za-z]\d?)/i);
    return m ? `${m[1]}${m[2].toUpperCase()}` : '';
  }

  function setIngestOk(html) {
    $('ingest-error').hidden = true;
    $('ingest-status').innerHTML = html;
  }

  function setIngestBusy(text) {
    $('ingest-error').hidden = true;
    $('ingest-status').textContent = text;
  }

  function showIngestError(main, detail, actions = []) {
    $('ingest-status').textContent = '';
    const box = $('ingest-error');
    box.innerHTML = `<p><strong>${escapeHtml(main)}</strong></p>` +
      [].concat(detail || []).filter(Boolean).map((d) => `<p class="small">${escapeHtml(d)}</p>`).join('') +
      (actions.length ? `<div class="callout-actions">${actions.map((a, i) =>
        `<button type="button" class="btn btn-secondary btn-sm" data-err-action="${i}">${escapeHtml(a.label)}</button>`).join('')}</div>` : '');
    box.hidden = false;
    box.querySelectorAll('[data-err-action]').forEach((b) => {
      b.addEventListener('click', () => actions[Number(b.dataset.errAction)].run());
    });
  }

  function openPasteBox() {
    setSource('cf');
    $('paste-box').open = true;
    $('problem-paste').focus();
  }

  function normalizeProblem(p, extra) {
    return {
      title: p.title || 'Đề chưa có tiêu đề',
      statement: p.statement || '',
      statement_vi: '',
      statement_vi_via: '',
      samples: (p.samples || []).map((s) => ({
        input: s.input ?? s.input_text ?? '',
        output: s.output ?? s.output_text ?? ''
      })),
      constraints_yaml: p.constraints_yaml || '',
      url: p.source_url || p.url || '',
      limits: p.limits || null,
      ...extra
    };
  }

  let mismatch = '';  // tên bài của code vừa mở từ Lịch sử khi đề đang mở là bài khác (L16)

  function setProblem(prob, viaLabel) {
    const prevKey = problemKey();
    mismatch = '';
    Tram.state.problem = prob;
    if (prevKey !== problemKey(prob)) showComments([], '');  // nhận xét là của bài nộp vừa mở, không phải đề mới
    markStale();  // đổi đề: kết quả cũ mờ đi, ghi rõ của đề nào (N2); quay lại đúng đề đó thì hết mờ
    stmtLang = 'orig';
    renderProblem();
    const n = prob.samples.length;
    if (!n) {
      showIngestError('Đề không có ví dụ Input/Output — hãy dán lại đề kèm ví dụ.', '', [{ label: 'Mở ô dán đề', run: openPasteBox }]);
    } else {
      setIngestOk(`<span class="badge badge-success">OK</span> Đã tải đề · ${escapeHtml(viaLabel)}`);
    }
    setStep(Tram.state.lastRun ? 4 : 2);
    resetPrep();
    detectChecker(prob).finally(() => { if (Tram.state.problem === prob) askPrep(); }); // kiểu chấm đổi khóa kho test
    Tram.emit('problem', prob);
  }

  /* Chuẩn bị đề khi tải đề (POST /api/prepare, 05/12/2026): đề đã có bộ test, lời giải tham chiếu và đáp án trong kho
     test thì báo ngay "Test đã sẵn sàng"; chưa có thì máy chủ chuẩn bị trong nền ngay sau khi tải đề,
     để Kiểm tra chỉ còn biên dịch và chạy bài nộp. Ràng buộc, lời giải tham chiếu, kiểu chấm khác nhau là các mục khác
     nhau trong kho test: đổi thì hỏi lại. */
  const PREP_START_MS = 1500; // chờ một nhịp để đổi đề liên tục không gọi LLM cho từng đề
  const PREP_POLL_MS = 3000;
  const prep = { key: '', started: false, timer: 0, poll: 0, idle: 0, seq: 0 };

  function prepPayload() {
    const prob = Tram.state.problem;
    if (!prob || !prob.samples.length) return null;
    const body = { problem: { title: prob.title, statement: prob.statement, samples: prob.samples,
      constraints_yaml: $('code-constraints').value } };
    if (prob.package_id) body.package = prob.package_id;
    const ref = $('code-reference').value;
    if (!prob.package_id && !isBlank(ref)) body.reference = ref;
    const checker = checkerSpec();
    if (checker) body.checker = checker;
    return body;
  }

  function showPrep(state) {
    const el = $('problem-prep');
    el.hidden = state !== 'ready' && state !== 'preparing';
    el.innerHTML = state === 'ready' ? '<span class="badge badge-success">Test đã sẵn sàng</span>' : 'Đang chuẩn bị test…';
  }

  async function askPrep() {
    clearTimeout(prep.poll);
    const body = prepPayload();
    if (!body) { showPrep(''); return; }
    const key = JSON.stringify(body);
    if (key !== prep.key) { prep.key = key; prep.idle = 0; }
    const seq = ++prep.seq;
    let state = 'idle';
    try {
      state = (await api('/api/prepare', { ...body, start: prep.started })).state;
    } catch (e) { /* máy chủ cũ hoặc lỗi: Kiểm tra vẫn tự làm đủ các bước */ }
    if (seq !== prep.seq || key !== prep.key) return; // đề hoặc tùy chọn vừa đổi, hoặc đã hỏi lại: lượt hỏi mới lo
    showPrep(state);
    // đang chuẩn bị: hỏi lại tới khi xong; đã xin chuẩn bị mà máy đang bận (idle): thử lại vài lần
    if (state === 'preparing' || (state === 'idle' && prep.started && ++prep.idle <= 10)) {
      prep.poll = setTimeout(askPrep, PREP_POLL_MS);
    }
  }

  function startPrep() {
    clearTimeout(prep.timer);
    if (prep.started || !Tram.state.problem) return;
    prep.started = true;
    askPrep();
  }

  function resetPrep() {
    clearTimeout(prep.timer);
    clearTimeout(prep.poll);
    prep.started = false;
    prep.key = '';
    showPrep('');
    if (Tram.state.problem) prep.timer = setTimeout(startPrep, PREP_START_MS);
  }

  /** Tải đề khác không được: đóng đề đang mở. Giữ lại thì nút Kiểm tra chấm code theo đề cũ (vd đề CLB) trong khi
   * người học tưởng đang chấm đề vừa tải, và nhận WA trên input của một bài khác. → câu báo kèm lỗi ('' nếu chưa mở đề). */
  function dropProblem() {
    const p = Tram.state.problem;
    if (!p) return '';
    Tram.state.problem = null;
    clearResults();
    renderProblem();
    resetPrep();
    document.querySelectorAll('.pkg-item').forEach((b) => b.setAttribute('aria-pressed', 'false'));
    setStep(1);
    return `Đề “${p.title}” đang mở đã được đóng để không chấm nhầm đề.`;
  }

  function renderProblem() {
    const p = Tram.state.problem;
    $('problem-view').hidden = !p;
    $('problem-side').hidden = !p;
    $('problem-side-empty').hidden = !!p;
    $('run-target').hidden = !p;
    const isPkg = !!p && p.source === 'pkg';
    $('reference-box').hidden = isPkg;
    $('reference-pkg-note').hidden = !isPkg;
    if (!p) return;
    $('problem-title').textContent = p.title;
    const srcLabel = p.set_label || { pkg: 'Kho đề', cf: 'Codeforces', paste: 'dán tay', demo: 'ví dụ mẫu' }[p.source] || '';
    $('run-target').innerHTML = `Chấm theo đề: <strong>${escapeHtml(p.title)}</strong>${srcLabel ? ` · ${escapeHtml(srcLabel)}` : ''}`;
    const meta = [`${p.samples.length} ví dụ`, srcLabel];
    if (p.package_id && PKGS) {
      const pk = PKGS.find((x) => x.id === p.package_id);
      if (pk && pk.tests) meta.push(`${pk.tests} test chính thức`);
    }
    $('problem-meta').innerHTML = meta.filter(Boolean).map(escapeHtml).join(' · ') +
      (p.url ? ` · <a href="${escapeAttr(p.url)}" target="_blank" rel="noopener noreferrer">Mở đề gốc<span class="visually-hidden"> (tab mới)</span></a>` : '');
    renderStatement();
    $('samples').innerHTML = p.samples.map((s, i) => `<tr><td>${i + 1}</td>` +
      `<td><pre>${escapeHtml(String(s.input).replace(/\n+$/, ''))}</pre></td>` +
      `<td><pre>${escapeHtml(String(s.output).replace(/\n+$/, ''))}</pre></td></tr>`).join('') ||
      '<tr><td colspan="3" class="muted">Chưa có ví dụ</td></tr>';
    $('code-constraints').value = p.constraints_yaml || '';
    updateConstraintsWarn();
  }

  function statementIsVietnamese(text) {
    const m = String(text || '').match(VI_CHARS);
    // đề dán tay ngắn chỉ có vài chữ có dấu (L17: "Cho hai số nguyên a và b…" từng bị coi là tiếng Anh)
    return !!m && m.length >= Math.max(3, String(text).length / 60);
  }

  // dòng chỉ ghi giới hạn: "Time: 1 second · Memory: 64 megabytes", "Time limit: 2 seconds.", "Giới hạn thời gian: 1 giây"
  const LIMIT_LINE = /^\s*(?:(?:time|memory|giới hạn (?:thời gian|bộ nhớ))(?: limit)?(?: per test)?\s*:?\s*[\d.,]+\s*[^\s·,;]+\s*[·,;]?\s*)+$/i;

  function renderStatement() {
    const p = Tram.state.problem;
    if (!p) return;
    const body = $('problem-body');
    const origVi = statementIsVietnamese(p.statement);
    const tabs = document.querySelector('.stmt-tabs');
    $('tab-en').hidden = origVi;
    $('tab-vi').hidden = origVi;
    tabs.hidden = origVi;
    const showVi = stmtLang === 'vi' && p.statement_vi;
    const text = showVi ? p.statement_vi : p.statement;
    body.setAttribute('lang', showVi || origVi ? 'vi' : 'en');
    body.setAttribute('aria-labelledby', showVi ? 'tab-vi' : 'tab-en');
    if (origVi) body.removeAttribute('aria-labelledby');
    body.setAttribute('aria-label', 'Nội dung đề bài');
    // giới hạn máy chấm dùng cho đề này (L07): đề ghi thì theo đề, không thì mặc định 2 giây · 256 MB
    const lim = p.limits;
    $('prob-limits').hidden = !lim;
    if (lim) {
      const tl = lim.time_limit_s ? `${String(lim.time_limit_s).replace('.', ',')} giây` : '2 giây';
      const ml = `${lim.memory_limit_mb || 256} MB`;
      $('prob-limits').textContent = `Giới hạn mỗi test: ${tl} · ${ml}` +
        (lim.time_limit_s ? '' : ' (đề không ghi giới hạn, máy chấm dùng mặc định)');
    }
    // đã có dòng "Giới hạn mỗi test" ở trên thì bỏ dòng giới hạn gốc của đề cho khỏi lặp (báo cáo 04/12, lỗi 5)
    const shown = lim ? String(text || '').split('\n').filter((l) => !LIMIT_LINE.test(l)).join('\n') : text;
    body.innerHTML = renderMd(shown, { dropSamples: p.samples.length > 0, dropTitle: true }) ||
      '<p class="muted">Đề không có phần mô tả.</p>';
    $('tab-en').setAttribute('aria-selected', String(!showVi));
    $('tab-vi').setAttribute('aria-selected', String(!!showVi));
    $('tab-en').tabIndex = showVi ? -1 : 0;
    $('tab-vi').tabIndex = showVi ? 0 : -1;
    const badge = $('mt-badge');
    badge.hidden = !showVi;
    badge.textContent = p.statement_vi_via ? `Bản dịch máy (${p.statement_vi_via})` : 'Bản dịch máy';
  }

  async function showVietnamese() {
    const p = Tram.state.problem;
    if (!p) return;
    if (!p.statement_vi) {
      if (isBlank(p.statement)) return;
      const tab = $('tab-vi');
      tab.setAttribute('aria-busy', 'true');
      tab.textContent = 'Đang dịch…';
      try {
        const data = await api('/api/translate/vi', { text: p.statement });
        p.statement_vi = data.translated || '';
        p.statement_vi_via = data.via || '';
      } catch (e) {
        showIngestError('Không dịch được đề sang tiếng Việt.', e.message);
        return;
      } finally {
        tab.removeAttribute('aria-busy');
        tab.textContent = 'Tiếng Việt';
      }
    }
    stmtLang = 'vi';
    renderStatement();
    $('tab-vi').focus();
  }

  function initStatementTabs() {
    $('tab-en').addEventListener('click', () => { stmtLang = 'orig'; renderStatement(); });
    $('tab-vi').addEventListener('click', () => { showVietnamese(); });
    document.querySelector('.stmt-tabs').addEventListener('keydown', (e) => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
      e.preventDefault();
      if (stmtLang === 'vi' && (e.key === 'ArrowLeft' || e.key === 'ArrowRight' || e.key === 'Home')) {
        stmtLang = 'orig'; renderStatement(); $('tab-en').focus();
      } else {
        showVietnamese();
      }
    });
  }

  /** Máy chủ ghi "# Không đọc được cận trong đề, đang dùng mặc định: n ≤ 30…" ở đầu ràng buộc khi đề không ghi được
   *  cận của một biến (src/problem_ingest/ingest.py ASSUMED_MARK): test sinh ra có thể nhỏ hơn đề nhiều. */
  function assumedBounds(text) {
    const m = /^# Không đọc được cận trong đề, đang dùng mặc định: (.*)$/m.exec(text || '');
    return m ? m[1].replace(/\. Sửa theo đề nếu sai\.$/, '') : '';
  }

  /** Mục "Tùy chọn nâng cao" (ràng buộc, lời giải tham chiếu, cách chấm) chỉ cho Giảng viên / Quản trị, và khi máy
   *  chủ tắt đăng nhập (chạy một mình). Góp ý 19/11/2026: sinh viên không cần xem. Các giá trị tự lấy từ đề vẫn dùng khi
   *  chấm, chỉ không hiện ra. */
  function canTune() {
    const st = (window.DoanAuth && window.DoanAuth.state) || {};
    if (!st.auth) return true;
    return !!(st.user && ['staff', 'admin'].includes(st.user.role));
  }

  function applyTuneAccess() {
    $('opts-box').hidden = !canTune();
    updateConstraintsWarn();
  }

  /** "n từ 0 đến 10^18 · độ dài s từ 1 đến 100" theo input_format của ô ràng buộc (YAML do máy chủ in ra). */
  function constraintSummary(text) {
    const items = [];
    const sums = [];
    let cur = null;
    let sub = null;  // khối lồng: weight của cạnh (B12), sum_limits ở gốc
    (text || '').split('\n').forEach((ln) => {
      const m = /^\s*-\s*name:\s*(\S+)/.exec(ln);
      if (m) { cur = { name: m[1] }; items.push(cur); sub = null; return; }
      if (/^sum_limits:\s*$/.test(ln)) { cur = null; sub = 'sum'; return; }
      if (/^\S/.test(ln)) { cur = null; sub = null; return; }
      if (sub === 'sum') { const s2 = /^\s+(\w+):\s*(\d+)\s*$/.exec(ln); if (s2) sums.push(s2); return; }
      if (cur && /^\s+weight:\s*$/.test(ln)) { cur.weight = { values: [] }; sub = cur.weight; return; }
      if (sub && cur && sub === cur.weight) {
        const w = /^\s+(name|min|max):\s*(-?[\w.]+)\s*$/.exec(ln) || /^\s+-\s*()(-?\d+)\s*$/.exec(ln);
        if (w) { if (w[1]) sub[w[1]] = w[2]; else sub.values.push(w[2]); return; }
        if (/^\s+values:\s*$/.test(ln)) return;
        if (/^\s{0,4}\w/.test(ln)) sub = null;
      }
      const kv = /^\s+(type|min|max|min_len|max_len|allow_self_loops):\s*(-?[\w.]+)\s*$/.exec(ln);
      if (cur && kv) cur[kv[1]] = kv[2];
    });
    const num = (v) => {
      const n = Number(v);
      if (!Number.isFinite(n)) return String(v);
      const e = Math.log10(Math.abs(n));
      return Math.abs(n) >= 1e6 && Number.isInteger(e) ? `${n < 0 ? '-' : ''}10^${e}` : n.toLocaleString('vi-VN');
    };
    return items.map((f) => {
      if (f.type === 'string') return f.max_len != null ? `độ dài ${f.name} từ ${num(f.min_len ?? 1)} đến ${num(f.max_len)}` : null;
      if (f.type === 'edge_list') {  // B12: miền thành phần thứ ba và u ≠ v hiện ra để người học đối chiếu với đề
        const w = f.weight || {};
        const parts = [w.values && w.values.length ? `${w.name || 'w'} ∈ {${w.values.join(', ')}}`
          : w.min != null && w.max != null ? `${w.name || 'w'} từ ${num(w.min)} đến ${num(w.max)}` : '',
        f.allow_self_loops === 'false' ? 'u ≠ v' : ''].filter(Boolean);
        return parts.length ? `cạnh: ${parts.join(', ')}` : null;
      }
      return f.min != null && f.max != null ? `${f.name} từ ${num(f.min)} đến ${num(f.max)}` : null;
    }).concat(sums.map((x) => `tổng ${x[1]} ≤ ${num(x[2])}`)).filter(Boolean).join(' · ');
  }

  /** Dòng "Ràng buộc đang dùng" dưới đề: trích sai cận (0 ≤ n đọc thành 1) trước đây chỉ thấy được trong "Tùy chọn nâng
   *  cao" (thử theo tên đề tài 04/12/2026). Ghi chú nới cận theo ví dụ của máy chủ đi kèm. */
  function renderConstraintLine(text) {
    const sum = constraintSummary(text);
    const widened = /^# Ví dụ trong đề nằm ngoài cận đọc được, đã nới cận: (.*?)\. Kiểm lại theo đề\.$/m.exec(text || '');
    $('prob-constraints').hidden = !sum;
    $('prob-constraints-text').textContent = sum ? `Ràng buộc đang dùng để sinh test: ${sum}` +
      (widened ? ` (đã nới theo ví dụ trong đề: ${widened[1]})` : '') : '';
    $('prob-constraints-edit').hidden = !canTune();
  }

  function updateConstraintsWarn() {
    const text = $('code-constraints').value;
    renderConstraintLine(text);
    const empty = isEmptyConstraints(text);
    const assumed = empty ? '' : assumedBounds(text);
    const tune = canTune();
    $('constraints-warn').hidden = !empty;
    $('constraints-warn').textContent = tune ? 'Chưa có ràng buộc đầu vào: chỉ chấm ví dụ trong đề. Mở "Tùy chọn nâng cao" để điền.'
      : 'Đề chưa đọc được ràng buộc đầu vào: hệ thống chỉ chấm được các ví dụ trong đề.';
    $('constraints-assumed').hidden = !assumed;
    $('constraints-assumed').textContent = assumed
      ? `Không đọc được cận trong đề, đang dùng mặc định ${assumed}: test sinh ra có thể không chạm cỡ tối đa của đề.` +
        (tune ? ' Mở "Tùy chọn nâng cao" → Ràng buộc để sửa theo đề rồi xóa dòng # ở đầu.' : '') : '';
    if ((empty || assumed) && Tram.state.problem && tune) $('opts-box').open = true;
  }

  function setSource(src) {
    const club = src === 'club';
    $('src-club').hidden = !club;
    $('src-cf').hidden = club;
    $(club ? 'src-club-radio' : 'src-cf-radio').checked = true;
    storeSet('doantn.source', src);
  }

  async function loadPackages() {
    const list = $('pkg-list');
    try {
      const [data, cls] = await Promise.all([api('/api/problems'), api('/api/classes').catch(() => ({}))]);
      PKGS = Array.isArray(data.problems) ? data.problems : [];
      SETS = Array.isArray(cls.study) ? cls.study : [];
      renderPkgSet();
      showSeed(data.seed);
      const saved = storeGet('doantn.source');
      // sinh viên trong lớp: mặc định mở bộ đề lớp, trừ khi chính họ đã bấm chọn Codeforces / dán đề
      const picked = storeGet('doantn.source.picked');
      if (!Tram.state.problem && ((PKGS.length && saved !== 'cf') || (SETS.length && picked !== 'cf'))) setSource('club');
    } catch (e) {
      PKGS = null;
      list.innerHTML = `<p class="muted small">Không tải được kho đề (${escapeHtml(e.message)}).</p>`;
    }
  }

  const dayVi = (ts) => new Date(ts * 1000).toLocaleDateString('vi-VN');
  const SET_STATUS = { ac: '✓ đã AC', tried: 'đã nộp, chưa AC', new: 'chưa nộp' };

  /** Danh sách đề theo bộ đang chọn: bộ đề một lớp (thứ tự giảng viên giao, trạng thái của mình, hạn, đề làm tiếp) hoặc
   *  kho đề chung. Chọn bộ nào được nhớ trong trình duyệt; mặc định là lớp mới vào gần nhất. */
  function renderPkgSet() {
    const sel = $('pkg-set');
    const saved = storeGet('doantn.pkgset');
    sel.innerHTML = SETS.map((c) => `<option value="${escapeAttr(c.id)}">Lớp ${escapeHtml(c.name)} · ${c.solved}/${c.problems.length} đề AC</option>`).join('') +
      '<option value="">Kho đề chung</option>';
    sel.value = saved === '' || SETS.some((c) => String(c.id) === saved) ? saved : SETS.length ? String(SETS[0].id) : '';
    $('pkg-set-row').hidden = !SETS.length;
    const set = SETS.find((c) => String(c.id) === sel.value);
    const list = $('pkg-list');
    const now = Date.now() / 1000;
    if (set) {
      list.innerHTML = set.problems.map((p, i) => {
        const past = p.due && p.due < now && p.status !== 'ac';
        const late = past && p.status === 'new';  // chỉ tô đỏ bài chưa nộp mà đã quá hạn (góp ý 05/12/2026)
        const meta = [SET_STATUS[p.status] || '', p.due ? `hạn ${dayVi(p.due)}${past ? ' (đã qua)' : ''}` : ''].filter(Boolean).join(' · ');
        return `<div role="listitem"><button type="button" class="pkg-item" aria-pressed="false" data-pkg="${escapeAttr(p.id)}" data-status="${escapeAttr(p.status)}">` +
          `<span class="pkg-title">${i + 1}. ${escapeHtml(p.title)}${p.id === set.next ? ' <span class="badge badge-info">làm tiếp</span>' : ''}</span>` +
          `<span class="pkg-meta${late ? ' is-late' : ''}">${escapeHtml(meta)}</span>` +
          (p.note ? `<span class="pkg-meta">${escapeHtml(p.note)}</span>` : '') + '</button></div>';
      }).join('') || '<p class="muted small">Giảng viên chưa giao đề nào cho lớp này. Chọn "Kho đề chung" để luyện thêm.</p>';
    } else if (!PKGS.length) {
      list.innerHTML = '<p class="muted small">Kho đề trống. Bấm "Tạo bộ đề mẫu" (24 bài benchmark, vài phút) ' +
        'hoặc mở một đề, dán lời giải tham chiếu rồi bấm "Thêm đề này vào kho riêng của tôi".</p>';
    } else {
      list.innerHTML = PKGS.map((p) => `<div role="listitem"><button type="button" class="pkg-item" aria-pressed="false" data-pkg="${escapeAttr(p.id)}">` +
        `<span class="pkg-title">${escapeHtml(p.title || p.id)}</span>` +
        `<span class="pkg-meta">${escapeHtml([p.topic || '', p.tests != null ? `${p.tests} test chính thức` : '', p.samples != null ? `${p.samples} ví dụ` : ''].filter(Boolean).join(' · '))}</span>` +
        '</button></div>').join('');
    }
    const cur = Tram.state.problem && Tram.state.problem.package_id;
    list.querySelectorAll('.pkg-item').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.pkg === cur)));
  }

  /** Sau mỗi lượt chấm đề trong kho: cập nhật trạng thái bộ đề lớp (đã AC, đề làm tiếp). */
  async function refreshSets() {
    if (!SETS.length) return;
    try {
      SETS = (await api('/api/classes')).study || [];
      renderPkgSet();
    } catch (e) { /* giữ danh sách cũ */ }
  }

  /** Tiến độ tạo bộ đề mẫu (server chạy nền): còn chạy → hỏi lại sau 3 giây, xong → tải lại danh sách. */
  function showSeed(seed) {
    const btn = $('btn-pkg-seed');
    const st = $('pkg-seed-status');
    const running = !!(seed && seed.running);
    btn.hidden = !running && PKGS && PKGS.length > 0;
    btn.disabled = running;
    st.hidden = !(seed && seed.total);
    if (seed && seed.total) {
      st.textContent = running ? `Đang tạo bộ đề mẫu: ${seed.done}/${seed.total} bài…`
        : `Đã tạo ${seed.done - seed.failed.length}/${seed.total} bài.${seed.failed.length ? ` Lỗi: ${seed.failed.join('; ')}` : ''}`;
    }
    if (running) setTimeout(loadPackages, 3000);
  }

  async function seedPackages() {
    $('btn-pkg-seed').disabled = true;
    try {
      const data = await api('/api/packages/seed', {});
      showSeed(data.seed);
    } catch (e) {
      $('btn-pkg-seed').disabled = false;
      $('pkg-seed-status').hidden = false;
      $('pkg-seed-status').textContent = e.message;
    }
  }

  async function addPackage() {
    const st = $('pkg-add-status');
    const prob = Tram.state.problem;
    st.hidden = false;
    if (!prob) { st.textContent = 'Mở một đề trước (link Codeforces hoặc dán đề).'; return; }
    const btn = $('btn-pkg-add');
    btn.disabled = true;
    st.textContent = 'Đang kiểm lời giải trên ví dụ và sinh test…';
    try {
      const data = await api('/api/packages/add', {
        problem: { title: prob.title, statement: prob.statement, samples: prob.samples, constraints_yaml: $('code-constraints').value },
        reference: $('code-reference').value, meta: { visibility: 'private' }
      });
      st.textContent = `Đã thêm "${data.problem || data.id}" vào kho riêng của bạn: ${data.tests} test. Đưa ra kho chung hay giao cho lớp ở trang Quản lý.`;
      loadPackages();
    } catch (e) {
      st.textContent = e.message;
    } finally {
      btn.disabled = false;
    }
  }

  async function loadPackage(id) {
    const btn = document.querySelector(`#pkg-list [data-pkg="${CSS.escape(id)}"]`);
    const set = SETS.find((c) => String(c.id) === $('pkg-set').value && c.problems.some((p) => p.id === id)) ||
      SETS.find((c) => c.problems.some((p) => p.id === id));
    setIngestBusy('Đang mở đề…');
    loadingProblem++;
    try {
      const data = await api(`/api/problem?id=${encodeURIComponent(id)}`);
      document.querySelectorAll('.pkg-item').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
      setSource('club');  // mở từ Lịch sử bài nộp khi đang ở tab Codeforces: link cũ trong ô không còn là đề đang mở
      setProblem(normalizeProblem(data.problem || {}, { source: 'pkg', package_id: id, set_label: set ? `Bộ đề lớp ${set.name}` : '' }),
        set ? 'Bộ đề lớp' : 'Kho đề');
    } catch (e) {
      showIngestError('Không mở được đề trong kho đề.', [e.message, dropProblem()]);
    } finally {
      loadingProblem--;
    }
  }

  /* ---------- Lớp của tôi (src/classroom.py): vào lớp bằng mã giảng viên phát ---------- */
  async function loadMyClasses() {
    const list = (await api('/api/classes')).classes || [];
    $('cl-mine').innerHTML = list.map((c) =>
      `<li><span>${escapeHtml(c.name)}${c.archived ? ' (đã đóng)' : ''} · <span class="hint">${escapeHtml(c.owner)}</span></span>
        <button type="button" class="btn btn-ghost btn-sm" data-leave="${escapeAttr(c.id)}" data-name="${escapeAttr(c.name)}">Rời lớp</button></li>`).join('') ||
      '<li class="hint">Bạn chưa vào lớp nào.</li>';
  }

  async function openClasses() {
    const dlg = $('dlg-classes');
    $('cl-join-note').textContent = '';
    if (!dlg.open) dlg.showModal();
    try { await loadMyClasses(); } catch (e) { $('cl-join-note').textContent = e.message; }
  }

  function initClasses() {
    document.addEventListener('click', (e) => { if (e.target.closest('#btn-classes')) openClasses(); });
    $('cl-join').addEventListener('submit', async (e) => {
      e.preventDefault();
      const note = $('cl-join-note');
      try {
        const d = await api('/api/classes/join', { code: $('cl-join-code').value });
        $('cl-join-code').value = '';
        await loadMyClasses();
        note.textContent = `Đã vào lớp “${d.class.name}”. Bộ đề của lớp hiện ở mục Bộ đề trên trang chấm.`;
        storeSet('doantn.pkgset', String(d.class.id));
        loadPackages().then(() => setSource('club'));  // vừa vào lớp: mở ngay bộ đề của lớp
      } catch (ex) { note.textContent = ex.message; }
    });
    $('cl-mine').addEventListener('click', async (e) => {
      const b = e.target.closest('[data-leave]');
      if (!b || !(await DoanUI.confirm('', { title: `Rời lớp “${b.dataset.name}”?`, ok: 'Rời lớp', danger: true }))) return;
      try {
        await api('/api/classes/leave', { id: Number(b.dataset.leave) });
        await loadMyClasses();
        loadPackages();
        $('cl-join-note').textContent = '';
      } catch (ex) { $('cl-join-note').textContent = ex.message; }
    });
  }

  /* ---------- Lịch sử bài nộp (bật đăng nhập: bảng submissions, src/auth.py) ---------- */
  async function openHistory() {
    const dlg = $('dlg-history');
    const rows = $('history-rows');
    rows.innerHTML = '<tr><td colspan="5" class="hint">Đang tải…</td></tr>';
    if (!dlg.open) dlg.showModal();
    try {
      const list = (await api('/api/submissions')).submissions || [];
      rows.innerHTML = window.DoanAuth.subRows(list, { action: 'Mở code' }) ||
        '<tr><td colspan="5" class="hint">Chưa nộp bài nào. Bấm Chấm bài, kết quả sẽ được lưu ở đây.</td></tr>';
    } catch (e) {
      rows.innerHTML = `<tr><td colspan="5" class="hint">${escapeHtml(e.message)}</td></tr>`;
    }
  }

  /* ---------- Lộ trình học (GET /api/roadmap, src/roadmap.py) ---------- */
  const RM_STATUS = { ac: ['✓', 'đã AC'], tried: ['•', 'đã nộp, chưa AC'], new: ['', 'chưa nộp'] };

  function roadmapHtml(d) {
    const classes = (d.classes || []).map((c) => {
      const next = c.problems.find((p) => p.id === c.next);
      const head = !c.problems.length ? 'giảng viên chưa giao đề' : `${c.solved}/${c.problems.length} đề AC`;
      return `<li class="rm-topic${c.next ? ' is-current' : c.problems.length ? ' is-done' : ''}"><div class="rm-head">` +
        `<span class="rm-title">Lớp ${escapeHtml(c.name)}</span><span class="rm-count">${escapeHtml(head)}</span></div>` +
        (next ? `<button type="button" class="btn btn-secondary btn-sm rm-next" data-rm-pkg="${escapeAttr(next.id)}">Làm tiếp: ${escapeHtml(next.title)}` +
          `${next.due ? ` (hạn ${escapeHtml(dayVi(next.due))})` : ''}</button>` : c.problems.length ? '<p class="small">Bạn đã AC mọi đề của lớp.</p>' : '') +
        `<div class="rm-probs">${c.problems.map((p) => pkgBtn({ ...p, available: true })).join('')}</div></li>`;
    }).join('');
    const own = roadmapTopicsHtml(d);
    return classes ? `<h3 class="sub-title">Bộ đề lớp của bạn</h3><ol class="rm-list">${classes}</ol>` +
      `<h3 class="sub-title">Lộ trình chung</h3>${own}` : own;
  }

  function pkgBtn(p) {
    const [icon, label] = RM_STATUS[p.status] || RM_STATUS.new;
    if (!p.available) {
      return `<span class="rm-prob is-missing" title="Chưa có trong kho đề">${escapeHtml(p.title)}` +
        '<span class="small"> · chưa có trong kho</span></span>';
    }
    return `<button type="button" class="rm-prob" data-rm-pkg="${escapeAttr(p.id)}" data-status="${escapeAttr(p.status)}">` +
      `${icon ? `<span aria-hidden="true">${icon}</span> ` : ''}${escapeHtml(p.title)}<span class="visually-hidden"> (${label})</span></button>`;
  }

  function roadmapTopicsHtml(d) {
    let html = '';
    if (!d.progress) {
      html += '<p class="hint">Máy chủ đang tắt đăng nhập nên chưa biết bài nào của ai: lộ trình hiện không kèm tiến độ và gợi ý.</p>';
    }
    if ((d.suggestions || []).length) {
      html += '<div class="callout callout-info rm-suggest"><p><strong>Gợi ý cho bạn</strong></p><ul>' + d.suggestions.map((s) =>
        `<li><p>Lỗi <strong>${escapeHtml(s.label)}</strong> gặp ở ${s.problems} bài trong ${d.recent} lần nộp gần nhất. ${escapeHtml(s.tip)}</p>` +
        (s.next ? `<button type="button" class="btn btn-secondary btn-sm rm-next" data-rm-pkg="${escapeAttr(s.next.id)}">` +
          `Làm tiếp: ${escapeHtml(s.next.title)}${s.next.status === 'tried' ? ' (đã nộp, chưa AC)' : ''}</button>`
          : `<p class="small muted">${!s.topics.length ? 'Lộ trình chưa có chủ đề luyện lỗi này.'
            : !s.available ? `Chủ đề ${escapeHtml(s.topics.join(', '))} chưa có bài nào trong kho đề.`
              : `Bạn đã AC mọi bài của chủ đề ${escapeHtml(s.topics.join(', '))}.`}</p>`) + '</li>').join('') + '</ul></div>';
    }
    const topics = d.topics || [];
    if (!topics.length) return html + '<p class="hint">Giảng viên chưa soạn lộ trình.</p>';
    if (d.progress && d.current == null && topics.some((t) => t.total)) {
      html += '<p class="callout callout-info">Bạn đã AC mọi bài đang có trong lộ trình.</p>';
    }
    const missing = topics.reduce((n, t) => n + (t.missing || 0), 0);
    if (topics.every((t) => !t.total)) {
      html += '<p class="hint">Kho đề chưa có bài nào của lộ trình này. Giảng viên bấm "Tạo bộ đề mẫu" hoặc soạn lại lộ trình ở trang Quản lý.</p>';
    } else if (missing) {  // báo cáo kiểm thử 03/12/2026, L05: bài thiếu hiện mã thô, bấm không phản hồi, không nói vì sao
      html += `<p class="hint">${missing} bài của lộ trình chưa có trong kho đề (hiện mờ, chưa mở được). Giảng viên bấm ` +
        '"Tạo bộ đề mẫu" ở Bộ đề CLB hoặc Quản lý › Kho đề để thêm, hoặc soạn lại lộ trình.</p>';
    }
    html += '<ol class="rm-list">' + topics.map((t, i) => {
      const state = t.done ? 'is-done' : i === d.current ? 'is-current' : d.current != null && i > d.current ? 'is-later' : '';
      const lack = t.missing ? `${t.missing} bài chưa có trong kho` : '';
      const count = [!t.total ? '' : t.done ? '✓ xong' : `${t.solved}/${t.total} bài AC`, lack].filter(Boolean).join(' · ')
        || 'chưa có bài';
      const skills = (t.skills || []).map((k) => d.skills[k] || k);
      return `<li class="rm-topic ${state}"><div class="rm-head"><span class="rm-title">${escapeHtml(t.title)}</span>` +
        `<span class="rm-count">${escapeHtml(count)}${i === d.current ? ' · đang học' : ''}</span></div>` +
        (t.note ? `<p class="small">${escapeHtml(t.note)}</p>` : '') +
        (skills.length ? `<p class="small muted">Luyện lỗi: ${escapeHtml(skills.join(', '))}</p>` : '') +
        `<div class="rm-probs">${t.problems.map((p) => pkgBtn(p)).join('')}</div></li>`;
    }).join('') + '</ol>';
    return html;
  }

  async function openRoadmap() {
    const dlg = $('dlg-roadmap');
    const body = $('roadmap-body');
    body.innerHTML = '<p class="hint">Đang tải…</p>';
    if (!dlg.open) dlg.showModal();
    try {
      body.innerHTML = roadmapHtml(await api('/api/roadmap'));
    } catch (e) {
      body.innerHTML = `<p class="hint">${escapeHtml(e.message)}</p>`;
    }
  }

  /* Nhận xét của giảng viên (src/comments.py): số chưa đọc trên nút Lịch sử; mở bài nộp thì hiện trên ô code. */
  async function refreshCommentBadge() {
    const st = window.DoanAuth && window.DoanAuth.state;
    const btn = $('btn-history');
    if (!btn || !st || !st.auth || !st.user) return;
    let n = 0;
    try { n = (await api('/api/comments/unseen')).count || 0; } catch (e) { return; }
    const ic = window.DoanIcon ? window.DoanIcon('history') : '';
    btn.innerHTML = `${ic}Lịch sử${n ? ` <span class="badge badge-warning">${n}</span>` : ''}`;
    btn.setAttribute('aria-label', n ? `Lịch sử, ${n} nhận xét mới của giảng viên` : 'Lịch sử');
  }

  function showComments(list, problem) {
    const box = $('sub-comments');
    box.hidden = !list.length;
    if (!list.length) { box.innerHTML = ''; return; }
    box.innerHTML = `<p><strong>Nhận xét của giảng viên</strong> về bài nộp “${escapeHtml(problem)}”</p>` + list.map((c) =>
      `<div class="sc-item"><p class="hint">${escapeHtml(c.author_name || c.author)} · ${escapeHtml(new Date(c.ts * 1000).toLocaleString('vi-VN'))}` +
      `${c.seen ? '' : ' · <span class="badge badge-warning">mới</span>'}</p><p class="sc-text">${escapeHtml(c.text)}</p></div>`).join('');
  }

  // Hội thoại với trợ giảng của một bài nộp (GET /api/submission → chat, bảng qa_answers): mở lại từ Lịch sử
  function chatTranscript(chat, { live }) {
    return chat.map((m) => {
      const a = answerHtml({ answer: m.answer, intent: m.intent, llm: m.llm });
      const asked = new Date(m.ts * 1000).toLocaleString('vi-VN');
      return `<div class="msg user"><div class="msg-who">Bạn hỏi · <span class="hint">${escapeHtml(asked)}</span></div>` +
        `<div class="msg-text">${escapeHtml(m.question)}</div></div>` +
        `<div class="msg"><div class="msg-who">${a.who}</div><div class="msg-text">${a.html}</div>` +
        `${live && m.helpful == null && worthVote(m) ? voteHtml(m.id) : ''}</div>`;
    }).join('');
  }

  async function openSubmission(id) {
    $('dlg-history').close();
    let s;
    let notes = [];
    let chat = [];
    try {
      const d = await api(`/api/submission?id=${encodeURIComponent(id)}`);
      s = d.submission;
      notes = d.comments || [];
      chat = d.chat || [];
    } catch (e) {
      showIngestError('Không mở được bài nộp.', e.message);
      return;
    }
    const cur = $('code-buggy').value;
    if (!isBlank(cur) && cur.trim() !== s.code.trim()) {
      const ok = await confirmDialog({ title: 'Mở code đã nộp?', text: `Thay code trong trình soạn bằng bài nộp “${s.problem}”?`,
        ok: 'Thay', cancel: 'Giữ code hiện tại' });
      if (!ok) return;
    }
    if (s.package) await loadPackage(s.package);
    setLanguage(['cpp', 'python', 'pypy'].includes(s.language) ? s.language : 'cpp');
    $('code-buggy').value = s.code;
    showComments(notes, s.problem);
    if (notes.length) refreshCommentBadge();
    onEditorInput();
    $('code-buggy').focus();
    // lượt chấm còn lưu trên máy chủ (7 ngày, src/runstore.py): mở lại cả kết quả và hội thoại để xem, hỏi tiếp, xin
    // gợi ý tiếp, không phải chấm lại. Đề Codeforces / dán tay (không có trong kho đề) lấy lại từ đề lưu cùng lượt chấm;
    // trước 22/11/2026 chỉ đề trong kho đề mở lại được, còn lại phải chấm lại.
    const runId = s.summary && s.summary.run_id;
    let d = null;
    try {
      if (!runId) throw new Error('không có lượt chấm lưu');
      d = await api(`/api/run?run_id=${encodeURIComponent(runId)}`);
    } catch (e) { d = null; }
    if (d && !s.package) {
      // đề lưu cùng lượt chấm không kèm giới hạn: lấy giới hạn máy chấm đã dùng (result.limits, L07)
      const lim = d.result && d.result.limits;
      const limits = lim ? { time_limit_s: lim.from_statement ? lim.time_limit_s : null,
        memory_limit_mb: lim.memory_limit_mb } : null;
      if (d.problem) {
        setProblem(normalizeProblem({ limits, ...d.problem }, { source: 'history', set_label: 'mở lại từ Lịch sử' }),
          'Lịch sử');
      }
      else d = null;  // lượt chấm cũ không lưu đề: không đoán đề
    }
    if (d) {
      onRunDone({ ...d, submission_id: s.id }, { code: s.code, language: s.language }, { replay: true });
      if (chat.length) {
        $('chat-box').innerHTML = chatTranscript(chat, { live: true });
        $('chat-box').scrollTop = $('chat-box').scrollHeight;
      }
      return;
    }
    // hết hạn lưu, đề không thuộc kho đề: nạp lại từ link Codeforces đã lưu cùng bài nộp; không có link thì đề đang
    // mở là đề khác, Kiểm tra phải hỏi trước khi chấm (báo cáo kiểm thử 03/12/2026, L16)
    const url = !s.package && s.summary && s.summary.url;
    if (cfProblemId(url)) {
      $('cf-url').value = url;
      await fetchFromUrl();
    }
    const prob = Tram.state.problem;
    if (!s.package && prob && prob.title !== s.problem) mismatch = s.problem;
    clearResults(); // hết hạn lưu: không để kết quả của một bài nộp khác nằm dưới code vừa mở
    showExpired(s, chat);
  }

  // Lượt chấm không mở lại được (quá hạn lưu 7 ngày, hoặc không lưu được): vẫn còn code (submissions) và hội thoại
  // (qa_answers, 365 ngày) để xem lại
  function showExpired(s, chat) {
    const box = $('sub-history');
    box.hidden = false;
    // đề trong kho đề đã nạp lại ở trên; đề Codeforces / dán tay chỉ lưu cùng lượt chấm nên phải tải lại
    const again = s.package ? 'bấm Kiểm tra để chấm lại.'
      : `đề “${escapeHtml(s.problem)}” không thuộc kho đề nên cũng hết hạn: tải lại đề (link Codeforces hoặc dán đề) rồi bấm Kiểm tra.`;
    // chỉ nói "giữ 7 ngày" khi bài nộp đã quá 7 ngày (báo cáo kiểm thử 03/12/2026, L03: bài 4 ngày tuổi cũng bị báo
    // vậy, trong khi lượt chấm mất vì quá lớn để lưu hoặc máy chủ khởi động lại trước khi ghi)
    const old = s.ts && Date.now() / 1000 - s.ts > 7 * 86400;
    box.innerHTML = (old ? '<p><strong>Kết quả chấm của bài nộp này không còn lưu</strong> (máy chủ giữ lượt chấm 7 ngày). '
      : '<p><strong>Kết quả chấm của bài nộp này không lưu lại được</strong> (máy chủ khởi động lại trước khi ghi xong, ' +
        'hoặc ghi vào cơ sở dữ liệu bị lỗi). ') +
      `Code đã mở lại ở trên; ${again}</p>` +
      (chat.length ? `<details open><summary>Hội thoại với trợ giảng (${chat.length} câu hỏi)</summary>` +
        `<div class="chat-log">${chatTranscript(chat, { live: false })}</div></details>` : '');
  }

  async function fetchFromUrl() {
    const url = $('cf-url').value.trim();
    if (!url) {
      showIngestError('Nhập link bài Codeforces trước.');
      $('cf-url').focus();
      return;
    }
    const btn = $('btn-fetch');
    btn.disabled = true;
    btn.textContent = 'Đang tải…';
    setIngestBusy('Đang tải đề…');
    loadingProblem++;
    try {
      const data = await api('/api/ingest/url', { url });
      setProblem(normalizeProblem(data.problem || {}, { source: 'cf', url: (data.problem && data.problem.source_url) || url }), 'Codeforces');
    } catch (e) {
      // tiêu đề theo nguyên nhân: link sai, máy chủ không ra được mạng, hay Codeforces chặn / đổi HTML
      const msg = e.message || '';
      const head = /Chỉ hỗ trợ URL|URL trống/.test(msg) ? 'Link này không phải bài trên codeforces.com.'
        : /Không kết nối được/.test(msg) ? 'Máy chủ không tải được Codeforces — hãy dán đề.'
          : 'Codeforces chặn tải tự động — hãy dán đề.';
      showIngestError(head, [msg, dropProblem()], [{ label: 'Mở ô dán đề', run: openPasteBox }, { label: 'Ví dụ mẫu', run: loadDemo }]);
    } finally {
      loadingProblem--;
      btn.disabled = false;
      btn.textContent = 'Tải đề';
    }
  }

  async function applyPaste() {
    const text = $('problem-paste').value;
    if (isBlank(text)) {
      showIngestError('Ô dán đề đang trống.');
      $('problem-paste').focus();
      return;
    }
    const btn = $('btn-paste');
    btn.disabled = true;
    setIngestBusy('Đang đọc đề đã dán…');
    loadingProblem++;
    try {
      const data = await api('/api/ingest/paste', { text });
      const url = $('cf-url').value.trim();
      setProblem(normalizeProblem(data.problem || {}, { source: 'paste', url: (data.problem && data.problem.source_url) || (cfProblemId(url) ? url : '') }), 'dán tay');
    } catch (e) {
      showIngestError('Không đọc được đề đã dán.', [e.message, dropProblem()]);
    } finally {
      loadingProblem--;
      btn.disabled = false;
    }
  }

  /* Quét ảnh đề (ui/ocr.js, chạy trên trình duyệt): chữ đọc được nối vào ô dán, người dùng sửa rồi mới bấm "Dùng đề
     này". Số trông như lũy thừa mất dấu mũ (105, 109, 1018) được nêu ra vì đọc nhầm là sai giới hạn của đề. */
  const OCR_MAX_FILES = 4;

  async function scanImages(files) {
    const btn = $('btn-ocr');
    if (btn.disabled || !files.length) return;
    if (files.length > OCR_MAX_FILES) {
      showIngestError(`Mỗi lần quét tối đa ${OCR_MAX_FILES} ảnh.`);
      return;
    }
    const box = $('problem-paste');
    const use = $('btn-paste');
    btn.disabled = use.disabled = true;
    let done = 0;
    let read = '';
    try {
      for (const f of files) {
        const at = files.length > 1 ? `Ảnh ${done + 1}/${files.length}: ` : '';
        const img = await createImageBitmap(f).catch(() => { throw new Error(`Không mở được "${f.name}". Hãy dùng ảnh PNG hoặc JPEG.`); });
        const text = await window.DoanOcr.read(img, (msg) => setIngestBusy(at + msg));
        if (!text) throw new Error('Không thấy chữ trong ảnh. Hãy chụp thẳng, rõ và đủ sáng rồi thử lại.');
        box.value = (isBlank(box.value) ? '' : box.value.trimEnd() + '\n\n') + text;
        read += text + '\n';
        done++;
      }
      const odd = [...new Set(read.match(/(?<![\d^.])10(?:[4-9]|1[0-8])(?![\d.])/g) || [])];
      setIngestOk('Đã đọc xong ảnh. So lại số mũ, dấu ≤, giới hạn và ví dụ với ảnh rồi bấm "Dùng đề này".' +
        (odd.length ? ` <strong>Có thể mất dấu mũ: ${odd.map((n) => `${n} (10^${n.slice(2)}?)`).join(', ')}.</strong>` : ''));
      box.focus();
    } catch (e) {
      showIngestError(files.length > 1 ? `Không đọc được ảnh ${done + 1}/${files.length}.` : 'Không đọc được ảnh.', e.message);
    } finally {
      btn.disabled = use.disabled = false;
    }
  }

  async function loadDemo() {
    setSource('cf');
    let replace = true;
    const cur = lang === 'cpp' ? $('code-buggy').value : buffers.cpp;
    if (!isBlank(cur) && cur.trim() !== DEMO.code.trim()) {
      replace = await confirmDialog({
        title: 'Dùng code mẫu?',
        text: 'Thay code C++ hiện tại bằng code mẫu (có lỗi)?',
        ok: 'Thay',
        cancel: 'Giữ code của tôi'
      });
    }
    setLanguage('cpp');
    if (replace) {
      $('code-buggy').value = DEMO.code;
      buffers.cpp = DEMO.code;
      onEditorInput();
    }
    $('cf-url').value = DEMO.url;  // ô link khớp đề đang mở, Kiểm tra không báo "link chưa được tải"
    setProblem(normalizeProblem(DEMO, { source: 'demo' }), 'ví dụ mẫu');
    if (replace) {
      setIngestOk('<span class="badge badge-success">OK</span> Đã tải đề mẫu và code mẫu có lỗi');
    }
  }

  function initProblem() {
    document.querySelectorAll('input[name="src"]').forEach((r) => r.addEventListener('change', () => {
      if (!r.checked) return;
      setSource(r.value);
      storeSet('doantn.source.picked', r.value);
    }));
    $('btn-fetch').addEventListener('click', fetchFromUrl);
    $('cf-url').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); fetchFromUrl(); } });
    $('btn-paste').addEventListener('click', applyPaste);
    $('btn-ocr').addEventListener('click', () => $('ocr-files').click());
    $('ocr-files').addEventListener('change', (e) => {
      const files = [...e.target.files];
      e.target.value = ''; // chọn lại đúng ảnh đó vẫn có sự kiện change
      scanImages(files);
    });
    $('problem-paste').addEventListener('paste', (e) => {
      const files = [...e.clipboardData.files].filter((f) => f.type.startsWith('image/'));
      if (!files.length || e.clipboardData.getData('text/plain')) return;
      e.preventDefault();
      scanImages(files);
    });
    $('btn-pkg-seed').addEventListener('click', seedPackages);
    $('btn-pkg-add').addEventListener('click', addPackage);
    $('btn-demo').addEventListener('click', loadDemo);
    $('btn-roadmap').addEventListener('click', openRoadmap);
    document.addEventListener('click', (e) => { if (e.target.closest('#btn-roadmap-top')) openRoadmap(); });
    $('pkg-list').addEventListener('click', (e) => {
      const b = e.target.closest('[data-pkg]');
      if (b) loadPackage(b.dataset.pkg);
    });
    $('pkg-set').addEventListener('change', () => { storeSet('doantn.pkgset', $('pkg-set').value); renderPkgSet(); });
    $('roadmap-body').addEventListener('click', (e) => {
      const b = e.target.closest('[data-rm-pkg]');
      if (!b) return;
      $('dlg-roadmap').close();
      loadPackage(b.dataset.rmPkg).then(() => $('code-buggy').focus());
    });
    document.addEventListener('click', (e) => { if (e.target.closest('#btn-history')) openHistory(); });
    initClasses();
    initReport();
    $('history-rows').addEventListener('click', (e) => {
      const row = e.target.closest('tr[data-sid]');
      if (row && e.target.closest('.sub-open')) openSubmission(row.dataset.sid);
    });
    $('prob-constraints-edit').addEventListener('click', () => {
      $('opts-box').open = true;
      $('code-constraints').focus();
    });
    $('code-constraints').addEventListener('input', () => {
      if (Tram.state.problem) Tram.state.problem.constraints_yaml = $('code-constraints').value;
      updateConstraintsWarn();
    });
    $('code-buggy').addEventListener('input', startPrep); // bắt đầu gõ code: chuẩn bị đề trong nền
    ['code-constraints', 'code-reference', 'checker-mode', 'checker-eps', 'checker-code', 'checker-lang'].forEach((id) =>
      $(id).addEventListener('change', () => { if (Tram.state.problem) askPrep(); }));
    initStatementTabs();
  }

  /* ================================================================ editor */

  const buffers = { cpp: '', python: '' };   // PyPy dùng chung code với Python
  const bufKey = (l) => (l === 'cpp' ? 'cpp' : 'python');
  let lang = 'cpp';
  let gutterHl = 0;

  function renderGutter() {
    const ta = $('code-buggy');
    const n = Math.max(1, ta.value.split('\n').length);
    let html = '';
    for (let i = 1; i <= n; i++) html += i === gutterHl ? `<span class="hl">${i}</span>` : `<span>${i}</span>`;
    $('gutter-buggy').innerHTML = html;
    $('gutter-buggy').scrollTop = ta.scrollTop;
  }

  function codeChangedSinceRun() {
    const lr = Tram.state.lastRun;
    if (!lr) return false;
    return lang !== lr.language || $('code-buggy').value !== lr.source;
  }

  function updateChangedBadge() {
    $('code-changed').hidden = !(Tram.state.lastRun && codeChangedSinceRun());
  }

  const emitCodeChange = debounce(() => {
    Tram.emit('code-change', { language: lang, changedSinceRun: codeChangedSinceRun() });
  }, 300);

  function onEditorInput() {
    buffers[bufKey(lang)] = $('code-buggy').value;
    gutterHl = 0;
    renderGutter();
    updateChangedBadge();
    emitCodeChange();
  }

  function setLanguage(next) {
    if (next === lang) return;
    buffers[bufKey(lang)] = $('code-buggy').value;
    lang = next;
    Tram.state.language = next;
    $(`lang-${next}`).checked = true;
    const ta = $('code-buggy');
    ta.value = buffers[bufKey(next)] || '';
    const name = Tram.langName(next);
    $('code-label').textContent = `Code ${name}`;
    ta.placeholder = `Dán code ${name} vào đây…`;
    gutterHl = 0;
    renderGutter();
    updateChangedBadge();
    emitCodeChange();
  }

  function selectEditorLine(n) {
    const lr = Tram.state.lastRun;
    const line = Number(n);
    if (!lr || codeChangedSinceRun() || !Number.isInteger(line)) return false;
    const ta = $('code-buggy');
    const lines = ta.value.split('\n');
    if (line < 1 || line > lines.length) return false;
    let start = 0;
    for (let i = 0; i < line - 1; i++) start += lines[i].length + 1;
    $('card-code').scrollIntoView({ behavior: scrollBehavior, block: 'start' });
    ta.focus({ preventScroll: true });
    ta.setSelectionRange(start, start + lines[line - 1].length);
    ta.scrollTop = Math.max(0, (line - 4) * EDITOR_LINE_PX);
    gutterHl = line;
    renderGutter();
    announce(`Đã chọn dòng ${line} trong bài làm.`);
    return true;
  }

  function initEditor() {
    const ta = $('code-buggy');
    ta.value = '';
    ta.addEventListener('input', onEditorInput);
    ta.addEventListener('scroll', () => { $('gutter-buggy').scrollTop = ta.scrollTop; });
    document.querySelectorAll('input[name="lang"]').forEach((r) => r.addEventListener('change', () => { if (r.checked) setLanguage(r.value); }));
    renderGutter();
  }

  /* ================================================================ nộp bài */

  let running = false;
  let runTimer = 0;
  let loadingProblem = 0;  // số lượt tải đề đang chờ: bấm Kiểm tra lúc này sẽ gửi đi đề cũ

  function fmtElapsed(s) {
    if (s < 60) return `${s} giây`;
    return `${Math.floor(s / 60)} phút ${s % 60} giây`;
  }

  /* Bước đang làm của lượt chấm (GET /api/run/progress): máy chấm ghi các giai đoạn đã xong theo thứ tự của
     result.timing; bước đang làm là giai đoạn kế tiếp. Chưa có tệp tiến độ = lượt chấm còn chờ trong hàng đợi. */
  const PROGRESS_ORDER = ['ingest', 'static', 'generation', 'oracle', 'compile', 'small', 'large', 'boundary', 'coverage',
    'llm_branch', 'guided', 'localization', 'complexity', 'judge'];
  const PROGRESS_DOING = {
    dmoj: 'Chạy test của bộ đề', ingest: 'Đọc đề', static: 'Phân tích tĩnh code', generation: 'Sinh test',
    oracle: 'Dựng kết quả đúng cho các test (đề chưa có lời giải: nhờ LLM viết lời giải, bước lâu nhất)',
    compile: 'Biên dịch code', small: 'Chạy test nhỏ', large: 'Chạy test lớn', boundary: 'Đo độ phủ biên',
    coverage: 'Đo độ phủ', llm_branch: 'LLM sinh test khó', guided: 'Sinh thêm test theo độ phủ',
    localization: 'Định vị dòng nghi lỗi', complexity: 'Ước lượng độ phức tạp', judge: 'Tổng hợp kết quả',
    end: 'Soạn giải thích và gửi kết quả'
  };

  function progressDoing(p, llmTests, queue) {
    if (!p && queue && queue.position) {
      const eta = queue.eta_s ? `, ước tính ${fmtElapsed(queue.eta_s)}` : '';
      return `Đang chờ máy chấm rảnh: thứ ${queue.position} trong hàng${eta}`;
    }
    if (!p) return 'Đang gửi bài lên máy chấm';
    const done = p.done || [];
    const last = done[done.length - 1];
    if (!last) return PROGRESS_DOING.ingest;
    if (last === 'dmoj') return PROGRESS_DOING.ingest;
    let i = PROGRESS_ORDER.indexOf(last) + 1;
    if (PROGRESS_ORDER[i] === 'llm_branch' && !llmTests) i++;
    return PROGRESS_DOING[PROGRESS_ORDER[i] || 'end'];
  }

  /* Kết quả sơ bộ: có ngay sau test nhỏ, trong lúc máy chấm còn đo độ phủ và tìm dòng nghi lỗi. */
  function progressEarly(p) {
    const e = p && p.early;
    if (!e) return '';
    const bad = (e.marks || '').indexOf('x') + 1;
    if (e.wrong && bad > (e.small || 0)) return 'Code chạy sai ở một test lớn. ';  // bảng kết quả đánh số test lớn khác
    if (e.wrong) return bad ? `Code chạy sai ở test ${bad}. ` : 'Đã tìm ra test làm code chạy sai. ';
    return `Đã chạy ${e.tests} test, chưa thấy sai. `;
  }

  /* Mỗi test một ô, đổi màu khi có kết quả thật của test đó (o đúng, x sai, ? chưa có đáp án để so, . chưa chạy). */
  function drawRunTests(p) {
    const box = $('run-tests');
    const marks = (p && p.early && p.early.marks) || '';
    box.hidden = !marks;
    if (box.dataset.marks === marks) return;
    const old = box.dataset.marks || '';
    box.dataset.marks = marks;
    const cls = { o: 'ok', x: 'bad', '?': 'na' };
    box.innerHTML = Array.from(marks, (m, i) =>
      `<span class="${cls[m] || ''}${cls[m] && old[i] !== m ? ' fresh' : ''}" style="--i:${Math.min(i, 30)}"></span>`).join('');
    const n = (c) => marks.split(c).length - 1;
    box.setAttribute('aria-label', `Đã chạy ${marks.length - n('.')} trên ${marks.length} test, ${n('x')} test sai`);
  }

  /* Máy chủ đầy (503): trang tự gửi lại sau RUN_RETRY_S giây, tối đa RUN_RETRY_MAX lần, thay vì bắt sinh viên bấm
     "Nộp lại" (thử tải 40 người: mỗi người gặp 503 tới hàng chục lần). Lượt bị 503 không tính vào giới hạn nộp. */
  const RUN_RETRY_S = 10;
  const RUN_RETRY_MAX = 30;
  let runRetryNote = '';

  function newProgressId() {
    const b = new Uint8Array(16);
    crypto.getRandomValues(b);
    return Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
  }

  function setBusy(on, label, progressId = '', llmTests = false) {
    $('run-idle').hidden = on;
    $('run-busy').hidden = !on;
    clearInterval(runTimer);
    const llmBtn = $('btn-run-llm');
    const step = $('run-step');
    step.textContent = '';
    drawRunTests(null);
    // nút Sinh test khó trong khung "chưa nên coi là đúng" (needs-llm): nút ở thanh hành động bị ẩn, nên tiến độ
    // phải hiện ở chính khung Kết quả, không chỉ ở khung code phía trên (báo cáo 04/12, lỗi 4)
    const llmProg = $('llm-progress');
    const llmBusy = on && llmBtn.dataset.busy === '1';
    llmProg.hidden = !llmBusy;
    llmProg.textContent = '';
    document.querySelectorAll('[data-run-llm]').forEach((b) => {
      b.disabled = llmBusy;
      if (!llmBusy) b.textContent = 'Sinh test khó (LLM)';
    });
    if (on) {
      const t0 = Date.now();
      let asking = false;
      const tick = () => {
        const s = Math.floor((Date.now() - t0) / 1000);
        $('run-elapsed').textContent = `${label}… ${fmtElapsed(s)}`;
        if (llmBusy) {
          const busyText = `Đang chạy LLM… ${fmtElapsed(s)}`;
          llmBtn.textContent = busyText;
          document.querySelectorAll('[data-run-llm]').forEach((b) => { b.textContent = busyText; });
          llmProg.textContent = busyText + (step.textContent ? ` · ${step.textContent}` : '');
        }
        if (runRetryNote) step.textContent = runRetryNote;
        else if (progressId && s > 0 && !asking) {  // s = 0: POST có thể chưa tới máy chủ
          asking = true;
          fetch(`/api/run/progress?id=${progressId}`, { credentials: 'same-origin' })
            .then((r) => (r.ok ? r.json() : null))
            .then((d) => {
              if (d && d.ok && d.progress && !$('run-busy').hidden) drawRunTests(d.progress);
              const text = d && d.ok ? `${progressEarly(d.progress)}Bước đang làm: ${progressDoing(d.progress, llmTests, d.queue)}` : '';
              if (text && !$('run-busy').hidden && !runRetryNote && step.textContent !== text) {
                step.textContent = text;
                swapAnim(step);  // bước mới trượt vào, thay vì chữ đổi bất ngờ
              }
            })
            .catch(() => { /* máy chủ cũ / mất mạng: chỉ hiện thời gian */ })
            .finally(() => { asking = false; });
        }
      };
      tick();
      runTimer = setInterval(tick, 1000);
    } else {
      llmBtn.dataset.busy = '';
      llmBtn.textContent = 'Sinh test khó (LLM)';
    }
    updateLlmButton();
  }

  function showRunError(main, detail, actions = [], tech = '') {
    const box = $('run-error');
    box.innerHTML = `<p><strong>${escapeHtml(main)}</strong></p>` +
      (detail ? `<p class="small">${escapeHtml(detail)}</p>` : '') +
      (actions.length ? `<div class="callout-actions">${actions.map((a, i) =>
        `<button type="button" class="btn btn-secondary btn-sm" data-run-action="${i}">${escapeHtml(a.label)}</button>`).join('')}</div>` : '') +
      (tech ? `<details class="small"><summary>Chi tiết kỹ thuật</summary><pre class="code-block wrap">${escapeHtml(tech)}</pre></details>` : '');
    box.hidden = false;
    box.querySelectorAll('[data-run-action]').forEach((b) => b.addEventListener('click', () => actions[Number(b.dataset.runAction)].run()));
  }

  async function runCheck({ llmTests = false, fromLast = false } = {}) {
    if (running) return;
    $('run-error').hidden = true;
    if (loadingProblem) {
      showRunError('Đang tải đề mới — đợi tải xong rồi bấm Kiểm tra.');
      return;
    }
    const prob = Tram.state.problem;
    if (!prob) {
      showRunError('Chưa có đề — chọn đề ở mục 01.', '',
        [{ label: 'Ví dụ mẫu', run: loadDemo }]);
      return;
    }
    if (!prob.samples.length) {
      showRunError('Đề chưa có ví dụ — dán lại đề kèm ví dụ.', '', [{ label: 'Mở ô dán đề', run: openPasteBox }]);
      return;
    }
    if (mismatch) {
      // code mở từ Lịch sử là của bài khác (L16): báo một lần, bấm lại thì chấm theo đề đang mở
      showRunError(`Code vừa mở là bài “${mismatch}”, nhưng đề đang mở là “${prob.title}”.`,
        'Tải lại đề đó (link Codeforces hoặc dán đề) rồi bấm Kiểm tra; bấm Kiểm tra lần nữa nếu vẫn muốn chấm theo đề đang mở.');
      mismatch = '';
      return;
    }
    const typed = $('src-cf').hidden ? '' : cfProblemId($('cf-url').value);
    if (typed && typed !== cfProblemId(prob.url)) {
      // Dán link mà chưa bấm Tải đề: chấm lúc này là chấm đề đang mở (vd bài CLB), không phải bài trong link
      showRunError(`Bài ${typed} trong ô link chưa được tải — đề đang mở là “${prob.title}”.`,
        'Bấm Tải đề để chấm bài trong link, hoặc xóa link nếu muốn chấm đề đang mở.',
        [{ label: `Tải đề ${typed}`, run: fetchFromUrl }]);
      return;
    }
    const lr = Tram.state.lastRun;
    const code = fromLast && lr ? lr.source : $('code-buggy').value;
    const language = fromLast && lr ? lr.language : lang;
    if (isBlank(code)) {
      showRunError(`Ô code ${Tram.langName(language)} đang trống.`);
      $('code-buggy').focus();
      return;
    }
    const payload = {
      problem: {
        title: prob.title,
        statement: prob.statement,
        samples: prob.samples,
        constraints_yaml: $('code-constraints').value,
        url: prob.url || ''
      },
      code,
      language,
      llm_tests: !!llmTests,
      progress_id: newProgressId()
    };
    if (prob.package_id) payload.package = prob.package_id;
    const ref = $('code-reference').value;
    if (!prob.package_id && !isBlank(ref)) payload.reference = ref;
    const checker = checkerSpec();
    if (checker) payload.checker = checker;

    running = true;
    $('btn-run-llm').dataset.busy = llmTests ? '1' : '';
    setBusy(true, llmTests ? 'Đang chấm lại với test LLM' : 'Đang chấm', payload.progress_id, !!llmTests);
    announce(llmTests ? 'Đang chấm lại, có sinh thêm test bằng LLM…' : 'Đang chấm bài…');
    const key = problemKey(prob);
    try {
      let data;
      for (let attempt = 1; ; attempt++) {
        try {
          data = await api('/api/run', payload);
          break;
        } catch (e) {
          if (e.status !== 503 || !(e.data && e.data.busy) || attempt >= RUN_RETRY_MAX || problemKey() !== key) throw e;
          const jobs = e.data.jobs || {};
          for (let left = RUN_RETRY_S; left > 0; left--) {
            runRetryNote = `Máy chấm đang đầy (${jobs.running ?? '?'} bài đang chấm, ${jobs.waiting ?? '?'} bài chờ) — ` +
              `tự gửi lại sau ${left} giây (lần ${attempt}/${RUN_RETRY_MAX - 1}), không cần bấm lại.`;
            $('run-step').textContent = runRetryNote;
            await new Promise((r) => setTimeout(r, 1000));
          }
          runRetryNote = '';
        }
      }
      if (problemKey() !== key) {  // đã đổi đề trong lúc chấm: kết quả của đề cũ không được hiện dưới đề mới
        showRunError('Đề đã đổi trong lúc chấm nên kết quả của đề cũ không hiện. Bấm Kiểm tra để chấm đề đang mở.');
        return;
      }
      onRunDone(data, payload);
    } catch (e) {
      if (e.status === 503 || e.status === 409) {
        showRunError(e.message || 'Máy chủ đang đầy — đợi rồi nộp lại.', '',
          [{ label: 'Nộp lại', run: () => runCheck({ llmTests, fromLast }) }]);
      } else {
        showRunError(`Chấm thất bại: ${e.message}`, e.hint || '', [], e.data && e.data.detail ? String(e.data.detail) : '');
      }
      announce(`Chấm thất bại: ${e.message}`);
      if (llmTests) $('verdict').scrollIntoView({ behavior: scrollBehavior, block: 'start' });
    } finally {
      running = false;
      runRetryNote = '';
      setBusy(false);
      refreshHealth();
    }
  }

  /* Cách chấm output (src/oracle/checkers.py): exact mặc định; float kèm sai số; custom kèm code + ngôn ngữ. */
  function checkerSpec() {
    const mode = $('checker-mode').value;
    if (mode === 'exact') return null;
    if (mode === 'float') return { mode, eps: $('checker-eps').value.trim() || '1e-6' };
    if (mode === 'custom') return { mode, language: $('checker-lang').value, code: $('checker-code').value };
    return { mode };
  }

  let CHECKER_TEMPLATES = null;

  function syncChecker() {
    const mode = $('checker-mode').value;
    $('checker-eps-field').hidden = mode !== 'float';
    $('checker-custom').hidden = mode !== 'custom';
  }

  /* Kiểu chấm tự nhận từ đề (src/oracle/checkers.py detect_from_statement). Chỉ đổi form khi người dùng chưa tự chọn
     cho đề này; đề nhiều đáp án chỉ gợi ý (trình chấm phải tự viết, chọn sẵn "custom" với code trống sẽ chặn lượt chấm). */
  let checkerTouched = false;
  let checkerAuto = false;
  let checkerOpened = false;

  async function detectChecker(prob) {
    const note = $('checker-auto');
    checkerTouched = false;
    let hint = null;
    try {
      hint = (await api('/api/checkers/detect', { statement: prob.statement || '' })).hint;
    } catch (e) { /* máy chủ cũ: giữ form như cũ */ }
    if (Tram.state.problem !== prob || checkerTouched) return;
    if (checkerAuto && (!hint || hint.mode === 'custom')) { $('checker-mode').value = 'exact'; checkerAuto = false; }
    note.hidden = !hint;
    if (!hint) {
      if (checkerOpened) $('opts-box').open = false; // chỉ đóng hộp do chính bước này mở
      checkerOpened = false;
      syncChecker();
      return;
    }
    const quote = `Đề viết: “${hint.quote}”`;
    if (hint.mode === 'custom') {
      note.textContent = `${quote} — đề có nhiều đáp án đúng. So chuỗi sẽ chấm sai bài đúng in đáp án khác: chọn "Trình chấm tự viết" và viết trình chấm.`;
    } else {
      $('checker-mode').value = hint.mode;
      const eps = hint.eps ? hint.eps.toExponential() : '';
      if (eps) $('checker-eps').value = eps;
      checkerAuto = true;
      note.textContent = `Tự chọn "${$('checker-mode').selectedOptions[0].textContent}"${eps ? ` (${eps})` : ''}. ${quote}`;
    }
    if (!$('opts-box').open) {
      $('opts-box').open = true;
      checkerOpened = true;
    }
    syncChecker();
  }

  function initChecker() {
    const touch = () => { checkerTouched = true; checkerAuto = false; };
    $('checker-mode').addEventListener('change', () => { touch(); syncChecker(); });
    ['checker-eps', 'checker-code'].forEach((id) => $(id).addEventListener('input', touch));
    syncChecker();
    $('checker-template').addEventListener('click', async () => {
      try {
        CHECKER_TEMPLATES = CHECKER_TEMPLATES || (await api('/api/checkers')).templates;
      } catch (e) {
        announce(`Không tải được khung mẫu: ${e.message}`);
        return;
      }
      const ta = $('checker-code');
      if (!isBlank(ta.value) && !(await DoanUI.confirm('Code trình chấm đang có sẽ bị thay bằng khung mẫu.',
        { title: 'Dùng khung mẫu?', ok: 'Thay bằng khung mẫu' }))) return;
      ta.value = CHECKER_TEMPLATES[$('checker-lang').value] || '';
      ta.focus();
    });
  }

  function initRun() {
    $('btn-run').addEventListener('click', () => runCheck());
    $('btn-kit').addEventListener('click', () => {
      const lr = Tram.state.lastRun;
      if (lr) window.location.href = `/api/kit?run_id=${encodeURIComponent(lr.run_id)}&only=tests`;
    });
    $('btn-run-llm').addEventListener('click', () => {
      if ($('btn-run-llm').getAttribute('aria-disabled') === 'true') return;
      runCheck({ llmTests: true, fromLast: true });
    });
    $('btn-compare').addEventListener('click', compareWithReference);
  }

  /* ---------- Báo "kết quả chấm sai" (src/reports.py): chỉ khi đã đăng nhập và lượt chấm có test sai ---------- */
  const REPORT_VI = { open: 'Đã báo kết quả sai, chờ giảng viên xem.', wrong: 'Giảng viên xác nhận: máy chấm sai test này. Test đã bị loại.',
    right: 'Giảng viên đã xem: máy chấm đúng test này.' };

  function showReportState(rep) {
    const el = $('report-state');
    el.hidden = !rep;
    el.textContent = rep ? REPORT_VI[rep.status] + (rep.note ? ` Ghi chú: ${rep.note}` : '') : '';
    $('btn-report').textContent = rep && rep.status === 'open' ? 'Sửa báo cáo' : 'Báo kết quả sai';
    if (rep && rep.status !== 'open') $('btn-report').hidden = true;
  }

  function updateReport() {
    const lr = Tram.state.lastRun;
    const st = window.DoanAuth && window.DoanAuth.state;
    const can = !!(lr && st && st.auth && st.user && ((lr.result || {}).bugs || []).length);
    $('btn-report').hidden = !can;
    if (!can) { showReportState(null); return; }
    // gọi lại cho cùng lượt chấm (vd sau khi mở kết quả): dòng trên vừa hiện lại nút, áp lại trạng thái báo đã biết, nếu
    // không nút "Báo kết quả sai" hiện cạnh kết luận của giảng viên (lỗi theo thời điểm, gặp khi chạy cả bộ test)
    if (updateReport.loaded === lr.run_id) {
      if (updateReport.last !== undefined) showReportState(updateReport.last);
      return;
    }
    updateReport.loaded = lr.run_id;
    updateReport.last = undefined;
    showReportState(null);
    api(`/api/report?run_id=${encodeURIComponent(lr.run_id)}`).then((d) => {
      if (Tram.state.lastRun && Tram.state.lastRun.run_id === lr.run_id) { updateReport.last = d.report; showReportState(d.report); }
    }).catch(() => {});
  }

  function initReport() {
    $('btn-report').addEventListener('click', () => {
      $('report-note').textContent = '';
      $('report-reason').value = (updateReport.last && updateReport.last.reason) || '';
      $('dlg-report').showModal();
    });
    $('report-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const lr = Tram.state.lastRun;
      if (!lr) return;
      try {
        const d = await api('/api/report', { run_id: lr.run_id, reason: $('report-reason').value });
        updateReport.last = d.report;
        showReportState(d.report);
        $('dlg-report').close();
      } catch (ex) { $('report-note').textContent = ex.message; }
    });
  }

  function updateLlmButton() {
    const btn = $('btn-run-llm');
    const note = $('llm-note');
    const lr = Tram.state.lastRun;
    const avail = !!(HEALTH && HEALTH.llm && HEALTH.llm.available);
    const V = lr ? classify(lr.result) : null;
    const ce = V && V.code === 'CE';
    // khung "chưa nên coi là đúng" đã có nút này (needs-llm): không hiện thêm một nút giống hệt bên dưới
    btn.hidden = !lr || ce || !!(V && V.needsLlm && avail);
    $('btn-kit').hidden = !lr || ce;
    updateReport();
    const disabled = !avail || running;
    btn.setAttribute('aria-disabled', String(disabled));
    if (!avail) {
      btn.title = 'Máy chủ chưa cấu hình LLM';
      note.textContent = 'LLM chưa cấu hình';
    } else {
      btn.title = 'Chấm lại cùng code với LLM: đọc đề trước, chỉ đọc code khi chưa tìm ra test sai (tiết kiệm token)';
      const lt = lr && lr.result && lr.result.llm_tests;
      note.textContent = lr && lr.llm_tests ? (lt && lt.note ? lt.note : 'Đã bật vòng LLM') : '';
    }
    note.hidden = btn.hidden || !note.textContent;
  }

  /* ================================================================ phân loại kết quả */

  const SAN_VI = {
    'stack-buffer-overflow': 'đọc/ghi ngoài mảng cục bộ (trên stack)',
    'heap-buffer-overflow': 'đọc/ghi ngoài mảng cấp phát động (trên heap)',
    'global-buffer-overflow': 'đọc/ghi ngoài mảng toàn cục',
    'stack-overflow': 'tràn stack (thường do đệ quy quá sâu)',
    'heap-use-after-free': 'dùng vùng nhớ đã giải phóng',
    'signed-integer-overflow': 'tràn số nguyên có dấu',
    'out-of-bounds-index': 'chỉ số ngoài mảng',
    'division-by-zero': 'chia cho 0',
    'integer-divide-by-zero': 'chia cho 0',
    'null-dereference': 'truy cập con trỏ rỗng',
    SEGV: 'truy cập bộ nhớ không hợp lệ'
  };
  const PROTO_VI = {
    AC: 'Đúng', WA: 'Sai kết quả', TLE: 'Quá thời gian', RE: 'Lỗi khi chạy', RTE: 'Lỗi khi chạy', MLE: 'Quá bộ nhớ',
    CE: 'Lỗi biên dịch', JE: 'Chưa có kết quả đúng', OLE: 'In quá nhiều', IR: 'Mã thoát khác 0',
    IE: 'Lỗi máy chấm', PARTIAL: 'Còn test sai', UN: 'Chạy ổn, chưa có đáp án để so', SKIP: 'Bỏ qua sau test sai'
  };
  const STAGE_VI = {
    sample: 'ví dụ trong đề', small: 'bộ test nhỏ tự sinh', large: 'bộ test lớn', boundary: 'test biên',
    llm: 'vòng LLM', guided: 'vòng LLM', stress: 'test lớn', suite: 'bộ test tự sinh'
  };

  function sanitizerOf(r) {
    const b0 = (r.bugs || [])[0] || {};
    const s = (b0.sanitizer && typeof b0.sanitizer === 'object') ? b0.sanitizer : (r.localization && r.localization.sanitizer);
    return s && typeof s === 'object' ? s : null;
  }

  // kind của test lớn / cỡ tối đa (result.stress_tests) → verdict hiện trên bảng; UN = chạy ổn nhưng chưa có đáp án để so
  const STRESS_VERDICT = { ok: 'AC', runtime_ok_unchecked: 'UN', skipped: 'SKIP', tle: 'TLE', logic_mismatch: 'WA',
    no_expected: 'UN' };

  /** Dòng của bảng "Tất cả test": icpc.protocol (ví dụ, test nhỏ, test LLM, test lớn đã sai) rồi tới test lớn / cỡ
   *  tối đa còn lại của subtask 3, 4 (result.stress_tests). Trước đây test subtask 3, 4 chạy đúng không có trên bảng. */
  function protocolRows(r) {
    // test sinh từ hằng số trong code nộp, ngoài bộ test cố định của đề (L08): đánh dấu trên bảng
    const fromCode = new Set([...(r.tests || []), ...(r.stress_tests || [])].filter((t) => t.from_code)
      .map((t) => String(t.input || '').trim()));
    const rows = protocolRowsRaw(r);
    rows.forEach((p) => { p.from_code = fromCode.has(String(p.stdin_full ?? p.stdin ?? '').trim()); });
    return rows;
  }

  function protocolRowsRaw(r) {
    const proto = r.icpc && Array.isArray(r.icpc.protocol) ? r.icpc.protocol : null;
    if (proto) {
      const rows = proto.map((p, idx) => ({ ...p, _idx: idx, _path: `icpc.protocol.${idx}` }));
      const seen = new Set(rows.map((p) => String(p.stdin_full ?? p.stdin ?? '').trim()));
      let n = rows.reduce((m, p) => Math.max(m, Number(p.id) || 0), 0);
      (r.stress_tests || []).forEach((s, i) => {
        const key = String(s.input || '').trim();
        if (!key || seen.has(key)) return;
        seen.add(key);
        n += 1;
        rows.push({ id: n, name: `test-${n}`, verdict: STRESS_VERDICT[s.kind] || (s.kind && s.kind.includes('mem') ? 'RE' : 'RE'),
          stdin: s.input, stdout: s.user, expected: s.brute, stdin_full: s.input, stdout_full: s.user, expected_full: s.brute,
          time_ms: s.time_ms, group: s.tier, _idx: rows.length, _path: `stress_tests.${i}`, _flat: true });
      });
      return rows;
    }
    return (r.tests || []).map((t, idx) => ({
      id: t.id ?? idx + 1,
      name: `test-${t.id ?? idx + 1}`,
      verdict: t.ok ? 'AC' : (t.kind === 'tle' ? 'TLE' : t.kind === 'no_expected' ? 'JE' : t.kind === 'logic_mismatch' ? 'WA' : 'RE'),
      stdin: t.input, stdout: t.user, expected: t.brute,
      stdin_full: t.input, stdout_full: t.user, expected_full: t.brute,
      _idx: idx, _path: `tests.${idx}`, _flat: true
    }));
  }

  function rowIsBad(p) { return !['AC', 'UN', 'SKIP'].includes(String(p.verdict || '').toUpperCase()) && p.name !== 'compile'; }

  function confidenceOf(r) {
    if (r.confidence && typeof r.confidence === 'object') return r.confidence;
    const g = r.generation;
    if (g && typeof g === 'object') {
      const n = (g.small || 0) + (g.large || 0) + (g.llm || 0);
      return { checked_tests: n, enough: n > 0, _derived: true };
    }
    return { checked_tests: null, enough: true, _derived: true };
  }

  function oracleStatus(r) {
    const o = r.oracle;
    if (!o) return 'none';
    if (o.status) return o.status;
    return o.verified ? 'verified' : 'unverified';
  }

  function compileStderr(r) {
    const b0 = (r.bugs || [])[0] || {};
    return str((r.compile_error && (r.compile_error.stderr || r.compile_error.message)) ||
      (r.scorecard && r.scorecard.judge && r.scorecard.judge.compile_stderr) ||
      (r.icpc && r.icpc.judge && r.icpc.judge.compile_stderr) ||
      b0.stderr || (r.dmoj && r.dmoj.compile_error) || '');
  }

  /** Phân loại một lượt chấm thành câu verdict tiếng Việt. */
  /* Số test của lượt chấm, cùng cách đếm với bảng subtask ở tab Tất cả test (và với trợ giảng, qa._test_counts):
     run = mọi test đã chạy, checked = test so được với đáp án, ok = test đúng trong số đó, unchecked = chưa có đáp án.
     Trước đây thẻ kết quả ghi "33/33 test đúng · 53 tự sinh · 32 đã so" từ ba bộ đếm khác nhau. */
  function testCounts(r) {
    const st = ((r || {}).subtasks || {}).subtasks;
    if (Array.isArray(st) && st.length) {
      const sum = (k) => st.reduce((a, x) => a + (Number(x[k]) || 0), 0);
      const ok = sum('ok'), fail = sum('fail'), unchecked = sum('unchecked'), skipped = sum('skipped');
      // skipped: nhóm đã sai một test thì test còn lại của nhóm không chạy, không đếm vào "test đã chạy"
      return { ok, checked: ok + fail, unchecked, skipped, run: sum('tests') - skipped };
    }
    const icpc = (r || {}).icpc || {};
    if (icpc.tests_total == null) return null;
    return { ok: icpc.tests_passed || 0, checked: icpc.tests_total, unchecked: 0, skipped: 0, run: icpc.tests_total };
  }

  function classify(r) {
    r = r || {};
    const bugs = r.bugs || [];
    const b0 = bugs[0];
    const icpc = r.icpc || {};
    const rows = protocolRows(r).filter((p) => p.name !== 'compile');
    // một cách đếm với ô số liệu và bảng subtask (báo cáo kiểm thử 03/12/2026, L02: tiêu đề "test 4/15" mà ô số liệu
    // "20/21 test đúng"): tổng = mọi test đã chạy, gồm test lớn chạy riêng (stress_tests) mà icpc không đếm
    const counts = testCounts(r);
    const total = counts ? counts.run : (icpc.tests_total ?? rows.length);
    const passed = counts ? counts.ok : (icpc.tests_passed ?? rows.filter((p) => !rowIsBad(p)).length);
    const firstBad = rows.find(rowIsBad);
    // có test chưa có đáp án thì "trên N test" là mẫu số thứ hai cạnh ô "x/y test đúng" (L02, kiểm lại 04/12: 1547B
    // "0/39 test đúng" mà tiêu đề "test 1 trên 49 test"): bỏ, số test đã chạy đã có ô riêng
    const at = firstBad ? ` ở test ${firstBad.id}${counts && counts.unchecked ? '' : ` trên ${total} test`}` : '';
    // before = số test đứng trước test lỗi trong bảng, khớp "ở test N" của tiêu đề (lỗi 3, 04/12)
    const out = { total, passed, firstBad, before: firstBad ? rows.indexOf(firstBad) : null };
    const ce = r.compile_error || icpc.verdict === 'CE' || (b0 && b0.kind === 'compile_error') || (r.scorecard && r.scorecard.verdict === 'CE');
    if (ce) {
      return { ...out, code: 'CE', tone: 'danger', icon: '✗', title: 'Lỗi biên dịch', sub: '' };
    }
    if (b0) {
      const kind = b0.kind;
      if (kind === 'logic_mismatch') {
        return { ...out, code: 'WA', tone: 'danger', icon: '✗', title: `Sai kết quả${at}`, sub: '' };
      }
      if (kind === 'tle') {
        const tl = icpc.time_limit_ms ? icpc.time_limit_ms / 1000 : (r.complexity && r.complexity.time_limit_s) || 2;
        return { ...out, code: 'TLE', tone: 'danger', icon: '✗', title: `Quá thời gian${at}`,
          sub: `Giới hạn ${tl} giây` };
      }
      if (kind === 'mle' || kind === 'memory_limit') {
        return { ...out, code: 'MLE', tone: 'danger', icon: '✗', title: `Vượt giới hạn bộ nhớ${at}`, sub: '' };
      }
      if (kind === 'no_expected') {
        return { ...out, code: 'JE', tone: 'warning', icon: '!', title: 'Chưa có kết quả đúng để so',
          sub: 'JE không phải lỗi của bạn' };
      }
      const hide = !Tram.state.revealed; // đang chờ người học đoán loại lỗi → chưa nói loại lỗi
      if (kind === 'undefined_behavior') {
        // UBSan (tràn số có dấu, dịch bit…): bản contest vẫn chạy hết, không crash → không gọi là "lỗi khi chạy"
        return { ...out, code: 'RE', tone: 'danger', icon: '✗',
          title: `${hide ? 'Bản kiểm tra bắt được lỗi' : 'Hành vi không xác định'}${at}`,
          sub: hide ? 'Xem thẻ Phản ví dụ' : 'Máy chấm thật thường ra WA, hoặc mỗi máy in một kết quả khác' };
      }
      const what = hide ? '' : kind === 'memory_error' ? 'truy cập bộ nhớ sai' : '';
      // loại lỗi + dòng của sanitizer nằm ở thẻ Phản ví dụ, không nhắc lại ở đây
      return { ...out, code: 'RE', tone: 'danger', icon: '✗', title: `Lỗi khi chạy${what ? ` (${what})` : ''}${at}`,
        sub: sanitizerOf(r) ? '' : 'Mã thoát khác 0' };
    }
    if (oracleStatus(r) !== 'verified') {
      return { ...out, code: 'JE', tone: 'warning', icon: '!', title: 'Chưa có kết quả đúng để so',
        sub: 'Code chạy hết test, chưa so được đúng/sai' };
    }
    const conf = confidenceOf(r);
    if (conf.enough === false) {
      const n = r.samples_count ?? (Tram.state.problem ? Tram.state.problem.samples.length : rows.length);
      return { ...out, code: 'AC?', tone: 'warning', icon: '!', title: 'Chưa đủ test để kết luận',
        sub: `Đúng ${n} ví dụ · chưa sinh được test`, notEnough: true };
    }
    // đề không có test chính thức, chưa chạy test LLM (api_run._hold_until_llm): không báo như đã chắc đúng
    const tc = testCounts(r);
    const n = tc ? tc.checked : total;
    const more = tc && tc.unchecked ? ` · ${tc.unchecked} test chưa có đáp án để so` : '';
    if ((r.answer_gate || {}).needs_llm) {
      return { ...out, code: 'AC', tone: 'info', icon: '✓', title: `Đúng cả ${n} test có đáp án`,
        sub: `Chưa chạy test do LLM sinh — chưa nên coi là đúng${more}`, ac: true, needsLlm: true };
    }
    return { ...out, code: 'AC', tone: 'success', icon: '✓', title: `Đúng cả ${n} test có đáp án`,
      sub: `Chưa thấy lỗi — chưa chắc đúng${more}`, ac: true };
  }

  function dmojSummary(d) {
    if (!d || d.available === false || !d.verdict) return null;
    const total = d.total ?? (d.tests || []).length;
    let ff = d.first_fail;
    if (ff && typeof ff === 'object') ff = ff.id;
    const at = ff != null ? ` ở test ${ff}/${total}` : '';
    const map = {
      AC: [`Đúng cả ${total} test chính thức`, 'success'], WA: [`Sai kết quả${at}`, 'danger'], TLE: [`Quá thời gian${at}`, 'danger'],
      MLE: [`Vượt giới hạn bộ nhớ${at}`, 'danger'], RTE: [`Lỗi khi chạy${at}`, 'danger'], IR: [`Lỗi khi chạy (mã thoát khác 0)${at}`, 'danger'],
      OLE: [`In ra quá nhiều${at}`, 'danger'], CE: ['Lỗi biên dịch', 'danger'], IE: ['Máy chấm gặp lỗi nội bộ', 'warning']
    };
    const [title, tone] = map[d.verdict] || [`${d.verdict}${at}`, 'warning'];
    if (d.verdict === 'IE') return { headline: false, title, tone, line: d.error || 'DMOJ lỗi nội bộ — kết quả của hệ thống.', total, ff };
    return { headline: true, title, tone, line: `DMOJ: ${d.verdict === 'AC' ? `AC cả ${total} test` : `${d.verdict}${ff != null ? ` ở test ${ff}/${total}` : ''}`}`, total, ff };
  }

  /* ================================================================ thẻ kết quả */

  function codeBlock(text, extraClass = '') {
    const t = String(text ?? '');
    // khối dài có thể cuộn → cho phép focus để cuộn bằng bàn phím
    const scrollable = t.length > 240 || t.split('\n').length > 8 || t.split('\n').some((l) => l.length > 60);
    return `<pre class="code-block ${extraClass}"${scrollable ? ' tabindex="0"' : ''}>${escapeHtml(t)}</pre>`;
  }

  function maskHtml() {
    return '<div class="masked">Đoán trước để xem · <button type="button" class="link-btn" data-goto-predict aria-label="Đến phần đoán">Đoán</button></div>';
  }

  function trimOut(s) { return String(s ?? '').replace(/\r\n?/g, '\n').replace(/\s+$/, ''); }

  /** Vị trí khác đầu tiên giữa hai output (theo dòng, rồi theo từ). */
  function firstDiff(a, b) {
    const al = trimOut(a).split('\n').map((l) => l.trim());
    const bl = trimOut(b).split('\n').map((l) => l.trim());
    const n = Math.max(al.length, bl.length);
    for (let i = 0; i < n; i++) {
      const at = (al[i] ?? '').split(/\s+/).filter(Boolean);
      const bt = (bl[i] ?? '').split(/\s+/).filter(Boolean);
      const m = Math.max(at.length, bt.length);
      for (let k = 0; k < m; k++) {
        if (at[k] !== bt[k]) return { line: i, tok: k, a: at[k], b: bt[k] };
      }
      if (al[i] === undefined || bl[i] === undefined) return { line: i, tok: 0, a: at[0], b: bt[0] };
    }
    return null;
  }

  function markedOutput(text, diff) {
    const lines = trimOut(text).split('\n');
    if (!diff) return escapeHtml(lines.join('\n'));
    return lines.map((line, i) => {
      if (i !== diff.line) return escapeHtml(line);
      let k = -1;
      return line.split(/(\s+)/).map((part) => {
        if (!part || /^\s+$/.test(part)) return escapeHtml(part);
        k += 1;
        return k === diff.tok ? `<mark>${escapeHtml(part)}</mark>` : escapeHtml(part);
      }).join('');
    }).join('\n') + (diff.line >= lines.length ? '\n<mark>(thiếu dòng)</mark>' : '');
  }

  function ioCell(title, inner, headExtra = '') {
    return `<div class="io-cell"><div class="io-cell-head"><h4>${title}</h4>${headExtra}</div>${inner}</div>`;
  }

  function inputBlock(text, path) {
    const chars = Tram.truncated(path);
    const t = String(text ?? '');
    const PREVIEW = 1200;
    const shown = t.length > PREVIEW ? t.slice(0, PREVIEW) : t;
    const more = (chars || t.length) - shown.length;
    let html = codeBlock(shown.replace(/\n+$/, '') || '(trống)');
    if (more > 0) html += `<p class="small muted">… +${fmtInt(more)} ký tự</p>`;
    if (chars) html += `<p class="small"><a href="${escapeAttr(Tram.fullUrl(path))}" download>Tải đầy đủ (${fmtInt(chars)} ký tự)</a></p>`;
    return html;
  }

  function copyBtn(path) {
    return `<button type="button" class="btn btn-ghost btn-sm" data-copy-path="${escapeAttr(path)}" aria-label="Chép input">Chép</button>`;
  }

  function valueAt(path) {
    let cur = Tram.state.lastRun && Tram.state.lastRun.result;
    for (const part of path.split('.')) {
      if (cur == null) return undefined;
      cur = cur[/^\d+$/.test(part) ? Number(part) : part];
    }
    return cur;
  }

  async function copyPath(path, btn) {
    let text = str(valueAt(path));
    try {
      if (Tram.truncated(path)) {
        const res = await fetch(Tram.fullUrl(path));
        if (res.ok) text = await res.text();
      }
      await navigator.clipboard.writeText(text);
      announce('Đã chép input vào bộ nhớ tạm.');
      if (btn) { const old = btn.textContent; btn.textContent = 'Đã chép'; setTimeout(() => { btn.textContent = old; }, 1500); }
    } catch (e) {
      announce('Không chép được — hãy bôi đen và chép tay.');
    }
  }

  /* Vì sao chưa có kết quả đúng (result.oracle.why, src/solver/brute.py) → lý do + cách khắc phục. */
  const JE_WHY = {
    no_llm: ['LLM chưa bật trên máy chủ, nên hệ thống không tự viết được lời giải trâu để tính kết quả đúng.',
      'Dán một lời giải đúng vào "Lời giải tham chiếu" rồi chấm lại, hoặc nhờ người quản lý máy chủ cấu hình API key LLM.'],
    llm_user_budget: ['Bạn đã dùng hết {n} token LLM của hôm nay, nên hệ thống không tự viết được lời giải trâu để tính kết quả đúng.',
      'Dán lời giải tham chiếu rồi chấm lại, hoặc chấm lại sau 0 giờ (giờ Việt Nam) khi hạn mức được tính lại.'],
    llm_budget: ['Máy chủ đã dùng hết ngân sách token LLM của hôm nay.',
      'Dán lời giải tham chiếu rồi chấm lại, hoặc thử lại vào ngày mai.'],
    llm_error: ['Gọi LLM để viết lời giải trâu bị lỗi.',
      'Chấm lại sau ít phút, hoặc dán lời giải tham chiếu.'],
    unverified: ['LLM đã viết lời giải trâu nhưng lời giải đó không qua được các ví dụ trong đề, nên không được dùng để chấm.',
      'Dán lời giải tham chiếu. Nếu đề có nhiều đáp án đúng hoặc in số thực, chọn "Cách chấm output" phù hợp rồi chấm lại.'],
    no_compiler: ['Máy chủ không có trình biên dịch C++ để chạy lời giải trâu.',
      'Người quản lý máy chủ cần cài g++ hoặc bật Docker.'],
    reference_ce: ['Lời giải tham chiếu bạn dán không biên dịch được.', 'Sửa lời giải tham chiếu rồi chấm lại.'],
    reference_wrong: ['Lời giải tham chiếu bạn dán in sai ít nhất một ví dụ trong đề.',
      'Kiểm tra lại lời giải. Nếu đề có nhiều đáp án đúng, chọn "Cách chấm output" phù hợp.']
  };

  /* B14 (05/12/2026): JE vẫn báo phần đã kiểm được (chạy xong, lỗi khi chạy, quá thời gian), không chỉ "chưa so được". */
  function jeChecked(r) {
    const rows = protocolRows(r).filter((p) => p.name !== 'compile');
    const c = testCounts(r);
    const n = c ? c.run : rows.length;
    const v = (p) => String(p.verdict || '').toUpperCase();
    const crash = rows.filter((p) => ['RE', 'RTE', 'MLE'].includes(v(p))).length;
    const slow = rows.filter((p) => v(p) === 'TLE').length;
    let s = crash || slow
      ? `${n} test đã chạy: ${crash} test lỗi khi chạy, ${slow} test quá thời gian.`
      : `${n} test chạy xong, không lỗi runtime, không quá thời gian.`;
    if (c && c.checked) s += ` ${c.ok}/${c.checked} test có đáp án cho kết quả đúng.`;
    if (c && c.unchecked) s += ` ${c.unchecked} test chưa có đáp án để so.`;
    return s;
  }

  function renderJeReason(r, V) {
    const box = $('verdict-je');
    const why = (r.oracle && r.oracle.why) || '';
    const hasJe = V.code === 'JE' || protocolRows(r).some((p) => String(p.verdict || '').toUpperCase() === 'JE');
    const verified = oracleStatus(r) === 'verified';
    // oracle có nhưng test này chưa có đáp án (lời giải tham chiếu chạy quá lâu, hoặc các lời giải không thống nhất)
    const reason = !verified ? (JE_WHY[why] || (V.code === 'JE' ? ['Hệ thống chưa tạo được lời giải tham chiếu cho đề này.',
      'Dán lời giải tham chiếu rồi chấm lại.'] : null))
      : V.code === 'JE' ? ['Lời giải tham chiếu chưa tính được kết quả đúng cho test này (chạy quá lâu, hoặc các lời giải tham chiếu cho kết quả khác nhau).',
        'Dán lời giải tham chiếu rồi chấm lại.'] : null;
    box.hidden = !(reason && hasJe);
    if (box.hidden) { box.innerHTML = ''; return; }
    const d = (r.oracle && r.oracle.why_detail) || '';
    const text = why === 'llm_user_budget' && !verified
      ? reason[0].replace('{n}', Number(d || 200000).toLocaleString('vi-VN'))
      : reason[0] + (d && !verified ? ` (${d})` : '');
    box.innerHTML = (V.code === 'JE' ? `<p><strong>Đã kiểm được:</strong> ${escapeHtml(jeChecked(r))}</p>` : '') +
      `<p><strong>Vì sao chưa có kết quả đúng:</strong> ${escapeHtml(text)}</p>` +
      `<p><strong>Cách khắc phục:</strong> ${escapeHtml(reason[1])}</p>`;
  }

  function renderVerdict(r, V) {
    const card = $('verdict');
    const dmAll = dmojSummary(r.dmoj);
    const dm = dmAll && dmAll.headline ? dmAll : null;
    const tone = dm ? dm.tone : V.tone;
    card.dataset.tone = tone;
    $('verdict-icon').textContent = tone === 'success' ? '✓' : tone === 'danger' ? '✗' : '!';
    $('verdict-title').textContent = dm ? dm.title : V.title;
    $('verdict-sub').textContent = dm ? '' : V.sub;
    $('verdict-sub').hidden = !!dm;
    // đề máy chủ đã chấm (từ kết quả, không từ đề đang mở trên trang)
    $('verdict-problem').textContent = r.problem ? `Đề: ${r.problem}${r.package ? ' · Kho đề' : ''}` : '';
    $('verdict-problem').hidden = !r.problem;
    const code = dm ? r.dmoj.verdict : V.code;
    const termKey = code === 'AC?' ? 'AC' : code;
    $('verdict-badge').innerHTML = `<span class="vbadge tone-${tone}">${Tram.term(termKey, code === 'AC?' ? 'AC?' : code)}</span>`;

    const dBox = $('verdict-dmoj');
    if (dm) {
      const tests = r.dmoj.tests || [];
      dBox.innerHTML = `<p class="dmoj-line">${escapeHtml(dm.line)}</p>` +
        (tests.length ? `<ul class="test-strip" aria-label="Kết quả từng test chính thức">${tests.map((t) => {
          const v = String(t.verdict || '?').toUpperCase();
          const cls = v === 'AC' ? 'v-ok' : (v === 'SC' || v === 'IE') ? 'v-warn' : 'v-bad';
          const extra = [t.time_s != null ? fmtSeconds(t.time_s) : '', t.memory_kb != null ? `${fmtInt(Math.round(t.memory_kb / 1024))} MB` : ''].filter(Boolean).join(', ');
          return `<li class="${cls}" title="Test ${escapeAttr(t.id)}: ${escapeAttr(v)}${extra ? ` (${escapeAttr(extra)})` : ''}"><span aria-hidden="true">${escapeHtml(v)}</span>` +
            `<span class="visually-hidden">Test ${escapeHtml(t.id)}: ${escapeHtml(PROTO_VI[v] || v)}${extra ? `, ${escapeHtml(extra)}` : ''}</span></li>`;
        }).join('')}</ul>` : '') +
        `<p class="small">Hệ thống: ${escapeHtml(V.title)}${V.sub ? ` · ${escapeHtml(V.sub)}` : ''}</p>`;
      dBox.hidden = false;
    } else {
      dBox.hidden = true;
      dBox.innerHTML = '';
      if (dmAll) {
        dBox.innerHTML = `<p class="small">${escapeHtml(dmAll.line)}</p>`;
        dBox.hidden = false;
      } else if (r.dmoj && r.dmoj.available === false && Tram.state.problem && Tram.state.problem.package_id) {
        dBox.innerHTML = '<p class="small muted">DMOJ chưa chạy — kết quả của hệ thống.</p>';
        dBox.hidden = false;
      }
    }

    renderJeReason(r, V);

    const stats = [];
    if (V.code !== 'CE') {
      const tc = testCounts(r);
      if (tc && !dm) {
        stats.push([`${tc.ok}/${tc.checked}`, 'test đúng', 'Trên số test có đáp án để so (ví dụ, kho test, test tự sinh)']);
        stats.push([fmtInt(tc.run), 'test đã chạy', 'Gồm cả test chưa có đáp án']);
        if (tc.unchecked) stats.push([fmtInt(tc.unchecked), 'chưa so được', 'Test chạy xong nhưng chưa có đáp án đúng để so']);
        if (tc.skipped) stats.push([fmtInt(tc.skipped), 'chưa chạy', 'Nhóm đã sai một test, hoặc một test nhỏ đã chạy quá giờ, thì các test còn lại không chạy']);
      } else {
        stats.push([`${V.passed}/${V.total}`, dm ? 'đúng (hệ thống)' : 'test đúng']);
      }
      const st = r.subtasks;
      if (st && st.subtasks && st.subtasks.length) {
        stats.push([`${st.score_known ? '' : '≥ '}${st.score}/100`, 'điểm subtask',
          st.zero_reason === 'sample' ? 'Sai ví dụ trong đề thì cả lượt 0 điểm (tab Tất cả test)'
            : st.score_known ? 'Chấm theo subtask: mỗi nhóm chỉ được điểm khi đúng mọi test (tab Tất cả test)'
            : 'Có nhóm chưa so được đáp án nên điểm có thể cao hơn (tab Tất cả test)']);
      }
      const fb = r.first_bug;
      if (fb && fb.tests_executed_before != null && (r.bugs || []).length) {
        // đếm theo bảng test như tiêu đề "ở test N"; first_bug đếm theo thứ tự chạy (test lớn chạy trước vòng LLM)
        if (V.before != null) stats.push([fmtInt(V.before), 'test trước lỗi', `Số test đứng trước test ${V.firstBad.id} trong bảng Tất cả test`]);
        else stats.push([fmtInt(fb.tests_executed_before), 'test trước lỗi', `Số test đã chạy trước khi lộ lỗi (${STAGE_VI[fb.stage] || fb.stage || '—'})`]);
      }
    }
    let body = stats.length ? `<ul class="stats">${stats.map(([n, l, t]) => `<li${t ? ` title="${escapeAttr(t)}"` : ''}><span class="stat-num">${escapeHtml(n)}</span><span class="stat-lab">${escapeHtml(l)}</span></li>`).join('')}</ul>` : '';
    if (V.code === 'CE') {
      const msg = compileStderr(r);
      body += codeBlock(msg || '(máy chủ không gửi thông báo)', 'wrap');
    }
    if (V.needsLlm) {
      const can = !!(HEALTH && HEALTH.llm && HEALTH.llm.available);
      body += `<div class="callout callout-info" id="needs-llm"><p>Bộ test thường chỉ thử những dạng input quen thuộc; lỗi như trạng thái rò giữa các test hay trường hợp hiếm có thể vẫn còn. ${can
        ? 'Bấm <strong>Sinh test khó (LLM)</strong> để LLM đọc đề, viết bộ sinh test và đọc code tìm input làm sai. Lời giải tham chiếu chỉ mở sau bước này.'
        : 'Máy chủ chưa cấu hình LLM nên chưa kiểm thêm được; lời giải tham chiếu vẫn xin được qua gợi ý bậc cuối.'}</p>${can
        ? '<div class="callout-actions"><button type="button" class="btn btn-primary btn-sm" data-run-llm>Sinh test khó (LLM)</button></div>' : ''}</div>`;
    } else if (V.notEnough && canTune()) {
      body += '<div class="callout-actions"><button type="button" class="btn btn-secondary btn-sm" data-open-constraints>Thêm ràng buộc đầu vào</button></div>';
    } else if (V.code === 'JE' && canTune() && !(Tram.state.problem && Tram.state.problem.package_id)) {
      body += '<div class="callout-actions"><button type="button" class="btn btn-secondary btn-sm" data-open-reference>Dán lời giải tham chiếu</button></div>';
    }
    $('verdict-body').innerHTML = body;

    const gate = r.answer_gate || {};
    const canCompare = (V.ac || (dm && r.dmoj.verdict === 'AC')) && gate.solution_available !== false && !gate.solution_locked
      && !gate.needs_llm;
    $('btn-compare').hidden = !canCompare;
    $('compare-out').hidden = true;
    $('compare-out').innerHTML = '';
    updateLlmButton();
  }

  async function compareWithReference() {
    const lr = Tram.state.lastRun;
    if (!lr) return;
    const btn = $('btn-compare');
    const out = $('compare-out');
    btn.disabled = true;
    try {
      const d = await api('/api/hint', { run_id: lr.run_id, want_solution: true });
      if (d.solution) {
        out.innerHTML = `<h4 class="sub-title">Lời giải tham chiếu</h4><p class="small muted">Nguồn: ${escapeHtml(d.solution_source || 'không rõ')}</p>` + codeBlock(d.solution);
      } else {
        out.innerHTML = `<p class="callout callout-info">${escapeHtml(d.reason || 'Chưa có lời giải tham chiếu đã kiểm chứng cho đề này.')}</p>`;
      }
      out.hidden = false;
      Tram.emit('hint-used', { level: 5 });
    } catch (e) {
      out.innerHTML = `<p class="callout callout-danger" role="alert">${escapeHtml(e.message)}</p>`;
      out.hidden = false;
    } finally {
      btn.disabled = false;
    }
  }

  function renderCounterexample(r, V) {
    const card = $('cx-card');
    const body = $('cx-body');
    const b0 = (r.bugs || [])[0];
    const revealed = Tram.state.revealed;
    if (V.code === 'CE') {
      card.hidden = true;
      body.innerHTML = '';
      return;
    }
    if (!b0) {
      const dIn = r.dmoj && r.dmoj.first_fail_input;
      if (dIn) {
        card.hidden = false;
        $('cx-title').textContent = 'Test DMOJ đầu tiên bị sai';
        body.innerHTML = ioCell('Input', inputBlock(dIn, 'dmoj.first_fail_input'), copyBtn('dmoj.first_fail_input'));
        return;
      }
      card.hidden = true;
      body.innerHTML = '';
      return;
    }
    card.hidden = false;
    // B15: test chưa có đáp án thì không gọi là phản ví dụ (chưa có gì chứng minh code sai)
    const cxName = b0.kind === 'no_expected' ? 'Test chưa so được' : 'Phản ví dụ';
    $('cx-title').textContent = cxName;
    document.querySelector('[data-tab="cx"]').textContent = cxName;
    const userOut = str(b0.user);
    const exp = str(b0.brute);
    let html = '';
    const inCell = ioCell('Input', inputBlock(b0.input, 'bugs.0.input'), copyBtn('bugs.0.input'));
    if (b0.kind === 'logic_mismatch') {
      const diff = revealed && exp ? firstDiff(userOut, exp) : null;
      html += '<div class="io-grid">' + inCell +
        ioCell('Bạn in ra', `<pre class="code-block">${markedOutput(userOut, diff) || '(không in gì)'}</pre>`) +
        ioCell('Kết quả đúng', revealed ? `<pre class="code-block">${markedOutput(exp, diff)}</pre>` : maskHtml()) + '</div>';
      if (r.checker) {
        // lý do của trình chấm thường nêu đáp án đúng ("cần '3'") → ẩn tới khi người học đã đoán (như ô Kết quả đúng)
        html += `<p class="small muted">Chấm bằng: ${escapeHtml(r.checker.label)}${revealed && b0.checker_reason ? ` — lý do sai: ${escapeHtml(b0.checker_reason)}` : ''}.</p>`;
      }
      if (diff) {
        html += `<p class="small muted">Khác ngay từ dòng ${diff.line + 1}, từ thứ ${diff.tok + 1}</p>`;
      }
      if ((r.nondeterministic || []).length) {
        // orchestrator._changed: chạy lại cùng input ra output khác → phản ví dụ có thể không lặp lại khi tự chạy
        html += '<p class="small warn-text">Chạy lại cùng input, code của bạn in ra kết quả khác nhau' +
          (b0.nondeterministic && b0.user_again != null ? ` (lần đầu <code>${escapeHtml(str(b0.user).trim())}</code>, lần sau <code>${escapeHtml(str(b0.user_again).trim())}</code>)` : '') +
          '. Code không tất định: kiểm tra biến chưa khởi tạo, rand()/time(), đọc ngoài mảng.</p>';
      }
    } else if (b0.kind === 'tle') {
      const tl = (r.icpc && r.icpc.time_limit_ms ? r.icpc.time_limit_ms / 1000 : null) || (r.complexity && r.complexity.time_limit_s) || 2;
      const cx = r.complexity || {};
      const measured = b0.seconds ?? b0.time_s ?? (r.tle_profile && r.tle_profile.seconds);
      html += '<div class="io-grid cols-2">' + inCell +
        ioCell('Thời gian', `<dl class="kv"><dt>Giới hạn</dt><dd>${escapeHtml(fmtSeconds(tl))}</dd></dl>` + (revealed
          ? `<dl class="kv"><dt>Đo được</dt><dd>${measured != null ? escapeHtml(fmtSeconds(measured)) : `vượt ${escapeHtml(fmtSeconds(tl))} (bị dừng)`}</dd>` +
            (cx.predicted_seconds != null && cx.max_n != null ? `<dt>Ước lượng ở n = ${escapeHtml(fmtInt(cx.max_n))}</dt><dd>khoảng ${escapeHtml(fmtSeconds(cx.predicted_seconds))}${cx.label ? ` (${escapeHtml(cx.label)})` : ''}</dd>` : '') +
            '</dl>'
          : maskHtml())) + '</div>';
    } else if (b0.kind === 'no_expected') {
      html += '<div class="io-grid">' + inCell +
        ioCell('Bạn in ra', codeBlock(userOut || '(không in gì)')) +
        ioCell('Kết quả đúng', '<div class="masked">(chưa có)</div>') + '</div>';
      html += '<p class="small muted">Code chạy test này xong, không lỗi khi chạy, không quá thời gian. Hệ thống chưa có ' +
        'kết quả đúng để so, nên chưa kết luận được output này đúng hay sai.</p>';
    } else {
      const san = sanitizerOf(r);
      let sanHtml = '';
      if (san && !revealed) {
        sanHtml = '';   // phần đoán loại lỗi nằm ngay bên dưới
      } else if (san) {
        const tool = { asan: 'AddressSanitizer', ubsan: 'UndefinedBehaviorSanitizer' }[String(san.tool || '').toLowerCase()] || san.tool || 'sanitizer';
        sanHtml = `<dl class="kv"><dt>Loại lỗi</dt><dd>${Tram.term(san.kind || 'RE', san.kind || 'lỗi khi chạy')}${SAN_VI[san.kind] ? ` — ${escapeHtml(SAN_VI[san.kind])}` : ''}</dd>` +
          (san.line ? `<dt>Dòng</dt><dd>${escapeHtml(san.line)}${san.col ? `, cột ${escapeHtml(san.col)}` : ''} <button type="button" class="link-btn" data-open-line="${escapeAttr(san.line)}" aria-label="Mở dòng ${escapeAttr(san.line)} trong bài làm">Mở</button></dd>` : '') +
          '</dl>' +
          (san.message ? `<details class="small san-msg"><summary>Thông báo ${escapeHtml(tool)}</summary>${codeBlock(String(san.message).split('\n').slice(0, 12).join('\n'), 'wrap')}</details>` : '');
      } else {
        sanHtml = b0.stderr ? `<p class="small">${escapeHtml(String(b0.stderr).slice(0, 800))}</p>` : '';
      }
      html += '<div class="io-grid cols-2">' + inCell + ioCell('Bạn in ra', codeBlock(userOut || '(không in gì)')) + '</div>' + sanHtml;
    }
    // B12: qua hết ví dụ nhưng sai test tự sinh → nhắc người học đối chiếu test với đề (test đã qua bước kiểm ràng buộc)
    const sample = ((r.subtasks || {}).subtasks || []).find((x) => x.group === 'sample');
    if (sample && sample.status === 'ok' && b0.kind !== 'no_expected') {
      html += '<p class="small muted">Code qua hết ví dụ của đề nhưng sai ở test tự sinh này. Test đã qua bước kiểm ' +
        'ràng buộc ghi ở dòng "Ràng buộc đang dùng" dưới đề; nếu đề còn điều kiện chưa có ở đó, bấm "Báo kết quả sai".</p>';
    }
    body.innerHTML = html;
  }

  /* ---------- Hiểu lỗi + hỏi đáp ---------- */

  let CHAT_NOTES = []; // giả thuyết của người học chưa gửi; lịch sử hỏi đáp giữ ở máy chủ
  let pendingQuestions = [];
  let chatBusy = false;
  /* Nhãn ngắn trên chip; câu gửi đi (data-ask) giữ nguyên. */
  const CHIP_SHORT = {
    'Vì sao input này sai?': 'Vì sao sai?', 'Chạy tay với input này': 'Chạy tay', 'Còn trường hợp biên nào tương tự?': 'Biên tương tự?',
    'Có cách nhanh hơn không?': 'Cách nhanh hơn?', 'Thông báo lỗi biên dịch này nghĩa là gì?': 'Lỗi này nghĩa là gì?',
    'Vì sao code chạy chậm?': 'Vì sao chậm?', 'Vì sao chưa có kết quả đúng để so?': 'Vì sao chưa có kết quả?', 'Vì sao chương trình bị lỗi khi chạy?': 'Vì sao lỗi khi chạy?'
  };
  const INTENT_VI = { why_wrong: 'Vì sao sai', explain_flow: 'Chạy tay', optimize: 'Tối ưu', general: 'Chung', boundary: 'Trường hợp biên', off_topic: 'Ngoài phạm vi', prompt: 'Ngoài phạm vi', code_request: 'Xin code', concept: 'Kiến thức', invalid_test: 'Test sai đề' };

  function chipsFor(r, V) {
    const base = ['Vì sao input này sai?', 'Chạy tay với input này', 'Còn trường hợp biên nào tương tự?', 'Có cách nhanh hơn không?'];
    if (V.code === 'CE') return ['Thông báo lỗi biên dịch này nghĩa là gì?'];
    if (V.code === 'TLE') return ['Vì sao code chạy chậm?', 'Có cách nhanh hơn không?', 'Chạy tay với input này'];
    if (V.code === 'RE') return ['Vì sao chương trình bị lỗi khi chạy?', 'Chạy tay với input này', 'Còn trường hợp biên nào tương tự?'];
    // B15: JE chưa chứng minh code sai → không hỏi "Vì sao sai?"
    if (V.code === 'JE') return ['Vì sao chưa có kết quả đúng để so?', 'Còn trường hợp biên nào tương tự?', 'Có cách nhanh hơn không?'];
    if (!(r.bugs || []).length) return ['Còn trường hợp biên nào tương tự?', 'Có cách nhanh hơn không?'];
    return base;
  }

  /** Kết quả chấm hiện trước, lời giải thích do LLM viết xin sau (POST /api/explain). Lỗi → bản tự động có sẵn. */
  async function askExplain(r) {
    if (r.explaining) return;
    r.explaining = true;
    try { r.explanation = (await api('/api/explain', { run_id: r.run_id })).explanation || r.explanation; } catch (e) { /* giữ bản tự động */ }
    r.explain_pending = false;
    const lr = Tram.state.lastRun;
    if (lr && lr.result === r) renderExplain(r, classify(r));
  }

  function renderExplain(r, V) {
    const box = $('explain-body');
    const expl = str(r.explanation);
    if (!Tram.state.revealed) {
      box.innerHTML = maskHtml();
    } else if (r.explain_pending) {
      box.innerHTML = '<div class="msg"><div class="msg-who">Hệ thống</div><div class="msg-text">Đang viết lời giải thích…</div></div>';
      askExplain(r);
    } else if (expl) {
      box.innerHTML = '<div class="msg"><div class="msg-who">Hệ thống</div>' +
        `<div class="msg-text rich">${renderMd(expl, { keepBreaks: true, baseLevel: 5 })}</div></div>`;
    } else {
      box.innerHTML = '';
    }
    $('chat-chips').innerHTML = chipsFor(r, V).map((q) => `<button type="button" class="chip" data-ask="${escapeAttr(q)}">${escapeHtml(CHIP_SHORT[q] || q)}</button>`).join('');
  }

  function appendMsg(cls, who, html) {
    const el = document.createElement('div');
    el.className = `msg ${cls}`;
    el.innerHTML = `<div class="msg-who">${who}</div><div class="msg-text">${html}</div>`;
    $('chat-box').appendChild(el);
    $('chat-box').scrollTop = $('chat-box').scrollHeight;
    return el;
  }

  // vết xử lý của một câu trả lời (src/explainer/qa.py answer(trace=True)); máy chủ chỉ gửi cho Giảng viên trở lên
  function answerHtml(d) {
    const label = d.llm ? 'LLM' : 'Tự động';
    // Tự động: không qua LLM (máy chủ chưa có LLM, LLM lỗi hoặc hết hạn mức, người học tắt gửi code, xin code khi khóa)
    const tip = d.llm ? 'Câu trả lời do LLM viết từ bằng chứng của lượt chấm'
      : 'Câu trả lời ghép tự động từ bằng chứng của lượt chấm, không qua LLM';
    const who = `Trợ giảng · ${escapeHtml(INTENT_VI[d.intent] || d.intent || 'Trả lời')} · <span class="badge ${d.llm ? 'badge-info' : ''}" title="${escapeAttr(tip)}">${escapeHtml(label)}</span>`;
    const lines = (d.focus_lines || []).filter((n) => Number.isInteger(Number(n)));
    const focus = lines.length ? `<div class="focus-lines">${lines.map((n) =>
      `<button type="button" class="btn btn-ghost btn-sm" data-open-line="${escapeAttr(n)}">Mở dòng ${escapeHtml(n)}</button>`).join('')}</div>` : '';
    // ghi chú kho kiến thức mà câu trả lời đã tra (src/explainer/knowledge.py)
    const notes = Array.isArray(d.notes) ? d.notes.filter((n) => n && n.title) : [];
    // B13: phản ví dụ sai ràng buộc của đề → một chip thay cho ghi chú tham khảo (ghi chú off-by-one, mảng nhỏ dẫn
    // người học đi sửa đoạn code vốn đúng)
    const tc = d.test_check || {};
    const refs = tc.hop_le === false
      ? `<details class="small chat-refs"><summary>Test vi phạm ràng buộc đề</summary>${(tc.vi_pham || []).map((v) => `<p>${escapeHtml(v)}</p>`).join('')}</details>`
      : notes.length ? `<details class="small chat-refs"><summary>Tham khảo: ${notes.map((n) => escapeHtml(n.title)).join(' · ')}</summary>${
        notes.map((n) => `<p><strong>${escapeHtml(n.title)}.</strong> ${escapeHtml(n.body || '')}</p>`).join('')}</details>` : '';
    // tài liệu máy chủ tra trên mạng cho câu hỏi kiến thức (src/explainer/web_lookup.py): chỉ nhận đường dẫn http(s)
    const srcs = Array.isArray(d.sources) ? d.sources.filter((x) => x && /^https?:\/\//.test(String(x.url || ''))) : [];
    const srcHtml = srcs.length ? `<p class="small chat-refs">Nguồn tra cứu: ${srcs.map((x) =>
      `<a href="${escapeAttr(x.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(x.title || x.url)}</a>`).join(' · ')}</p>` : '';
    // bằng chứng JSON và vết xử lý vẫn có trong phản hồi /api/ask (giảng viên) nhưng không hiện: người dùng thấy rối
    return { who, html: `<div class="rich">${renderMd(d.answer || '', { keepBreaks: true, baseLevel: 5 })}</div>${focus}${srcHtml}${refs}` };
  }

  // "Có ích / Không" dưới câu trả lời (src/learning.py): số liệu buổi chạy thử, giảng viên xem ở tab Hiệu quả.
  // Máy chủ chỉ gửi answer_id cho người đã đăng nhập.
  const VOTE_WHY = { wrong: 'Sai so với code của mình', unclear: 'Khó hiểu', off: 'Không trả lời đúng câu hỏi', spoiler: 'Nói gần hết lời giải' };
  function voteHtml(id) {
    return `<div class="qa-vote" data-aid="${escapeAttr(id)}"><span class="hint">Câu trả lời này có giúp bạn không?</span>` +
      '<button type="button" class="btn btn-ghost btn-sm" data-vote="1" aria-pressed="false">Có ích</button>' +
      '<button type="button" class="btn btn-ghost btn-sm" data-vote="0" aria-pressed="false">Không</button>' +
      `<span class="qa-why chips" hidden>${Object.entries(VOTE_WHY).map(([k, v]) =>
        `<button type="button" class="chip" data-why="${k}" aria-pressed="false">${escapeHtml(v)}</button>`).join('')}</span>` +
      '<span class="hint qa-vote-note" aria-live="polite"></span></div>';
  }

  // Chỉ hỏi "có giúp không" ở câu trả lời đáng đánh giá (góp ý 29/11/2026: hiện dưới mọi câu thì rối): câu LLM viết,
  // thuộc loại câu hỏi chính và đủ dài. Câu trả lời tự động, từ chối xin code / ngoài phạm vi, câu ngắn thì không hỏi.
  const VOTE_INTENTS = ['why_wrong', 'explain_flow', 'boundary', 'optimize', 'concept'];
  const VOTE_MIN_CHARS = 300;
  function worthVote(d) {
    return !!d.llm && VOTE_INTENTS.includes(d.intent) && String(d.answer || '').length > VOTE_MIN_CHARS;
  }

  async function sendVote(b) {
    const box = b.closest('.qa-vote');
    const helpful = !b.dataset.why && b.dataset.vote === '1';
    const kept = box.querySelector('[data-why][aria-pressed="true"]');
    const reason = helpful ? '' : b.dataset.why || (kept ? kept.dataset.why : '');
    const note = box.querySelector('.qa-vote-note');
    try {
      await api('/api/ask/feedback', { answer_id: Number(box.dataset.aid), helpful, reason });
    } catch (e) {
      note.textContent = e.message;
      return;
    }
    box.querySelectorAll('[data-vote]').forEach((x) => x.setAttribute('aria-pressed', String((x.dataset.vote === '1') === helpful)));
    box.querySelectorAll('[data-why]').forEach((x) => x.setAttribute('aria-pressed', String(x.dataset.why === reason)));
    box.querySelector('.qa-why').hidden = helpful;
    note.textContent = helpful ? 'Cảm ơn bạn.' : reason ? 'Đã ghi lý do, cảm ơn bạn.' : 'Đã ghi. Chọn lý do nếu được.';
  }

  // Bước máy chủ làm khi trả lời (src/explainer/qa.py answer: bằng chứng → ghi chú → LLM → kiểm lộ đáp án và bằng chứng).
  // Trang không biết máy chủ đang ở bước nào: đổi chữ theo thời gian ước lượng, để người hỏi thấy việc đang chạy thay vì
  // một dòng "Đang trả lời…" đứng yên. Câu trả lời tự động (không LLM) về ngay, chỉ kịp thấy bước đầu.
  const THINKING = [[0, 'Đọc bằng chứng của lượt chấm'], [700, 'Tra ghi chú kiến thức'], [1400, 'Hỏi trợ giảng LLM'],
    [5000, 'Kiểm câu trả lời không lộ lời giải'], [9000, 'Câu hỏi dài, sắp xong']];

  function thinking(el) {
    const label = el.querySelector('.thinking-step');
    const timers = THINKING.slice(1).map(([ms, text]) => setTimeout(() => {
      label.textContent = text;
      swapAnim(label);
    }, ms));
    return () => timers.forEach(clearTimeout);
  }

  /** Chạy lại keyframe m-swap (ui/css/motion.css) khi nội dung một phần tử đổi. */
  function swapAnim(el) {
    el.classList.remove('m-swap');
    void el.offsetWidth;  // buộc trình duyệt tính lại để animation chạy lại từ đầu
    el.classList.add('m-swap');
  }

  /** Các khối của câu trả lời (đoạn, danh sách, khối code…) hiện so le: đặt --i cho animation-delay, tối đa 8 bậc. */
  function staggerAnswer(el) {
    el.querySelectorAll('.rich > *').forEach((b, i) => b.style.setProperty('--i', String(Math.min(i, 8))));
  }

  async function doAsk(q) {
    const lr = Tram.state.lastRun;
    const pending = appendMsg('', 'Trợ giảng', '<span class="typing" aria-hidden="true"><i></i><i></i><i></i></span>' +
      `<span class="thinking-step">${THINKING[0][1]}</span>`);
    pending.setAttribute('aria-busy', 'true');
    pending.scrollIntoView({ behavior: scrollBehavior, block: 'nearest' });  // thấy ngay trợ giảng đang trả lời
    const stopThinking = thinking(pending);
    chatBusy = true;
    $('chat-send').disabled = true;
    const notes = CHAT_NOTES.splice(0);
    try {
      const d = await api('/api/ask', { run_id: lr.run_id, question: q, notes });
      const a = answerHtml(d);
      pending.innerHTML = `<div class="msg-who">${a.who}</div><div class="msg-text">${a.html}</div>${d.answer_id && worthVote(d) ? voteHtml(d.answer_id) : ''}`;
      staggerAnswer(pending);
      $('chat-box').scrollTop = $('chat-box').scrollHeight;
      pending.scrollIntoView({ behavior: scrollBehavior, block: 'nearest' });
    } catch (e) {
      pending.classList.add('err');
      CHAT_NOTES.unshift(...notes); // gửi lại ở câu hỏi sau
      const msg = e.status === 404 ? 'Hết phiên — hãy nộp lại bài.' : e.message;
      pending.innerHTML = `<div class="msg-who">Trợ giảng</div><div class="msg-text">${escapeHtml(msg)}</div>`;
    } finally {
      stopThinking();
      pending.removeAttribute('aria-busy');
      chatBusy = false;
      $('chat-send').disabled = false;
    }
  }

  function sendQuestion(question) {
    const q = String(question || '').trim();
    if (!q) return;
    if (!Tram.state.lastRun) { announce('Hãy nộp bài trước khi hỏi.'); return; }
    Tram.emit('ask', { question: q });
    appendMsg('user', 'Bạn hỏi', escapeHtml(q));
    if (!Tram.state.revealed) {
      pendingQuestions.push(q);
      appendMsg('', 'Trợ giảng', 'Đoán trước để xem trả lời.');
      announce('Câu hỏi đã được ghi lại. Hãy đoán ở thẻ Phản ví dụ trước.');
      return;
    }
    if (chatBusy) { pendingQuestions.push(q); return; }
    doAsk(q).then(flushPending);
  }

  function flushPending() {
    if (!Tram.state.revealed || chatBusy || !pendingQuestions.length) return;
    const q = pendingQuestions.shift();
    doAsk(q).then(flushPending);
  }

  function initChat() {
    $('chat-box').addEventListener('click', (e) => {
      const b = e.target.closest('.qa-vote [data-vote], .qa-vote [data-why]');
      if (b) sendVote(b);
    });
    $('chat-form').addEventListener('submit', (e) => {
      e.preventDefault();
      const t = $('chat-text').value;
      $('chat-text').value = '';
      sendQuestion(t);
    });
    Tram.on('hypothesis', (p) => {
      const text = p && p.text ? String(p.text) : '';
      if (!text) return;
      CHAT_NOTES.push(`Giả thuyết của mình về lỗi: ${text}`);
      appendMsg('hyp', 'Giả thuyết của bạn', escapeHtml(text));
    });
  }

  /* ---------- Bảng test ---------- */

  function preview(s, n = 60) {
    const t = String(s ?? '').replace(/\n+$/, '');
    const one = t.replace(/\n/g, ' ⏎ ');
    return one.length > n ? `${one.slice(0, n)}…` : one;
  }

  function vClass(v) {
    v = String(v || '').toUpperCase();
    if (v === 'AC') return 'v-ok';
    if (v === 'JE' || v === 'PARTIAL' || v === 'UN') return 'v-warn';
    if (v === 'SKIP') return 'v-skip';
    return 'v-bad';
  }

  const CODE_TAG = ' <span class="muted small" title="Sinh từ hằng số trong code của bạn, ngoài bộ test cố định của ' +
    'đề; không tính vào số so sánh với lần nộp trước">theo code</span>';
  const SUBTASK_VI = { sample: 'Ví dụ', small: 'Test nhỏ', large: 'Test vừa', max: 'Giới hạn tối đa' };

  /** Bộ sinh tạo nhiều test na ná nhau; web giữ một test mỗi dạng (orchestrator, suites.reduce_tier). */
  function reducedNote(g) {
    if (!g || !g.kept) return '';
    const made = ['small', 'large', 'max'].reduce((n, k) => n + (Number(g[k]) || 0), 0);
    const kept = ['small', 'large', 'max'].reduce((n, k) => n + (Number(g.kept[k]) || 0), 0);
    if (made <= kept) return '';
    return `<p class="muted small">Bộ sinh tạo ${made} test, giữ ${kept} test khác dạng nhau (bỏ ${made - kept} test na ná: ` +
      'cùng cỡ, cùng kiểu dãy, cùng chạm cận). Ví dụ của đề, test từng bắt lỗi và test do LLM sinh luôn được giữ.</p>';
  }

  /** B12 (05/12/2026): test sinh tự động sai ràng buộc của đề bị loại trước khi chấm, không tính là lỗi của bài. */
  function invalidNote(inv) {
    if (!inv || !inv.count) return '';
    const ex = (inv.examples || [])[0] || {};
    return `<p class="muted small">Đã loại ${inv.count} test không hợp lệ (sai ràng buộc của đề), không tính là lỗi của bài` +
      `${ex.reason ? `, ví dụ: ${escapeHtml(ex.reason)}` : ''}.</p>`;
  }

  /** Bảng subtask kiểu olympic: nhóm tăng dần kích thước, được điểm khi đúng cả nhóm. */
  function renderSubtasks(r) {
    const box = $('subtasks');
    const st = r.subtasks;
    if (!st || !st.subtasks || !st.subtasks.length) { box.hidden = true; box.innerHTML = ''; return; }
    const tl = (r.icpc || {}).time_limit_ms || 2000;
    const row = (x) => {
      const res = x.status === 'ok' ? `<span class="vtag ${vClass('AC')}">AC</span>`
        : x.status === 'fail' ? `<span class="vtag ${vClass(x.verdict)}">${Tram.term(x.verdict, x.verdict)}</span>${x.skipped ? ` <span class="muted small">bỏ ${x.skipped} test sau test sai</span>` : ''}`
          : `<span class="muted small">${x.unchecked ? `${x.unchecked} test chưa có đáp án để so` : `${x.skipped} test chưa chạy`}</span>`;
      const time = x.max_time_ms == null ? '—' : `${(x.max_time_ms / 1000).toLocaleString('vi-VN', { maximumFractionDigits: 2 })} s / ${tl / 1000} s`;
      return `<tr class="${x.status === 'fail' ? 'row-bad' : ''}"><th scope="row">${x.id} · ${escapeHtml(SUBTASK_VI[x.group] || x.group)}</th>` +
        `<td>${escapeHtml(x.limit)}</td><td>${x.ok}/${x.tests}</td><td>${res}</td>` +
        `<td title="Thời gian chạy lâu nhất trong nhóm (đo ngoài, gồm khởi động tiến trình)">${time}</td>` +
        `<td class="num">${x.earned == null ? '?' : x.earned}/${x.points}</td></tr>`;
    };
    box.innerHTML = `<div class="table-scroll"><table class="table subtask-table"><caption class="visually-hidden">Điểm theo subtask</caption>` +
      '<thead><tr><th scope="col">Subtask</th><th scope="col">Giới hạn</th><th scope="col">Đúng</th><th scope="col">Kết quả</th>' +
      '<th scope="col">Chạy lâu nhất</th><th scope="col" class="num">Điểm</th></tr></thead>' +
      `<tbody>${st.subtasks.map(row).join('')}</tbody>` +
      `<tfoot><tr><th scope="row" colspan="5">Tổng${st.zero_reason === 'sample' ? ' (sai ví dụ trong đề: cả lượt 0 điểm)'
        : st.score_known ? '' : ' (nhóm "?" chưa so được đáp án)'}</th><td class="num"><strong>${st.score}/100</strong></td></tr></tfoot></table></div>` +
      reducedNote(r.generation) + invalidNote(r.invalid_tests);
    box.hidden = false;
  }

  function renderProtocol(r) {
    renderSubtasks(r);
    const rows = protocolRows(r);
    const icpc = r.icpc || {};
    const bad = rows.filter(rowIsBad);
    const ordered = [...bad, ...rows.filter((p) => !rowIsBad(p))];
    const only = $('proto-only-fail');
    $('proto-only-fail-label').textContent = `Chỉ test sai (${bad.length})`;
    if (!bad.length) { only.checked = false; only.disabled = true; } else { only.disabled = false; }
    const V = classify(r);
    $('icpc-protocol').hidden = V.code === 'CE';
    $('proto-summary').textContent = [
      icpc.time_limit_ms ? `giới hạn ${icpc.time_limit_ms / 1000} giây` : '',
      icpc.memory_limit_mb ? `${icpc.memory_limit_mb} MB` : ''
    ].filter(Boolean).join(' · ');
    const revealed = Tram.state.revealed;
    // Gom theo subtask (góp ý 18/11/2026: bảng 60+ test khó xem): mỗi nhóm một dòng tiêu đề bấm để mở / thu gọn;
    // nhóm có test sai mở sẵn. Lượt không chấm theo subtask: bảng phẳng như trước.
    const st = ((r.subtasks || {}).subtasks || []);
    const grouped = st.length && rows.some((p) => p.group);
    const order = grouped ? [...st.map((x) => x.group), null] : [null];
    const anyBad = bad.some((p) => !['UN', 'JE'].includes(String(p.verdict).toUpperCase()));
    // gom theo subtask thì nhóm có test sai đã mở sẵn, nhóm khác thu gọn: ô "Chỉ test sai" thừa (và làm mất tiêu đề
    // của subtask không sai, không mở xem được test lớn)
    only.closest('label').hidden = !!grouped;
    if (grouped) only.checked = false;
    const head = (g) => {
      const x = st.find((s) => s.group === g);
      const list = rows.filter((p) => (p.group || null) === g);
      if (!list.length) return '';
      // JE (chưa có kết quả đúng) và UN (chạy ổn, chưa so) không phải test sai: đếm vào "chưa so được"
      const unknown = (p) => ['UN', 'JE'].includes(String(p.verdict).toUpperCase());
      const nBad = list.filter((p) => rowIsBad(p) && !unknown(p)).length;
      const nUn = list.filter(unknown).length;
      const open = PROTO_OPEN[g] ?? (nBad > 0 || (!anyBad && g === order[0]));
      const label = x ? `Subtask ${x.id} · ${SUBTASK_VI[g] || g}${x.limit ? ` (${x.limit})` : ''}` : 'Test khác';
      const sum = [`${list.length - nBad - nUn}/${list.length} đúng`, nBad ? `${nBad} sai` : '', nUn ? `${nUn} chưa so được` : '']
        .filter(Boolean).join(' · ');
      return `<tr class="proto-grp${nBad ? ' row-bad' : ''}" data-grp-head="${escapeAttr(g || '')}"><th colspan="6" scope="rowgroup">` +
        `<button type="button" class="proto-grp-btn" data-grp="${escapeAttr(g || '')}" aria-expanded="${open}">` +
        `<span class="proto-grp-name">${escapeHtml(label)}</span><span class="proto-grp-sum">${escapeHtml(sum)}</span></button></th></tr>`;
    };
    const body = (list) => list.map((p) => {
      const v = String(p.verdict || '?').toUpperCase();
      const isBad = rowIsBad(p);
      const masked = isBad && !revealed && v !== 'JE';
      const exp = v === 'JE' ? '(chưa có)' : str(p.expected);
      const id = `pd-${p._idx}`;
      const name = p.name === 'compile' ? 'Biên dịch' : `#${p.id}`;
      return `<tr class="row-main${isBad ? ' row-bad' : ''}" data-bad="${isBad ? 1 : 0}">` +
        `<td data-label="Test">${escapeHtml(name)}${p.from_code ? CODE_TAG : ''}</td>` +
        `<td data-label="Kết quả"><span class="vcell"><span class="vtag ${vClass(v)}" title="${escapeAttr(PROTO_VI[v] || p.verdict_name || '')}">${Tram.term(v, v)}</span>` +
        `<span class="vname${grouped ? ' visually-hidden' : ''}">${escapeHtml(PROTO_VI[v] || p.verdict_name || '')}</span></span></td>` +
        `<td class="cell-io" data-label="Input"><span class="preview">${escapeHtml(preview(p.stdin))}</span></td>` +
        `<td class="cell-io" data-label="Bạn in ra">${v === 'TLE' && !str(p.stdout).trim() ? `<span class="muted small">${escapeHtml(stoppedNote(''))}</span>` : `<span class="preview">${escapeHtml(preview(p.stdout))}</span>`}</td>` +
        `<td class="cell-io" data-label="Kết quả đúng">${masked ? '<span class="muted small">Đang ẩn</span>' : `<span class="preview">${escapeHtml(preview(exp))}</span>`}</td>` +
        `<td class="cell-act"><button type="button" class="btn btn-ghost btn-sm" aria-expanded="false" aria-controls="${id}" data-proto="${p._idx}">Xem<span class="visually-hidden"> chi tiết test ${escapeHtml(p.id)}</span></button></td></tr>` +
        `<tr class="row-detail" id="${id}" data-bad="${isBad ? 1 : 0}" hidden><td colspan="6"></td></tr>`;
    }).join('');
    $('icpc-tbody').innerHTML = (grouped
      ? order.map((g) => {
        const list = ordered.filter((p) => (p.group || null) === g);
        return list.length ? head(g) + body(list).replaceAll('<tr class="row-main', `<tr data-grp="${escapeAttr(g || '')}" class="row-main`) : '';
      }).join('')
      : body(ordered)) || '<tr><td colspan="6" class="muted">Không có test nào.</td></tr>';
    applyProtoFilter();
  }

  const PROTO_OPEN = {};  // nhóm subtask người dùng đã tự mở / thu gọn (giữ khi vẽ lại bảng)

  /** Test bị dừng vì quá thời gian (báo cáo 04/12, N3): nói rõ thay vì để trống hay ghi tên loại lỗi "tle". */
  function stoppedNote(out) {
    const r = Tram.state.lastRun && Tram.state.lastRun.result;
    const tl = ((r && r.icpc && r.icpc.time_limit_ms) || 2000) / 1000;
    return `(dừng sau ${String(tl).replace('.', ',')} giây${str(out).trim() ? '' : ', chưa in gì'})`;
  }

  function protoDetailHtml(p) {
    const v = String(p.verdict || '').toUpperCase();
    const revealed = Tram.state.revealed;
    const masked = rowIsBad(p) && !revealed && v !== 'JE';
    const inp = str(p.stdin_full ?? p.stdin);
    const out = str(p.stdout_full ?? p.stdout);
    const exp = str(p.expected_full ?? p.expected);
    const base = p._path;
    const k = p._flat ? { in: 'input', out: 'user', exp: 'brute' } : { in: 'stdin_full', out: 'stdout_full', exp: 'expected_full' };
    const dl = (key) => {
      const chars = Tram.truncated(`${base}.${key}`);
      return chars ? `<p class="small"><a href="${escapeAttr(Tram.fullUrl(`${base}.${key}`))}" download>Tải đầy đủ (${fmtInt(chars)} ký tự)</a></p>` : '';
    };
    const diff = v === 'WA' && !masked && exp ? firstDiff(out, exp) : null;
    const expHtml = v === 'JE' ? '<div class="masked">Chưa có kết quả đúng để so</div>'
      : masked ? maskHtml() : `<pre class="code-block">${markedOutput(exp, diff) || '(trống)'}</pre>${dl(k.exp)}`;
    const msg = p.message && !['logic_mismatch', 'no_expected', 'ok', 'tle'].includes(p.message) ? `<p class="small muted">Máy chấm: ${escapeHtml(p.message)}</p>` : '';
    const stopped = v === 'TLE' ? `<p class="small muted">${escapeHtml(stoppedNote(out))}</p>` : '';
    return '<div class="proto-detail">' +
      `<div><h4>Input</h4>${codeBlock(inp.slice(0, 4000).replace(/\n+$/, '') || '(trống)')}${dl(k.in)}</div>` +
      `<div><h4>Bạn in ra</h4>${v === 'TLE' && !out.trim() ? '' : `<pre class="code-block">${markedOutput(out, diff) || '(không in gì)'}</pre>`}${stopped}${dl(k.out)}</div>` +
      `<div><h4>Kết quả đúng</h4>${expHtml}</div></div>${msg}`;
  }

  function toggleProtoRow(btn) {
    const r = Tram.state.lastRun && Tram.state.lastRun.result;
    if (!r) return;
    const idx = Number(btn.dataset.proto);
    const p = protocolRows(r).find((x) => x._idx === idx);
    const row = $(btn.getAttribute('aria-controls'));
    if (!p || !row) return;
    const open = btn.getAttribute('aria-expanded') !== 'true';
    btn.setAttribute('aria-expanded', String(open));
    if (open) row.firstElementChild.innerHTML = protoDetailHtml(p);
    row.hidden = !open;
  }

  function applyProtoFilter() {
    const only = $('proto-only-fail').checked;
    const open = {};
    document.querySelectorAll('#icpc-tbody .proto-grp-btn').forEach((b) => { open[b.dataset.grp] = b.getAttribute('aria-expanded') === 'true'; });
    document.querySelectorAll('#icpc-tbody tr.row-main').forEach((tr) => {
      const collapsed = tr.dataset.grp !== undefined && open[tr.dataset.grp] === false;
      const hide = (only && tr.dataset.bad !== '1') || collapsed;
      tr.hidden = hide;
      const btn = tr.querySelector('[aria-controls]');
      const det = btn && $(btn.getAttribute('aria-controls'));
      if (det) det.hidden = hide || btn.getAttribute('aria-expanded') !== 'true';
    });
  }

  function dl(pairs) {
    const items = pairs.filter(([, v]) => v !== undefined && v !== null && v !== '');
    if (!items.length) return '<p class="muted small">Không có dữ liệu.</p>';
    return `<dl class="kv">${items.map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(v)}</dd>`).join('')}</dl>`;
  }

  const SKIP_NOTE = 'Bỏ qua: test nhỏ đã tìm ra lỗi (tiết kiệm thời gian chấm).';

  /* ---------- [03] Đồ thị kiểm thử: mạng test, mỗi test một chấm, các test cùng đường đi trong code nối với nhau ----------
     Mô hình (cụm, phía nhánh, node nghi ngờ) tính thuần JS; danh sách + bảng chi tiết là DOM nên vẫn dùng
     được bằng bàn phím khi không có WebGL. Phần 3D: three.js tải lười; nền tối cố định, tự xoay chậm (tgSpin) khi đang
     hiện; cuộn thường vẫn cuộn trang. Kiểu xem "CFG + đường đi" đã bỏ (góp ý 19/11/2026: rối, không giúp học). */

  const TG = {
    three: null, renderer: null, scene: null, camera: null, group: null, ro: null, webglError: '',
    model: null, sel: null, userPicked: false, zoom: 1, fit: 8, builtFor: null,
    testMesh: new Map(), pickables: [], marker: null,
    netEdges: [], raf: 0, dragging: false, inView: true
  };
  // Màu kiểu "Mạng test" (sân khấu luôn tối, xem .cfg3d-net): xanh = đúng, đỏ = sai, cam = chưa có kết quả đúng
  const NET_COLOR = { pass: 0x00e68c, fail: 0xff4f5e, je: 0xffb347, edge: 0x2e8f6c, bg: 0x050a08 };
  const KIND_VI = { entry: 'vào hàm', exit: 'ra khỏi hàm', block: 'khối lệnh', cond: 'điều kiện', loop: 'vòng lặp' };
  const SRC_VI = { sample: 'ví dụ trong đề', bank: 'test từng bắt lỗi bài nộp trước', small: 'bộ test nhỏ tự sinh',
    large: 'bộ test lớn', llm: 'vòng LLM', code: 'theo hằng số trong code của bạn' };
  const SIDE_VI = { T: 'điều kiện thỏa', F: 'điều kiện không thỏa', TF: 'cả hai phía' };
  // nhãn ngắn của phía nhánh: "F" từng bị đọc thành "test sai"
  const SIDE_SHORT = { T: 'thỏa', F: 'không thỏa', TF: 'cả hai' };
  const LOOP_SIDE_VI = { T: 'vào vòng lặp', F: 'không vào vòng lặp', TF: 'lặp rồi thoát' };

  function loadThree() {
    if (window.THREE) return Promise.resolve(window.THREE);
    if (TG.three) return TG.three;
    TG.three = new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = 'vendor/three.min.js';
      s.onload = () => (window.THREE ? resolve(window.THREE) : reject(new Error('three.js không có THREE')));
      s.onerror = () => reject(new Error('không tải được vendor/three.min.js'));
      document.head.appendChild(s);
    });
    return TG.three;
  }

  function cssColor(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || '#888888';
  }

  /* ----- mô hình ----- */

  function nodeLines(o) {
    const out = [];
    const a = o.n.kind === 'entry' || o.n.kind === 'exit' ? o.lo : o.n.start;
    const b = o.n.kind === 'entry' || o.n.kind === 'exit' ? o.hi : (o.n.end ?? o.n.start);
    for (let l = a; l <= b; l++) out.push(l);
    return out;
  }

  /** Phía nhánh test t đi ở node điều kiện/vòng lặp o, suy từ dòng đã chạy: 'T' | 'F' | 'TF' | null.
      Chỉ dùng dòng của node đích KHÔNG nằm trên dòng điều kiện (if viết một dòng không tách được), và bỏ
      bằng chứng khi node đích phía này vẫn tới được từ phía kia (điểm hợp nhánh sau if). */
  function sideOf(t, o) {
    if (!t.lines || !o.T || !o.F || !t.nodes || !t.nodes.has(o.key)) return null;
    const own = new Set(nodeLines(o));
    const ev = (d) => {
      const ex = nodeLines(d).filter((l) => !own.has(l));
      return ex.length ? ex.some((l) => t.lines.has(l)) : null;
    };
    let tT = ev(o.T);
    let tF = ev(o.F);
    if (tF === true && o.T.reach.has(o.F.key)) tF = null;
    if (tT === true && o.F.reach.has(o.T.key)) tT = null;
    if (o.n.kind !== 'loop') {
      if (tT === false && tF == null) tF = true;
      if (tF === false && tT == null) tT = true;
    }
    if (tT && tF) return 'TF';
    if (tT) return 'T';
    if (tF) return 'F';
    return null;
  }

  function suspiciousLine(r) {
    const loc = r.localization || {};
    // Lỗi sanitizer: dòng là một phần đáp án của câu đoán → chỉ chỉ ra sau khi người học đoán xong
    const san = sanitizerOf(r);
    if (!Tram.state.revealed && san && san.line) return null;
    if (san && san.line) return { line: Number(san.line), why: 'sanitizer' };
    // Ochiai không tách được dòng (✓ 0 / đồng hạng lớn) mà output chỉ ra được dòng in thừa / in sai: dùng dòng đó, như
    // tab Dòng nghi ngờ (localization.output_check). Ví dụ có kết quả đúng nên chỉ có sau khi đoán, còn dòng thì có sẵn
    const oc = loc.output_check || {};
    const out = (oc.suspects || [])[0] || (oc.value_suspects || [])[0];
    if (out && (loc.flat || !loc.passed_total)) return { line: Number(out.line), why: 'output' };
    if (loc.line) return { line: Number(loc.line), why: loc.method === 'sanitizer' ? 'sanitizer' : 'sbfl' };
    if (r.tle_profile && r.tle_profile.line) return { line: Number(r.tle_profile.line), why: 'tle' };
    return null;
  }

  /** Dòng protocol theo kết quả hiện tại: mô hình đồ thị dựng trước khi mở kết quả đúng giữ bản đang ẩn. */
  function currentRow(row) {
    const r = Tram.state.lastRun && Tram.state.lastRun.result;
    return (r && protocolRows(r).find((x) => x._path === row._path)) || row;
  }

  function tgModel(r) {
    const g = r.cfg_graph;
    const fns = (g && Array.isArray(g.functions) ? g.functions : []).filter((f) => Array.isArray(f.nodes) && f.nodes.length);
    const rows = protocolRows(r).filter((p) => p.name !== 'compile');
    const rowById = new Map(rows.map((p) => [String(p.id), p]));
    const paths = Array.isArray(r.test_paths) && r.test_paths.length ? r.test_paths : null;

    const nodes = [];
    const nodeByKey = new Map();
    fns.forEach((fn, fi) => {
      const lo = Math.min(...fn.nodes.map((n) => n.start));
      const hi = Math.max(...fn.nodes.map((n) => n.end ?? n.start));
      fn.nodes.forEach((n) => {
        const o = { key: `${fi}:${n.id}`, fi, fn, n, lo, hi, tests: [], T: null, F: null, reach: new Set() };
        nodes.push(o);
        nodeByKey.set(o.key, o);
      });
      const adj = new Map();
      (fn.edges || []).forEach((e) => {
        const a = nodeByKey.get(`${fi}:${e.src}`), b = nodeByKey.get(`${fi}:${e.dst}`);
        if (!a || !b) return;
        if (e.label === 'T') a.T = b;
        if (e.label === 'F') a.F = b;
        if (e.label === 'back') return;
        if (!adj.has(a.key)) adj.set(a.key, []);
        adj.get(a.key).push(b.key);
      });
      fn.nodes.forEach((n) => {
        const o = nodeByKey.get(`${fi}:${n.id}`);
        const stack = [...(adj.get(o.key) || [])];
        while (stack.length) {
          const k = stack.pop();
          if (o.reach.has(k)) continue;
          o.reach.add(k);
          (adj.get(k) || []).forEach((x) => stack.push(x));
        }
      });
    });

    const source = paths || rows.map((p) => ({ id: p.id, lines: null, src: null }));
    const tests = [];
    source.forEach((tp) => {
      const row = rowById.get(String(tp.id));
      if (!row) return;
      const v = String(row.verdict || '?').toUpperCase();
      const status = v === 'AC' ? 'pass' : v === 'JE' ? 'je' : 'fail';
      const lines = Array.isArray(tp.lines) ? new Set(tp.lines) : null;
      const t = { id: tp.id, row, v, status, src: tp.src || null, lines, nodes: null, cluster: null };
      if (lines && nodes.length) t.nodes = new Set(nodes.filter((o) => nodeLines(o).some((l) => lines.has(l))).map((o) => o.key));
      tests.push(t);
    });

    const mode = paths ? (nodes.length ? 'cfg' : 'lines') : 'verdict';
    const groups = new Map();
    tests.forEach((t) => {
      let sig;
      if (mode === 'verdict') sig = `v:${t.status === 'pass' ? 'AC' : t.v}`;
      else if (!t.lines) sig = 'none';
      else sig = mode === 'cfg' ? [...t.nodes].sort().join(',') : [...t.lines].sort((a, b) => a - b).join(',');
      if (!groups.has(sig)) groups.set(sig, []);
      groups.get(sig).push(t);
    });
    const rank = { fail: 0, je: 1, pass: 2 };
    const clusters = [...groups.entries()].map(([sig, ts]) => ({
      sig,
      tests: ts.sort((a, b) => rank[a.status] - rank[b.status] || Number(a.id) - Number(b.id)),
      fail: ts.filter((t) => t.status === 'fail').length,
      je: ts.filter((t) => t.status === 'je').length,
      unmeasured: sig === 'none',
      sides: new Map()
    })).sort((a, b) => (a.unmeasured - b.unmeasured) || (b.fail - a.fail) || (b.tests.length - a.tests.length));
    let k = 0;
    clusters.forEach((c) => {
      c.tests.forEach((t) => { t.cluster = c; });
      if (mode === 'verdict') {
        const v = c.sig.slice(2);
        c.name = v === 'AC' ? 'Đúng' : (PROTO_VI[v] || v);
      } else if (c.unmeasured) {
        c.name = 'Không đo được đường đi';
      } else {
        k += 1;
        c.idx = k;
        c.name = `Đường đi ${k}`;
      }
    });

    // Node ← test đi qua; phía nhánh của từng test ở node điều kiện/vòng lặp
    tests.forEach((t) => {
      if (!t.nodes) return;
      t.sides = new Map();
      nodes.forEach((o) => {
        if (!t.nodes.has(o.key)) return;
        o.tests.push(t);
        if (o.T && o.F) t.sides.set(o.key, sideOf(t, o));
      });
    });
    // Điểm rẽ: node điều kiện/vòng lặp mà các test đi qua không cùng một phía → nối cụm tới đó
    const decisions = nodes.filter((o) => o.T && o.F && new Set(o.tests.map((t) => t.sides.get(o.key)).filter(Boolean)).size >= 2);
    clusters.forEach((c) => {
      const t0 = c.tests[0];
      if (!t0 || !t0.sides) return;
      decisions.forEach((o) => { if (t0.sides.get(o.key)) c.sides.set(o.key, t0.sides.get(o.key)); });
    });

    const sus = suspiciousLine(r);
    let susNode = null;
    if (sus && nodes.length) {
      const inside = nodes.filter((o) => o.n.kind !== 'entry' && o.n.kind !== 'exit' && o.n.start <= sus.line && sus.line <= (o.n.end ?? o.n.start));
      inside.sort((a, b) => ((a.n.end - a.n.start) - (b.n.end - b.n.start)) || ((b.T ? 1 : 0) - (a.T ? 1 : 0)));
      susNode = inside[0] || null;
    }
    return { fns, nodes, nodeByKey, tests, testById: new Map(tests.map((t) => [String(t.id), t])), clusters, mode, decisions,
      sus, susNode, totalRows: rows.length, branches: (r.coverage_llvm && r.coverage_llvm.branches) || [] };
  }

  /* ----- DOM: chú giải, danh sách cụm, danh sách node, bảng chi tiết ----- */

  function testBtn(t, pressed) {
    const mark = t.status === 'fail' ? '✗' : t.status === 'je' ? '?' : '✓';
    const what = t.status === 'fail' ? (PROTO_VI[t.v] || 'sai') : t.status === 'je' ? 'chưa có kết quả đúng' : 'đúng';
    return `<li><button type="button" class="tg-test is-${t.status}" data-tg-test="${escapeAttr(t.id)}" aria-pressed="${pressed ? 'true' : 'false'}" aria-label="#${escapeAttr(t.id)} (${escapeAttr(what)})">` +
      `<span aria-hidden="true">${mark}</span>#${escapeHtml(t.id)}</button></li>`;
  }

  function lineRef(o) {
    const n = o.n;
    return `dòng ${n.start}${n.end > n.start ? `–${n.end}` : ''}`;
  }

  function sideText(o, side) {
    return ((o.n.kind === 'loop' ? LOOP_SIDE_VI : SIDE_VI)[side]) || '';
  }

  function clusterMeta(c, M) {
    const parts = [`${c.tests.length} test`];
    if (c.fail) parts.push(`${c.fail} sai`);
    if (c.je) parts.push(`${c.je} JE`);
    return parts.join(' · ');
  }

  // Phía của một test tại điều kiện / vòng lặp, viết cho người học (góp ý 19/11/2026: "nói rõ mỗi đường đi làm gì")
  const WHAT_IF = { T: 'chỉ đi nhánh thỏa', F: 'chỉ đi nhánh không thỏa', TF: 'lúc thỏa lúc không (đi cả hai nhánh)' };
  const WHAT_LOOP = { T: 'vào vòng lặp', F: 'không vào vòng lặp lần nào', TF: 'lặp rồi thoát' };

  /** "1–3, 7, 9–10" từ danh sách dòng đã sắp xếp. */
  function lineRanges(ls) {
    const out = [];
    ls.forEach((l) => {
      const last = out[out.length - 1];
      if (last && l === last[1] + 1) last[1] = l; else out.push([l, l]);
    });
    return out.map(([a, b]) => (a === b ? `${a}` : `${a}–${b}`)).join(', ');
  }

  function codeAt(line, max = 42) {
    const src = String((Tram.state.lastRun && Tram.state.lastRun.source) || '').split('\n')[line - 1] || '';
    const t = src.trim();
    return t.length > max ? `${t.slice(0, max - 1)}…` : t;
  }

  /** Một đường đi làm gì: ở mỗi điều kiện / vòng lặp mà các test rẽ khác nhau (M.decisions), đường này đi phía nào.
   *  Không có CFG (thiếu libclang) thì so tập dòng đã chạy với các đường khác: chạy thêm / bỏ qua dòng nào. */
  function clusterWhat(c, M) {
    if (M.mode === 'verdict' || c.unmeasured) return '';
    if (M.mode === 'cfg') {
      const items = [...c.sides.entries()].map(([key, side]) => ({ o: M.nodeByKey.get(key), side }))
        .filter((x) => x.o).sort((a, b) => a.o.n.start - b.o.n.start);
      if (!items.length) return M.clusters.length > 1 ? 'Khác các đường còn lại ở số khối lệnh chạy qua, không ở điều kiện nào.' : 'Mọi test đi cùng một đường.';
      return items.slice(0, 4).map(({ o, side }) => {
        const what = (o.n.kind === 'loop' ? WHAT_LOOP : WHAT_IF)[side] || '';
        return `dòng ${o.n.start} <code>${escapeHtml(codeAt(o.n.start))}</code>: ${escapeHtml(what)}`;
      }).join(' · ') + (items.length > 4 ? ` · <span class="muted">+${items.length - 4} chỗ rẽ</span>` : '');
    }
    const sets = M.clusters.filter((x) => !x.unmeasured && x.tests[0] && x.tests[0].lines).map((x) => x.tests[0].lines);
    const own = c.tests[0] && c.tests[0].lines;
    if (!own || sets.length < 2) return 'Mọi test đi cùng một đường.';
    const all = new Set(sets.flatMap((x) => [...x]));
    const common = [...all].filter((l) => sets.every((x) => x.has(l)));
    const extra = [...own].filter((l) => !common.includes(l)).sort((a, b) => a - b);
    const skip = [...all].filter((l) => !own.has(l)).sort((a, b) => a - b);
    const parts = [];
    if (extra.length) parts.push(`chạy dòng ${lineRanges(extra)}`);
    if (skip.length) parts.push(`bỏ qua dòng ${lineRanges(skip)}`);
    return escapeHtml(parts.join('; ')) + (parts.length ? ' (so với các đường khác)' : '');
  }

  function clusterLines(c) {
    return new Set(c.tests.flatMap((t) => (t.lines ? [...t.lines] : [])));
  }

  /** Mô tả của mọi đường đi; hai đường cùng phía rẽ ở mọi chỗ rẽ nhận ra được (khác nhau ở khối lệnh, vd nhánh else if
   *  không xác định được phía) thì ghi thêm dòng chạy thêm / không chạy so với đường giống nó. */
  function clusterWhats(M) {
    const what = new Map(M.clusters.map((c) => [c, clusterWhat(c, M)]));
    const same = new Map();
    M.clusters.forEach((c) => {
      const w = what.get(c);
      if (!w || c.unmeasured) return;
      if (!same.has(w)) same.set(w, []);
      same.get(w).push(c);
    });
    same.forEach((group) => {
      if (group.length < 2) return;
      const sets = group.map(clusterLines);
      const common = [...sets[0]].filter((l) => sets.every((x) => x.has(l)));
      const union = new Set(sets.flatMap((x) => [...x]));
      group.forEach((c, i) => {
        const extra = [...sets[i]].filter((l) => !common.includes(l)).sort((a, b) => a - b);
        const miss = [...union].filter((l) => !sets[i].has(l)).sort((a, b) => a - b);
        const add = extra.length ? `chạy thêm dòng ${lineRanges(extra)}` : miss.length ? `không chạy dòng ${lineRanges(miss)}` : '';
        if (add) what.set(c, `${what.get(c)} · ${escapeHtml(add)}`);
      });
    });
    return what;
  }

  function tgRenderLists() {
    const M = TG.model;
    $('tg-clusters-title').textContent = M.mode === 'verdict' ? 'Nhóm theo kết quả' : 'Các đường đi';
    M.whats = clusterWhats(M);
    $('tg-clusters').innerHTML = M.clusters.map((c, i) => {
      const what = M.whats.get(c);
      return `<div class="tg-cluster" data-cluster="${i}"><div class="tg-cluster-head"><span class="tg-cluster-name">${escapeHtml(c.name)}</span>` +
        `<span class="tg-cluster-meta">${escapeHtml(clusterMeta(c, M))}</span></div>` +
        (what ? `<p class="tg-cluster-what small">${what}</p>` : '') +
        `<ul class="tg-tests" aria-label="${escapeAttr(c.name)}">${c.tests.map((t) => testBtn(t, false)).join('')}</ul></div>`;
    }).join('') || '<p class="muted small">Không có test.</p>';
  }

  function tgLegend() {
    const M = TG.model;
    const item = (cls, label, tip, mark = '') => `<li title="${escapeAttr(tip)}"><span class="tg-key tg-key-${cls}" aria-hidden="true">${mark}</span>${escapeHtml(label)}</li>`;
    const present = (s) => M.tests.some((t) => t.status === s);
    $('tg-legend').innerHTML = [['pass', 'đúng', 'Test đúng'], ['fail', 'sai', 'Test sai (kèm số test)'], ['je', 'chưa có kết quả đúng', 'JE: chưa có kết quả đúng để so']]
      .filter(([s]) => present(s)).map(([s, l, tip]) => item(`net-${s}`, l, tip)).join('') +
      (M.mode === 'verdict' ? '' : item('net-edge', 'cùng đường đi', 'Nét nối hai test chạy qua cùng các dòng code'));
  }

  function codeLines(from, to, max = 10) {
    const lines = String(Tram.state.lastRun.source || '').split('\n');
    const out = [];
    for (let l = from; l <= Math.min(to, from + max - 1); l++) if (lines[l - 1] !== undefined) out.push(`${String(l).padStart(4)} | ${lines[l - 1]}`);
    return out.join('\n');
  }

  function tgPanelHtml() {
    const M = TG.model;
    const sel = TG.sel;
    if (sel && sel.type === 'test') {
      const t = M.testById.get(String(sel.id));
      const c = t.cluster;
      const v = t.v;
      let html = `<h3>Test #${escapeHtml(t.id)} <span class="vtag ${vClass(v)}">${Tram.term(v, v)}</span> <span class="small muted">${escapeHtml(PROTO_VI[v] || '')}</span></h3>`;
      html += `<p class="small muted">${escapeHtml(c.name)} · ${escapeHtml(clusterMeta(c, M))}${t.src ? ` · ${escapeHtml(SRC_VI[t.src] || t.src)}` : ''}</p>`;
      const what = (M.whats && M.whats.get(c)) || clusterWhat(c, M);
      if (what) html += `<p class="small tg-cluster-what">${what}</p>`;
      if (!(t.sides && t.sides.size) && !t.lines && M.mode !== 'verdict') {
        html += '<p class="small muted">Không đo được đường đi</p>';
      }
      html += protoDetailHtml(currentRow(t.row));
      return html;
    }
    if (sel && sel.type === 'node') {
      const o = M.nodeByKey.get(sel.key);
      const n = o.n;
      const fail = o.tests.filter((t) => t.status === 'fail');
      const pass = o.tests.filter((t) => t.status === 'pass');
      const je = o.tests.filter((t) => t.status === 'je');
      const ref = lineRef(o);
      let html = `<h3>${escapeHtml(ref.charAt(0).toUpperCase() + ref.slice(1))} · ${escapeHtml(KIND_VI[n.kind] || n.kind)} <span class="small muted">trong ${escapeHtml(fnLabel(o.fn.name))}</span></h3>`;
      if (M.susNode === o) {
        const loc = Tram.state.lastRun.result.localization || {};
        const why = M.sus.why === 'sanitizer' ? 'sanitizer báo lỗi ở đây'
          : M.sus.why === 'tle' ? 'chạy nhiều nhất trên input quá giờ'
          : M.sus.why === 'output' ? 'số giá trị in thừa / in sai khớp số lần chạy dòng này (xem tab Dòng nghi ngờ)'
          : `dòng bị nghi ngờ nhất${loc.tie_size > 1 ? ` · ${loc.tie_size} dòng cùng mức nghi ngờ, chưa chắc là dòng lỗi`
            : ((loc.ranking || [])[0] || {}).branch != null
              ? ' · nhiều dòng cùng điểm, dòng này đứng đầu vì test sai đi vào một nhánh của nó (if, vòng lặp) nhiều hơn test đúng' : ''}`;
        html += `<p class="small tg-sus"><strong>Nghi ngờ:</strong> ${escapeHtml(why)}</p>`;
      }
      if (n.kind !== 'entry' && n.kind !== 'exit') html += codeBlock(codeLines(n.start, n.end ?? n.start), 'wrap');
      html += `<p>${o.tests.length} test: <strong>${fail.length} sai</strong> · ${pass.length} đúng${je.length ? ` · ${je.length} JE` : ''}</p>`;
      if (n.covered === false) html += '<p class="small">Chưa test nào chạy tới</p>';
      if (o.T && o.F && o.tests.length) {
        const by = { T: [], F: [], TF: [], '': [] };
        o.tests.forEach((t) => by[t.sides.get(o.key) || ''].push(t));
        const li = (side, label) => {
          const ts = by[side];
          if (!ts.length) return '';
          const bad = ts.filter((t) => t.status === 'fail');
          return `<li><span>${escapeHtml(label)}: ${ts.length} test${bad.length ? ` (${bad.length} sai)` : ''}</span>` +
            `${bad.length ? `<ul class="tg-tests">${bad.map((t) => testBtn(t, false)).join('')}</ul>` : ''}</li>`;
        };
        html += `<ul class="tg-branch">${li('T', sideText(o, 'T'))}${li('F', sideText(o, 'F'))}${li('TF', sideText(o, 'TF'))}${li('', 'không rõ phía')}</ul>`;
      } else if (o.tests.length) {
        html += `<ul class="tg-tests">${o.tests.map((t) => testBtn(t, false)).join('')}</ul>`;
      }
      const b = M.branches.filter((x) => x.line >= n.start && x.line <= (n.end ?? n.start));
      if (b.length && (n.kind === 'cond' || n.kind === 'loop')) {
        html += `<p class="small muted" title="Đo bằng llvm-cov trên mọi lần chạy, kể cả test lớn; số test ở trên chỉ tính các test đã đo đường đi">${b.map((x) => `mọi lần chạy, kể cả test lớn: điều kiện thỏa ${fmtInt(x.true_count)} lần · không thỏa ${fmtInt(x.false_count)} lần`).join('; ')}</p>`;
      }
      if (n.kind !== 'entry' && n.kind !== 'exit') html += `<p><button type="button" class="link-btn" data-open-line="${escapeAttr(n.start)}" aria-label="Mở dòng ${escapeAttr(n.start)} trong bài làm">Mở dòng ${escapeHtml(n.start)}</button></p>`;
      return html;
    }
    const measured = M.tests.filter((t) => t.lines).length;
    const fails = M.tests.filter((t) => t.status === 'fail').length;
    let html = '<h3>Tổng quan</h3>';
    if (M.mode === 'verdict') {
      html += `<p>${M.tests.length} test${fails ? ` · <strong>${fails} sai</strong>` : ''}</p>`;
    } else {
      const k = M.clusters.filter((c) => !c.unmeasured).length;
      html += `<p>${M.tests.length} test · <strong>${k} đường đi</strong>${fails ? ` · ${fails} sai ở ${M.clusters.filter((c) => c.fail).length} đường` : ''}` +
        `${measured < M.tests.length ? ` · ${M.tests.length - measured} không đo được` : ''}</p>`;
      if (M.decisions.length) html += `<p class="small muted" title="Nét đứt trên đồ thị">Tách ở ${M.decisions.map((o) => escapeHtml(lineRef(o))).join(', ')}</p>`;
    }
    if (M.tests.length < M.totalRows) html += `<p class="small muted">Vẽ ${M.tests.length}/${M.totalRows} test (ưu tiên test sai)</p>`;
    return html;
  }

  function tgSyncDom() {
    const sel = TG.sel;
    $('cfg-panel').innerHTML = tgPanelHtml();
    const cl = sel && sel.type === 'test' ? TG.model.testById.get(String(sel.id)).cluster : null;
    document.querySelectorAll('#tg-clusters .tg-cluster').forEach((el) => {
      el.classList.toggle('is-active', !!cl && TG.model.clusters[Number(el.dataset.cluster)] === cl);
    });
    const through = sel && sel.type === 'node' ? new Set(TG.model.nodeByKey.get(sel.key).tests.map((t) => String(t.id))) : null;
    document.querySelectorAll('#panel-graph [data-tg-test]').forEach((b) => {
      b.setAttribute('aria-pressed', String(!!sel && sel.type === 'test' && String(sel.id) === b.dataset.tgTest));
      b.classList.toggle('is-dim', !!through && !through.has(b.dataset.tgTest) && !b.closest('#cfg-panel'));
    });
  }

  function tgSelect(sel, { user = false, quiet = false } = {}) {
    if (!TG.model) return;
    if (sel && sel.type === 'test' && !TG.model.testById.has(String(sel.id))) sel = null;
    if (sel && sel.type === 'node' && !TG.model.nodeByKey.has(sel.key)) sel = null;
    TG.sel = sel;
    if (user) TG.userPicked = true;
    tgSyncDom();
    tgApply3d();
    if (!quiet && sel) {
      if (sel.type === 'test') {
        const t = TG.model.testById.get(String(sel.id));
        announce(`Đã chọn test ${t.id}: ${PROTO_VI[t.v] || t.v}, ${t.cluster.name}, ${t.cluster.tests.length} test cùng nhóm.`);
      } else {
        const o = TG.model.nodeByKey.get(sel.key);
        announce(`Đã chọn ${lineRef(o)}, ${KIND_VI[o.n.kind] || o.n.kind}: ${o.tests.length} test đi qua.`);
      }
    }
  }

  function tgDefaultSel() {
    const M = TG.model;
    if (M.susNode) return { type: 'node', key: M.susNode.key };
    return null;
  }

  /** Dựng lại đồ thị cho lượt chấm hiện tại (gọi khi có kết quả, khi đổi theme). */
  async function tgBuild({ force = false } = {}) {
    const lr = Tram.state.lastRun;
    if (!lr) return;
    const r = lr.result;
    const fresh = TG.builtFor !== lr.run_id;
    if (fresh) {
      TG.model = tgModel(r);
      TG.userPicked = false;
      TG.sel = tgDefaultSel();
      TG.zoom = 1;
      tgRenderLists();
      tgViewUi();
      tgSyncDom();
      TG.builtFor = lr.run_id;
    }
    if (!fresh && !force) return;
    let T;
    try {
      T = await loadThree();
    } catch (e) {
      tgNo3d(`Không tải được đồ thị 3D (${e.message}).`);
      return;
    }
    if (Tram.state.lastRun !== lr) return;
    if (!tgEnsureRenderer(T)) return;
    try { await document.fonts.ready; } catch (e) { /* không có Font Loading API */ }
    tgScene(T);
    tgApply3d();
  }

  /** Ghi chú trên đồ thị + chú giải. */
  function tgViewUi() {
    const M = TG.model;
    const lr = Tram.state.lastRun;
    let note;
    if (M.mode === 'verdict') {
      note = M.fns.length ? 'Không đo được đường đi: gom theo kết quả.' : 'Không có đồ thị luồng: gom theo kết quả.';
    } else if (!M.fns.length) {
      note = `Không có đồ thị luồng${lr && lr.language === 'cpp' ? ' (thiếu libclang)' : ''}: gom theo dòng đã chạy.`;
    } else {
      note = '';
    }
    note = `Mỗi điểm tròn là một test${M.mode === 'verdict' ? '' : '; nét nối = các test đi cùng một đường trong code'}. ${note}`.trim();
    $('cfg-note').textContent = note;
    tgLegend();
  }

  function tgNo3d(msg) {
    const box = $('cfg3d');
    box.innerHTML = `<p class="cfg3d-fallback">${escapeHtml(msg)}</p>`;
    box.style.cursor = 'default';
  }

  function tgEnsureRenderer(T) {
    if (TG.renderer) return true;
    if (TG.webglError) { tgNo3d(TG.webglError); return false; }
    const box = $('cfg3d');
    try {
      TG.renderer = new T.WebGLRenderer({ antialias: true, alpha: true });
    } catch (e) {
      TG.webglError = 'Trình duyệt không bật được WebGL — dùng danh sách đường đi.';
      tgNo3d(TG.webglError);
      return false;
    }
    TG.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    box.innerHTML = '';
    box.appendChild(TG.renderer.domElement);
    TG.scene = new T.Scene();
    TG.camera = new T.PerspectiveCamera(40, 1, 0.1, 200);
    TG.scene.add(new T.AmbientLight(0xffffff, 0.78));
    const dir = new T.DirectionalLight(0xffffff, 0.55);
    dir.position.set(3, 5, 8);
    TG.scene.add(dir);
    TG.group = new T.Group();
    TG.scene.add(TG.group);
    tgBindControls(box);
    TG.ro = new ResizeObserver(() => {
      const w = box.clientWidth, h = box.clientHeight;
      if (!w || !h) return;
      TG.camera.aspect = w / h;
      TG.renderer.setSize(w, h);
      // khung đổi giữa ngang/dọc → xếp lại các cụm (cột bên phải ↔ hàng bên dưới)
      if (TG.model && TG.narrow !== undefined && (w / h < 1) !== TG.narrow) { tgScene(window.THREE); tgApply3d(); return; }
      tgFit();
    });
    TG.ro.observe(box);
    // tự xoay chỉ khi khung đồ thị đang hiện trên màn hình và tab đang mở
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(([en]) => { TG.inView = en.isIntersecting; tgSpin(); }).observe(box);
    }
    document.addEventListener('visibilitychange', tgSpin);
    return true;
  }

  function tgRender() {
    if (TG.renderer && TG.scene) TG.renderer.render(TG.scene, TG.camera);
  }

  function tgFit() {
    if (!TG.camera) return;
    const b = TG.bounds || { w: 8, h: 6 };
    const half = Math.tan((TG.camera.fov * Math.PI) / 360);
    TG.fit = Math.max(b.h / 2 / half, b.w / 2 / (half * TG.camera.aspect)) * 1.06 + 0.6;
    TG.camera.position.set(0, 0, TG.fit / TG.zoom);
    TG.camera.lookAt(0, 0, 0);
    TG.camera.updateProjectionMatrix();
    const d = TG.fit / TG.zoom;
    TG.scene.fog = new window.THREE.Fog(NET_COLOR.bg, Math.max(0.5, d - 1.5), d + 4);
    tgRender();
  }

  function textSprite(T, text, { size = 0.26, color = '--text', bg = true, weight = 600 } = {}) {
    const px = 44;
    const cv = document.createElement('canvas');
    const ctx = cv.getContext('2d');
    const font = `${weight} ${px}px "Be Vietnam Pro", "Segoe UI", sans-serif`;
    ctx.font = font;
    const pad = bg ? 14 : 4;
    cv.width = Math.ceil(ctx.measureText(text).width) + pad * 2;
    cv.height = px + pad * 1.4;
    ctx.font = font;
    if (bg) {
      ctx.fillStyle = cssColor('--surface');
      ctx.globalAlpha = 0.9;
      const r = 10;
      ctx.beginPath();
      ctx.moveTo(r, 0); ctx.lineTo(cv.width - r, 0); ctx.quadraticCurveTo(cv.width, 0, cv.width, r);
      ctx.lineTo(cv.width, cv.height - r); ctx.quadraticCurveTo(cv.width, cv.height, cv.width - r, cv.height);
      ctx.lineTo(r, cv.height); ctx.quadraticCurveTo(0, cv.height, 0, cv.height - r);
      ctx.lineTo(0, r); ctx.quadraticCurveTo(0, 0, r, 0); ctx.fill();
      ctx.globalAlpha = 1;
    }
    ctx.fillStyle = color.startsWith('#') ? color : cssColor(color);
    ctx.textBaseline = 'middle';
    ctx.fillText(text, pad, cv.height / 2 + 2);
    const tex = new T.CanvasTexture(cv);
    tex.minFilter = T.LinearFilter;
    const sp = new T.Sprite(new T.SpriteMaterial({ map: tex, transparent: true, depthTest: false }));
    sp.renderOrder = 10;
    sp.scale.set((size * cv.width) / cv.height, size, 1);
    sp.userData.width = (size * cv.width) / cv.height;
    return sp;
  }

  function tgClear() {
    const dispose = (o) => {
      o.children.slice().forEach(dispose);
      if (o.geometry) o.geometry.dispose();
      if (o.material) {
        if (o.material.map) o.material.map.dispose();
        o.material.dispose();
      }
    };
    TG.group.children.slice().forEach((ch) => { dispose(ch); TG.group.remove(ch); });
    TG.testMesh = new Map();
    TG.netEdges = [];
    TG.pickables = [];
    TG.marker = null;
  }

  function tgScene(T) {
    $('cfg3d').classList.add('cfg3d-net');
    tgSceneNet(T);
    tgSpin();
  }

  /** Số chấm mỗi tầng: nở dần tới w rồi giữ, cuối thu lại (hình thoi như bản đầu của đồ thị). */
  function netLayers(n) {
    let w = Math.max(1, Math.min(7, Math.round(Math.sqrt(n) * 0.9)));
    while (w > 1 && w * w > n) w -= 1;
    const grow = [];
    for (let k = 1; k < w; k++) grow.push(k);
    const shrink = grow.slice().reverse();
    let mid = n - 2 * grow.reduce((s, k) => s + k, 0);
    const rows = [...grow];
    while (mid > 0) { rows.push(Math.min(w, mid)); mid -= w; }
    return [...rows, ...shrink].filter((k) => k > 0);
  }

  /** Mạng test: mỗi test một chấm phát sáng, xếp tầng theo nhóm đường đi; chỉ nối các test ĐI CÙNG ĐƯỜNG trong code
      (cùng cụm) nên nét nối có nghĩa, không vẽ cạnh ngẫu nhiên. */
  function tgSceneNet(T) {
    const M = TG.model;
    tgClear();
    TG.group.rotation.set(0.18, 0, 0);
    const root = new T.Group();
    TG.group.add(root);
    const light = new T.PointLight(0x00ff9c, 0.8);
    light.position.set(4, 5, 6);
    root.add(light);
    const tests = M.clusters.flatMap((c) => c.tests);
    const layers = netLayers(tests.length);
    const ySpan = Math.max(0.55, Math.min(0.9, 6.5 / Math.max(layers.length, 1)));
    let seed = 7 + tests.length * 13;
    const rand = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    const rows = [];
    let k = 0;
    layers.forEach((count, li) => {
      const row = [];
      for (let i = 0; i < count; i++, k++) {
        const t = tests[k];
        const color = NET_COLOR[t.status];
        const mesh = new T.Mesh(new T.SphereGeometry(0.14, 18, 18), new T.MeshPhongMaterial({
          color, emissive: color, emissiveIntensity: t.status === 'pass' ? 0.55 : 0.45, transparent: true }));
        const p = new T.Vector3((i - (count - 1) / 2) * 0.95 + (rand() - 0.5) * 0.3,
          -li * ySpan + (rand() - 0.5) * 0.2, (rand() - 0.5) * 1.4);
        mesh.position.copy(p);
        root.add(mesh);
        const hit = new T.Mesh(new T.SphereGeometry(0.22, 8, 6), new T.MeshBasicMaterial({ visible: false }));
        hit.position.copy(p);
        hit.userData.pick = { type: 'test', id: t.id };
        root.add(hit);
        TG.pickables.push(hit);
        let tag = null;
        if (t.status === 'fail') {
          tag = textSprite(T, `#${t.id}`, { size: 0.2, color: '#FF8A93', bg: false, weight: 700 });
          tag.position.set(p.x + 0.16 + tag.userData.width / 2, p.y + 0.16, p.z);
          root.add(tag);
        }
        TG.testMesh.set(String(t.id), { mesh, tag, pos: p });
        row.push({ t, p });
      }
      rows.push(row);
    });
    const edgeMat = () => new T.LineBasicMaterial({ color: NET_COLOR.edge, transparent: true, opacity: 0.85 });
    rows.forEach((row, li) => {
      const next = rows[li + 1] || [];
      row.forEach((a) => {
        next.filter((b) => b.t.cluster === a.t.cluster)
          .sort((x, y) => Math.abs(x.p.x - a.p.x) - Math.abs(y.p.x - a.p.x)).slice(0, 2)
          .forEach((b) => {
            const line = new T.Line(new T.BufferGeometry().setFromPoints([a.p, b.p]), edgeMat());
            root.add(line);
            TG.netEdges.push({ line, c: a.t.cluster });
          });
      });
    });
    TG.marker = new T.Mesh(new T.TorusGeometry(0.26, 0.022, 8, 40), new T.MeshBasicMaterial({ color: 0xffffff }));
    TG.marker.visible = false;
    root.add(TG.marker);
    const box = new T.Box3().setFromObject(root);
    root.position.sub(box.getCenter(new T.Vector3()));
    const size = box.getSize(new T.Vector3());
    // xoay quanh trục đứng: bề ngang lớn nhất là max(x, z); thu khung 10% cho chấm to, phần thừa khi xoay vẫn lọt
    TG.bounds = { w: Math.max(size.x, size.z) * 0.9, h: size.y * 0.9 };
    tgFit();
  }

  /** Tự xoay chậm quanh trục đứng; dừng khi đang kéo, đang chọn test/dòng, khung ngoài màn hình, tab ẩn hoặc bật giảm
      chuyển động. */
  function tgSpinning() {
    return !reducedMotion && !document.hidden && TG.inView && !TG.sel && !!TG.renderer;
  }

  function tgSpin() {
    if (TG.raf || !tgSpinning()) return;
    const step = () => {
      TG.raf = 0;
      if (!tgSpinning()) return;
      if (!TG.dragging) {
        TG.group.rotation.y += 0.0028;
        tgRender();
      }
      TG.raf = requestAnimationFrame(step);
    };
    TG.raf = requestAnimationFrame(step);
  }

  /** Tô theo lựa chọn: test → cụm của nó; dòng nghi ngờ (node) → các test chạy qua dòng đó. */
  function tgApply3d() {
    if (!TG.renderer || !TG.model || !TG.testMesh.size) { tgRender(); return; }
    const M = TG.model;
    const sel = TG.sel;
    const selTest = sel && sel.type === 'test' ? M.testById.get(String(sel.id)) : null;
    const selNode = sel && sel.type === 'node' ? M.nodeByKey.get(sel.key) : null;
    const through = selNode ? new Set(selNode.tests) : null;

    M.tests.forEach((t) => {
      const art = TG.testMesh.get(String(t.id));
      if (!art) return;
      const dim = (selTest && t.cluster !== selTest.cluster) || (through && !through.has(t));
      const mats = art.mesh.isGroup ? art.mesh.children.map((c) => c.material) : [art.mesh.material];
      mats.forEach((m) => { m.opacity = dim ? 0.18 : 1; });
      art.mesh.scale.setScalar(selTest === t ? 1.6 : 1);
      if (art.tag) art.tag.material.opacity = dim ? 0.25 : 1;
    });
    TG.netEdges.forEach((e) => {
      const active = selTest ? selTest.cluster === e.c : through ? e.c.tests.some((t) => through.has(t)) : true;
      e.line.material.opacity = active ? 0.85 : 0.12;
    });
    if (TG.marker) {
      const art = selTest && TG.testMesh.get(String(selTest.id));
      TG.marker.visible = !!art;
      if (art) TG.marker.position.copy(art.pos);
    }
    tgRender();
    tgSpin(); // bỏ chọn → xoay tiếp
  }

  function tgBindControls(box) {
    const canvas = TG.renderer.domElement;
    const T = window.THREE;
    let drag = null;
    const pick = (e) => {
      const rect = canvas.getBoundingClientRect();
      const ptr = new T.Vector2(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
      const rc = new T.Raycaster();
      rc.setFromCamera(ptr, TG.camera);
      const hit = rc.intersectObjects(TG.pickables, false)[0];
      return hit ? hit.object.userData.pick : null;
    };
    canvas.addEventListener('pointerdown', (e) => {
      drag = { x: e.clientX, y: e.clientY, moved: false };
      TG.dragging = true;
      canvas.setPointerCapture(e.pointerId);
    });
    canvas.addEventListener('pointermove', (e) => {
      if (!drag) {
        canvas.style.cursor = pick(e) ? 'pointer' : 'grab';
        return;
      }
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
      if (!drag.moved) return;
      TG.group.rotation.y += dx * 0.008;
      TG.group.rotation.x = Math.max(-1.2, Math.min(1.2, TG.group.rotation.x + dy * 0.006));
      drag.x = e.clientX; drag.y = e.clientY;
      tgRender();
    });
    canvas.addEventListener('pointerup', (e) => {
      if (drag && !drag.moved) {
        const p = pick(e);
        tgSelect(p, { user: true });
      }
      drag = null;
      TG.dragging = false;
    });
    canvas.addEventListener('pointercancel', () => { drag = null; TG.dragging = false; });
    // Chỉ phóng to khi giữ Ctrl/⌘ — cuộn thường vẫn cuộn trang
    box.addEventListener('wheel', (e) => {
      if (!(e.ctrlKey || e.metaKey)) return;
      e.preventDefault();
      tgZoom(e.deltaY > 0 ? 1 / 1.15 : 1.15);
    }, { passive: false });
  }

  function tgZoom(f) {
    TG.zoom = Math.max(0.5, Math.min(5, TG.zoom * f));
    tgFit();
  }

  function tgRetheme() {
    if (TG.renderer && TG.model && Tram.state.lastRun) tgBuild({ force: true });
  }

  function initGraph() {
    $('cfg-zoom-in').addEventListener('click', () => tgZoom(1.25));
    $('cfg-zoom-out').addEventListener('click', () => tgZoom(1 / 1.25));
    $('cfg-reset').addEventListener('click', () => {
      TG.zoom = 1;
      if (TG.group) TG.group.rotation.set(0.18, 0, 0);
      tgFit();
    });
    $('panel-graph').addEventListener('click', (e) => {
      const tb = e.target.closest('[data-tg-test]');
      if (tb) {
        const inPanel = !!tb.closest('#cfg-panel');
        const same = !inPanel && TG.sel && TG.sel.type === 'test' && String(TG.sel.id) === tb.dataset.tgTest;
        tgSelect(same ? null : { type: 'test', id: tb.dataset.tgTest }, { user: true });
        if (inPanel) {
          // nút vừa bấm bị vẽ lại → đưa focus về tiêu đề bảng chi tiết thay vì để rơi về <body>
          const h = $('cfg-panel').querySelector('h3');
          if (h) { h.tabIndex = -1; h.focus(); }
        }
        return;
      }
      const nb = e.target.closest('[data-tg-node]');
      if (nb) {
        const same = TG.sel && TG.sel.type === 'node' && TG.sel.key === nb.dataset.tgNode;
        tgSelect(same ? null : { type: 'node', key: nb.dataset.tgNode }, { user: true });
        return;
      }
      const line = e.target.closest('[data-open-line]');
      if (line) {
        const n = Number(line.dataset.openLine);
        if (!selectEditorLine(n)) announce(`Code trong editor đã khác lần chấm nên không mở được dòng ${n}. Hãy nộp lại để cập nhật.`);
        return;
      }
      const proto = e.target.closest('[data-goto-predict]');
      if (proto) {
        const slot = Tram.slot('predict');
        const target = slot && slotHasContent(slot) ? slot : $('cx-card');
        showPane(target);
        target.scrollIntoView({ behavior: scrollBehavior, block: 'start' });
      }
    });
  }

  /** Sau khi mở cổng (đoán xong): vẽ lại bảng chi tiết (hiện kết quả đúng); nếu người học chưa tự chọn
      gì thì chỉ tới chỗ nghi ngờ vừa được phép hiện (vd. dòng sanitizer). */
  function tgOnReveal() {
    if (!TG.model || !Tram.state.lastRun) return;
    const r = Tram.state.lastRun.result;
    const sus = suspiciousLine(r);
    if (sus && !TG.model.susNode) {
      TG.model.sus = sus;
      const inside = TG.model.nodes.filter((o) => o.n.kind !== 'entry' && o.n.kind !== 'exit' && o.n.start <= sus.line && sus.line <= (o.n.end ?? o.n.start));
      inside.sort((a, b) => (a.n.end - a.n.start) - (b.n.end - b.n.start));
      TG.model.susNode = inside[0] || null;
      if (!TG.userPicked && TG.model.susNode) { tgSelect({ type: 'node', key: TG.model.susNode.key }, { quiet: true }); return; }
    }
    tgSyncDom();
  }

  /* ---------- slot: ẩn thẻ khi tính năng không vẽ gì ---------- */

  function slotHasContent(el) {
    return Array.from(el.childNodes).some((n) => n.nodeType === 1 || (n.nodeType === 3 && n.textContent.trim()));
  }

  function initSlots() {
    document.querySelectorAll('.slot-card [data-slot]').forEach((slot) => {
      const card = slot.closest('.slot-card');
      const sync = () => { card.hidden = !slotHasContent(slot); };
      new MutationObserver(sync).observe(slot, { childList: true, characterData: true, subtree: false });
      sync();
    });
  }

  function clearSlots() {
    document.querySelectorAll('[data-slot]').forEach((s) => { s.innerHTML = ''; });
  }

  /* ================================================================ vòng đời một lượt chấm */

  function renderRevealable() {
    const lr = Tram.state.lastRun;
    if (!lr) return;
    const r = lr.result;
    const V = classify(r);
    renderVerdict(r, V);
    renderCounterexample(r, V);
    renderExplain(r, V);
    renderProtocol(r);
  }

  let revealing = null;  // lượt POST /api/reveal đang chờ

  /** Mở kết quả đúng. Lượt có test sai thì máy chủ giữ kết quả đúng tới lúc này (result.withheld), nên F12 không đọc
   * được trước khi người học đoán. → Promise<boolean>: false nếu không lấy được (giữ nguyên trạng thái chưa mở). */
  function reveal() {
    const lr = Tram.state.lastRun;
    if (Tram.state.revealed) return Promise.resolve(true);
    if (!lr || !lr.result.withheld) { openReveal(); return Promise.resolve(true); }
    if (!revealing) {
      revealing = api('/api/reveal', { run_id: lr.run_id })
        .then((data) => {
          if (Tram.state.lastRun !== lr) return false;  // đã nộp lượt khác trong lúc chờ
          lr.result = data.result || lr.result;
          openReveal();
          return true;
        })
        .catch((e) => { announce(`Không lấy được kết quả đúng: ${e.message}`); return false; })
        .finally(() => { revealing = null; });
    }
    return revealing;
  }

  function openReveal() {
    if (Tram.state.revealed) return;
    Tram.state.revealed = true;
    renderRevealable();
    tgOnReveal();
    Tram.emit('reveal', { run_id: Tram.state.lastRun && Tram.state.lastRun.run_id });
    flushPending();
  }

  function clearResults() {
    Tram.state.lastRun = null;
    const hist = $('sub-history');
    if (hist) { hist.hidden = true; hist.innerHTML = ''; }
    Tram.state.revealed = true;
    $('panel-results').hidden = true;
    $('panel-graph').hidden = true;
    TG.builtFor = null;
    $('mobile-bar').hidden = true;
    document.body.classList.remove('has-mobile-bar');
    clearSlots();
    Tram.emit('reset');
    updateChangedBadge();
    showReflect(null);
    markStale();
  }

  /** Đề đang mở khác đề của lượt chấm đang hiện (báo cáo kiểm thử 04/12/2026, N2: bấm "Làm tiếp: 1547B" ở Lộ trình mà
   *  khung Kết quả vẫn là lượt Watermelon): làm mờ khung Kết quả và ghi rõ của đề nào, vẫn xem lại được. */
  function markStale() {
    const lr = Tram.state.lastRun;
    const stale = !!(lr && lr.problemKey && Tram.state.problem && lr.problemKey !== problemKey());
    $('panel-results').classList.toggle('is-stale', stale);
    const note = $('results-stale');
    note.hidden = !stale;
    note.textContent = stale ? `Kết quả của đề ${lr.title || 'trước'}, bấm Kiểm tra để chấm đề đang mở.` : '';
  }

  function onRunDone(data, payload, opts = {}) {
    const result = data.result || {};
    clearSlots();
    Tram.emit('reset');
    const lastRun = {
      run_id: data.run_id,
      result,
      source: payload.code,
      language: payload.language,
      problemKey: problemKey(),
      title: (Tram.state.problem && Tram.state.problem.title) || result.problem || '',
      at: new Date().toISOString(),
      llm_tests: !!payload.llm_tests
    };
    Tram.state.lastRun = lastRun;
    if (payload.package) refreshSets();  // trạng thái bộ đề lớp (đã AC, đề làm tiếp)
    Tram.state.revealed = true;  // 06/12/2026: bỏ bước đoán, kết quả đúng của test sai hiện ngay, hỏi trợ giảng được ngay
    CHAT_NOTES = [];
    pendingQuestions = [];
    $('chat-box').innerHTML = '';
    TG.builtFor = null;

    const V = classify(result);
    renderRevealable();

    $('panel-graph').hidden = V.code === 'CE';
    if (V.code !== 'CE') tgBuild();
    $('panel-results').hidden = false;
    rtShow(RT_ORDER.find(rtHasContent) || 'cx');
    $('mobile-bar').hidden = false;
    $('mb-cx').setAttribute('href', $('cx-card').hidden ? '#verdict' : '#cx-card');
    $('mb-cx').textContent = $('cx-card').hidden ? 'Kết quả' : $('cx-title').textContent;
    document.body.classList.add('has-mobile-bar');
    setStep(4);
    updateChangedBadge();
    markStale();

    // replay: mở lại lượt chấm cũ (Lịch sử, quay lại trang), không phải lần nộp mới (báo cáo 04/12, N1)
    Tram.emit('result', { result, run_id: data.run_id, source: payload.code, language: payload.language, problemKey: lastRun.problemKey,
      submission_id: data.submission_id || null, replay: !!opts.replay });
    showReflect(data.reflect);

    if (opts.quiet) return;  // dựng lại sau khi quay lại trang: giữ chỗ cuộn, không báo "đã chấm xong"
    const title = $('verdict-title');
    $('verdict').scrollIntoView({ behavior: scrollBehavior, block: 'start' });
    title.focus({ preventScroll: true });
    announce(`Đã chấm xong: ${title.textContent}.`);
  }

  /* ================================================================ giữ lượt chấm khi rời trang
   * Sang trang khác (Quản lý, đề gốc Codeforces…) rồi bấm Back, hay tải lại trang: trình duyệt thường giữ nguyên trang
   * (bfcache, máy chủ gửi no-cache cho trang). Khi không giữ được, dựng lại từ sessionStorage của tab: lượt chấm lấy lại
   * từ máy chủ (GET /api/run, không chấm lại), đề, code đang sửa và khung hỏi đáp như lúc rời đi. Đóng tab là hết. */
  const SESSION_KEY = 'doantn.session';

  function saveSession() {
    const lr = Tram.state.lastRun;
    const p = Tram.state.problem;
    try {
      if (!lr || !p || !lr.run_id) { window.sessionStorage.removeItem(SESSION_KEY); return; }
      window.sessionStorage.setItem(SESSION_KEY, JSON.stringify({
        run_id: lr.run_id, problem: p, code: lr.source, language: lr.language, editor: $('code-buggy').value,
        chat: $('chat-box').innerHTML, scroll: window.scrollY
      }));
    } catch (e) { /* storage bị chặn hoặc đầy: lần sau mở trang trống như cũ */ }
  }

  async function restoreSession() {
    let s = null;
    try { s = JSON.parse(window.sessionStorage.getItem(SESSION_KEY) || 'null'); } catch (e) { s = null; }
    if (!s || !s.run_id || !s.problem || Tram.state.lastRun) return;
    let d;
    try {
      d = await api(`/api/run?run_id=${encodeURIComponent(s.run_id)}`);
    } catch (e) {  // lượt chấm hết hạn / của tài khoản khác: bỏ phiên, trang trống như mở mới
      try { window.sessionStorage.removeItem(SESSION_KEY); } catch (err) { /* bỏ qua */ }
      return;
    }
    if (Tram.state.lastRun) return;  // người dùng đã kịp làm việc khác trong lúc chờ
    setProblem(s.problem, 'lượt chấm trước khi rời trang');
    setLanguage(['cpp', 'python', 'pypy'].includes(s.language) ? s.language : 'cpp');
    $('code-buggy').value = s.editor ?? s.code ?? '';
    onEditorInput();
    onRunDone(d, { code: s.code, language: s.language }, { quiet: true, replay: true });
    if (s.chat) $('chat-box').innerHTML = s.chat;
    if (s.scroll) window.scrollTo(0, s.scroll);
  }

  /* ================================================================ tự giải thích sau khi sửa (src/learning.py) */

  // Viết lại lỗi của chính mình bằng lời giúp nhớ lâu hơn đọc lời giải (hiệu ứng tự giải thích); câu này vào Sổ lỗi
  let reflectSid = null;

  function showReflect(info) {
    reflectSid = info && info.sid ? info.sid : null;
    $('reflect-box').hidden = !reflectSid;
    if (!reflectSid) return;
    const what = info.label ? `lỗi ${info.label.toLowerCase()}` : 'lỗi';
    $('reflect-lead').textContent = `Bạn đã sửa được ${what} sau ${info.tries} lần nộp. Viết một câu cho Sổ lỗi của bạn: ` +
      'lần trước sai vì đâu, bạn đã sửa gì? Tự nói lại bằng lời giúp nhớ lâu hơn.';
    $('reflect-text').value = '';
    $('reflect-note').textContent = '';
  }

  function initReflect() {
    $('reflect-box').addEventListener('submit', async (e) => {
      e.preventDefault();
      const text = $('reflect-text').value.trim();
      if (text.length < 5) { $('reflect-note').textContent = 'Viết ít nhất một câu ngắn (5 ký tự).'; $('reflect-text').focus(); return; }
      try {
        await api('/api/reflect', { sid: reflectSid, text });
      } catch (ex) {
        $('reflect-note').textContent = ex.message;
        return;
      }
      $('reflect-note').textContent = 'Đã lưu. Xem lại ở Sổ lỗi (tab Tất cả test).';
      announce('Đã lưu câu tự giải thích vào Sổ lỗi.');
      Tram.emit('reflected', { sid: reflectSid });
    });
    $('reflect-skip').addEventListener('click', () => { $('reflect-box').hidden = true; });
  }

  function initResultsDelegation() {
    $('panel-results').addEventListener('click', (e) => {
      const t = e.target;
      const copy = t.closest('[data-copy-path]');
      if (copy) { copyPath(copy.dataset.copyPath, copy); return; }
      const line = t.closest('[data-open-line]');
      if (line) {
        const n = Number(line.dataset.openLine);
        if (!selectEditorLine(n)) {
          announce(`Code trong editor đã khác lần chấm nên không mở được dòng ${n}. Hãy nộp lại để cập nhật.`);
          line.setAttribute('aria-disabled', 'true');
          line.title = 'Đã sửa sau lượt chấm — nộp lại để mở đúng dòng';
        }
        return;
      }
      if (t.closest('[data-goto-predict]')) {
        const slot = Tram.slot('predict');
        const target = slot && slotHasContent(slot) ? slot : $('cx-card');
        showPane(target);
        target.scrollIntoView({ behavior: scrollBehavior, block: 'start' });
        const f = target.querySelector('input, textarea, button, [tabindex]');
        if (f) f.focus({ preventScroll: true });
        return;
      }
      const ask = t.closest('[data-ask]');
      if (ask) { sendQuestion(ask.dataset.ask); return; }
      const proto = t.closest('[data-proto]');
      if (proto) { toggleProtoRow(proto); return; }
      const grp = t.closest('.proto-grp-btn');
      if (grp) {
        const open = grp.getAttribute('aria-expanded') !== 'true';
        grp.setAttribute('aria-expanded', String(open));
        PROTO_OPEN[grp.dataset.grp || null] = open;
        applyProtoFilter();
        return;
      }
      if (t.closest('[data-open-constraints]')) {
        $('opts-box').open = true;
        $('code-constraints').focus();
        return;
      }
      if (t.closest('[data-run-llm]')) {
        $('btn-run-llm').click();
        return;
      }
      if (t.closest('[data-open-reference]')) {
        $('opts-box').open = true;
        $('code-reference').focus();
      }
    });
    $('proto-only-fail').addEventListener('change', applyProtoFilter);
    $('mb-code').addEventListener('click', (e) => {
      e.preventDefault();
      $('card-code').scrollIntoView({ behavior: scrollBehavior, block: 'start' });
      $('code-buggy').focus({ preventScroll: true });
    });
  }

  /* ================================================================ tab của phần Kết quả */

  // Chỉ hiện một nhóm thẻ mỗi lúc thay vì xếp dọc cả chục thẻ; nút tab của nhóm đang trống (thẻ hidden) tự ẩn.
  const RT = { active: 'cx', queued: false };
  const RT_ORDER = ['cx', 'heat', 'graph', 'learn', 'try', 'tests', 'more'];

  function rtPanes(tab) {
    return Array.from(document.querySelectorAll(`#panel-results [data-pane="${tab}"]`));
  }

  function rtHasContent(tab) {
    return rtPanes(tab).some((el) => !el.hidden && !(el.classList.contains('card-pair') && !el.querySelector('.slot-card:not([hidden])')));
  }

  function rtSync() {
    RT.queued = false;
    const btns = Array.from(document.querySelectorAll('#rtabs [data-tab]'));
    btns.forEach((b) => { const off = !rtHasContent(b.dataset.tab); if (b.hidden !== off) b.hidden = off; });
    if (!rtHasContent(RT.active)) RT.active = RT_ORDER.find(rtHasContent) || RT.active;
    btns.forEach((b) => {
      const on = b.dataset.tab === RT.active;
      b.setAttribute('aria-selected', String(on));
      b.tabIndex = on ? 0 : -1;
    });
    document.querySelectorAll('#panel-results [data-pane]').forEach((el) => el.classList.toggle('is-off', el.dataset.pane !== RT.active));
  }

  function rtShow(tab) {
    RT.active = tab;
    rtSync();
  }

  /** Mở tab chứa el (link "#cx-card", nút Đoán, câu hỏi gửi sang Hỏi & gợi ý…) trước khi cuộn tới. */
  function showPane(el) {
    const pane = el && el.closest && el.closest('#panel-results [data-pane]');
    if (pane && pane.dataset.pane !== RT.active) rtShow(pane.dataset.pane);
  }

  function initResultTabs() {
    const bar = $('rtabs');
    bar.addEventListener('click', (e) => {
      const b = e.target.closest('[data-tab]');
      if (b) rtShow(b.dataset.tab);
    });
    bar.addEventListener('keydown', (e) => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
      const btns = Array.from(bar.querySelectorAll('[data-tab]:not([hidden])'));
      const i = btns.indexOf(document.activeElement);
      if (i < 0) return;
      e.preventDefault();
      const j = e.key === 'Home' ? 0 : e.key === 'End' ? btns.length - 1 : (i + (e.key === 'ArrowRight' ? 1 : -1) + btns.length) % btns.length;
      rtShow(btns[j].dataset.tab);
      btns[j].focus();
    });
    // thẻ hiện/ẩn theo kết quả (slot của features điền sau) → cập nhật nút tab, gộp nhiều thay đổi trong một khung hình
    new MutationObserver((ms) => {
      if (RT.queued || ms.every((m) => m.target.closest && m.target.closest('#rtabs'))) return;
      RT.queued = true;
      requestAnimationFrame(rtSync);
    }).observe($('panel-results'), { attributes: true, attributeFilter: ['hidden'], subtree: true });
    // link nội bộ (bước 03 "Đồ thị", thanh lối tắt điện thoại) tới một thẻ trong tab đang đóng
    document.addEventListener('click', (e) => {
      const a = e.target.closest('a[href^="#"]');
      if (a && a.getAttribute('href').length > 1) showPane(document.getElementById(a.getAttribute('href').slice(1)));
    }, true);
    rtSync();
  }

  /* ================================================================ khởi động */

  initTheme();
  initPresent();
  initProblem();
  initEditor();
  initRun();
  initChecker();
  initChat();
  initGraph();
  initSlots();
  initResultsDelegation();
  initReflect();
  initResultTabs();
  setSource(storeGet('doantn.source') === 'club' ? 'club' : 'cf');
  setStep(1);
  refreshHealth();
  loadPackages();
  if (window.DoanAuth && window.DoanAuth.state.ready) {
    window.DoanAuth.state.ready.then(applyTuneAccess, applyTuneAccess);
    window.DoanAuth.state.ready.then(refreshCommentBadge, () => {});
  }
  setInterval(() => { if (!document.hidden && !running) refreshHealth(); }, 60000);
  window.addEventListener('pagehide', saveSession);
  restoreSession();
})();
