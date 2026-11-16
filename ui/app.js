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

  function featureActive(name) {
    const f = features[name];
    return !!(f && typeof f.onResult === 'function');
  }

  const LANG_NAMES = { cpp: 'C++', python: 'Python', pypy: 'PyPy' };
  // Python: "<module>" = phần code ngoài mọi hàm, không thêm ()
  const fnLabel = (name) => (name === '<module>' ? 'ngoài hàm' : `${name}()`);

  const Tram = {
    version: 1,
    state: { problem: null, language: 'cpp', revealed: true, lastRun: null },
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
    reveal,
    langName(l) { return LANG_NAMES[l] || 'C++'; }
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
        document.querySelectorAll('#advanced, #advanced details').forEach((d) => { d.open = true; });
        announce('Đã bật chế độ trình bày: chữ lớn hơn, mở mọi phần phân tích nâng cao.');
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
      HEALTH = await api('/api/health');
    } catch (e) {
      HEALTH = null;
      chip.dataset.state = 'down';
      text.textContent = 'Mất kết nối máy chủ';
      chip.title = 'Chạy: python scripts/serve_web.py';
      updateLlmButton();
      return;
    }
    const sb = HEALTH.sandbox || {};
    const llm = HEALTH.llm || {};
    const sandbox = sb.mode === 'docker' ? 'trong Docker' : 'trực tiếp';
    const assist = llm.available ? `LLM bật${llm.provider ? ` (${llm.provider})` : ''}` : 'LLM tắt';
    chip.dataset.state = HEALTH.busy ? 'busy' : 'ok';
    text.textContent = `${HEALTH.busy ? 'Đang bận' : 'Sẵn sàng'} · ${assist}`;
    $('status-detail').textContent = `. Chạy code ${sandbox}.`;
    const tools = HEALTH.tools || {};
    const yes = (b) => (b ? 'có' : 'không');
    chip.title = `g++: ${yes(tools.gpp)} · clang++: ${yes(tools.clangpp)} · llvm-cov: ${yes(tools.llvm_cov)} · libclang: ${yes(tools.libclang)}` +
      (llm.model ? ` · model: ${llm.model}` : '') +
      (llm.model_ignored ? ` · bỏ qua DOANTN_MODEL=${llm.model_ignored} (không phải model của ${llm.provider})` : '');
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

  const VI_CHARS = /[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]/gi;
  let stmtLang = 'orig';
  let PKGS = null;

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
      ...extra
    };
  }

  function setProblem(prob, viaLabel) {
    const prevKey = problemKey();
    Tram.state.problem = prob;
    if (prevKey && prevKey !== problemKey(prob)) clearResults();
    stmtLang = 'orig';
    renderProblem();
    const n = prob.samples.length;
    if (!n) {
      showIngestError('Đề không có ví dụ Input/Output — hãy dán lại đề kèm ví dụ.', '', [{ label: 'Mở ô dán đề', run: openPasteBox }]);
    } else {
      setIngestOk(`<span class="badge badge-success">OK</span> Đã tải đề · ${escapeHtml(viaLabel)}`);
    }
    setStep(Tram.state.lastRun ? 4 : 2);
    detectChecker(prob);
    Tram.emit('problem', prob);
  }

  /** Tải đề khác không được: đóng đề đang mở. Giữ lại thì nút Kiểm tra chấm code theo đề cũ (vd đề CLB) trong khi
   * người học tưởng đang chấm đề vừa tải, và nhận WA trên input của một bài khác. → câu báo kèm lỗi ('' nếu chưa mở đề). */
  function dropProblem() {
    const p = Tram.state.problem;
    if (!p) return '';
    Tram.state.problem = null;
    clearResults();
    renderProblem();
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
    const srcLabel = { pkg: 'Bộ đề CLB', cf: 'Codeforces', paste: 'dán tay', demo: 'ví dụ mẫu' }[p.source] || '';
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
    const cfId = cfProblemId(p.url);
    $('cf-check').hidden = !cfId;
    $('cf-status-out').textContent = '';
  }

  function statementIsVietnamese(text) {
    const m = String(text || '').match(VI_CHARS);
    return !!m && m.length > Math.max(8, String(text).length / 60);
  }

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
    body.innerHTML = renderMd(text, { dropSamples: p.samples.length > 0, dropTitle: true }) ||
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

  function updateConstraintsWarn() {
    const empty = isEmptyConstraints($('code-constraints').value);
    $('constraints-warn').hidden = !empty;
    if (empty && Tram.state.problem) $('constraints-box').open = true;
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
      const data = await api('/api/problems');
      PKGS = Array.isArray(data.problems) ? data.problems : [];
      if (!PKGS.length) {
        list.innerHTML = '<p class="muted small">Bộ đề CLB trống. Bấm "Tạo bộ đề mẫu" (24 bài benchmark, vài phút) ' +
          'hoặc mở một đề, dán lời giải tham chiếu rồi bấm "Thêm đề này vào Bộ đề CLB".</p>';
      } else {
        list.innerHTML = PKGS.map((p) => `<div role="listitem"><button type="button" class="pkg-item" aria-pressed="false" data-pkg="${escapeAttr(p.id)}">` +
          `<span class="pkg-title">${escapeHtml(p.title || p.id)}</span>` +
          `<span class="pkg-meta">${escapeHtml([p.tests != null ? `${p.tests} test chính thức` : '', p.samples != null ? `${p.samples} ví dụ` : ''].filter(Boolean).join(' · '))}</span>` +
          '</button></div>').join('');
        list.querySelectorAll('[data-pkg]').forEach((b) => b.addEventListener('click', () => loadPackage(b.dataset.pkg)));
      }
      if (data.dmoj === false && PKGS.length) {
        $('pkg-hint').textContent = 'DMOJ chưa chạy: không có verdict chính thức.';
        $('pkg-hint').hidden = false;
      }
      showSeed(data.seed);
      const saved = storeGet('doantn.source');
      if (PKGS.length && saved !== 'cf' && !Tram.state.problem) setSource('club');
    } catch (e) {
      PKGS = null;
      list.innerHTML = `<p class="muted small">Không tải được Bộ đề CLB (${escapeHtml(e.message)}).</p>`;
    }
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
        reference: $('code-reference').value
      });
      st.textContent = `Đã thêm "${data.problem || data.id}" vào Bộ đề CLB: ${data.tests} test.`;
      loadPackages();
    } catch (e) {
      st.textContent = e.message;
    } finally {
      btn.disabled = false;
    }
  }

  async function loadPackage(id) {
    const btn = document.querySelector(`[data-pkg="${CSS.escape(id)}"]`);
    setIngestBusy('Đang mở đề…');
    loadingProblem++;
    try {
      const data = await api(`/api/problem?id=${encodeURIComponent(id)}`);
      document.querySelectorAll('.pkg-item').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
      setSource('club');  // mở từ Lịch sử bài nộp khi đang ở tab Codeforces: link cũ trong ô không còn là đề đang mở
      setProblem(normalizeProblem(data.problem || {}, { source: 'pkg', package_id: id }), 'Bộ đề CLB');
    } catch (e) {
      showIngestError('Không mở được đề trong Bộ đề CLB.', [e.message, dropProblem()]);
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
        note.textContent = `Đã vào lớp “${d.class.name}”.`;
      } catch (ex) { note.textContent = ex.message; }
    });
    $('cl-mine').addEventListener('click', async (e) => {
      const b = e.target.closest('[data-leave]');
      if (!b || !window.confirm(`Rời lớp “${b.dataset.name}”?`)) return;
      try {
        await api('/api/classes/leave', { id: Number(b.dataset.leave) });
        await loadMyClasses();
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
    const pkgBtn = (p) => {
      const [icon, label] = RM_STATUS[p.status] || RM_STATUS.new;
      if (!p.available) return `<span class="rm-prob is-missing" title="Chưa có trong Bộ đề CLB">${escapeHtml(p.title)}</span>`;
      return `<button type="button" class="rm-prob" data-rm-pkg="${escapeAttr(p.id)}" data-status="${escapeAttr(p.status)}">` +
        `${icon ? `<span aria-hidden="true">${icon}</span> ` : ''}${escapeHtml(p.title)}<span class="visually-hidden"> (${label})</span></button>`;
    };
    let html = '';
    if (!d.progress) {
      html += '<p class="hint">Máy chủ đang tắt đăng nhập nên chưa biết bài nào của ai: lộ trình hiện không kèm tiến độ và gợi ý.</p>';
    }
    if ((d.suggestions || []).length) {
      html += '<div class="callout callout-info rm-suggest"><p><strong>Gợi ý cho bạn</strong></p><ul>' + d.suggestions.map((s) =>
        `<li><p>Lỗi <strong>${escapeHtml(s.label)}</strong> gặp ở ${s.problems} bài trong ${d.recent} lần nộp gần nhất. ${escapeHtml(s.tip)}</p>` +
        (s.next ? `<button type="button" class="btn btn-secondary btn-sm rm-next" data-rm-pkg="${escapeAttr(s.next.id)}">` +
          `Làm tiếp: ${escapeHtml(s.next.title)}${s.next.status === 'tried' ? ' (đã nộp, chưa AC)' : ''}</button>`
          : `<p class="small muted">${s.topics.length ? `Bạn đã AC mọi bài của chủ đề ${escapeHtml(s.topics.join(', '))}.`
            : 'Lộ trình chưa có chủ đề luyện lỗi này.'}</p>`) + '</li>').join('') + '</ul></div>';
    }
    const topics = d.topics || [];
    if (!topics.length) return html + '<p class="hint">Giảng viên chưa soạn lộ trình.</p>';
    if (d.progress && d.current == null && topics.some((t) => t.total)) {
      html += '<p class="callout callout-info">Bạn đã AC mọi bài đang có trong lộ trình.</p>';
    }
    if (topics.every((t) => !t.total)) {
      html += '<p class="hint">Bộ đề CLB chưa có bài nào của lộ trình này. Giảng viên bấm "Tạo bộ đề mẫu" hoặc soạn lại lộ trình ở trang Quản lý.</p>';
    }
    html += '<ol class="rm-list">' + topics.map((t, i) => {
      const state = t.done ? 'is-done' : i === d.current ? 'is-current' : d.current != null && i > d.current ? 'is-later' : '';
      const count = !t.total ? 'chưa có bài' : t.done ? '✓ xong' : `${t.solved}/${t.total} bài AC`;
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

  async function openSubmission(id) {
    $('dlg-history').close();
    let s;
    try {
      s = (await api(`/api/submission?id=${encodeURIComponent(id)}`)).submission;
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
    onEditorInput();
    $('code-buggy').focus();
    // lượt chấm còn lưu trên máy chủ (7 ngày, src/runstore.py): mở lại cả kết quả để hỏi đáp, xin gợi ý tiếp, không
    // phải nộp lại. Chỉ với đề Bộ đề CLB, vì chỉ đề đó được nạp lại ở trên.
    const runId = s.package && s.summary && s.summary.run_id;
    try {
      if (!runId) throw new Error('không có lượt chấm lưu');
      const d = await api(`/api/run?run_id=${encodeURIComponent(runId)}`);
      onRunDone(d, { code: s.code, language: s.language }, { revealed: !d.result.withheld });
    } catch (e) {
      clearResults(); // hết hạn lưu: chỉ có code; không để kết quả của một bài nộp khác nằm dưới code vừa mở
    }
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

  async function fetchCfStatus() {
    const p = Tram.state.problem;
    const handle = $('cf-handle').value.trim();
    const out = $('cf-status-out');
    if (!handle) { out.textContent = 'Nhập handle trước.'; $('cf-handle').focus(); return; }
    const pid = cfProblemId(p && p.url);
    if (!pid) { out.textContent = 'Đề này không có link Codeforces.'; return; }
    storeSet('doantn.cf_handle', handle);
    const btn = $('btn-cf-status');
    btn.disabled = true;
    out.textContent = 'Đang hỏi Codeforces…';
    try {
      const d = await api(`/api/cf_status?handle=${encodeURIComponent(handle)}&problem=${encodeURIComponent(pid)}`);
      if (!d.verdict && !d.submission_id) {
        out.textContent = `Chưa thấy lần nộp nào của ${handle} cho bài ${pid}.`;
      } else {
        const names = {
          OK: 'Accepted — đúng', WRONG_ANSWER: 'Sai kết quả (WA)', TIME_LIMIT_EXCEEDED: 'Quá thời gian (TLE)',
          MEMORY_LIMIT_EXCEEDED: 'Quá bộ nhớ (MLE)', RUNTIME_ERROR: 'Lỗi khi chạy (RE)', COMPILATION_ERROR: 'Lỗi biên dịch (CE)',
          TESTING: 'Đang chấm', IDLENESS_LIMIT_EXCEEDED: 'Quá thời gian chờ', SKIPPED: 'Bị bỏ qua', CHALLENGED: 'Bị hack'
        };
        let when = '';
        if (d.when) {
          const dt = typeof d.when === 'number' ? new Date(d.when * 1000) : new Date(d.when);
          when = Number.isNaN(dt.getTime()) ? String(d.when) : dt.toLocaleString('vi-VN');
        }
        const short = { AC: 'OK', WA: 'WRONG_ANSWER', TLE: 'TIME_LIMIT_EXCEEDED', MLE: 'MEMORY_LIMIT_EXCEEDED', RE: 'RUNTIME_ERROR', CE: 'COMPILATION_ERROR', ILE: 'IDLENESS_LIMIT_EXCEEDED' };
        const key = d.cf_verdict || short[d.verdict] || d.verdict;
        out.textContent = `Codeforces${d.problem_name ? ` (${d.problem_name})` : ''}, lần nộp gần nhất${d.submission_id ? ` #${d.submission_id}` : ''}${when ? ` (${when})` : ''}: ` +
          `${names[key] || d.verdict || 'chưa rõ'}${d.passed_tests != null ? ` · qua ${d.passed_tests} test` : ''}.`;
      }
    } catch (e) {
      out.textContent = e.message || 'Không kết nối được Codeforces.';
    } finally {
      btn.disabled = false;
    }
  }

  function initProblem() {
    document.querySelectorAll('input[name="src"]').forEach((r) => r.addEventListener('change', () => { if (r.checked) setSource(r.value); }));
    $('btn-fetch').addEventListener('click', fetchFromUrl);
    $('cf-url').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); fetchFromUrl(); } });
    $('btn-paste').addEventListener('click', applyPaste);
    $('btn-pkg-seed').addEventListener('click', seedPackages);
    $('btn-pkg-add').addEventListener('click', addPackage);
    $('btn-demo').addEventListener('click', loadDemo);
    $('btn-roadmap').addEventListener('click', openRoadmap);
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
    $('btn-cf-status').addEventListener('click', fetchCfStatus);
    $('cf-handle').value = storeGet('doantn.cf_handle') || '';
    $('code-constraints').addEventListener('input', () => {
      if (Tram.state.problem) Tram.state.problem.constraints_yaml = $('code-constraints').value;
      $('constraints-warn').hidden = !isEmptyConstraints($('code-constraints').value);
    });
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
    if (!p) return 'Đang chờ máy chấm rảnh (có lượt khác đang chấm)';
    const done = p.done || [];
    const last = done[done.length - 1];
    if (!last) return PROGRESS_DOING.ingest;
    if (last === 'dmoj') return PROGRESS_DOING.ingest;
    let i = PROGRESS_ORDER.indexOf(last) + 1;
    if (PROGRESS_ORDER[i] === 'llm_branch' && !llmTests) i++;
    return PROGRESS_DOING[PROGRESS_ORDER[i] || 'end'];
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
    if (on) {
      const t0 = Date.now();
      let asking = false;
      const tick = () => {
        const s = Math.floor((Date.now() - t0) / 1000);
        $('run-elapsed').textContent = `${label}… ${fmtElapsed(s)}`;
        if (llmBtn.dataset.busy === '1') llmBtn.textContent = `Đang chạy LLM… ${fmtElapsed(s)}`;
        if (runRetryNote) step.textContent = runRetryNote;
        else if (progressId && s > 0 && s % 2 === 0 && !asking) {  // s = 0: POST có thể chưa tới máy chủ
          asking = true;
          fetch(`/api/run/progress?id=${progressId}`, { credentials: 'same-origin' })
            .then((r) => (r.ok ? r.json() : null))
            .then((d) => {
              if (d && d.ok && !$('run-busy').hidden && !runRetryNote) step.textContent = `Bước đang làm: ${progressDoing(d.progress, llmTests, d.queue)}`;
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
      if (checkerOpened) $('checker-box').open = false; // chỉ đóng hộp do chính bước này mở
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
    $('checker-box').open = true;
    checkerOpened = true;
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
      if (!isBlank(ta.value) && !window.confirm('Thay code trình chấm đang có bằng khung mẫu?')) return;
      ta.value = CHECKER_TEMPLATES[$('checker-lang').value] || '';
      ta.focus();
    });
  }

  function initRun() {
    $('btn-run').addEventListener('click', () => runCheck());
    $('btn-kit').addEventListener('click', () => {
      const lr = Tram.state.lastRun;
      if (lr) window.location.href = `/api/kit?run_id=${encodeURIComponent(lr.run_id)}`;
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
    if (updateReport.loaded === lr.run_id) return;
    updateReport.loaded = lr.run_id;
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
    const ce = lr && classify(lr.result).code === 'CE';
    btn.hidden = !lr || ce;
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
    IE: 'Lỗi máy chấm', PARTIAL: 'Còn test sai'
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

  function protocolRows(r) {
    const proto = r.icpc && Array.isArray(r.icpc.protocol) ? r.icpc.protocol : null;
    if (proto) return proto.map((p, idx) => ({ ...p, _idx: idx, _path: `icpc.protocol.${idx}` }));
    return (r.tests || []).map((t, idx) => ({
      id: t.id ?? idx + 1,
      name: `test-${t.id ?? idx + 1}`,
      verdict: t.ok ? 'AC' : (t.kind === 'tle' ? 'TLE' : t.kind === 'no_expected' ? 'JE' : t.kind === 'logic_mismatch' ? 'WA' : 'RE'),
      stdin: t.input, stdout: t.user, expected: t.brute,
      stdin_full: t.input, stdout_full: t.user, expected_full: t.brute,
      _idx: idx, _path: `tests.${idx}`, _flat: true
    }));
  }

  function rowIsBad(p) { return String(p.verdict || '').toUpperCase() !== 'AC' && p.name !== 'compile'; }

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

  /** Lượt chấm có thứ để người học tự đoán trước khi xem (khớp modeFor của ui/features/predict.js):
      output đúng (WA), loại lỗi sanitizer (RE) hoặc thời gian chạy ở n lớn nhất (TLE). */
  function hasPredictable(r) {
    const b0 = (r.bugs || [])[0];
    if (!b0) return false;
    if (b0.kind === 'logic_mismatch') return str(b0.brute) !== '' || !!b0.expected_hidden;
    if (b0.kind === 'tle') {
      const cx = r.complexity || {};
      return cx.predicted_seconds != null && cx.max_n != null;
    }
    if (['memory_error', 'undefined_behavior', 'runtime_error'].includes(b0.kind)) {
      const san = sanitizerOf(r);
      return !!(san && san.kind);
    }
    return false;
  }

  function compileStderr(r) {
    const b0 = (r.bugs || [])[0] || {};
    return str((r.compile_error && (r.compile_error.stderr || r.compile_error.message)) ||
      (r.scorecard && r.scorecard.judge && r.scorecard.judge.compile_stderr) ||
      (r.icpc && r.icpc.judge && r.icpc.judge.compile_stderr) ||
      b0.stderr || (r.dmoj && r.dmoj.compile_error) || '');
  }

  /** Phân loại một lượt chấm thành câu verdict tiếng Việt. */
  function classify(r) {
    r = r || {};
    const bugs = r.bugs || [];
    const b0 = bugs[0];
    const icpc = r.icpc || {};
    const rows = protocolRows(r).filter((p) => p.name !== 'compile');
    const total = icpc.tests_total ?? rows.length;
    const passed = icpc.tests_passed ?? rows.filter((p) => !rowIsBad(p)).length;
    const firstBad = rows.find(rowIsBad);
    const at = firstBad ? ` ở test ${firstBad.id}/${total}` : '';
    const out = { total, passed, firstBad };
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
    if ((r.answer_gate || {}).needs_llm) {
      return { ...out, code: 'AC', tone: 'info', icon: '✓', title: `Đúng cả ${total} test thường`,
        sub: 'Chưa chạy test do LLM sinh — chưa nên coi là đúng', ac: true, needsLlm: true };
    }
    return { ...out, code: 'AC', tone: 'success', icon: '✓', title: `Đúng cả ${total} test`,
      sub: 'Chưa thấy lỗi — chưa chắc đúng', ac: true };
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

  function renderJeReason(r, V) {
    const box = $('verdict-je');
    const why = (r.oracle && r.oracle.why) || '';
    const hasJe = V.code === 'JE' || protocolRows(r).some((p) => String(p.verdict || '').toUpperCase() === 'JE');
    const reason = JE_WHY[why];
    box.hidden = !(reason && hasJe && oracleStatus(r) !== 'verified');
    if (box.hidden) { box.innerHTML = ''; return; }
    const detail = r.oracle.why_detail ? ` (${r.oracle.why_detail})` : '';
    box.innerHTML = `<p><strong>Vì sao chưa có kết quả đúng:</strong> ${escapeHtml(reason[0] + detail)}</p>` +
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
    $('verdict-problem').textContent = r.problem ? `Đề: ${r.problem}${r.package ? ' · Bộ đề CLB' : ''}` : '';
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

    const conf = confidenceOf(r);
    const gen = r.generation || {};
    const genN = (gen.small || 0) + (gen.large || 0) + (gen.max || 0) + (gen.llm || 0);
    const stats = [];
    if (V.code !== 'CE') {
      stats.push([`${V.passed}/${V.total}`, dm ? 'đúng (hệ thống)' : 'test đúng']);
      if (r.generation) stats.push([fmtInt(genN), 'tự sinh']);
      const st = r.subtasks;
      if (st && st.subtasks && st.subtasks.length) {
        stats.push([`${st.score_known ? '' : '≥ '}${st.score}/100`, 'điểm subtask',
          st.score_known ? 'Chấm theo subtask: mỗi nhóm chỉ được điểm khi đúng mọi test (tab Tất cả test)'
            : 'Có nhóm chưa so được đáp án nên điểm có thể cao hơn (tab Tất cả test)']);
      }
      if (conf.checked_tests != null && !conf._derived) stats.push([fmtInt(conf.checked_tests), 'đã so', 'Số test so được với kết quả đúng']);
      const fb = r.first_bug;
      if (fb && fb.tests_executed_before != null && (r.bugs || []).length) {
        stats.push([fmtInt(fb.tests_executed_before), 'test trước lỗi', `Số test đã chạy trước khi lộ lỗi (${STAGE_VI[fb.stage] || fb.stage || '—'})`]);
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
    } else if (V.notEnough) {
      body += '<div class="callout-actions"><button type="button" class="btn btn-secondary btn-sm" data-open-constraints>Thêm ràng buộc đầu vào</button></div>';
    } else if (V.code === 'JE' && !(Tram.state.problem && Tram.state.problem.package_id)) {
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
    $('cx-title').textContent = 'Phản ví dụ';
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
        if (r.oracle && r.oracle.checker) {
          html += '<p class="small muted">Nhiều đáp án đúng: bộ kiểm tra đã xác nhận output sai.</p>';
        }
        html += `<p class="small muted">Khác từ dòng ${diff.line + 1}, từ thứ ${diff.tok + 1}</p>`;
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
    'Vì sao code chạy chậm?': 'Vì sao chậm?', 'Vì sao chương trình bị lỗi khi chạy?': 'Vì sao lỗi khi chạy?'
  };
  const INTENT_VI = { why_wrong: 'Vì sao sai', explain_flow: 'Chạy tay', optimize: 'Tối ưu', general: 'Chung', boundary: 'Trường hợp biên', off_topic: 'Ngoài phạm vi', prompt: 'Ngoài phạm vi' };

  function chipsFor(r, V) {
    const base = ['Vì sao input này sai?', 'Chạy tay với input này', 'Còn trường hợp biên nào tương tự?', 'Có cách nhanh hơn không?'];
    if (V.code === 'CE') return ['Thông báo lỗi biên dịch này nghĩa là gì?'];
    if (V.code === 'TLE') return ['Vì sao code chạy chậm?', 'Có cách nhanh hơn không?', 'Chạy tay với input này'];
    if (V.code === 'RE') return ['Vì sao chương trình bị lỗi khi chạy?', 'Chạy tay với input này', 'Còn trường hợp biên nào tương tự?'];
    if (!(r.bugs || []).length) return ['Còn trường hợp biên nào tương tự?', 'Có cách nhanh hơn không?'];
    return base;
  }

  function renderExplain(r, V) {
    const box = $('explain-body');
    const expl = str(r.explanation);
    if (!Tram.state.revealed) {
      box.innerHTML = maskHtml();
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
  const TRACE_KEY = { result: 'Kết quả', intent: 'Ý định', focus: 'Vùng code', library: 'Số ghi chú trong kho',
    error_group: 'Nhóm lỗi của lượt chấm', notes: 'Ghi chú lấy được (điểm)', used: 'Đã dùng câu trả lời LLM', model: 'Model',
    tokens: 'Token', cached: 'Lấy từ cache', missing: 'Thiếu cache', skipped: 'Không gọi', error: 'Lỗi khi gọi',
    system_parts: 'Lời dặn hệ thống (tên phần)', system_chars: 'Độ dài lời dặn (ký tự)', checks: 'Bộ lọc đã chạy' };

  function traceHtml(steps) {
    const val = (k, v) => {
      if (k === 'notes') return v.length ? v.map((n) => `${escapeHtml(n.title)} (${escapeHtml(n.score)})`).join(' · ')
        : 'không có ghi chú nào đạt ngưỡng';
      if (Array.isArray(v)) return escapeHtml(v.join(' · ') || '—');
      if (typeof v === 'boolean') return v ? 'có' : 'không';
      return escapeHtml(v == null || v === '' ? '—' : String(v));
    };
    const total = steps.reduce((a, s) => a + (Number(s.ms) || 0), 0);
    const items = steps.map((s) => {
      const kv = Object.entries(s).filter(([k]) => !['step', 'ms', 'evidence', 'prompt', 'raw'].includes(k))
        .map(([k, v]) => `<div class="trace-kv"><span class="hint">${escapeHtml(TRACE_KEY[k] || k)}:</span> ${val(k, v)}</div>`).join('');
      const blocks = [['evidence', 'Bằng chứng'], ['prompt', 'Prompt gửi LLM (phần người dùng)'], ['raw', 'Câu trả lời thô của LLM (trước bộ lọc)']]
        .filter(([k]) => s[k] != null && s[k] !== '')
        .map(([k, label]) => `<details><summary>${label}</summary>${codeBlock(typeof s[k] === 'string' ? s[k] : JSON.stringify(s[k], null, 2), 'wrap')}</details>`).join('');
      return `<li><strong>${escapeHtml(s.step)}</strong> <span class="hint">${escapeHtml(Number(s.ms).toFixed(1))} ms</span>${kv}${blocks}</li>`;
    }).join('');
    return `<details class="small chat-trace"><summary>Vết xử lý (giảng viên) · ${steps.length} bước · ${escapeHtml(total.toFixed(0))} ms</summary><ol>${items}</ol></details>`;
  }

  function answerHtml(d) {
    const label = d.llm ? 'LLM' : 'Tự động';
    const who = `Trợ giảng · ${escapeHtml(INTENT_VI[d.intent] || d.intent || 'Trả lời')} · <span class="badge ${d.llm ? 'badge-info' : ''}">${escapeHtml(label)}</span>`;
    const lines = (d.focus_lines || []).filter((n) => Number.isInteger(Number(n)));
    const focus = lines.length ? `<div class="focus-lines">${lines.map((n) =>
      `<button type="button" class="btn btn-ghost btn-sm" data-open-line="${escapeAttr(n)}">Mở dòng ${escapeHtml(n)}</button>`).join('')}</div>` : '';
    const evi = d.evidence ? `<details class="small"><summary>Bằng chứng (JSON)</summary>${codeBlock(JSON.stringify(d.evidence, null, 2), 'wrap')}</details>` : '';
    // ghi chú kho kiến thức mà câu trả lời đã tra (src/explainer/knowledge.py)
    const notes = Array.isArray(d.notes) ? d.notes.filter((n) => n && n.title) : [];
    const refs = notes.length ? `<details class="small chat-refs"><summary>Tham khảo: ${notes.map((n) => escapeHtml(n.title)).join(' · ')}</summary>${
      notes.map((n) => `<p><strong>${escapeHtml(n.title)}.</strong> ${escapeHtml(n.body || '')}</p>`).join('')}</details>` : '';
    const trace = Array.isArray(d.trace) && d.trace.length ? traceHtml(d.trace) : '';
    return { who, html: `<div class="rich">${renderMd(d.answer || '', { keepBreaks: true, baseLevel: 5 })}</div>${focus}${refs}${trace}${evi}` };
  }

  async function doAsk(q) {
    const lr = Tram.state.lastRun;
    const pending = appendMsg('', 'Trợ giảng', '<span>Đang trả lời…</span>');
    chatBusy = true;
    $('chat-send').disabled = true;
    const notes = CHAT_NOTES.splice(0);
    try {
      const d = await api('/api/ask', { run_id: lr.run_id, question: q, notes });
      const a = answerHtml(d);
      pending.innerHTML = `<div class="msg-who">${a.who}</div><div class="msg-text">${a.html}</div>`;
    } catch (e) {
      pending.classList.add('err');
      CHAT_NOTES.unshift(...notes); // gửi lại ở câu hỏi sau
      const msg = e.status === 404 ? 'Hết phiên — hãy nộp lại bài.' : e.message;
      pending.innerHTML = `<div class="msg-who">Trợ giảng</div><div class="msg-text">${escapeHtml(msg)}</div>`;
    } finally {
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
    if (v === 'JE' || v === 'PARTIAL') return 'v-warn';
    return 'v-bad';
  }

  const SUBTASK_VI = { sample: 'Ví dụ', small: 'Test nhỏ', large: 'Test vừa', max: 'Giới hạn tối đa' };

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
      `<tfoot><tr><th scope="row" colspan="5">Tổng${st.score_known ? '' : ' (nhóm "?" chưa so được đáp án)'}</th><td class="num"><strong>${st.score}/100</strong></td></tr></tfoot></table></div>`;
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
    $('icpc-tbody').innerHTML = ordered.map((p) => {
      const v = String(p.verdict || '?').toUpperCase();
      const isBad = rowIsBad(p);
      const masked = isBad && !revealed && v !== 'JE';
      const exp = v === 'JE' ? '(chưa có)' : str(p.expected);
      const id = `pd-${p._idx}`;
      const name = p.name === 'compile' ? 'Biên dịch' : `#${p.id}`;
      return `<tr class="row-main${isBad ? ' row-bad' : ''}" data-bad="${isBad ? 1 : 0}">` +
        `<td data-label="Test">${escapeHtml(name)}</td>` +
        `<td data-label="Kết quả"><span class="vcell"><span class="vtag ${vClass(v)}">${Tram.term(v, v)}</span><span class="vname">${escapeHtml(PROTO_VI[v] || p.verdict_name || '')}</span></span></td>` +
        `<td class="cell-io" data-label="Input"><span class="preview">${escapeHtml(preview(p.stdin))}</span></td>` +
        `<td class="cell-io" data-label="Bạn in ra"><span class="preview">${escapeHtml(preview(p.stdout))}</span></td>` +
        `<td class="cell-io" data-label="Kết quả đúng">${masked ? '<span class="muted small">Đang ẩn</span>' : `<span class="preview">${escapeHtml(preview(exp))}</span>`}</td>` +
        `<td class="cell-act"><button type="button" class="btn btn-ghost btn-sm" aria-expanded="false" aria-controls="${id}" data-proto="${p._idx}">Xem<span class="visually-hidden"> chi tiết test ${escapeHtml(p.id)}</span></button></td></tr>` +
        `<tr class="row-detail" id="${id}" data-bad="${isBad ? 1 : 0}" hidden><td colspan="6"></td></tr>`;
    }).join('') || '<tr><td colspan="6" class="muted">Không có test nào.</td></tr>';
    applyProtoFilter();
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
    const msg = p.message && !['logic_mismatch', 'no_expected', 'ok'].includes(p.message) ? `<p class="small muted">Máy chấm: ${escapeHtml(p.message)}</p>` : '';
    return '<div class="proto-detail">' +
      `<div><h4>Input</h4>${codeBlock(inp.slice(0, 4000).replace(/\n+$/, '') || '(trống)')}${dl(k.in)}</div>` +
      `<div><h4>Bạn in ra</h4><pre class="code-block">${markedOutput(out, diff) || '(không in gì)'}</pre>${dl(k.out)}</div>` +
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
    document.querySelectorAll('#icpc-tbody tr.row-main').forEach((tr) => {
      const hide = only && tr.dataset.bad !== '1';
      tr.hidden = hide;
      const btn = tr.querySelector('[aria-controls]');
      const det = btn && $(btn.getAttribute('aria-controls'));
      if (det) det.hidden = hide || btn.getAttribute('aria-expanded') !== 'true';
    });
  }

  /* ---------- Phân tích nâng cao ---------- */

  const STAGE_NAME_VI = {
    ingest: 'Đọc đề', static: 'Phân tích tĩnh', judge: 'Máy chấm', generator: 'Sinh test', gen: 'Sinh test',
    solver: 'Dựng kết quả đúng', oracle: 'Kết quả đúng', sandbox: 'Chạy trong sandbox', boundary: 'Độ phủ biên',
    localize: 'Định vị dòng nghi ngờ', complexity: 'Độ phức tạp', explainer: 'Giải thích', answer_gate: 'Khóa lời giải',
    scorer: 'Chấm điểm chi tiết', report: 'Ghi báo cáo', dmoj: 'Máy chấm DMOJ', llm: 'Vòng LLM', llm_branch: 'Vòng LLM', tle: 'Đo thời gian',
    generation: 'Sinh test', compile: 'Biên dịch', small: 'Chạy bộ test nhỏ', large: 'Chạy bộ test lớn', guided: 'Sinh test theo nhánh',
    coverage: 'Đo độ phủ', localization: 'Định vị dòng nghi ngờ'
  };

  function lineCoverage(r) {
    const map = new Map();
    const g = r.cfg_graph;
    if (g && Array.isArray(g.functions)) {
      g.functions.forEach((fn) => (fn.nodes || []).forEach((n) => {
        if (n.kind === 'entry' || n.kind === 'exit' || n.covered == null) return;
        for (let l = n.start; l <= (n.end || n.start); l++) {
          const prev = map.get(l);
          map.set(l, prev === true || n.covered === true);
        }
      }));
    }
    return map;
  }

  function renderAdvCoverage(r) {
    const lr = Tram.state.lastRun;
    const pct = r.coverage_estimate;
    const src = r.coverage_source || '';
    const label = src === 'llvm-cov' ? 'Độ phủ nhánh (đo bằng llvm-cov)'
      : src === 'pytrace' ? 'Độ phủ nhánh (đo bằng sys.settrace)' : 'Tỉ lệ test đúng (không đo được độ phủ)';
    let html = typeof pct === 'number'
      ? `<p class="small muted">${escapeHtml(label)}</p><div class="gauge"><span class="gauge-num">${escapeHtml(pct)}%</span><div class="gauge-bar" role="img" aria-label="${escapeAttr(`${label}: ${pct}%`)}"><span style="width:${Math.max(0, Math.min(100, Number(pct)))}%"></span></div></div>`
      : '<p class="muted">Lượt chấm này không có số liệu độ phủ.</p>';
    const cov = lineCoverage(r);
    const branches = new Map(((r.coverage_llvm && r.coverage_llvm.branches) || []).map((b) => [b.line, b]));
    const sus = r.localization && r.localization.line;
    if (cov.size) {
      const lines = String(lr.source || '').split('\n');
      const unc = [...cov.values()].filter((v) => v === false).length;
      html += `<h3 class="sub-title">Từng dòng code</h3><p class="small muted">${unc ? `${unc} dòng chưa test nào chạy tới.` : 'Mọi khối lệnh đều đã được chạy ít nhất một lần.'}${sus ? ` Dòng nghi ngờ nhất: ${escapeHtml(sus)}.` : ''}</p>` +
        (unc ? '<label class="small cov-filter"><input type="checkbox" id="cov-only-unc"> Chỉ hiện dòng chưa chạy và dòng nghi ngờ</label>' : '');
      html += '<ol class="cov-list" aria-label="Độ phủ từng dòng">' + lines.map((code, i) => {
        const ln = i + 1;
        const st = cov.get(ln);
        const b = branches.get(ln);
        const stText = st === true ? '✓ đã chạy' : st === false ? '✗ chưa chạy' : '';
        const bText = b ? ` · nhánh đúng ${fmtInt(b.true_count)} / sai ${fmtInt(b.false_count)} lần` : '';
        return `<li class="${st === false ? 'unc' : ''}${ln === sus ? ' sus' : ''}"><span class="ln">${ln}</span>` +
          `<span class="st ${st === true ? 'st-cov' : st === false ? 'st-unc' : ''}">${escapeHtml(stText)}${ln === sus ? ' · nghi ngờ' : ''}</span>` +
          `<span>${escapeHtml(code)}${bText ? `<span class="br-count">${escapeHtml(bText)}</span>` : ''}</span></li>`;
      }).join('') + '</ol>';
    }
    $('adv-coverage-body').innerHTML = html;
    const only = $('cov-only-unc');
    if (only) only.addEventListener('change', () => $('adv-coverage-body').querySelector('.cov-list').classList.toggle('only-unc', only.checked));
  }

  function dl(pairs) {
    const items = pairs.filter(([, v]) => v !== undefined && v !== null && v !== '');
    if (!items.length) return '<p class="muted small">Không có dữ liệu.</p>';
    return `<dl class="kv">${items.map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(v)}</dd>`).join('')}</dl>`;
  }

  const SKIP_NOTE = 'Bỏ qua: test nhỏ đã tìm ra lỗi (tiết kiệm thời gian chấm).';

  function renderAdvMetrics(r) {
    const bd = r.boundary;
    const cx = r.complexity;
    const skipped = (r.fail_fast && r.fail_fast.skipped) || [];
    const fill = r.llm_branch;
    let html = '<h3 class="sub-title">Độ phủ biên</h3>';
    html += bd ? dl([
      ['Số điểm biên', bd.points],
      ['Đã chạm biên (trước vòng LLM)', bd.percent_before != null ? `${bd.percent_before}%` : null],
      ['Đã chạm biên (cuối)', bd.percent_after != null ? `${bd.percent_after}% (${bd.eq_hit_after}/${bd.evaluated})` : null],
      ['Lệch 1 đơn vị', bd.near_percent != null ? `${bd.near_percent}%` : null],
      ['Ghi chú', bd.note]
    ]) : `<p class="muted small">${skipped.includes('boundary') ? SKIP_NOTE : 'Không đo được (lỗi biên dịch/cú pháp).'}</p>`;
    html += '<h3 class="sub-title">Độ phức tạp thực nghiệm</h3>';
    const hideTime = !Tram.state.revealed && ((r.bugs || [])[0] || {}).kind === 'tle';
    html += hideTime ? maskHtml() : cx ? dl([
      ['Bậc ước lượng', cx.label || 'không phân biệt được bậc'],
      ['Hệ số mũ k', cx.slope],
      ['R²', cx.r2],
      ['Số điểm đo', (cx.points || []).length],
      ['Biến kích thước', cx.size_var],
      ['n lớn nhất', cx.max_n != null ? fmtInt(cx.max_n) : null],
      ['Ước lượng ở n lớn nhất', cx.predicted_seconds != null ? fmtSeconds(cx.predicted_seconds) : null],
      ['Giới hạn thời gian', cx.time_limit_s != null ? fmtSeconds(cx.time_limit_s) : null],
      ['Ghi chú', cx.note]
    ]) : `<p class="muted small">${skipped.includes('complexity') ? SKIP_NOTE : 'Không đo.'}</p>`;
    html += '<h3 class="sub-title">Vòng LLM</h3>';
    if (fill) {
      html += dl([
        ['Mục tiêu đạt', `${fill.covered}/${fill.targets}`],
        ['Độ phủ nhánh', `${fill.percent_before}% → ${fill.percent_after}%`],
        ['Số lần gọi LLM', fill.llm_calls],
        ['Token', fill.tokens != null ? fmtInt(fill.tokens) : null],
        ['Input mới', (fill.added_inputs || []).length]
      ]);
      const objs = Object.entries(fill.objectives || {});
      if (objs.length) {
        html += `<ul class="small">${objs.map(([name, o]) => `<li>${escapeHtml(name)}: đạt ${escapeHtml(o.achieved)}/${escapeHtml(o.targets)}, ${escapeHtml(o.calls)} lần gọi, ${escapeHtml(o.added_inputs)} input${o.found_bug ? ' — làm lộ lỗi' : ''}</li>`).join('')}</ul>`;
      }
    } else {
      html += '<p class="muted small">Không chạy.</p>';
    }
    const ls = Object.entries(r.llm_stats || {}).filter(([, v]) => v && typeof v === 'object');
    if (ls.length) {
      // {mục đích: {calls, cached, missing, tokens}} — trước đây bị lọc mất vì giá trị là object
      html += '<h3 class="sub-title">Lời gọi LLM theo mục đích</h3><div class="table-wrap"><table class="adv-table"><thead><tr>' +
        '<th scope="col">Mục đích</th><th scope="col" class="num">Lời gọi</th><th scope="col" class="num">Từ cache</th>' +
        '<th scope="col" class="num">Thiếu</th><th scope="col" class="num">Token</th></tr></thead><tbody>' +
        ls.map(([k, v]) => `<tr><th scope="row">${escapeHtml(PURPOSE_VI[k] || k)}</th><td class="num">${escapeHtml(fmtInt(v.calls || 0))}</td>` +
          `<td class="num">${escapeHtml(fmtInt(v.cached || 0))}</td><td class="num">${escapeHtml(fmtInt(v.missing || 0))}</td>` +
          `<td class="num">${escapeHtml(fmtInt(v.tokens || 0))}</td></tr>`).join('') + '</tbody></table></div>';
    }
    $('adv-metrics-body').innerHTML = html;
  }

  /* Thời gian từng bước (result.timing, giây): thanh ngang một màu, dài theo phần trăm tổng; số ghi ngay cạnh thanh
     (đọc được không cần màu). Bước bị dừng sớm bỏ qua (fail_fast) ghi chữ, không vẽ thanh. */
  function timingHtml(r) {
    const t = r.timing || {};
    const total = Number(t.total) || 0;
    if (!total) return '';
    const skipped = new Set(((r.fail_fast && r.fail_fast.skipped) || []).map((s) => String(s).split(' ')[0]));
    const rows = Object.entries(t).filter(([k, v]) => k !== 'total' && typeof v === 'number')
      .sort((a, b) => b[1] - a[1]);
    const items = rows.map(([k, v]) => {
      const name = STAGE_NAME_VI[k] || k;
      const pct = (100 * v) / total;
      if (v < 0.0005) {
        return skipped.has(k) ? `<li class="t-skip"><span>${escapeHtml(name)}</span><span class="small muted">bỏ qua — test rẻ đã tìm ra lỗi</span></li>` : '';
      }
      const label = `${fmtSeconds(v)} · ${pct.toLocaleString('vi-VN', { maximumFractionDigits: pct < 10 ? 1 : 0 })}%`;
      return `<li title="${escapeAttr(`${name}: ${label}`)}"><span>${escapeHtml(name)}</span>` +
        `<span class="t-bar" aria-hidden="true"><span style="width:${Math.max(1, pct)}%"></span></span>` +
        `<span class="t-val">${escapeHtml(label)}</span></li>`;
    }).join('');
    return `<h3 class="sub-title">Thời gian từng bước</h3><p class="small muted">Tổng ${escapeHtml(fmtSeconds(total))}; thanh dài theo phần trăm tổng thời gian.</p>` +
      `<ol class="timing-list" aria-label="Thời gian từng bước chấm, từ lâu nhất">${items}</ol>`;
  }

  const SKIP_VI = { large: 'bộ test lớn', boundary: 'đo độ phủ biên', guided: 'vòng sinh test theo nhánh', complexity: 'đo độ phức tạp' };
  const PURPOSE_VI = { llm_branch: 'Sinh test khó', brute: 'Viết lời giải brute force', checker: 'Viết trình chấm', explain: 'Giải thích lỗi',
    scorer: 'Nhận xét phong cách', qa: 'Hỏi đáp', translate: 'Dịch đề' };

  function renderAdvSaving(r) {
    const ff = (r.fail_fast && r.fail_fast.skipped) || [];
    const tb = r.test_bank;
    const lt = r.llm_tests || {};
    let html = '<h3 class="sub-title">Dừng sớm</h3>';
    html += ff.length ? `<p class="small">Test rẻ đã tìm ra lỗi nên bỏ qua: ${escapeHtml(ff.map((s) => {
      const [k, ...rest] = String(s).split(' ');
      return (SKIP_VI[k] || k) + (rest.length ? ' ' + rest.join(' ') : '');
    }).join('; '))}.</p>` : '<p class="muted small">Không bỏ bước nào (chưa có test sai trước các bước đắt).</p>';
    html += '<h3 class="sub-title">Kho test của đề</h3>';
    html += tb ? dl([
      ['Test từng bắt lỗi bài nộp trước', `${fmtInt(tb.killers_loaded || 0)} nạp, ${fmtInt(tb.killers_hit || 0)} làm bài này sai`],
      ['Test mới lưu vào kho', fmtInt(tb.killers_saved || 0)],
      ['Đáp án lấy lại (không chạy lời giải đúng)', fmtInt(tb.answers_reused || 0)],
      ['Output bộ sinh LLM lấy lại', fmtInt(tb.gen_reused || 0)]
    ]) : '<p class="muted small">Lượt này không dùng kho test.</p>';
    html += '<h3 class="sub-title">Sinh test khó bằng LLM</h3>';
    const STAGE_VI = { 0: 'bậc 0 — bộ test thường đã tìm ra lỗi, không gọi LLM', 1: 'bậc 1 — LLM đọc đề / viết bộ sinh test', 2: 'bậc 2 — LLM đọc code tìm input làm sai' };
    html += lt.requested ? dl([
      ['Đã chạy tới', lt.stage != null ? STAGE_VI[lt.stage] || lt.stage : null],
      ['Kết quả', lt.note || null]
    ]) : '<p class="muted small">Không bật cho lượt này.</p>';
    $('adv-saving-body').innerHTML = html;
  }

  function renderAdvLog(r) {
    const stages = r.stages || [];
    let html = timingHtml(r);
    html += stages.length ? '<h3 class="sub-title">Nhật ký</h3>' : '';
    html += stages.length ? `<ol class="log-list">${stages.map((s) =>
      `<li><span class="stage">${escapeHtml(STAGE_NAME_VI[s.stage] || s.stage)}</span><span class="msg-t">${escapeHtml(s.msg)}</span></li>`).join('')}</ol>`
      : '<p class="muted small">Không có nhật ký.</p>';
    $('adv-log-body').innerHTML = html;
  }

  function renderAdvRubric(r) {
    const sc = r.scorecard;
    if (!sc) { $('adv-rubric-body').innerHTML = '<p class="muted small">Không có.</p>'; return; }
    const labels = { correctness: 'Đúng đắn', edge_cases: 'Trường hợp biên', robustness: 'Độ bền (không crash/quá giờ)', contest_style: 'Phong cách thi đấu' };
    const dims = sc.dimensions || {};
    let html = `<p class="small muted">Tổng: ${escapeHtml(sc.total ?? '—')}/100 (thang điểm báo cáo, không phải verdict)</p>`;
    html += `<div class="rubric">${Object.keys(dims).map((k) => {
      const d = dims[k] || {};
      const pct = Math.max(0, Math.min(100, (100 * (d.score || 0)) / Math.max(d.max || 1, 1)));
      return `<div class="rubric-item"><div><strong>${escapeHtml(labels[k] || k)}</strong> <span class="muted">${escapeHtml(d.score)}/${escapeHtml(d.max)}</span></div>` +
        `<div class="rubric-bar" aria-hidden="true"><span style="width:${pct}%"></span></div><p class="small muted">${escapeHtml(d.note || '')}</p></div>`;
    }).join('')}</div>`;
    $('adv-rubric-body').innerHTML = html;
  }

  function renderAdvTech(r) {
    const icpc = r.icpc || {};
    const sub = r.submission || {};
    const gate = r.answer_gate || {};
    const o = r.oracle || {};
    $('adv-tech-body').innerHTML = dl([
      ['Mã lượt chấm', Tram.state.lastRun.run_id],
      ['Ngôn ngữ', icpc.language || sub.language],
      ['Lệnh biên dịch', icpc.compiler],
      ['Giới hạn', icpc.time_limit_ms ? `${icpc.time_limit_ms} ms · ${icpc.memory_limit_mb || '—'} MB` : null],
      ['SHA-256 code đã chấm', icpc.source_sha256 || sub.sha256],
      ['Kích thước code', sub.bytes != null ? `${fmtInt(sub.bytes)} byte, ${sub.lines} dòng` : null],
      ['Nguồn kết quả đúng', gate.solution_source || o.note],
      ['Trạng thái kết quả đúng', { verified: 'đã kiểm chứng trên ví dụ', unverified: 'chưa kiểm chứng', none: 'không có' }[oracleStatus(r)]],
      ['Đo độ phủ', r.coverage_source],
      ['Sandbox', HEALTH && HEALTH.sandbox ? (HEALTH.sandbox.mode === 'docker' ? 'Docker' : 'chạy cục bộ') : null],
      ['Chuỗi bị cắt khi gửi về trình duyệt', (r.truncated || []).length ? (r.truncated || []).map((t) => `${t.path} (${fmtInt(t.chars)} ký tự)`).join('; ') : null],
      ['LLM của máy chủ', llmLine()],
      ['Lời dặn hệ thống (system prompt)', HEALTH && HEALTH.llm && HEALTH.llm.prompts ? (HEALTH.llm.prompts === 'file' ? 'bản riêng của máy chủ (không công khai)' : 'bản mặc định') : null]
    ]) + '<p class="adv-actions"><button type="button" class="btn btn-secondary btn-sm" id="adv-download">Tải kết quả (JSON)</button></p>';
    $('adv-download').addEventListener('click', () => {
      const blob = new Blob([JSON.stringify(r, null, 2)], { type: 'application/json' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `ket-qua-${Tram.state.lastRun.run_id}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    });
  }

  function llmLine() {
    const l = HEALTH && HEALTH.llm;
    if (!l) return null;
    if (!l.available) return 'không dùng (chỉ phân tích tất định)';
    const used = l.daily_tokens ? ` · hôm nay ${fmtInt(l.used_today || 0)}/${fmtInt(l.daily_tokens)} token` : '';
    return `${l.provider || l.mode}${l.model ? ` (${l.model})` : ''}${used}`;
  }

  /* ---------- [03] Đồ thị kiểm thử: mạng test (mặc định) hoặc CFG của code + các test gom cụm theo đường đi ----------
     Mô hình (cụm, phía nhánh, node nghi ngờ) tính thuần JS; danh sách + bảng chi tiết là DOM nên vẫn dùng
     được bằng bàn phím khi không có WebGL. Phần 3D: three.js tải lười. Kiểu CFG: màu đọc từ biến CSS, chỉ vẽ lại khi
     có thay đổi. Kiểu mạng test: nền tối cố định, tự xoay chậm (tgSpin) khi đang hiện; cuộn thường vẫn cuộn trang. */

  const TG = {
    three: null, renderer: null, scene: null, camera: null, group: null, ro: null, webglError: '',
    model: null, sel: null, userPicked: false, zoom: 1, fit: 8, builtFor: null,
    nodeMesh: new Map(), testMesh: new Map(), edges: [], clusterArt: new Map(), links: [], pickables: [], marker: null,
    // "net": mạng test (chấm phát sáng, tự xoay chậm) · "cfg": CFG của code + cụm test theo đường đi
    view: storeGet('doantn.tgView') === 'cfg' ? 'cfg' : 'net', netEdges: [], raf: 0, dragging: false, inView: true
  };
  // Màu kiểu "Mạng test" (sân khấu luôn tối, xem .cfg3d-net): xanh = đúng, đỏ = sai, cam = chưa có kết quả đúng
  const NET_COLOR = { pass: 0x00e68c, fail: 0xff4f5e, je: 0xffb347, edge: 0x2e8f6c, bg: 0x050a08 };
  // Góc nhìn ban đầu của kiểu CFG: nghiêng sẵn để thấy chiều sâu (nhánh T/F tách trước/sau, cụm test là khối cầu)
  const CFG_TILT = { x: 0.16, y: -0.42 };
  const KIND_VI = { entry: 'vào hàm', exit: 'ra khỏi hàm', block: 'khối lệnh', cond: 'điều kiện', loop: 'vòng lặp' };
  const SRC_VI = { sample: 'ví dụ trong đề', bank: 'test từng bắt lỗi bài nộp trước', small: 'bộ test nhỏ tự sinh', large: 'bộ test lớn', llm: 'vòng LLM' };
  const SIDE_VI = { T: 'đúng', F: 'sai', TF: 'cả hai phía' };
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

  function cfgLayers(fn) {
    const out = new Map();
    const indeg = new Map(fn.nodes.map((n) => [n.id, 0]));
    (fn.edges || []).forEach((e) => {
      if (e.label === 'back' || !indeg.has(e.src) || !indeg.has(e.dst)) return;
      if (!out.has(e.src)) out.set(e.src, []);
      out.get(e.src).push(e.dst);
      indeg.set(e.dst, indeg.get(e.dst) + 1);
    });
    const depth = new Map();
    const queue = fn.nodes.filter((n) => indeg.get(n.id) === 0).map((n) => n.id);
    queue.forEach((id) => depth.set(id, 0));
    while (queue.length) {
      const u = queue.shift();
      (out.get(u) || []).forEach((v) => {
        depth.set(v, Math.max(depth.get(v) ?? 0, depth.get(u) + 1));
        indeg.set(v, indeg.get(v) - 1);
        if (indeg.get(v) === 0) queue.push(v);
      });
    }
    let maxD = 0;
    depth.forEach((d) => { maxD = Math.max(maxD, d); });
    const layers = [];
    fn.nodes.forEach((n) => {
      const d = n.kind === 'exit' || indeg.get(n.id) > 0 ? maxD + 1 : (depth.get(n.id) ?? 0);
      (layers[d] = layers[d] || []).push(n);
    });
    return layers.filter(Boolean);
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
    const rs = [...c.sides.entries()].map(([key, side]) => `${lineRef(M.nodeByKey.get(key))}: ${side === 'TF' ? 'T+F' : side}`);
    return parts.join(' · ') + (rs.length ? ` · rẽ ${rs.join(', ')}` : '');
  }

  function tgRenderLists() {
    const M = TG.model;
    $('tg-clusters-title').textContent = M.mode === 'verdict' ? 'Nhóm theo kết quả' : 'Các đường đi';
    $('tg-clusters').innerHTML = M.clusters.map((c, i) =>
      `<div class="tg-cluster" data-cluster="${i}"><div class="tg-cluster-head"><span class="tg-cluster-name">${escapeHtml(c.name)}</span>` +
      `<span class="tg-cluster-meta">${escapeHtml(clusterMeta(c, M))}</span></div>` +
      `<ul class="tg-tests" aria-label="${escapeAttr(c.name)}">${c.tests.map((t) => testBtn(t, false)).join('')}</ul></div>`).join('') ||
      '<p class="muted small">Không có test.</p>';
    const order = { cond: 0, loop: 1, block: 2, entry: 3, exit: 4 };
    const ns = [...M.nodes].sort((a, b) => (order[a.n.kind] - order[b.n.kind]) || (a.n.start - b.n.start));
    $('tg-nodes').hidden = !ns.length;
    $('cfg-list').innerHTML = ns.map((o) => {
      const cov = o.n.covered === false ? ' · chưa chạy' : '';
      return `<button type="button" class="btn btn-ghost btn-sm" data-tg-node="${escapeAttr(o.key)}" aria-pressed="false">` +
        `${escapeHtml(o.fn.name)} · ${escapeHtml(KIND_VI[o.n.kind] || o.n.kind)} · ${escapeHtml(lineRef(o))} · ${o.tests.length} test${cov}</button>`;
    }).join('');
  }

  function tgLegend() {
    const M = TG.model;
    const item = (cls, label, tip, mark = '') => `<li title="${escapeAttr(tip)}"><span class="tg-key tg-key-${cls}" aria-hidden="true">${mark}</span>${escapeHtml(label)}</li>`;
    const present = (s) => M.tests.some((t) => t.status === s);
    if (tgView() === 'net') {
      $('tg-legend').innerHTML = [['pass', 'đúng', 'Test đúng'], ['fail', 'sai', 'Test sai (kèm số test)'], ['je', 'chưa có kết quả đúng', 'JE: chưa có kết quả đúng để so']]
        .filter(([s]) => present(s)).map(([s, l, tip]) => item(`net-${s}`, l, tip)).join('') +
        (M.mode === 'verdict' ? '' : item('net-edge', 'cùng đường đi', 'Nét nối hai test chạy qua cùng các dòng code'));
      return;
    }
    const keys = [['pass', '✓', 'đúng', 'Test đúng (chấm tròn)'], ['fail', '✗', 'sai', 'Test sai (dấu ✗)'], ['je', '', 'JE', 'Chưa có kết quả đúng (khối vuông)']]
      .filter(([s]) => present(s));
    let legend = keys.map(([s, m, l, tip]) => item(s, l, tip, s === 'fail' ? m : '')).join('');
    if (M.nodes.length) {
      legend += item('block', 'khối', 'Khối lệnh') + item('cond', 'điều kiện', 'Điều kiện (hình thoi)') +
        item('loop', 'vòng lặp', 'Vòng lặp (vòng tròn)') + item('unc', 'chưa chạy', 'Khung rỗng: chưa test nào chạy tới') +
        item('path', 'đường đi', 'Đường đi của test đang chọn');
    }
    $('tg-legend').innerHTML = legend;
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
      html += `<p class="small muted">${escapeHtml(c.name)} · ${escapeHtml(clusterMeta(c, M).split(' · rẽ')[0])}${t.src ? ` · ${escapeHtml(SRC_VI[t.src] || t.src)}` : ''}</p>`;
      if (t.sides && t.sides.size) {
        const rs = [...t.sides.entries()].filter(([, s]) => s).map(([key, s]) => {
          const o = M.nodeByKey.get(key);
          return `<li>${escapeHtml(lineRef(o))} <code>${escapeHtml(String(o.n.label || '').slice(0, 40))}</code>: <span class="tg-side-label">${s === 'TF' ? 'T+F' : s}</span> ${escapeHtml(sideText(o, s))}</li>`;
        });
        if (rs.length) html += `<h4 class="sub-title">Chỗ rẽ</h4><ul class="small">${rs.join('')}</ul>`;
      } else if (!t.lines && M.mode !== 'verdict') {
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
          : `Ochiai cao nhất${loc.tie_size > 1 ? ` · đồng hạng ${loc.tie_size} dòng, chưa chắc là dòng lỗi`
            : ((loc.ranking || [])[0] || {}).branch != null ? ' · tách khỏi các dòng cùng điểm nhờ một nhánh của dòng này' : ''}`;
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
          return `<li><span><span class="tg-side-label">${side === 'TF' ? 'T+F' : side || '?'}</span> ${escapeHtml(label)}: ${ts.length} test${bad.length ? ` (${bad.length} sai)` : ''}</span>` +
            `${bad.length ? `<ul class="tg-tests">${bad.map((t) => testBtn(t, false)).join('')}</ul>` : ''}</li>`;
        };
        html += `<ul class="tg-branch">${li('T', sideText(o, 'T'))}${li('F', sideText(o, 'F'))}${li('TF', sideText(o, 'TF'))}${li('', 'không rõ phía')}</ul>`;
      } else if (o.tests.length) {
        html += `<ul class="tg-tests">${o.tests.map((t) => testBtn(t, false)).join('')}</ul>`;
      }
      const b = M.branches.filter((x) => x.line >= n.start && x.line <= (n.end ?? n.start));
      if (b.length && (n.kind === 'cond' || n.kind === 'loop')) {
        html += `<p class="small muted" title="Cả bộ test, đo bằng llvm-cov">${b.map((x) => `T ${fmtInt(x.true_count)} lần · F ${fmtInt(x.false_count)} lần`).join('; ')}</p>`;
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
    document.querySelectorAll('#cfg-list [data-tg-node]').forEach((b) => {
      b.setAttribute('aria-pressed', String(!!sel && sel.type === 'node' && sel.key === b.dataset.tgNode));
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

  /** Ghi chú trên đồ thị + nút kiểu xem + chú giải theo kiểu xem hiện tại. */
  function tgViewUi() {
    const M = TG.model;
    const lr = Tram.state.lastRun;
    const net = tgView() === 'net';
    $('tg-view-cfg').hidden = !M.fns.length;
    $('tg-view-net').hidden = !M.fns.length;
    $('tg-view-net').setAttribute('aria-pressed', String(net));
    $('tg-view-cfg').setAttribute('aria-pressed', String(!net));
    let note;
    if (M.mode === 'verdict') {
      note = M.fns.length ? 'Không đo được đường đi: gom theo kết quả.' : 'Không có đồ thị luồng: gom theo kết quả.';
    } else if (!M.fns.length) {
      note = `Không có đồ thị luồng${lr && lr.language === 'cpp' ? ' (thiếu libclang)' : ''}: gom theo dòng đã chạy.`;
    } else {
      note = '';
    }
    if (net) note = `Mỗi chấm là một test${M.mode === 'verdict' ? '' : '; nét nối = các test đi cùng một đường trong code'}. ${note}`.trim();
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
    TG.scene.fog = tgView() === 'net' ? new window.THREE.Fog(NET_COLOR.bg, Math.max(0.5, d - 1.5), d + 4)
      : new window.THREE.Fog(cssColor('--cfg-bg'), d, d + 16);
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

  function stick(T, a, b, radius, color) {
    const dir = new T.Vector3().subVectors(b, a);
    const len = dir.length() || 0.0001;
    const m = new T.Mesh(new T.CylinderGeometry(radius, radius, len, 8, 1, true),
      new T.MeshBasicMaterial({ color: new T.Color(color), transparent: true }));
    m.position.copy(a).addScaledVector(dir, 0.5);
    m.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), dir.normalize());
    return m;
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
    TG.nodeMesh = new Map();
    TG.testMesh = new Map();
    TG.edges = [];
    TG.clusterArt = new Map();
    TG.links = [];
    TG.netEdges = [];
    TG.pickables = [];
    TG.marker = null;
  }

  /** Kiểu xem thực tế: không có CFG (thiếu libclang, bài không đo được) thì chỉ có mạng test. */
  function tgView() {
    return TG.model && TG.model.fns.length && TG.view === 'cfg' ? 'cfg' : 'net';
  }

  function tgScene(T) {
    const net = tgView() === 'net';
    $('cfg3d').classList.toggle('cfg3d-net', net);
    if (net) tgSceneNet(T); else tgSceneCfg(T);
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

  /** Tự xoay chậm (mạng test quay tròn, CFG lắc qua lại để thấy chiều sâu mà chữ vẫn đọc được); dừng khi đang kéo,
      người dùng đã chọn test/node (mạng test: mọi lựa chọn), khung ngoài màn hình, tab ẩn hoặc bật giảm chuyển động. */
  function tgSpinning() {
    const held = TG.sel && (tgView() === 'net' || TG.userPicked);
    return !reducedMotion && !document.hidden && TG.inView && !held && !!TG.renderer;
  }

  function tgSpin() {
    if (TG.raf || !tgSpinning()) return;
    const step = () => {
      TG.raf = 0;
      if (!tgSpinning()) return;
      if (!TG.dragging) {
        if (tgView() === 'net') TG.group.rotation.y += 0.0028;
        else { TG.phase = (TG.phase || 0) + 0.006; TG.group.rotation.y += 0.0016 * Math.cos(TG.phase); } // ±0,27 rad
        tgRender();
      }
      TG.raf = requestAnimationFrame(step);
    };
    TG.raf = requestAnimationFrame(step);
  }

  function tgSceneCfg(T) {
    const M = TG.model;
    tgClear();
    TG.group.rotation.set(CFG_TILT.x, CFG_TILT.y, 0);
    TG.phase = 0;
    const C = {
      node: cssColor('--cfg-node'), edge: cssColor('--cfg-edge'), path: cssColor('--cfg-path'),
      pass: cssColor('--cfg-pass'), fail: cssColor('--cfg-fail'), je: cssColor('--cfg-je')
    };
    TG.colors = C;
    const root = new T.Group();
    TG.group.add(root);
    const keyLight = new T.DirectionalLight(0xffffff, 0.5);
    keyLight.position.set(-5, 6, 7);
    root.add(keyLight);
    // vật liệu bóng: có điểm sáng và mặt tối nên khối/cầu ra hình 3D thay vì mảng màu phẳng
    const shiny = (color, extra = {}) => new T.MeshPhongMaterial({ color: new T.Color(color), emissive: new T.Color(color),
      emissiveIntensity: 0.18, shininess: 70, specular: 0x666666, transparent: true, ...extra });

    // 1) Xương sống: CFG từng hàm thành một cột, đọc từ trên xuống
    // Hàm ngắn xếp chồng dưới hàm trước trong cùng cột (không cao quá hàm dài nhất) để đồ thị gọn, chữ to hơn
    const pos = new Map();
    const fnLay = M.fns.map((fn, fi) => {
      const layers = cfgLayers(fn);
      return { fn, fi, layers, w: Math.max(1, ...layers.map((l) => l.length)) * 1.3 + 0.6, h: 0.7 + (layers.length - 1) * 1.05 };
    });
    const tallest = Math.max(0, ...fnLay.map((f) => f.h));
    const fcols = [];
    fnLay.forEach((f) => {
      const c = fcols.find((x) => x.h + 0.6 + f.h <= tallest);
      if (c) {
        f.y = -(c.h + 0.6);
        c.h += 0.6 + f.h;
        c.w = Math.max(c.w, f.w);
        c.items.push(f);
      } else {
        f.y = 0;
        fcols.push({ h: f.h, w: f.w, items: [f] });
      }
    });
    let x0 = 0;
    fcols.forEach((c) => {
      c.items.forEach((f) => {
        const mid = x0 + c.w / 2;
        f.layers.forEach((layer, li) => layer.forEach((n, i) => {
          // các node cùng tầng (nhánh T/F) tách cả trước/sau → xoay thấy rõ hai nhánh
          const off = i - (layer.length - 1) / 2;
          pos.set(`${f.fi}:${n.id}`, new T.Vector3(mid + off * 1.3, f.y - 0.7 - li * 1.05, off * 0.7));
        }));
        const lab = textSprite(T, fnLabel(f.fn.name), { size: 0.34, weight: 700 });
        lab.position.set(mid, f.y, 0);
        root.add(lab);
      });
      x0 += c.w + 0.9;
    });
    const spineRight = M.fns.length ? x0 - 0.9 : 0;
    const spineTop = 0.3;
    const spineBottom = M.fns.length ? -tallest - 0.2 : 0;

    M.nodes.forEach((o) => {
      const p = pos.get(o.key);
      const n = o.n;
      let geo;
      if (n.kind === 'cond') { geo = new T.OctahedronGeometry(0.26); }
      else if (n.kind === 'loop') { geo = new T.TorusGeometry(0.19, 0.065, 10, 28); }
      else if (n.kind === 'block') { geo = new T.BoxGeometry(0.4, 0.28, 0.28); }
      else { geo = new T.SphereGeometry(0.13, 18, 14); }
      const unc = n.covered === false;
      const mat = unc ? new T.MeshBasicMaterial({ color: new T.Color(C.edge), transparent: true, wireframe: true }) : shiny(C.node);
      const mesh = new T.Mesh(geo, mat);
      if (n.kind === 'cond') mesh.scale.set(1, 1.15, 0.55);
      mesh.position.copy(p);
      mesh.userData = { pick: { type: 'node', key: o.key }, base: unc ? C.edge : C.node };
      root.add(mesh);
      TG.nodeMesh.set(o.key, mesh);
      TG.pickables.push(mesh);
      if (n.kind !== 'exit') {
        const text = n.kind === 'cond' || n.kind === 'loop'
          ? `d.${n.start} ${String(n.label || '').slice(0, 24)}${String(n.label || '').length > 24 ? '…' : ''}`
          : n.kind === 'entry' ? '' : `d.${n.start}${n.end > n.start ? `–${n.end}` : ''}`;
        if (text) {
          const lab = textSprite(T, text, { size: n.kind === 'block' ? 0.24 : 0.27, color: '--muted', bg: true, weight: 500 });
          lab.position.set(p.x + 0.3 + lab.userData.width / 2, p.y, p.z);
          root.add(lab);
        }
      }
    });
    M.fns.forEach((fn, fi) => (fn.edges || []).forEach((e) => {
      const ka = `${fi}:${e.src}`, kb = `${fi}:${e.dst}`;
      const a = pos.get(ka), b = pos.get(kb);
      if (!a || !b) return;
      let obj;
      if (e.label === 'back') {
        const mid = new T.Vector3(Math.min(a.x, b.x) - 0.85, (a.y + b.y) / 2, Math.max(a.z, b.z) + 0.8);
        const curve = new T.QuadraticBezierCurve3(a, mid, b);
        obj = new T.Mesh(new T.TubeGeometry(curve, 32, 0.02, 8, false),
          new T.MeshBasicMaterial({ color: new T.Color(C.edge), transparent: true }));
        obj.userData.base = C.edge;
      } else {
        obj = new T.Group();
        const s = stick(T, a, b, 0.022, C.edge);
        const dir = new T.Vector3().subVectors(b, a).normalize();
        const cone = new T.Mesh(new T.ConeGeometry(0.075, 0.2, 12), new T.MeshBasicMaterial({ color: new T.Color(C.edge), transparent: true }));
        cone.position.copy(a).lerp(b, 0.62);
        cone.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), dir);
        obj.add(s, cone);
        obj.userData.base = C.edge;
        if (e.label === 'T' || e.label === 'F') {
          const lab = textSprite(T, e.label, { size: 0.2, color: '--muted', bg: true, weight: 700 });
          lab.position.copy(a).lerp(b, 0.3).add(new T.Vector3(0.14, 0, 0));
          root.add(lab);
        }
      }
      obj.userData.edge = { a: ka, b: kb, label: e.label };
      root.add(obj);
      TG.edges.push(obj);
    }));

    // 2) Các cụm test: mỗi cụm là một đĩa, thành viên nối về tâm, quanh là quỹ đạo mảnh. Khung rộng → cột bên
    //    phải xương sống; khung hẹp (điện thoại, dọc) → hàng bên dưới để đồ thị không bị thu quá nhỏ
    const discs = M.clusters.map((c) => ({ c, R: 0.25 * Math.sqrt(c.tests.length) + 0.3 }));
    const boxEl = $('cfg3d');
    TG.narrow = (boxEl.clientWidth || 1) / (boxEl.clientHeight || 1) < 1;
    if (!TG.narrow) {
      const spineH = Math.max(spineTop - spineBottom, 3);
      const columns = [];
      let col = [], h = 0;
      const maxH = Math.max(spineH * 1.3, 5);
      discs.forEach((d) => {
        const need = 2 * d.R + 0.75;
        if (col.length && h + need > maxH) { columns.push(col); col = []; h = 0; }
        col.push(d); h += need;
      });
      if (col.length) columns.push(col);
      let cx = M.fns.length ? spineRight + 1.8 : 0;
      columns.forEach((cl) => {
        const width = Math.max(...cl.map((d) => d.R)) * 2;
        const total = cl.reduce((s, d) => s + 2 * d.R + 0.75, 0);
        let y = M.fns.length ? (spineTop + spineBottom) / 2 + total / 2 : total / 2;
        cl.forEach((d) => {
          y -= 0.55;
          d.hub = new T.Vector3(cx + width / 2, y - d.R, 0);
          y -= 2 * d.R + 0.2;
        });
        cx += width + 1.4;
      });
    } else {
      const rowW = Math.max(spineRight, 6.5);
      const rows = [];
      let row = [], w = 0;
      discs.forEach((d) => {
        const need = 2 * d.R + 0.6;
        if (row.length && w + need > rowW) { rows.push(row); row = []; w = 0; }
        row.push(d); w += need;
      });
      if (row.length) rows.push(row);
      let y = M.fns.length ? spineBottom - 0.6 : 0;
      rows.forEach((rw) => {
        const H = Math.max(...rw.map((d) => d.R)) * 2;
        const total = rw.reduce((s, d) => s + 2 * d.R + 0.6, 0) - 0.6;
        let x = (M.fns.length ? spineRight / 2 : 0) - total / 2;
        rw.forEach((d) => {
          d.hub = new T.Vector3(x + d.R, y - 0.55 - H / 2, 0);
          x += 2 * d.R + 0.6;
        });
        y -= H + 1.0;
      });
    }
    discs.forEach((d, di) => {
      const hub = d.hub;
      hub.z = di % 2 ? -0.9 : 0.9; // cụm xen kẽ trước/sau xương sống → nét đứt tới điểm rẽ đi xiên vào chiều sâu
      const art = { hub, rings: [], spokes: [], label: null };
      const lab = textSprite(T, `${d.c.name} · ${d.c.tests.length} test${d.c.fail && M.mode !== 'verdict' ? ` (${d.c.fail} sai)` : ''}`,
        { size: 0.3, color: d.c.fail ? '--danger' : '--text', weight: 600 });
      lab.position.set(hub.x, hub.y + d.R + 0.22, hub.z);
      root.add(lab);
      art.label = lab;
      // hai quỹ đạo vuông góc quanh cụm (kiểu quả địa cầu)
      [0, Math.PI / 2].forEach((rx) => {
        const ring = new T.Mesh(new T.TorusGeometry(d.R, 0.01, 6, 72), new T.MeshBasicMaterial({ color: new T.Color(C.edge), transparent: true, opacity: 0.8 }));
        ring.position.copy(hub);
        ring.rotation.x = rx;
        root.add(ring);
        art.rings.push(ring);
      });
      const n = d.c.tests.length;
      d.c.tests.forEach((t, i) => {
        // test rải đều trên mặt cầu bán kính 0,8R (xoắn Fibonacci)
        const rr = n === 1 ? 0 : d.R * 0.8;
        const yy = n === 1 ? 0 : 1 - (2 * (i + 0.5)) / n;
        const rxz = Math.sqrt(Math.max(0, 1 - yy * yy));
        const th = i * 2.39996;
        const p = new T.Vector3(hub.x + rr * rxz * Math.cos(th), hub.y + rr * yy, hub.z + rr * rxz * Math.sin(th));
        let mesh;
        const color = C[t.status];
        if (t.status === 'fail') {
          mesh = new T.Group();
          [Math.PI / 4, -Math.PI / 4].forEach((rot) => {
            const bar = new T.Mesh(new T.BoxGeometry(0.34, 0.085, 0.085), shiny(color));
            bar.rotation.z = rot;
            mesh.add(bar);
          });
        } else if (t.status === 'je') {
          mesh = new T.Mesh(new T.BoxGeometry(0.17, 0.17, 0.17), shiny(color));
        } else {
          mesh = new T.Mesh(new T.SphereGeometry(0.1, 20, 16), shiny(color));
        }
        mesh.position.copy(p);
        root.add(mesh);
        const hit = new T.Mesh(new T.SphereGeometry(0.17, 8, 6), new T.MeshBasicMaterial({ visible: false }));
        hit.position.copy(p);
        hit.userData.pick = { type: 'test', id: t.id };
        root.add(hit);
        TG.pickables.push(hit);
        if (rr > 0) {
          const sp = stick(T, hub, p, 0.006, C.edge);
          sp.material.opacity = 0.7;
          root.add(sp);
          art.spokes.push(sp);
        }
        let tag = null;
        if (t.status === 'fail') {
          tag = textSprite(T, `#${t.id}`, { size: 0.22, color: '--danger', weight: 700 });
          tag.position.set(p.x + 0.12 + tag.userData.width / 2, p.y + 0.14, p.z + 0.1);
          root.add(tag);
        }
        TG.testMesh.set(String(t.id), { mesh, tag, pos: p });
      });
      TG.clusterArt.set(d.c, art);
    });

    // 3) Nét đứt: cụm → điểm rẽ (node điều kiện mà các cụm đi khác phía), nhãn T/F gần node
    discs.forEach((d) => {
      d.c.sides.forEach((side, key) => {
        const p = pos.get(key);
        if (!p) return;
        const g = new T.BufferGeometry().setFromPoints([d.hub, p]);
        const line = new T.Line(g, new T.LineDashedMaterial({ color: new T.Color(C.edge), dashSize: 0.12, gapSize: 0.09, transparent: true, opacity: 0.85 }));
        line.computeLineDistances();
        root.add(line);
        // nhãn phía nhánh đặt ngay ngoài quỹ đạo của cụm: "cụm này đi phía T/F ở node kia"
        const lab = textSprite(T, side === 'TF' ? 'T+F' : side, { size: 0.22, color: '--text', weight: 700 });
        lab.position.copy(d.hub).addScaledVector(new T.Vector3().subVectors(p, d.hub).normalize(), d.R + 0.28);
        root.add(lab);
        TG.links.push({ c: d.c, key, line, lab });
      });
    });

    // Vòng đánh dấu test đang chọn
    TG.marker = new T.Mesh(new T.TorusGeometry(0.24, 0.025, 8, 40), new T.MeshBasicMaterial({ color: new T.Color(C.path) }));
    TG.marker.visible = false;
    root.add(TG.marker);

    const box = new T.Box3().setFromObject(root);
    const center = box.getCenter(new T.Vector3());
    const size = box.getSize(new T.Vector3());
    // lưới sàn mờ dưới đồ thị: mốc để mắt cảm được phối cảnh khi xoay
    const span = Math.ceil(Math.max(size.x, size.z) + 2);
    const grid = new T.GridHelper(span, span, new T.Color(C.edge), new T.Color(C.edge));
    grid.material.transparent = true;
    grid.material.opacity = 0.22;
    grid.position.set(center.x, box.min.y - 0.5, center.z);
    root.add(grid);
    root.position.sub(center);
    // khung nhìn nghiêng CFG_TILT ± biên lắc: bề ngang chiếu ≈ x·cos + z·sin
    TG.bounds = { w: size.x * 0.92 + size.z * 0.6, h: size.y + size.z * 0.2 };
    TG.zoom = TG.zoom || 1;
    tgFit();
  }

  /** Tô theo lựa chọn: test → đường đi của nó trên CFG + cụm của nó; node → các test đi qua node. */
  function tgApply3d() {
    if (!TG.renderer || !TG.model || !TG.nodeMesh.size && !TG.testMesh.size) { tgRender(); return; }
    const T = window.THREE;
    const M = TG.model;
    const C = TG.colors;
    const sel = TG.sel;
    const selTest = sel && sel.type === 'test' ? M.testById.get(String(sel.id)) : null;
    const selNode = sel && sel.type === 'node' ? M.nodeByKey.get(sel.key) : null;
    const onPath = selTest && selTest.nodes ? selTest.nodes : null;
    const through = selNode ? new Set(selNode.tests) : null;

    TG.nodeMesh.forEach((mesh, key) => {
      const o = M.nodeByKey.get(key);
      const hot = (onPath && onPath.has(key)) || selNode === o;
      mesh.material.color = new T.Color(hot ? C.path : mesh.userData.base);
      mesh.material.opacity = selTest && !hot ? 0.25 : 1;
      const s = selNode === o ? 1.55 : hot ? 1.25 : 1;
      mesh.scale.set(s, s * (o.n.kind === 'cond' ? 1.15 : 1), s * (o.n.kind === 'cond' ? 0.55 : 1));
    });
    TG.edges.forEach((obj) => {
      const { a, b, label } = obj.userData.edge;
      let hot = false;
      if (onPath && onPath.has(a) && onPath.has(b)) {
        const side = selTest.sides && selTest.sides.get(a);
        hot = !(label === 'T' || label === 'F') || !side || side === 'TF' || side === label;
      }
      const mats = obj.isGroup ? obj.children.map((c) => c.material) : [obj.material];
      mats.forEach((m) => {
        m.color = new T.Color(hot ? C.path : obj.userData.base);
        m.opacity = selTest && !hot ? 0.2 : 1;
      });
      if (obj.isGroup) obj.children[0].scale.set(hot ? 2.6 : 1, 1, hot ? 2.6 : 1);
    });
    M.tests.forEach((t) => {
      const art = TG.testMesh.get(String(t.id));
      if (!art) return;
      const dim = (selTest && t.cluster !== selTest.cluster) || (through && !through.has(t));
      const mats = art.mesh.isGroup ? art.mesh.children.map((c) => c.material) : [art.mesh.material];
      mats.forEach((m) => { m.opacity = dim ? 0.18 : 1; });
      art.mesh.scale.setScalar(selTest === t ? 1.6 : 1);
      if (art.tag) art.tag.material.opacity = dim ? 0.25 : 1;
    });
    TG.clusterArt.forEach((art, c) => {
      const active = selTest ? selTest.cluster === c : through ? c.tests.some((t) => through.has(t)) : true;
      art.rings.forEach((ring) => {
        ring.material.color = new T.Color(selTest && active ? C.path : C.edge);
        ring.material.opacity = active ? 0.9 : 0.2;
      });
      art.spokes.forEach((sp) => { sp.material.opacity = active ? 0.75 : 0.12; sp.material.color = new T.Color(selTest && active ? C.path : C.edge); });
      art.label.material.opacity = active ? 1 : 0.35;
    });
    TG.netEdges.forEach((e) => {
      const active = selTest ? selTest.cluster === e.c : through ? e.c.tests.some((t) => through.has(t)) : true;
      e.line.material.opacity = active ? 0.85 : 0.12;
    });
    TG.links.forEach((l) => {
      const active = selTest ? selTest.cluster === l.c : selNode ? selNode.key === l.key : true;
      l.line.material.opacity = active ? 0.95 : 0.12;
      l.line.material.color = new T.Color(active && sel ? C.path : C.edge);
      l.lab.material.opacity = active ? 1 : 0.2;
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
      if (TG.group) TG.group.rotation.set(...(tgView() === 'net' ? [0.18, 0, 0] : [CFG_TILT.x, CFG_TILT.y, 0]));
      TG.phase = 0;
      tgFit();
    });
    [['tg-view-net', 'net'], ['tg-view-cfg', 'cfg']].forEach(([id, view]) => $(id).addEventListener('click', () => {
      if (TG.view === view || !TG.model) return;
      TG.view = view;
      storeSet('doantn.tgView', view);
      TG.zoom = 1;
      tgViewUi();
      if (TG.renderer && window.THREE) { tgScene(window.THREE); tgApply3d(); }
    }));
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
    renderAdvMetrics(r);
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
    Tram.state.revealed = true;
    $('panel-results').hidden = true;
    $('panel-graph').hidden = true;
    TG.builtFor = null;
    $('mobile-bar').hidden = true;
    document.body.classList.remove('has-mobile-bar');
    clearSlots();
    Tram.emit('reset');
    updateChangedBadge();
  }

  // opts.revealed: lượt chấm mở lại từ Lịch sử mà người học đã đoán xong từ trước (máy chủ không còn giữ kết quả đúng)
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
      at: new Date().toISOString(),
      llm_tests: !!payload.llm_tests
    };
    Tram.state.lastRun = lastRun;
    Tram.state.revealed = !!opts.revealed || !(featureActive('predict') && hasPredictable(result));
    // không có gì để đoán mà máy chủ vẫn giữ kết quả đúng của test sai: hiện bản đang ẩn rồi lấy về ngay
    const fetchNow = Tram.state.revealed && !!result.withheld;
    if (fetchNow) Tram.state.revealed = false;
    CHAT_NOTES = [];
    pendingQuestions = [];
    $('chat-box').innerHTML = '';
    TG.builtFor = null;

    const V = classify(result);
    renderRevealable();
    renderAdvCoverage(result);
    renderAdvSaving(result);
    renderAdvLog(result);
    renderAdvRubric(result);
    renderAdvTech(result);

    $('panel-graph').hidden = V.code === 'CE';
    if (V.code !== 'CE') tgBuild();
    $('panel-results').hidden = false;
    rtShow(RT_ORDER.find(rtHasContent) || 'cx');
    $('mobile-bar').hidden = false;
    $('mb-cx').setAttribute('href', $('cx-card').hidden ? '#verdict' : '#cx-card');
    $('mb-cx').textContent = $('cx-card').hidden ? 'Kết quả' : 'Phản ví dụ';
    document.body.classList.add('has-mobile-bar');
    setStep(4);
    updateChangedBadge();

    Tram.emit('result', { result, run_id: data.run_id, source: payload.code, language: payload.language, problemKey: lastRun.problemKey });
    if (fetchNow) reveal();

    const title = $('verdict-title');
    $('verdict').scrollIntoView({ behavior: scrollBehavior, block: 'start' });
    title.focus({ preventScroll: true });
    announce(`Đã chấm xong: ${title.textContent}.`);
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
      if (t.closest('[data-open-constraints]')) {
        $('constraints-box').open = true;
        $('code-constraints').focus();
        return;
      }
      if (t.closest('[data-run-llm]')) {
        $('btn-run-llm').click();
        return;
      }
      if (t.closest('[data-open-reference]')) {
        $('reference-box').open = true;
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
  initResultTabs();
  setSource(storeGet('doantn.source') === 'club' ? 'club' : 'cf');
  setStep(1);
  refreshHealth();
  loadPackages();
  setInterval(() => { if (!document.hidden && !running) refreshHealth(); }, 60000);
})();
