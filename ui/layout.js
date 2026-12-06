/* Bố cục thanh ngang hai hàng của trang chấm (06/12/2026), bật khi <html data-layout="tabs">; data-layout="scroll" là
   bố cục cuộn dọc cũ, không đổi gì. Hàng 1: Đề bài, Bài làm, Kết quả, tên đề và nút Kiểm tra; hàng 2: mục con của phần
   đang chọn. Không dựng lại nội dung: chỉ ẩn hiện các khối sẵn có theo thuộc tính data-lt trong index.html (css/layout.css);
   mục con của Kết quả là các tab #rtabs của app.js. Nạp sau app.js (cần window.Tram). */
(function () {
  'use strict';
  const Tram = window.Tram;
  if (!Tram) return;
  const $ = (id) => document.getElementById(id);
  const root = document.documentElement;
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const tabsOn = () => root.dataset.layout !== 'scroll';

  const GROUPS = [
    { g: 'de', num: '01', label: 'Đề bài', card: 'card-problem',
      subs: [['load', 'Tải đề'], ['stmt', 'Nội dung đề'], ['samples', 'Ví dụ']] },
    { g: 'code', num: '02', label: 'Bài làm', card: 'card-code', subs: [['code', 'Code'], ['opts', 'Tùy chọn nâng cao']] },
    { g: 'kq', num: '03', label: 'Kết quả', card: 'panel-results', subs: null }  // mục con = các tab #rtabs
  ];
  const S = { g: 'de', sub: { de: 'load', code: 'code' }, queued: false };

  function build() {
    const nav = document.createElement('nav');
    nav.id = 'ltabs';
    nav.className = 'ltabs';
    nav.setAttribute('aria-label', 'Các phần của trang chấm');
    nav.innerHTML = `<div class="lt-main"><div class="lt-inner">
        <div class="lt-groups" role="tablist" aria-label="Phần">${GROUPS.map((G) =>
          `<button type="button" role="tab" class="lt-tab" id="lt-${G.g}" data-g="${G.g}" aria-controls="${G.card}">` +
          `<span class="lt-num" aria-hidden="true">${G.num}</span>${G.label}` +
          '<span class="lt-done" hidden><span aria-hidden="true">✓</span><span class="visually-hidden"> (xong)</span></span>' +
          (G.g === 'kq' ? '<span class="lt-verdict" id="lt-verdict" hidden></span>' : '') + '</button>').join('')}</div>
        <p class="lt-title" id="lt-title" hidden>Chấm theo đề: <b></b></p>
        <button type="button" class="btn btn-primary lt-run" id="lt-run">Kiểm tra</button>
      </div></div>
      <div class="lt-sub" id="lt-sub-row"><div class="lt-inner" role="tablist" id="lt-sub" aria-label="Mục con"></div></div>`;
    document.querySelector('.steps-wrap').after(nav);

    const empty = document.createElement('p');
    empty.id = 'lt-empty';
    empty.className = 'panel lt-empty';
    empty.hidden = true;
    empty.textContent = 'Chưa có kết quả. Viết code ở Bài làm rồi bấm Kiểm tra.';
    $('panel-results').before(empty);

    // "Đề tóm tắt" cạnh ô code: đọc đề mà không phải chuyển phần
    const brief = document.createElement('aside');
    brief.id = 'lt-brief';
    brief.className = 'lt-brief';
    brief.dataset.lt = 'code';
    brief.setAttribute('aria-label', 'Đề tóm tắt');
    $('opts-box').before(brief);
  }

  function fillBrief() {
    const p = Tram.state.problem;
    const box = $('lt-brief');
    if (!p) {
      box.innerHTML = '<p class="muted small">Chưa có đề. <button type="button" class="btn-link" data-lt-go="de" data-lt-sub="load">Tải đề</button></p>';
      return;
    }
    const line = (id) => ($(id).hidden ? '' : $(id).textContent.trim());
    const lim = line('prob-limits');
    const con = $('prob-constraints').hidden ? '' : $('prob-constraints-text').textContent.trim();
    const rows = Array.from($('samples').rows).filter((tr) => tr.cells.length === 3).slice(0, 3)
      .map((tr) => `<tr><td><pre>${esc(tr.cells[1].textContent)}</pre></td><td><pre>${esc(tr.cells[2].textContent)}</pre></td></tr>`).join('');
    box.innerHTML = `<h3 class="sub-title">Đề tóm tắt</h3><p class="lt-brief-title">${esc(p.title || '')}</p>` +
      (lim ? `<p class="hint">${esc(lim)}</p>` : '') + (con ? `<p class="hint">${esc(con)}</p>` : '') +
      (rows ? `<div class="table-scroll"><table class="table lt-io"><thead><tr><th scope="col">Input</th><th scope="col">Output</th></tr></thead><tbody>${rows}</tbody></table></div>` : '') +
      '<button type="button" class="btn-link" data-lt-go="de" data-lt-sub="stmt">Xem đề đầy đủ</button>';
  }

  function subItems() {
    if (S.g === 'kq') {
      if ($('panel-results').hidden) return [];
      return Array.from(document.querySelectorAll('#rtabs [data-tab]')).filter((b) => !b.hidden)
        .map((b) => ({ k: b.dataset.tab, label: b.textContent, sel: b.getAttribute('aria-selected') === 'true' }));
    }
    const noProblem = !Tram.state.problem;
    return GROUPS.find((G) => G.g === S.g).subs
      .filter(([k]) => k !== 'opts' || !$('opts-box').hidden)  // sinh viên không có Tùy chọn nâng cao (app.js canTune)
      .map(([k, label]) => ({ k, label, sel: S.sub[S.g] === k, off: noProblem && (k === 'stmt' || k === 'samples') }));
  }

  function renderSub() {
    const items = subItems();
    const html = items.map((it) => `<button type="button" role="tab" data-sub="${it.k}" aria-selected="${it.sel}"` +
      ` tabindex="${it.sel ? 0 : -1}"${it.off ? ' disabled' : ''}>${esc(it.label)}</button>`).join('');
    const box = $('lt-sub');
    if (box.innerHTML !== html) box.innerHTML = html;  // không vẽ lại khi không đổi: giữ tiêu điểm bàn phím
    $('lt-sub-row').hidden = !items.length;
  }

  function status() {
    const p = Tram.state.problem;
    const results = !$('panel-results').hidden;
    document.querySelectorAll('#ltabs .lt-tab').forEach((b) => {
      const sel = b.dataset.g === S.g;
      b.setAttribute('aria-selected', String(sel));
      b.tabIndex = sel ? 0 : -1;
    });
    $('lt-de').querySelector('.lt-done').hidden = !p;
    $('lt-code').querySelector('.lt-done').hidden = !Tram.state.lastRun;
    const v = $('lt-verdict');
    const copy = $('verdict-badge').cloneNode(true);  // bỏ phần chữ chỉ cho trình đọc màn hình ("(giải thích)" của Thuật ngữ)
    copy.querySelectorAll('.visually-hidden').forEach((e) => e.remove());
    const badge = copy.textContent.trim();
    v.hidden = !results || !badge;
    v.textContent = badge;
    v.dataset.tone = $('verdict').dataset.tone || '';
    const t = $('lt-title');
    t.hidden = !p;
    t.querySelector('b').textContent = p ? p.title || '' : '';
    const busy = !$('run-busy').hidden;
    const run = $('lt-run');
    run.disabled = busy;
    run.textContent = busy ? 'Đang chấm…' : 'Kiểm tra';
    $('lt-empty').hidden = !(S.g === 'kq' && !results);
  }

  function apply() {
    if (S.sub.code === 'opts' && $('opts-box').hidden) S.sub.code = 'code';
    root.dataset.ltg = S.g;
    root.dataset.lts = S.g === 'kq' ? '' : S.sub[S.g];
    document.querySelectorAll('[data-lt]').forEach((el) => {
      el.classList.toggle('lt-cur', el.dataset.lt === S.sub.de || el.dataset.lt === S.sub.code);
    });
    if (S.g === 'code' && S.sub.code === 'code') fillBrief();
    if (S.g === 'code' && S.sub.code === 'opts') $('opts-box').open = true;
    status();
    renderSub();
  }

  /** Chuyển sang phần g, mục con sub (Kết quả: tên tab trong #rtabs). */
  function go(g, sub) {
    S.g = g;
    if (sub && g !== 'kq') S.sub[g] = sub;
    if (sub && g === 'kq') {
      const b = document.querySelector(`#rtabs [data-tab="${sub}"]`);
      if (b && !b.hidden) b.click();
    }
    apply();
  }

  /** Mở phần và mục con chứa el (lệnh cuộn tới một khối, link "#card-code"…) trước khi cuộn tới nó. */
  function reveal(el) {
    if (!tabsOn() || !el || !el.closest) return;
    const g = el.closest('#card-problem') ? 'de' : el.closest('#card-code') ? 'code' : el.closest('#panel-results') ? 'kq' : null;
    if (!g) return;
    const marked = el.closest('[data-lt]');
    const sub = marked ? marked.dataset.lt : g === 'code' && el.id === 'card-code' ? 'code' : null;
    if (g !== S.g || (sub && sub !== S.sub[g])) go(g, sub);
  }

  function arrows(bar, sel, pick) {
    bar.addEventListener('keydown', (e) => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
      const btns = Array.from(bar.querySelectorAll(`${sel}:not([disabled])`));
      const i = btns.indexOf(document.activeElement);
      if (i < 0) return;
      e.preventDefault();
      const j = e.key === 'Home' ? 0 : e.key === 'End' ? btns.length - 1 : (i + (e.key === 'ArrowRight' ? 1 : -1) + btns.length) % btns.length;
      pick(btns[j]);
      const again = bar.querySelector(`${sel}[aria-selected="true"]`);
      if (again) again.focus();
    });
  }

  function refreshSoon() {
    if (S.queued) return;
    S.queued = true;
    requestAnimationFrame(() => { S.queued = false; status(); renderSub(); });
  }

  function init() {
    build();
    $('ltabs').querySelector('.lt-groups').addEventListener('click', (e) => {
      const b = e.target.closest('[data-g]');
      if (b) go(b.dataset.g);
    });
    $('lt-sub').addEventListener('click', (e) => {
      const b = e.target.closest('[data-sub]');
      if (b && !b.disabled) go(S.g, b.dataset.sub);
    });
    arrows($('ltabs').querySelector('.lt-groups'), '[data-g]', (b) => go(b.dataset.g));
    arrows($('lt-sub'), '[data-sub]', (b) => go(S.g, b.dataset.sub));
    // nút Kiểm tra luôn thấy: chuyển sang Bài làm (tiến độ chấm nằm ở đó) rồi bấm nút Kiểm tra của app.js
    $('lt-run').addEventListener('click', () => {
      if (S.g !== 'code') go('code', 'code');
      $('btn-run').click();
    });
    document.addEventListener('click', (e) => {
      const b = e.target.closest('[data-lt-go]');
      if (b) go(b.dataset.ltGo, b.dataset.ltSub);
    });
    // link nội bộ (#card-code, #cx-card…) và các lệnh scrollIntoView của app.js, welcome.js, features: mở đúng phần trước
    document.addEventListener('click', (e) => {
      const a = e.target.closest('a[href^="#"]');
      if (a && a.getAttribute('href').length > 1) reveal(document.getElementById(a.getAttribute('href').slice(1)));
    }, true);
    const scroll = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = function (...args) {
      reveal(this);
      return scroll.apply(this, args);
    };
    // focus() bằng code cũng vậy: nút "Sửa" ràng buộc đặt con trỏ vào ô ràng buộc ở mục Tùy chọn nâng cao đang ẩn
    const focus = HTMLElement.prototype.focus;
    HTMLElement.prototype.focus = function (...args) {
      reveal(this);
      return focus.apply(this, args);
    };
    Tram.on('problem', () => { S.sub.de = 'stmt'; go('code', 'code'); });  // quay lại Đề bài thì thấy nội dung đề
    Tram.on('result', () => go('kq'));
    Tram.on('reset', refreshSoon);
    const mo = new MutationObserver(refreshSoon);
    mo.observe($('rtabs'), { attributes: true, attributeFilter: ['hidden', 'aria-selected'], subtree: true });
    mo.observe($('panel-results'), { attributes: true, attributeFilter: ['hidden'] });
    mo.observe($('run-busy'), { attributes: true, attributeFilter: ['hidden'] });
    new MutationObserver(apply).observe($('opts-box'), { attributes: true, attributeFilter: ['hidden'] });
    mo.observe($('verdict-badge'), { childList: true, subtree: true, characterData: true });
    document.addEventListener('doantn:layout', apply);
    if (Tram.state.problem) S.g = Tram.state.lastRun ? 'kq' : 'code';
    apply();
  }

  init();
  window.TramLayout = { go, state: S };
})();
