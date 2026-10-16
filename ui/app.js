/* Trạm kiểm thử thuật toán — lõi giao diện.
   Định nghĩa window.Tram (hook cho ui/features/*.js), nạp đề, editor, nộp bài (/api/run), các thẻ kết quả,
   hỏi đáp (/api/ask) và phần phân tích nâng cao (CFG 3D tải lười).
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
    ask(question) { sendQuestion(question); },
    reveal,
    supports(feature) {
      const lr = Tram.state.lastRun;
      if (lr && lr.language === 'python' && ['heatmap', 'boundary', 'complexity'].includes(feature)) return false;
      return true;
    }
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
    cfgRecolor();
  }

  function initTheme() {
    const saved = storeGet('doantn.theme') || 'system';
    const radio = $(`theme-${['light', 'dark'].includes(saved) ? saved : 'system'}`);
    if (radio) radio.checked = true;
    document.querySelectorAll('input[name="theme"]').forEach((r) => {
      r.addEventListener('change', () => { if (r.checked) applyTheme(r.value); });
    });
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener?.('change', () => cfgRecolor());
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
      text.textContent = 'Không kết nối được máy chủ chấm';
      chip.title = 'Chạy: python scripts/serve_web.py';
      updateLlmButton();
      return;
    }
    const sb = HEALTH.sandbox || {};
    const llm = HEALTH.llm || {};
    const sandbox = sb.mode === 'docker' ? 'trong Docker' : 'trực tiếp trên máy chủ';
    const assist = llm.available ? 'LLM bật' : 'không dùng LLM';
    chip.dataset.state = HEALTH.busy ? 'busy' : 'ok';
    text.textContent = `${HEALTH.busy ? 'Máy chấm đang bận' : 'Máy chấm sẵn sàng'} · ${assist}`;
    $('status-detail').textContent = `. Chạy code ${sandbox}; trợ giảng ${llm.available ? 'dùng LLM' : 'trả lời tự động, không dùng LLM'}.`;
    const tools = HEALTH.tools || {};
    const yes = (b) => (b ? 'có' : 'không');
    chip.title = `g++: ${yes(tools.gpp)} · clang++: ${yes(tools.clangpp)} · llvm-cov: ${yes(tools.llvm_cov)} · libclang: ${yes(tools.libclang)}`;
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
      (detail ? `<p class="small">${escapeHtml(detail)}</p>` : '') +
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
      showIngestError('Đề đã tải nhưng không tìm thấy ví dụ Input/Output nào.',
        'Hệ thống cần ít nhất một ví dụ để chấm. Hãy dán lại đề kèm phần ví dụ.', [{ label: 'Mở ô dán đề', run: openPasteBox }]);
    } else {
      setIngestOk(`<span class="badge badge-success">OK</span> Đã tải đề “${escapeHtml(prob.title)}” · ${n} ví dụ · ${escapeHtml(viaLabel)}`);
    }
    setStep(Tram.state.lastRun ? 3 : 2);
    Tram.emit('problem', prob);
  }

  function renderProblem() {
    const p = Tram.state.problem;
    $('problem-view').hidden = !p;
    if (!p) return;
    $('problem-title').textContent = p.title;
    const srcLabel = { pkg: 'Bộ đề CLB', cf: 'Codeforces', paste: 'dán tay', demo: 'ví dụ mẫu (nhúng sẵn, không cần mạng)' }[p.source] || '';
    const meta = [`${p.samples.length} ví dụ`, srcLabel && `Nguồn: ${srcLabel}`];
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
    const isPkg = p.source === 'pkg';
    $('reference-box').hidden = isPkg;
    $('reference-pkg-note').hidden = !isPkg;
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
        list.innerHTML = '<p class="muted small">Bộ đề CLB đang trống trên máy chủ này. Hãy dùng đề Codeforces hoặc dán đề.</p>';
      } else {
        list.innerHTML = PKGS.map((p) => `<div role="listitem"><button type="button" class="pkg-item" aria-pressed="false" data-pkg="${escapeAttr(p.id)}">` +
          `<span class="pkg-title">${escapeHtml(p.title || p.id)}</span>` +
          `<span class="pkg-meta">${escapeHtml([p.tests != null ? `${p.tests} test chính thức` : '', p.samples != null ? `${p.samples} ví dụ` : ''].filter(Boolean).join(' · '))}</span>` +
          '</button></div>').join('');
        list.querySelectorAll('[data-pkg]').forEach((b) => b.addEventListener('click', () => loadPackage(b.dataset.pkg)));
      }
      if (data.dmoj === false && PKGS.length) {
        $('pkg-hint').textContent = 'Đề do CLB soạn. Máy chấm DMOJ chưa chạy trên máy chủ này — bài vẫn được phân tích, nhưng không có verdict chính thức theo từng test.';
      }
      const saved = storeGet('doantn.source');
      if (PKGS.length && saved !== 'cf' && !Tram.state.problem) setSource('club');
    } catch (e) {
      PKGS = null;
      list.innerHTML = `<p class="muted small">Chưa lấy được Bộ đề CLB (${escapeHtml(e.message)}). Hãy dùng đề Codeforces hoặc dán đề.</p>`;
    }
  }

  async function loadPackage(id) {
    const btn = document.querySelector(`[data-pkg="${CSS.escape(id)}"]`);
    setIngestBusy('Đang mở đề…');
    try {
      const data = await api(`/api/problem?id=${encodeURIComponent(id)}`);
      document.querySelectorAll('.pkg-item').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
      setProblem(normalizeProblem(data.problem || {}, { source: 'pkg', package_id: id }), 'Bộ đề CLB');
    } catch (e) {
      showIngestError('Không mở được đề trong Bộ đề CLB.', e.message);
    }
  }

  async function fetchFromUrl() {
    const url = $('cf-url').value.trim();
    if (!url) {
      showIngestError('Hãy nhập link bài Codeforces trước, ví dụ https://codeforces.com/problemset/problem/4/A.');
      $('cf-url').focus();
      return;
    }
    const btn = $('btn-fetch');
    btn.disabled = true;
    btn.textContent = 'Đang tải…';
    setIngestBusy('Đang tải và đọc đề từ Codeforces…');
    try {
      const data = await api('/api/ingest/url', { url });
      setProblem(normalizeProblem(data.problem || {}, { source: 'cf', url: (data.problem && data.problem.source_url) || url }), 'Codeforces');
    } catch (e) {
      showIngestError('Codeforces chặn tải tự động — hãy dán đề thủ công.',
        `Chi tiết: ${e.message}`, [{ label: 'Mở ô dán đề', run: openPasteBox }, { label: 'Thử với ví dụ mẫu', run: loadDemo }]);
    } finally {
      btn.disabled = false;
      btn.textContent = 'Tải đề';
    }
  }

  async function applyPaste() {
    const text = $('problem-paste').value;
    if (isBlank(text)) {
      showIngestError('Ô dán đề đang trống — hãy chép đề (kèm ví dụ) vào ô bên trên.');
      $('problem-paste').focus();
      return;
    }
    const btn = $('btn-paste');
    btn.disabled = true;
    setIngestBusy('Đang đọc đề đã dán…');
    try {
      const data = await api('/api/ingest/paste', { text });
      const url = $('cf-url').value.trim();
      setProblem(normalizeProblem(data.problem || {}, { source: 'paste', url: (data.problem && data.problem.source_url) || (cfProblemId(url) ? url : '') }), 'dán tay');
    } catch (e) {
      showIngestError('Không đọc được đề đã dán.', `${e.message}. Kiểm tra đề có phần Input/Output và ví dụ.`);
    } finally {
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
        text: 'Ô code C++ đang có code của bạn. Thay bằng code mẫu (có lỗi) của đề 4A, hay giữ code của bạn và chỉ tải đề?',
        ok: 'Thay bằng code mẫu',
        cancel: 'Giữ code của tôi'
      });
    }
    setLanguage('cpp');
    if (replace) {
      $('code-buggy').value = DEMO.code;
      buffers.cpp = DEMO.code;
      onEditorInput();
    }
    setProblem(normalizeProblem(DEMO, { source: 'demo' }), 'ví dụ mẫu');
    if (replace) {
      setIngestOk('<span class="badge badge-success">OK</span> Đã tải đề mẫu “4A — Watermelon” và một bài làm mẫu có lỗi. Bấm “Kiểm tra bài làm” để xem hệ thống tìm lỗi.');
    }
  }

  async function fetchCfStatus() {
    const p = Tram.state.problem;
    const handle = $('cf-handle').value.trim();
    const out = $('cf-status-out');
    if (!handle) { out.textContent = 'Hãy nhập handle Codeforces.'; $('cf-handle').focus(); return; }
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
    $('btn-demo').addEventListener('click', loadDemo);
    $('btn-cf-status').addEventListener('click', fetchCfStatus);
    $('cf-handle').value = storeGet('doantn.cf_handle') || '';
    $('code-constraints').addEventListener('input', () => {
      if (Tram.state.problem) Tram.state.problem.constraints_yaml = $('code-constraints').value;
      $('constraints-warn').hidden = !isEmptyConstraints($('code-constraints').value);
    });
    initStatementTabs();
  }

  /* ================================================================ editor */

  const buffers = { cpp: '', python: '' };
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
    buffers[lang] = $('code-buggy').value;
    gutterHl = 0;
    renderGutter();
    updateChangedBadge();
    emitCodeChange();
  }

  function setLanguage(next) {
    if (next === lang) return;
    buffers[lang] = $('code-buggy').value;
    lang = next;
    Tram.state.language = next;
    $(`lang-${next}`).checked = true;
    const ta = $('code-buggy');
    ta.value = buffers[next] || '';
    const name = next === 'python' ? 'Python' : 'C++';
    $('code-label').textContent = `Code ${name} của bạn`;
    ta.placeholder = `Dán code ${name} của bạn vào đây…`;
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

  function fmtElapsed(s) {
    if (s < 60) return `${s} giây`;
    return `${Math.floor(s / 60)} phút ${s % 60} giây`;
  }

  function setBusy(on, label) {
    $('run-idle').hidden = on;
    $('run-busy').hidden = !on;
    clearInterval(runTimer);
    const llmBtn = $('btn-run-llm');
    if (on) {
      const t0 = Date.now();
      const tick = () => {
        const s = Math.floor((Date.now() - t0) / 1000);
        $('run-elapsed').textContent = `${label}… ${fmtElapsed(s)}`;
        if (llmBtn.dataset.busy === '1') llmBtn.textContent = `Đang chấm lại với test LLM… ${fmtElapsed(s)}`;
      };
      tick();
      runTimer = setInterval(tick, 1000);
    } else {
      llmBtn.dataset.busy = '';
      llmBtn.textContent = 'Sinh thêm test khó bằng LLM';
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
    const prob = Tram.state.problem;
    if (!prob) {
      showRunError('Chưa có đề bài.', 'Chọn đề ở bước 1 (Bộ đề CLB, link Codeforces, dán đề) hoặc bấm “Thử với ví dụ mẫu”.',
        [{ label: 'Thử với ví dụ mẫu', run: loadDemo }]);
      return;
    }
    if (!prob.samples.length) {
      showRunError('Đề chưa có ví dụ Input/Output.', 'Cần ít nhất một ví dụ để chấm — hãy dán lại đề kèm ví dụ.', [{ label: 'Mở ô dán đề', run: openPasteBox }]);
      return;
    }
    const lr = Tram.state.lastRun;
    const code = fromLast && lr ? lr.source : $('code-buggy').value;
    const language = fromLast && lr ? lr.language : lang;
    if (isBlank(code)) {
      showRunError(`Ô code ${language === 'python' ? 'Python' : 'C++'} đang trống.`, 'Dán code của bạn vào ô “Bài làm của bạn” rồi bấm lại.');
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
      llm_tests: !!llmTests
    };
    if (prob.package_id) payload.package = prob.package_id;
    const ref = $('code-reference').value;
    if (!prob.package_id && !isBlank(ref)) payload.reference = ref;

    running = true;
    $('btn-run-llm').dataset.busy = llmTests ? '1' : '';
    setBusy(true, llmTests ? 'Đang chấm lại với test LLM' : 'Đang chấm');
    announce(llmTests ? 'Đang chấm lại, có sinh thêm test bằng LLM…' : 'Đang chấm bài…');
    try {
      const data = await api('/api/run', payload);
      onRunDone(data, payload);
    } catch (e) {
      if (e.status === 409) {
        showRunError('Đang chấm một bài khác — đợi xong rồi nộp lại.', 'Máy chấm chỉ chạy một bài một lúc để thời gian đo được chính xác.',
          [{ label: 'Nộp lại', run: () => runCheck({ llmTests, fromLast }) }]);
      } else {
        showRunError(`Chấm thất bại: ${e.message}`, e.hint || '', [], e.data && e.data.detail ? String(e.data.detail) : '');
      }
      announce(`Chấm thất bại: ${e.message}`);
      if (llmTests) $('verdict').scrollIntoView({ behavior: scrollBehavior, block: 'start' });
    } finally {
      running = false;
      setBusy(false);
      refreshHealth();
    }
  }

  function initRun() {
    $('btn-run').addEventListener('click', () => runCheck());
    $('btn-run-llm').addEventListener('click', () => {
      if ($('btn-run-llm').getAttribute('aria-disabled') === 'true') return;
      runCheck({ llmTests: true, fromLast: true });
    });
    $('btn-compare').addEventListener('click', compareWithReference);
  }

  function updateLlmButton() {
    const btn = $('btn-run-llm');
    const note = $('llm-note');
    const lr = Tram.state.lastRun;
    const avail = !!(HEALTH && HEALTH.llm && HEALTH.llm.available);
    const ce = lr && classify(lr.result).code === 'CE';
    btn.hidden = !lr || ce;
    const disabled = !avail || running;
    btn.setAttribute('aria-disabled', String(disabled));
    if (!avail) {
      btn.title = 'Máy chủ chưa cấu hình LLM';
      note.textContent = 'Máy chủ chưa cấu hình LLM nên chưa sinh thêm test bằng LLM được. Các test hiện tại do bộ sinh test thuật toán tạo.';
    } else {
      btn.removeAttribute('title');
      const lt = lr && lr.result && lr.result.llm_tests;
      note.textContent = lr && lr.llm_tests
        ? (lt && lt.note ? lt.note : 'Lượt này đã bật vòng LLM tìm input khó.')
        : 'Chấm lại cùng code, bật thêm vòng LLM tìm input khó (chậm hơn).';
    }
    note.hidden = btn.hidden;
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
    CE: 'Lỗi biên dịch', JE: 'Chưa có kết quả đúng để so — không phải lỗi của bạn', OLE: 'In quá nhiều', IR: 'Mã thoát khác 0',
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

  function sanitizerLabel(s) {
    if (!s) return '';
    const tool = { asan: 'AddressSanitizer', ubsan: 'UndefinedBehaviorSanitizer' }[String(s.tool || '').toLowerCase()] || s.tool || '';
    return `${tool ? tool + ': ' : ''}${s.kind || ''}${SAN_VI[s.kind] ? ` — ${SAN_VI[s.kind]}` : ''}`;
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

  function hasComparableExpected(r) {
    const b0 = (r.bugs || [])[0];
    return !!(b0 && b0.kind === 'logic_mismatch' && str(b0.brute) !== '');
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
      return { ...out, code: 'CE', tone: 'danger', icon: '✗', title: 'Lỗi biên dịch',
        sub: 'Trình biên dịch từ chối code nên chưa chạy test nào. Đọc thông báo bên dưới, sửa rồi nộp lại.' };
    }
    if (b0) {
      const kind = b0.kind;
      if (kind === 'logic_mismatch') {
        return { ...out, code: 'WA', tone: 'danger', icon: '✗', title: `Sai kết quả${at}`,
          sub: 'Code chạy xong nhưng in ra khác kết quả đúng.' };
      }
      if (kind === 'tle') {
        const tl = icpc.time_limit_ms ? icpc.time_limit_ms / 1000 : (r.complexity && r.complexity.time_limit_s) || 2;
        return { ...out, code: 'TLE', tone: 'danger', icon: '✗', title: `Quá thời gian${at}`,
          sub: `Code chạy quá giới hạn ${tl} giây trên một input lớn.` };
      }
      if (kind === 'mle' || kind === 'memory_limit') {
        return { ...out, code: 'MLE', tone: 'danger', icon: '✗', title: `Vượt giới hạn bộ nhớ${at}`, sub: 'Code dùng nhiều bộ nhớ hơn giới hạn của đề.' };
      }
      if (kind === 'no_expected') {
        return { ...out, code: 'JE', tone: 'warning', icon: '!', title: 'Chưa có kết quả đúng để so',
          sub: 'Hệ thống chưa dựng được lời giải đúng đã kiểm chứng cho đề này: test tự sinh chỉ chạy được, chưa chấm được đúng/sai. Các dòng JE không phải lỗi của bạn.' };
      }
      const san = sanitizerOf(r);
      const what = kind === 'memory_error' ? 'truy cập bộ nhớ sai' : kind === 'undefined_behavior' ? 'hành vi không xác định' : '';
      return { ...out, code: 'RE', tone: 'danger', icon: '✗', title: `Lỗi khi chạy${what ? ` (${what})` : ''}${at}`,
        sub: san ? sanitizerLabel(san) : 'Chương trình dừng bất thường (mã thoát khác 0).' };
    }
    if (oracleStatus(r) !== 'verified') {
      return { ...out, code: 'JE', tone: 'warning', icon: '!', title: 'Chưa có kết quả đúng để so',
        sub: 'Code chạy được trên mọi test, nhưng hệ thống chưa có lời giải đúng đã kiểm chứng nên chưa kết luận được đúng/sai.' };
    }
    const conf = confidenceOf(r);
    if (conf.enough === false) {
      const n = r.samples_count ?? (Tram.state.problem ? Tram.state.problem.samples.length : rows.length);
      return { ...out, code: 'AC?', tone: 'warning', icon: '!', title: `Chỉ chấm được ${n} ví dụ — chưa đủ để kết luận đúng`,
        sub: 'Code cho kết quả đúng trên ví dụ của đề, nhưng hệ thống không sinh được test nào để so (thường do thiếu ràng buộc đầu vào).', notEnough: true };
    }
    return { ...out, code: 'AC', tone: 'success', icon: '✓', title: `Đúng cả ${total} test`,
      sub: 'Test chỉ chứng minh được code sai, không chứng minh được code đúng — vẫn có thể còn trường hợp hệ thống chưa thử.', ac: true };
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
    if (d.verdict === 'IE') return { headline: false, title, tone, line: d.error || 'Máy chấm DMOJ gặp lỗi nội bộ — kết quả dưới đây là phân tích của hệ thống.', total, ff };
    return { headline: true, title, tone, line: `Máy chấm DMOJ: ${d.verdict === 'AC' ? `AC cả ${total} test` : `${d.verdict}${ff != null ? ` ở test ${ff}/${total}` : ''}`}`, total, ff };
  }

  /* ================================================================ thẻ kết quả */

  function codeBlock(text, extraClass = '') {
    const t = String(text ?? '');
    // khối dài có thể cuộn → cho phép focus để cuộn bằng bàn phím
    const scrollable = t.length > 240 || t.split('\n').length > 8 || t.split('\n').some((l) => l.length > 60);
    return `<pre class="code-block ${extraClass}"${scrollable ? ' tabindex="0"' : ''}>${escapeHtml(t)}</pre>`;
  }

  function maskHtml() {
    return '<div class="masked">Hãy tự đoán output đúng trước (hoặc bỏ qua) ở thẻ Phản ví dụ. ' +
      '<button type="button" class="link-btn" data-goto-predict>Đến thẻ Phản ví dụ</button></div>';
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

  function inputSummary(text, chars) {
    return `${fmtInt(chars || String(text ?? '').length)} ký tự`;
  }

  function inputBlock(text, path) {
    const chars = Tram.truncated(path);
    const t = String(text ?? '');
    const PREVIEW = 1200;
    const shown = t.length > PREVIEW ? t.slice(0, PREVIEW) : t;
    const more = (chars || t.length) - shown.length;
    let html = codeBlock(shown.replace(/\n+$/, '') || '(trống)');
    if (more > 0) html += `<p class="small muted">… còn ${fmtInt(more)} ký tự chưa hiện.</p>`;
    if (chars) html += `<p class="small"><a href="${escapeAttr(Tram.fullUrl(path))}" download>Tải input đầy đủ (${fmtInt(chars)} ký tự)</a></p>`;
    return html;
  }

  function copyBtn(path, label = 'Chép input') {
    return `<button type="button" class="btn btn-ghost btn-sm" data-copy-path="${escapeAttr(path)}">${escapeHtml(label)}</button>`;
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
        `<p class="small"><strong>Phân tích của hệ thống:</strong> ${escapeHtml(V.title)}. ${escapeHtml(V.sub)}</p>`;
      dBox.hidden = false;
    } else {
      dBox.hidden = true;
      dBox.innerHTML = '';
      if (dmAll) {
        dBox.innerHTML = `<p class="small">${escapeHtml(dmAll.line)}</p>`;
        dBox.hidden = false;
      } else if (r.dmoj && r.dmoj.available === false && Tram.state.problem && Tram.state.problem.package_id) {
        dBox.innerHTML = '<p class="small muted">Máy chấm DMOJ chưa chạy trên máy chủ này — kết quả dưới đây là phân tích của hệ thống.</p>';
        dBox.hidden = false;
      }
    }

    const conf = confidenceOf(r);
    const gen = r.generation || {};
    const genN = (gen.small || 0) + (gen.large || 0) + (gen.llm || 0);
    const stats = [];
    if (V.code !== 'CE') {
      stats.push([`${V.passed}/${V.total}`, dm ? 'test đúng (phân tích của hệ thống)' : 'test đúng']);
      if (r.generation) stats.push([fmtInt(genN), 'test tự sinh']);
      if (conf.checked_tests != null && !conf._derived) stats.push([fmtInt(conf.checked_tests), 'test so với kết quả đúng']);
      const fb = r.first_bug;
      if (fb && fb.tests_executed_before != null && (r.bugs || []).length) {
        stats.push([fmtInt(fb.tests_executed_before), `test chạy trước khi lộ lỗi (${STAGE_VI[fb.stage] || fb.stage || '—'})`]);
      }
    }
    let body = stats.length ? `<ul class="stats">${stats.map(([n, l]) => `<li><span class="stat-num">${escapeHtml(n)}</span><span class="stat-lab">${escapeHtml(l)}</span></li>`).join('')}</ul>` : '';
    if (V.code === 'CE') {
      const msg = compileStderr(r);
      body += `<h4 class="sub-title">Thông báo của trình biên dịch</h4>${codeBlock(msg || '(máy chủ không gửi thông báo)', 'wrap')}`;
    }
    if (V.notEnough) {
      body += '<div class="callout callout-warning"><p>Mở “Ràng buộc đầu vào” ở bước 1, điền giới hạn của từng biến rồi chấm lại để hệ thống sinh được test.</p>' +
        '<div class="callout-actions"><button type="button" class="btn btn-secondary btn-sm" data-open-constraints>Mở ràng buộc đầu vào</button></div></div>';
    } else if (V.code === 'JE' && !(Tram.state.problem && Tram.state.problem.package_id)) {
      body += '<div class="callout callout-warning"><p>Nếu có lời giải đúng (C++), dán vào “Lời giải tham chiếu” rồi chấm lại để hệ thống so được kết quả.</p>' +
        '<div class="callout-actions"><button type="button" class="btn btn-secondary btn-sm" data-open-reference>Dán lời giải tham chiếu</button></div></div>';
    }
    $('verdict-body').innerHTML = body;

    const gate = r.answer_gate || {};
    const canCompare = (V.ac || (dm && r.dmoj.verdict === 'AC')) && gate.solution_available !== false;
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
        out.innerHTML = `<h4 class="sub-title">Lời giải tham chiếu</h4><p class="small muted">Nguồn: ${escapeHtml(d.solution_source || 'không rõ')}. ` +
          'So cách làm với bài của bạn: độ phức tạp, cách xử lý trường hợp biên.</p>' + codeBlock(d.solution);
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
        $('cx-title').textContent = 'Test chính thức đầu tiên bị sai';
        body.innerHTML = '<p class="muted small">Máy chấm DMOJ báo sai ở test này; phân tích của hệ thống chưa tìm ra input nhỏ hơn.</p>' +
          ioCell('Input', inputBlock(dIn, 'dmoj.first_fail_input'), copyBtn('dmoj.first_fail_input'));
        return;
      }
      card.hidden = true;
      body.innerHTML = '';
      return;
    }
    card.hidden = false;
    $('cx-title').textContent = 'Phản ví dụ';
    const fb = r.first_bug || {};
    const where = STAGE_VI[fb.stage] ? `Tìm thấy ở ${STAGE_VI[fb.stage]}${fb.tests_executed_before != null ? ` sau ${fb.tests_executed_before} test` : ''}.` : '';
    const userOut = str(b0.user);
    const exp = str(b0.brute);
    let html = '';
    const inCell = ioCell('Input', inputBlock(b0.input, 'bugs.0.input'), copyBtn('bugs.0.input'));
    if (b0.kind === 'logic_mismatch') {
      const diff = revealed && exp ? firstDiff(userOut, exp) : null;
      html += `<p>Với input dưới đây, code của bạn in ra khác kết quả đúng. ${escapeHtml(where)}</p>`;
      html += '<div class="io-grid">' + inCell +
        ioCell('Bạn in ra', `<pre class="code-block">${markedOutput(userOut, diff) || '(không in gì)'}</pre>`) +
        ioCell('Kết quả đúng', revealed ? `<pre class="code-block">${markedOutput(exp, diff)}</pre>` : maskHtml()) + '</div>';
      if (diff) {
        if (r.oracle && r.oracle.checker) {
          html += '<p class="small muted">Đề này có thể có nhiều đáp án đúng: “Kết quả đúng” chỉ là một đáp án hợp lệ; bộ kiểm tra của đề đã xác nhận output của bạn sai.</p>';
        }
        html += `<p class="small">Khác nhau từ dòng ${diff.line + 1}, từ thứ ${diff.tok + 1}: bạn in <code>${escapeHtml(diff.a ?? '(không có)')}</code>, kết quả đúng là <code>${escapeHtml(diff.b ?? '(không có)')}</code> (tô nền trong hai ô).</p>`;
      }
    } else if (b0.kind === 'tle') {
      const chars = Tram.truncated('bugs.0.input') || String(b0.input || '').length;
      const tl = (r.icpc && r.icpc.time_limit_ms ? r.icpc.time_limit_ms / 1000 : null) || (r.complexity && r.complexity.time_limit_s) || 2;
      const cx = r.complexity || {};
      const measured = b0.seconds ?? b0.time_s ?? (r.tle_profile && r.tle_profile.seconds);
      html += `<p>Input lớn (${escapeHtml(inputSummary(b0.input, chars))}) làm code chạy quá giới hạn. ${escapeHtml(where)}</p>`;
      html += '<div class="io-grid cols-2">' + inCell +
        ioCell('Thời gian', `<dl class="kv"><dt>Giới hạn</dt><dd>${escapeHtml(fmtSeconds(tl))}</dd>` +
          `<dt>Đo được</dt><dd>${measured != null ? escapeHtml(fmtSeconds(measured)) : `vượt ${escapeHtml(fmtSeconds(tl))} (bị dừng)`}</dd>` +
          (cx.predicted_seconds != null && cx.max_n != null ? `<dt>Ước lượng ở n = ${escapeHtml(fmtInt(cx.max_n))}</dt><dd>khoảng ${escapeHtml(fmtSeconds(cx.predicted_seconds))}${cx.label ? ` (${escapeHtml(cx.label)})` : ''}</dd>` : '') +
          '</dl>') + '</div>';
    } else if (b0.kind === 'no_expected') {
      html += `<p>Hệ thống chạy code của bạn trên input này nhưng chưa có kết quả đúng để so. ${escapeHtml(where)}</p>`;
      html += '<div class="io-grid">' + inCell +
        ioCell('Bạn in ra', codeBlock(userOut || '(không in gì)')) +
        ioCell('Kết quả đúng', '<div class="masked">Chưa có kết quả đúng — đây không phải lỗi của bạn.</div>') + '</div>';
    } else {
      const san = sanitizerOf(r);
      html += `<p>Code của bạn dừng bất thường với input dưới đây. ${escapeHtml(where)}</p>`;
      let sanHtml = '';
      if (san) {
        const frames = Array.isArray(san.frames) ? san.frames : [];
        sanHtml = `<dl class="kv"><dt>Loại lỗi</dt><dd>${Tram.term(san.kind || 'RE', san.kind || 'lỗi khi chạy')}${SAN_VI[san.kind] ? ` — ${escapeHtml(SAN_VI[san.kind])}` : ''}</dd>` +
          (san.line ? `<dt>Dòng</dt><dd>${escapeHtml(san.line)}${san.col ? `, cột ${escapeHtml(san.col)}` : ''} <button type="button" class="link-btn" data-open-line="${escapeAttr(san.line)}">Mở dòng ${escapeHtml(san.line)} trong bài làm</button></dd>` : '') +
          `<dt>Công cụ</dt><dd>${escapeHtml({ asan: 'AddressSanitizer', ubsan: 'UndefinedBehaviorSanitizer' }[String(san.tool || '').toLowerCase()] || san.tool || '—')}</dd></dl>` +
          (san.message ? `<h4 class="sub-title">Thông báo</h4>${codeBlock(String(san.message).split('\n').slice(0, 12).join('\n'), 'wrap')}` : '') +
          (frames.length ? `<h4 class="sub-title">Ngăn xếp lời gọi</h4><ol class="frames">${frames.slice(0, 8).map((f) => `<li>${escapeHtml(typeof f === 'string' ? f : [f.fn || f.function, f.file && `${f.file}:${f.line ?? ''}`].filter(Boolean).join(' — '))}</li>`).join('')}</ol>` : '');
      } else {
        sanHtml = `<p class="small">${escapeHtml(b0.stderr ? String(b0.stderr).slice(0, 800) : 'Không có thông tin sanitizer cho lượt này.')}</p>`;
      }
      html += '<div class="io-grid cols-2">' + inCell + ioCell('Bạn in ra (trước khi dừng)', codeBlock(userOut || '(không in gì)')) + '</div>' + sanHtml;
    }
    body.innerHTML = html;
  }

  /* ---------- Hiểu lỗi + hỏi đáp ---------- */

  let CHAT_HISTORY = [];
  let pendingQuestions = [];
  let chatBusy = false;
  const INTENT_VI = { why_wrong: 'Vì sao sai', explain_flow: 'Chạy tay', optimize: 'Tối ưu', general: 'Chung', boundary: 'Trường hợp biên' };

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
      box.innerHTML = '<div class="msg"><div class="msg-who">Tóm tắt của hệ thống</div>' +
        `<div class="msg-text rich">${renderMd(expl, { keepBreaks: true, baseLevel: 5 })}</div></div>`;
    } else {
      box.innerHTML = '<p class="muted">Lượt chấm này không có phần giải thích.</p>';
    }
    $('chat-chips').innerHTML = chipsFor(r, V).map((q) => `<button type="button" class="chip" data-ask="${escapeAttr(q)}">${escapeHtml(q)}</button>`).join('');
  }

  function appendMsg(cls, who, html) {
    const el = document.createElement('div');
    el.className = `msg ${cls}`;
    el.innerHTML = `<div class="msg-who">${who}</div><div class="msg-text">${html}</div>`;
    $('chat-box').appendChild(el);
    $('chat-box').scrollTop = $('chat-box').scrollHeight;
    return el;
  }

  function answerHtml(d) {
    const label = d.llm ? 'LLM' : 'Tự động (không dùng LLM)';
    const who = `Trợ giảng · ${escapeHtml(INTENT_VI[d.intent] || d.intent || 'Trả lời')} · <span class="badge ${d.llm ? 'badge-info' : ''}">${escapeHtml(label)}</span>`;
    const lines = (d.focus_lines || []).filter((n) => Number.isInteger(Number(n)));
    const focus = lines.length ? `<div class="focus-lines"><span class="small muted">Dòng liên quan:</span>${lines.map((n) =>
      `<button type="button" class="btn btn-ghost btn-sm" data-open-line="${escapeAttr(n)}">Mở dòng ${escapeHtml(n)}</button>`).join('')}</div>` : '';
    const evi = d.evidence ? `<details class="small"><summary>Bằng chứng (JSON)</summary>${codeBlock(JSON.stringify(d.evidence, null, 2), 'wrap')}</details>` : '';
    return { who, html: `<div class="rich">${renderMd(d.answer || '', { keepBreaks: true, baseLevel: 5 })}</div>${focus}${evi}` };
  }

  async function doAsk(q) {
    const lr = Tram.state.lastRun;
    const pending = appendMsg('', 'Trợ giảng', '<span>Đang trả lời…</span>');
    chatBusy = true;
    $('chat-send').disabled = true;
    try {
      const d = await api('/api/ask', { run_id: lr.run_id, question: q, history: CHAT_HISTORY.slice(-8) });
      const a = answerHtml(d);
      pending.innerHTML = `<div class="msg-who">${a.who}</div><div class="msg-text">${a.html}</div>`;
      CHAT_HISTORY.push({ role: 'user', content: q }, { role: 'assistant', content: d.answer || '' });
    } catch (e) {
      pending.classList.add('err');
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
      appendMsg('', 'Trợ giảng', 'Câu hỏi sẽ được trả lời ngay sau khi bạn tự đoán output đúng (hoặc bấm bỏ qua) ở thẻ Phản ví dụ.');
      announce('Câu hỏi đã được ghi lại. Hãy đoán output đúng ở thẻ Phản ví dụ trước.');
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
      CHAT_HISTORY.push({ role: 'user', content: `Giả thuyết của mình về lỗi: ${text}` });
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

  function renderProtocol(r) {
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
      `${V.passed}/${V.total} test đúng`,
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
        `<td class="cell-io" data-label="Kết quả đúng">${masked ? '<span class="muted small">Đang ẩn — đoán trước ở thẻ Phản ví dụ</span>' : `<span class="preview">${escapeHtml(preview(exp))}</span>`}</td>` +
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
    const expHtml = v === 'JE' ? '<div class="masked">Chưa có kết quả đúng cho test này — không phải lỗi của bạn.</div>'
      : masked ? maskHtml() : `<pre class="code-block">${markedOutput(exp, diff) || '(trống)'}</pre>${dl(k.exp)}`;
    const msg = p.message && !['logic_mismatch', 'no_expected', 'ok'].includes(p.message) ? `<p class="small muted">Ghi chú của máy chấm: ${escapeHtml(p.message)}</p>` : '';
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
    scorer: 'Chấm điểm chi tiết', report: 'Ghi báo cáo', dmoj: 'Máy chấm DMOJ', llm: 'Vòng LLM', llm_branch: 'Vòng LLM', tle: 'Đo thời gian'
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
    const label = src === 'llvm-cov' ? 'Độ phủ nhánh (đo bằng llvm-cov)' : 'Tỉ lệ test đúng (không đo được độ phủ)';
    let html = typeof pct === 'number'
      ? `<p class="small muted">${escapeHtml(label)}</p><div class="gauge"><span class="gauge-num">${escapeHtml(pct)}%</span><div class="gauge-bar" role="img" aria-label="${escapeAttr(`${label}: ${pct}%`)}"><span style="width:${Math.max(0, Math.min(100, Number(pct)))}%"></span></div></div>`
      : '<p class="muted">Lượt chấm này không có số liệu độ phủ.</p>';
    if (lr.language === 'python') {
      html += '<p class="hint">Với Python, hệ thống chưa đo độ phủ từng dòng.</p>';
      $('adv-coverage-body').innerHTML = html;
      return;
    }
    const cov = lineCoverage(r);
    const branches = new Map(((r.coverage_llvm && r.coverage_llvm.branches) || []).map((b) => [b.line, b]));
    const sus = r.localization && r.localization.line;
    if (cov.size) {
      const lines = String(lr.source || '').split('\n');
      const unc = [...cov.values()].filter((v) => v === false).length;
      html += `<h3 class="sub-title">Từng dòng code</h3><p class="small muted">${unc ? `${unc} dòng chưa test nào chạy tới.` : 'Mọi khối lệnh đều đã được chạy ít nhất một lần.'}${sus ? ` Dòng nghi ngờ nhất: ${escapeHtml(sus)}.` : ''}</p>`;
      html += '<ol class="cov-list" aria-label="Độ phủ từng dòng">' + lines.map((code, i) => {
        const ln = i + 1;
        const st = cov.get(ln);
        const b = branches.get(ln);
        const stText = st === true ? '✓ đã chạy' : st === false ? '✗ chưa chạy' : '';
        const bText = b ? ` · nhánh đúng ${fmtInt(b.true_count)} / sai ${fmtInt(b.false_count)} lần` : '';
        return `<li class="${st === false ? 'unc' : ''}${ln === sus ? ' sus' : ''}"><span class="ln">${ln}</span>` +
          `<span class="st ${st === true ? 'st-cov' : st === false ? 'st-unc' : ''}">${escapeHtml(stText)}${ln === sus ? ' · nghi ngờ' : ''}</span>` +
          `<span>${escapeHtml(code)}${bText ? `<span class="visually-hidden">${escapeHtml(bText)}</span>` : ''}</span></li>`;
      }).join('') + '</ol>';
    }
    $('adv-coverage-body').innerHTML = html;
  }

  function dl(pairs) {
    const items = pairs.filter(([, v]) => v !== undefined && v !== null && v !== '');
    if (!items.length) return '<p class="muted small">Không có dữ liệu.</p>';
    return `<dl class="kv">${items.map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(v)}</dd>`).join('')}</dl>`;
  }

  function renderAdvMetrics(r) {
    const bd = r.boundary;
    const cx = r.complexity;
    const fill = r.llm_branch;
    let html = '<h3 class="sub-title">Độ phủ biên</h3>';
    html += bd ? dl([
      ['Số điểm biên', bd.points],
      ['Đã chạm biên (trước vòng LLM)', bd.percent_before != null ? `${bd.percent_before}%` : null],
      ['Đã chạm biên (cuối)', bd.percent_after != null ? `${bd.percent_after}% (${bd.eq_hit_after}/${bd.evaluated})` : null],
      ['Lệch 1 đơn vị', bd.near_percent != null ? `${bd.near_percent}%` : null],
      ['Ghi chú', bd.note]
    ]) : '<p class="muted small">Không đo (Python hoặc code không có phép so sánh).</p>';
    html += '<h3 class="sub-title">Độ phức tạp thực nghiệm</h3>';
    html += cx ? dl([
      ['Bậc ước lượng', cx.label || 'không phân biệt được bậc'],
      ['Hệ số mũ k', cx.slope],
      ['R²', cx.r2],
      ['Số điểm đo', (cx.points || []).length],
      ['Biến kích thước', cx.size_var],
      ['n lớn nhất', cx.max_n != null ? fmtInt(cx.max_n) : null],
      ['Ước lượng ở n lớn nhất', cx.predicted_seconds != null ? fmtSeconds(cx.predicted_seconds) : null],
      ['Giới hạn thời gian', cx.time_limit_s != null ? fmtSeconds(cx.time_limit_s) : null],
      ['Ghi chú', cx.note]
    ]) : '<p class="muted small">Không đo.</p>';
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
      html += '<p class="muted small">Vòng LLM không chạy trong lượt này. Dùng nút “Sinh thêm test khó bằng LLM” để bật.</p>';
    }
    const ls = r.llm_stats;
    if (ls && typeof ls === 'object' && Object.keys(ls).length) {
      html += dl(Object.entries(ls).filter(([, v]) => typeof v !== 'object').map(([k, v]) => [k, String(v)]));
    }
    $('adv-metrics-body').innerHTML = html;
  }

  function renderAdvLog(r) {
    const stages = r.stages || [];
    const t = r.timing || {};
    let html = t.total != null ? `<p class="small muted">Tổng thời gian chấm: ${escapeHtml(fmtSeconds(t.total))}</p>` : '';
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
    let html = `<p class="small muted">Thang điểm dùng cho báo cáo đồ án, không phải verdict của máy chấm. Tổng: ${escapeHtml(sc.total ?? '—')}/100.</p>`;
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
      ['Chuỗi bị cắt khi gửi về trình duyệt', (r.truncated || []).length ? (r.truncated || []).map((t) => `${t.path} (${fmtInt(t.chars)} ký tự)`).join('; ') : null]
    ]);
  }

  /* ---------- CFG 3D (tải lười three.js, màu từ biến CSS, không tự xoay, không chiếm cuộn trang) ---------- */

  const CFG = { three: null, renderer: null, scene: null, camera: null, group: null, nodes: [], selected: null, ro: null, builtFor: null };

  function loadThree() {
    if (window.THREE) return Promise.resolve(window.THREE);
    if (CFG.three) return CFG.three;
    CFG.three = new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = 'vendor/three.min.js';
      s.onload = () => (window.THREE ? resolve(window.THREE) : reject(new Error('three.js không có THREE')));
      s.onerror = () => reject(new Error('không tải được vendor/three.min.js'));
      document.head.appendChild(s);
    });
    return CFG.three;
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

  const KIND_VI = { entry: 'vào hàm', exit: 'ra khỏi hàm', block: 'khối lệnh', cond: 'điều kiện', loop: 'vòng lặp' };

  function cfgRender() {
    if (CFG.renderer) CFG.renderer.render(CFG.scene, CFG.camera);
  }

  function cfgMaterial(n, selected) {
    const T = window.THREE;
    if (selected) return new T.MeshLambertMaterial({ color: new T.Color(cssColor('--cfg-select')) });
    if (n.covered === false) return new T.MeshBasicMaterial({ color: new T.Color(cssColor('--cfg-uncovered')), wireframe: true });
    if (n.covered === true) return new T.MeshLambertMaterial({ color: new T.Color(cssColor('--cfg-covered')) });
    return new T.MeshLambertMaterial({ color: new T.Color(cssColor('--cfg-neutral')) });
  }

  function cfgRecolor() {
    if (!CFG.group || !window.THREE) return;
    CFG.nodes.forEach((m) => {
      m.material.dispose();
      m.material = cfgMaterial(m.userData.n, m === CFG.selected);
    });
    CFG.group.children.forEach((ch) => {
      if (ch.isLine) ch.material.color = new window.THREE.Color(cssColor(ch.userData.back ? '--cfg-back' : '--cfg-edge'));
    });
    cfgRender();
  }

  function cfgSelect(mesh) {
    const prev = CFG.selected;
    CFG.selected = mesh;
    [prev, mesh].forEach((m) => {
      if (!m) return;
      m.material.dispose();
      m.material = cfgMaterial(m.userData.n, m === CFG.selected);
      m.scale.setScalar(m === CFG.selected ? 1.4 : 1);
    });
    cfgRender();
    const panel = $('cfg-panel');
    if (!mesh) { panel.hidden = true; return; }
    const { n, fn } = mesh.userData;
    const lines = String(Tram.state.lastRun.source || '').split('\n');
    const end = Math.min(n.end || n.start, n.start + 11);
    const code = [];
    for (let l = n.start; l <= end; l++) if (lines[l - 1] !== undefined) code.push(`${String(l).padStart(4)} | ${lines[l - 1]}`);
    const state = n.covered === true ? 'đã chạy — ít nhất một test đi qua khối này' : n.covered === false ? 'chưa chạy — chưa test nào đi tới khối này' : 'chưa có số liệu độ phủ';
    panel.innerHTML = `<p><strong>${escapeHtml(fn.name)} · ${escapeHtml(KIND_VI[n.kind] || n.kind)} · dòng ${escapeHtml(n.start)}${n.end > n.start ? `–${escapeHtml(n.end)}` : ''}</strong></p>` +
      `<p class="small">Trạng thái: ${escapeHtml(state)}.</p>${code.length ? codeBlock(code.join('\n')) : ''}`;
    panel.hidden = false;
  }

  async function cfgBuild() {
    const lr = Tram.state.lastRun;
    if (!lr) return;
    const r = lr.result;
    const g = r.cfg_graph;
    const fns = g && Array.isArray(g.functions) ? g.functions.filter((f) => Array.isArray(f.nodes) && f.nodes.length) : [];
    const note = $('cfg-note');
    const strip = $('cfg-strip');
    if (!fns.length) {
      $('cfg-wrap').hidden = true;
      note.textContent = lr.language === 'python'
        ? 'Chưa có đồ thị luồng điều khiển cho Python. Dưới đây là kết quả từng test.'
        : 'Lượt chấm này không có đồ thị luồng điều khiển (cần libclang). Dưới đây là kết quả từng test.';
      const rows = protocolRows(r).filter((p) => p.name !== 'compile');
      strip.innerHTML = `<ul class="test-strip" aria-label="Kết quả từng test">${rows.map((p) => {
        const v = String(p.verdict || '?').toUpperCase();
        return `<li class="${vClass(v)}"><span aria-hidden="true">${escapeHtml(v)}</span><span class="visually-hidden">Test ${escapeHtml(p.id)}: ${escapeHtml(PROTO_VI[v] || v)}</span></li>`;
      }).join('')}</ul>`;
      strip.hidden = false;
      return;
    }
    strip.hidden = true;
    if (CFG.builtFor === lr.run_id) return;
    let T;
    try {
      T = await loadThree();
    } catch (e) {
      note.textContent = `Không tải được đồ thị 3D (${e.message}). Danh sách độ phủ từng dòng ở mục “Độ phủ code” vẫn dùng được.`;
      $('cfg-wrap').hidden = true;
      return;
    }
    $('cfg-wrap').hidden = false;
    const total = fns.reduce((s, f) => s + f.nodes.length, 0);
    note.textContent = `${total} node trong ${fns.length} hàm. Mỗi node là một khối lệnh, điều kiện hoặc vòng lặp của code bạn.`;
    const box = $('cfg3d');
    if (!CFG.renderer) {
      CFG.scene = new T.Scene();
      CFG.camera = new T.PerspectiveCamera(50, 1, 0.1, 100);
      CFG.camera.position.set(0, 0.4, 7);
      CFG.renderer = new T.WebGLRenderer({ antialias: true, alpha: true });
      CFG.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      box.appendChild(CFG.renderer.domElement);
      CFG.scene.add(new T.AmbientLight(0xffffff, 0.75));
      const dir = new T.DirectionalLight(0xffffff, 0.6);
      dir.position.set(3, 5, 6);
      CFG.scene.add(dir);
      CFG.group = new T.Group();
      CFG.scene.add(CFG.group);
      cfgBindControls(box);
      CFG.ro = new ResizeObserver(() => {
        const w = box.clientWidth, h = box.clientHeight;
        if (!w || !h) return;
        CFG.camera.aspect = w / h;
        CFG.camera.updateProjectionMatrix();
        CFG.renderer.setSize(w, h);
        cfgRender();
      });
      CFG.ro.observe(box);
    }
    // xóa node cũ
    while (CFG.group.children.length) {
      const ch = CFG.group.children.pop();
      if (ch.geometry) ch.geometry.dispose();
      if (ch.material) ch.material.dispose();
    }
    CFG.nodes = [];
    CFG.selected = null;
    $('cfg-panel').hidden = true;
    CFG.group.rotation.set(0, 0, 0);
    const placed = [];
    let offsetX = 0;
    fns.forEach((fn) => {
      const layers = cfgLayers(fn);
      const width = Math.max(...layers.map((l) => l.length)) * 0.8;
      const byId = new Map();
      layers.forEach((layer, li) => layer.forEach((n, i) => {
        const p = { x: offsetX + width / 2 + (i - (layer.length - 1) / 2) * 0.8, y: -li * 0.7, z: ((n.id * 37) % 7 - 3) * 0.12 };
        byId.set(n.id, p);
        placed.push({ fn, n, p });
      }));
      fn._pos = byId;
      offsetX += width + 1;
    });
    const xs = placed.map((o) => o.p.x), ys = placed.map((o) => o.p.y);
    const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
    const k = Math.min(2.2, 6.4 / Math.max(Math.max(...xs) - Math.min(...xs), 0.1), 4 / Math.max(Math.max(...ys) - Math.min(...ys), 0.1));
    placed.forEach(({ fn, n, p }) => {
      const geo = n.kind === 'cond' || n.kind === 'loop' ? new T.OctahedronGeometry(0.2)
        : n.kind === 'block' ? new T.BoxGeometry(0.26, 0.26, 0.26) : new T.SphereGeometry(0.16, 20, 20);
      const mesh = new T.Mesh(geo, cfgMaterial(n, false));
      mesh.position.set((p.x - cx) * k, (p.y - cy) * k, p.z);
      p.v = mesh.position;
      mesh.userData = { n, fn };
      CFG.group.add(mesh);
      CFG.nodes.push(mesh);
    });
    fns.forEach((fn) => (fn.edges || []).forEach((e) => {
      const a = fn._pos.get(e.src), b = fn._pos.get(e.dst);
      if (!a || !b) return;
      const back = e.label === 'back';
      const line = new T.Line(new T.BufferGeometry().setFromPoints([a.v, b.v]),
        new T.LineBasicMaterial({ color: new T.Color(cssColor(back ? '--cfg-back' : '--cfg-edge')) }));
      line.userData = { back };
      CFG.group.add(line);
    }));
    CFG.camera.position.set(0, 0, 7);
    CFG.builtFor = lr.run_id;
    $('cfg-list').innerHTML = CFG.nodes.map((m, i) => {
      const { n, fn } = m.userData;
      const st = n.covered === true ? 'đã chạy' : n.covered === false ? 'chưa chạy' : 'không rõ';
      return `<button type="button" class="btn btn-ghost btn-sm" data-cfg-node="${i}">${escapeHtml(fn.name)} · ${escapeHtml(KIND_VI[n.kind] || n.kind)} · dòng ${escapeHtml(n.start)} · ${st}</button>`;
    }).join('');
    cfgRender();
  }

  function cfgBindControls(box) {
    const canvas = CFG.renderer.domElement;
    const T = window.THREE;
    let drag = null;
    canvas.addEventListener('pointerdown', (e) => {
      drag = { x: e.clientX, y: e.clientY, moved: false };
      canvas.setPointerCapture(e.pointerId);
    });
    canvas.addEventListener('pointermove', (e) => {
      if (!drag) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
      CFG.group.rotation.y += dx * 0.008;
      CFG.group.rotation.x = Math.max(-1, Math.min(1, CFG.group.rotation.x + dy * 0.006));
      drag.x = e.clientX; drag.y = e.clientY;
      cfgRender();
    });
    canvas.addEventListener('pointerup', (e) => {
      if (drag && !drag.moved) {
        const rect = canvas.getBoundingClientRect();
        const ptr = new T.Vector2(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
        const rc = new T.Raycaster();
        rc.setFromCamera(ptr, CFG.camera);
        const hit = rc.intersectObjects(CFG.nodes)[0];
        cfgSelect(hit ? hit.object : null);
      }
      drag = null;
    });
    canvas.addEventListener('pointercancel', () => { drag = null; });
    // Chỉ phóng to khi giữ Ctrl/⌘ — cuộn thường vẫn cuộn trang
    box.addEventListener('wheel', (e) => {
      if (!(e.ctrlKey || e.metaKey)) return;
      e.preventDefault();
      cfgZoom(e.deltaY > 0 ? 0.5 : -0.5);
    }, { passive: false });
  }

  function cfgZoom(d) {
    if (!CFG.camera) return;
    CFG.camera.position.z = Math.max(3, Math.min(16, CFG.camera.position.z + d));
    cfgRender();
  }

  function initAdvanced() {
    $('adv-cfg').addEventListener('toggle', () => { if ($('adv-cfg').open) cfgBuild(); });
    $('cfg-zoom-in').addEventListener('click', () => cfgZoom(-0.8));
    $('cfg-zoom-out').addEventListener('click', () => cfgZoom(0.8));
    $('cfg-reset').addEventListener('click', () => {
      if (!CFG.group) return;
      CFG.group.rotation.set(0, 0, 0);
      CFG.camera.position.set(0, 0, 7);
      cfgRender();
    });
    $('cfg-list').addEventListener('click', (e) => {
      const b = e.target.closest('[data-cfg-node]');
      if (b) cfgSelect(CFG.nodes[Number(b.dataset.cfgNode)]);
    });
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
    renderCounterexample(r, V);
    renderExplain(r, V);
    renderProtocol(r);
  }

  function reveal() {
    if (Tram.state.revealed) return;
    Tram.state.revealed = true;
    renderRevealable();
    Tram.emit('reveal', { run_id: Tram.state.lastRun && Tram.state.lastRun.run_id });
    flushPending();
  }

  function clearResults() {
    Tram.state.lastRun = null;
    Tram.state.revealed = true;
    $('panel-results').hidden = true;
    $('mobile-bar').hidden = true;
    document.body.classList.remove('has-mobile-bar');
    clearSlots();
    Tram.emit('reset');
    updateChangedBadge();
  }

  function onRunDone(data, payload) {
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
    Tram.state.revealed = !(featureActive('predict') && hasComparableExpected(result));
    CHAT_HISTORY = [];
    pendingQuestions = [];
    $('chat-box').innerHTML = '';
    CFG.builtFor = null;

    const V = classify(result);
    renderVerdict(result, V);
    renderRevealable();
    renderAdvCoverage(result);
    renderAdvMetrics(result);
    renderAdvLog(result);
    renderAdvRubric(result);
    renderAdvTech(result);
    if ($('adv-cfg').open) cfgBuild();

    $('panel-results').hidden = false;
    $('mobile-bar').hidden = false;
    $('mb-cx').setAttribute('href', $('cx-card').hidden ? '#verdict' : '#cx-card');
    $('mb-cx').textContent = $('cx-card').hidden ? 'Xem kết quả' : 'Xem phản ví dụ';
    document.body.classList.add('has-mobile-bar');
    setStep((result.bugs || []).length || V.code === 'CE' ? 4 : 3);
    updateChangedBadge();

    Tram.emit('result', { result, run_id: data.run_id, source: payload.code, language: payload.language, problemKey: lastRun.problemKey });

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
          line.title = 'Code đã sửa so với lần chấm';
        }
        return;
      }
      if (t.closest('[data-goto-predict]')) {
        const slot = Tram.slot('predict');
        const target = slot && slotHasContent(slot) ? slot : $('cx-card');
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

  /* ================================================================ khởi động */

  initTheme();
  initPresent();
  initProblem();
  initEditor();
  initRun();
  initChat();
  initAdvanced();
  initSlots();
  initResultsDelegation();
  setSource(storeGet('doantn.source') === 'club' ? 'club' : 'cf');
  setStep(1);
  refreshHealth();
  loadPackages();
  setInterval(() => { if (!document.hidden && !running) refreshHealth(); }, 60000);
})();
