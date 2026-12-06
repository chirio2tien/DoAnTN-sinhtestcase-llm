/* Hộp thoại, danh sách chọn và ô ngày tự vẽ (06/12/2026), thay cho đồ của trình duyệt: hộp "svtdmu.id.vn says"
   (alert/confirm/prompt), danh sách xổ xuống của <select> và ô ngày mm/dd/yyyy của <input type="date">. Dùng chung cho
   trang chấm và trang Quản lý; nạp trước app.js, admin.js.

   <select> và <input type="date"> gốc vẫn nằm trong trang (ẩn, giữ id, giá trị và sự kiện change): code cũ đọc ghi
   .value như trước, thành phần tự vẽ đặt ngay sau thẻ gốc và đồng bộ hai chiều. Thẻ thêm sau bằng JS cũng tự được thay
   (MutationObserver). Thẻ có data-native thì để nguyên. Phần tự vẽ không chép class của thẻ gốc (để
   querySelector('.cp-due') vẫn trả thẻ gốc); CSS theo chỗ đặt dùng ".cp-due + .ui-date". */
(function () {
  'use strict';

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const icon = (name) => (window.DoanIcon ? window.DoanIcon(name) : '');
  let uid = 0;
  const nextId = (p) => `${p}-${++uid}`;

  /* ================================================================ hộp thoại */

  /** Hộp thoại trong trang. input: {value, label, maxlength} → trả chuỗi (null nếu Hủy); alert → undefined;
   *  còn lại → true/false. danger: nút đồng ý màu đỏ, tiêu điểm đặt sẵn ở nút Hủy. */
  function dialog({ title = '', text = '', ok = 'OK', cancel = 'Hủy', danger = false, input = null, alert = false } = {}) {
    const back = document.activeElement;
    const dlg = document.createElement('dialog');
    if (typeof dlg.showModal !== 'function') {  // trình duyệt quá cũ: dùng hộp của trình duyệt
      const msg = title && text ? `${title}\n\n${text}` : title || text;
      if (alert) { window.alert(msg); return Promise.resolve(); }
      return Promise.resolve(input ? window.prompt(msg, input.value || '') : window.confirm(msg));
    }
    const tid = nextId('ui-dlg-title');
    dlg.className = 'dialog ui-dialog';
    dlg.setAttribute('aria-labelledby', tid);
    dlg.innerHTML = `<form method="dialog" novalidate>
        <h2 class="dialog-title" id="${tid}"></h2>
        <p class="ui-dialog-text"></p>
        ${input ? `<label class="visually-hidden" for="${tid}-in"></label><input type="text" id="${tid}-in" class="ui-dialog-input" spellcheck="false">` : ''}
        <div class="dialog-actions">
          ${alert ? '' : '<button type="submit" value="cancel" class="btn btn-ghost ui-dialog-cancel"></button>'}
          <button type="submit" value="ok" class="btn ${danger ? 'btn-danger' : 'btn-primary'} ui-dialog-ok"></button>
        </div></form>`;
    const q = (s) => dlg.querySelector(s);
    q('.dialog-title').textContent = title;
    q('.dialog-title').hidden = !title;
    q('.ui-dialog-text').textContent = text;
    q('.ui-dialog-text').hidden = !text;
    q('.ui-dialog-ok').textContent = alert ? (ok === 'OK' ? 'Đã hiểu' : ok) : ok;
    if (!alert) q('.ui-dialog-cancel').textContent = cancel;
    const field = q('.ui-dialog-input');
    if (field) {
      field.value = input.value || '';
      if (input.maxlength) field.maxLength = input.maxlength;
      q('label').textContent = input.label || title;
      // Enter trong ô nhập là đồng ý (nộp form ngầm định sẽ lấy nút đầu tiên là Hủy)
      field.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); dlg.close('ok'); } });
    }
    (back && back.closest && back.closest('dialog[open]') || document.body).appendChild(dlg);
    return new Promise((resolve) => {
      dlg.addEventListener('close', () => {
        const yes = dlg.returnValue === 'ok';
        const value = field ? field.value : null;
        dlg.remove();
        if (back && back.isConnected && typeof back.focus === 'function') back.focus({ preventScroll: true });
        resolve(alert ? undefined : input ? (yes ? value : null) : yes);
      }, { once: true });
      dlg.showModal();
      if (field) { field.focus(); field.select(); } else (danger ? q('.ui-dialog-cancel') : q('.ui-dialog-ok')).focus();
    });
  }

  const confirmBox = (text, opts = {}) => dialog({ title: opts.title || 'Xác nhận', text, ok: opts.ok || 'Đồng ý',
    cancel: opts.cancel || 'Hủy', danger: !!opts.danger });
  const promptBox = (title, value = '', opts = {}) => dialog({ title, text: opts.text || '', ok: opts.ok || 'Lưu',
    cancel: opts.cancel || 'Hủy', input: { value, label: title, maxlength: opts.maxlength } });
  const alertBox = (text, opts = {}) => dialog({ title: opts.title || 'Không làm được', text, ok: opts.ok || 'OK', alert: true });

  /* ================================================================ lớp nổi dùng chung (danh sách, lịch) */

  const POP = { el: null, owner: null, onKey: null };

  function closePop(refocus) {
    if (!POP.el) return;
    const owner = POP.owner;
    POP.el.remove();
    POP.el = null;
    POP.owner = null;
    POP.onKey = null;
    if (owner) {
      owner.trigger.setAttribute('aria-expanded', 'false');
      if (refocus) owner.focusTarget.focus({ preventScroll: true });
    }
  }

  function placePop() {
    if (!POP.el) return;
    const r = POP.owner.anchor.getBoundingClientRect();
    const pop = POP.el;
    pop.style.minWidth = `${Math.round(r.width)}px`;
    const h = pop.offsetHeight;
    const w = pop.offsetWidth;
    const below = window.innerHeight - r.bottom - 8;
    const top = below >= h || below >= r.top ? r.bottom + 4 : Math.max(8, r.top - h - 4);
    pop.style.top = `${Math.round(top)}px`;
    pop.style.left = `${Math.round(Math.max(8, Math.min(r.left, window.innerWidth - w - 8)))}px`;
  }

  function openPop(owner, el) {
    closePop(false);
    POP.el = el;
    POP.owner = owner;
    el.classList.add('ui-pop');
    // trong hộp thoại đang mở (lớp trên cùng) thì lớp nổi phải nằm trong hộp đó mới bấm được
    (owner.trigger.closest('dialog[open]') || document.body).appendChild(el);
    owner.trigger.setAttribute('aria-expanded', 'true');
    placePop();
  }

  document.addEventListener('pointerdown', (e) => {
    if (POP.el && !POP.el.contains(e.target) && !POP.owner.wrap.contains(e.target)) closePop(false);
  }, true);
  window.addEventListener('scroll', (e) => { if (POP.el && !POP.el.contains(e.target)) placePop(); }, true);
  window.addEventListener('resize', () => closePop(false));

  /* ================================================================ danh sách chọn */

  function fire(el, type) { el.dispatchEvent(new Event(type, { bubbles: true })); }

  function enhanceSelect(sel) {
    if (sel._ui || sel.multiple || sel.hasAttribute('data-native') || Number(sel.size) > 1) return;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'ui-select';
    btn.setAttribute('aria-haspopup', 'listbox');
    btn.setAttribute('aria-expanded', 'false');
    btn.innerHTML = `<span class="ui-select-text"></span>${icon('chevron-down')}`;
    const ui = { trigger: btn, anchor: btn, wrap: btn, focusTarget: btn, sync };
    sel._ui = ui;
    sel.classList.add('ui-native');
    sel.tabIndex = -1;
    sel.setAttribute('aria-hidden', 'true');
    sel.after(btn);
    // nhãn: <label for=id> và aria-label của thẻ gốc chuyển sang nút
    const label = sel.id && document.querySelector(`label[for="${CSS.escape(sel.id)}"]`);
    if (label) {
      label.id = label.id || nextId('ui-lbl');
      btn.setAttribute('aria-labelledby', `${label.id} ${nextId('ui-val')}`);
      btn.querySelector('.ui-select-text').id = btn.getAttribute('aria-labelledby').split(' ')[1];
      label.addEventListener('click', (e) => { e.preventDefault(); btn.focus(); });
    } else if (sel.getAttribute('aria-label') || sel.title) {
      btn.setAttribute('aria-label', sel.getAttribute('aria-label') || sel.title);
    } else if (sel.closest('label')) {  // <label>Lớp <select></label>: tên nút = chữ của nhãn
      const copy = sel.closest('label').cloneNode(true);
      copy.querySelectorAll('select, button').forEach((n) => n.remove());
      const name = copy.textContent.trim();
      if (name) btn.setAttribute('aria-label', name);
    }
    if (sel.title) btn.title = sel.title;

    function sync() {
      const opt = sel.options[sel.selectedIndex];
      btn.querySelector('.ui-select-text').textContent = opt ? opt.textContent : '';
      btn.disabled = sel.disabled;
      btn.hidden = sel.hidden;
      if (POP.owner === ui) renderList();
    }

    let active = -1;
    function items() { return Array.from(sel.options); }
    function renderList() {
      const pop = POP.el;
      const list = items();
      pop.innerHTML = list.map((o, i) => {
        const group = o.parentElement && o.parentElement.tagName === 'OPTGROUP' && o === o.parentElement.querySelector('option')
          ? `<li class="ui-opt-group" role="presentation">${esc(o.parentElement.label)}</li>` : '';
        return `${group}<li role="option" id="${pop.id}-${i}" data-i="${i}" class="ui-opt${i === active ? ' is-active' : ''}"` +
          ` aria-selected="${i === sel.selectedIndex}"${o.disabled ? ' aria-disabled="true"' : ''}>` +
          `<span class="ui-opt-check" aria-hidden="true">${i === sel.selectedIndex ? icon('check') : ''}</span>${esc(o.textContent)}</li>`;
      }).join('');
      pop.setAttribute('aria-activedescendant', active >= 0 ? `${pop.id}-${active}` : '');
      const cur = pop.querySelector('.is-active');
      if (cur) cur.scrollIntoView({ block: 'nearest' });
    }
    function move(to) {
      const list = items();
      if (!list.length) return;
      let i = Math.max(0, Math.min(list.length - 1, to));
      const step = to < active ? -1 : 1;
      while (list[i] && list[i].disabled) i += step;
      if (!list[i]) return;
      active = i;
      renderList();
    }
    function choose(i) {
      const o = items()[i];
      if (!o || o.disabled) return;
      const changed = sel.selectedIndex !== i;
      sel.selectedIndex = i;
      closePop(true);
      if (changed) { fire(sel, 'input'); fire(sel, 'change'); }
    }
    let typed = '';
    let typedAt = 0;
    function typeAhead(ch, from) {
      const now = Date.now();
      typed = now - typedAt > 700 ? ch : typed + ch;
      typedAt = now;
      const list = items();
      const norm = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
      for (let k = 1; k <= list.length; k++) {
        const i = (from + (typed.length > 1 ? 0 : 1) * k + (typed.length > 1 ? k - 1 : 0)) % list.length;
        if (!list[i].disabled && norm(list[i].textContent.trim()).startsWith(norm(typed))) return i;
      }
      return -1;
    }
    function open() {
      if (btn.disabled) return;
      const pop = document.createElement('ul');
      pop.id = nextId('ui-list');
      pop.className = 'ui-list';
      pop.setAttribute('role', 'listbox');
      pop.tabIndex = -1;
      if (btn.getAttribute('aria-labelledby')) pop.setAttribute('aria-labelledby', btn.getAttribute('aria-labelledby').split(' ')[0]);
      active = sel.selectedIndex;
      openPop(ui, pop);
      renderList();
      placePop();
      pop.focus({ preventScroll: true });
      pop.addEventListener('click', (e) => {
        const li = e.target.closest('[data-i]');
        if (li) choose(Number(li.dataset.i));
      });
      pop.addEventListener('pointermove', (e) => {
        const li = e.target.closest('[data-i]');
        if (li && Number(li.dataset.i) !== active && li.getAttribute('aria-disabled') !== 'true') { active = Number(li.dataset.i); renderList(); }
      });
      pop.addEventListener('keydown', (e) => {
        const n = items().length;
        if (e.key === 'ArrowDown') move(active + 1);
        else if (e.key === 'ArrowUp') move(active - 1);
        else if (e.key === 'Home') move(0);
        else if (e.key === 'End') move(n - 1);
        else if (e.key === 'PageDown') move(active + 8);
        else if (e.key === 'PageUp') move(active - 8);
        else if (e.key === 'Enter' || e.key === ' ') choose(active);
        else if (e.key === 'Escape') closePop(true);
        else if (e.key === 'Tab') { closePop(true); return; }
        else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
          const i = typeAhead(e.key, active);
          if (i >= 0) { active = i; renderList(); }
        } else return;
        e.preventDefault();
        e.stopPropagation();
      });
    }
    btn.addEventListener('click', () => { if (POP.owner === ui) closePop(true); else open(); });
    btn.addEventListener('keydown', (e) => {
      if (['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(e.key) || (e.altKey && e.key === 'ArrowDown')) {
        e.preventDefault();
        open();
      } else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {  // gõ chữ: chọn luôn như <select>
        const i = typeAhead(e.key, sel.selectedIndex);
        if (i >= 0 && i !== sel.selectedIndex) { sel.selectedIndex = i; fire(sel, 'input'); fire(sel, 'change'); }
      }
    });
    sel.addEventListener('change', sync);
    sel.addEventListener('input', sync);
    sel.addEventListener('focus', () => btn.focus());
    new MutationObserver(sync).observe(sel, { childList: true, subtree: true, characterData: true, attributes: true,
      attributeFilter: ['disabled', 'hidden', 'selected', 'label'] });
    sync();
  }

  /* ================================================================ ô ngày */

  const MONTHS = ['Tháng 1', 'Tháng 2', 'Tháng 3', 'Tháng 4', 'Tháng 5', 'Tháng 6', 'Tháng 7', 'Tháng 8', 'Tháng 9',
    'Tháng 10', 'Tháng 11', 'Tháng 12'];
  const DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
  const pad = (n) => String(n).padStart(2, '0');
  const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const fromIso = (s) => {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || '');
    return m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : null;
  };
  const show = (s) => { const d = fromIso(s); return d ? `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}` : ''; };
  /** "7/5/2030", "07-05-2030", "7.5.30" → "2030-05-07"; sai → null. */
  function parse(text) {
    const m = /^\s*(\d{1,2})[/.\-\s](\d{1,2})[/.\-\s](\d{2}|\d{4})\s*$/.exec(text || '');
    if (!m) return null;
    const y = m[3].length === 2 ? 2000 + Number(m[3]) : Number(m[3]);
    const d = new Date(y, Number(m[2]) - 1, Number(m[1]));
    return d.getDate() === Number(m[1]) && d.getMonth() === Number(m[2]) - 1 ? iso(d) : null;
  }

  function enhanceDate(inp) {
    if (inp._ui || inp.hasAttribute('data-native')) return;
    const wrap = document.createElement('span');
    wrap.className = 'ui-date';
    wrap.innerHTML = '<input type="text" class="ui-date-text" inputmode="numeric" autocomplete="off" spellcheck="false"' +
      ' placeholder="dd/mm/yyyy" maxlength="10">' +
      `<button type="button" class="ui-date-btn" aria-haspopup="dialog" aria-expanded="false" aria-label="Mở lịch">${icon('calendar')}</button>`;
    const text = wrap.querySelector('.ui-date-text');
    const btn = wrap.querySelector('.ui-date-btn');
    const ui = { trigger: btn, anchor: wrap, wrap, focusTarget: text, sync };
    inp._ui = ui;
    inp.classList.add('ui-native');
    inp.tabIndex = -1;
    inp.setAttribute('aria-hidden', 'true');
    inp.after(wrap);
    if (inp.title) { text.title = inp.title; wrap.title = inp.title; }
    const label = inp.id && document.querySelector(`label[for="${CSS.escape(inp.id)}"]`);
    if (label) {
      text.id = nextId('ui-date');
      label.htmlFor = text.id;  // bấm nhãn vào ô chữ
    } else if (inp.getAttribute('aria-label') || inp.title) {
      text.setAttribute('aria-label', inp.getAttribute('aria-label') || inp.title);
    }

    function sync() {
      if (document.activeElement !== text) text.value = show(inp.value);
      text.disabled = btn.disabled = inp.disabled;
      wrap.hidden = inp.hidden;
      wrap.classList.toggle('is-bad', false);
      if (POP.owner === ui) renderCal();
    }
    function set(value) {
      if (inp.value === value) { sync(); return; }
      inp.value = value;
      text.value = show(value);
      fire(inp, 'input');
      fire(inp, 'change');
    }
    text.addEventListener('change', () => {
      const t = text.value.trim();
      if (!t) { set(''); return; }
      const v = parse(t);
      if (v) set(v); else { wrap.classList.add('is-bad'); text.setAttribute('aria-invalid', 'true'); }
    });
    text.addEventListener('input', () => { wrap.classList.remove('is-bad'); text.removeAttribute('aria-invalid'); });
    text.addEventListener('blur', () => { if (!wrap.classList.contains('is-bad')) text.value = show(inp.value); });
    text.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown' || (e.altKey && e.key === 'ArrowDown')) { e.preventDefault(); open(); }
      if (e.key === 'Enter') text.dispatchEvent(new Event('change'));
    });

    let view = null;   // tháng đang xem (ngày 1)
    let focus = null;  // ngày đang trỏ bằng bàn phím
    function renderCal() {
      const pop = POP.el;
      const sel = fromIso(inp.value);
      const today = iso(new Date());
      const first = new Date(view.getFullYear(), view.getMonth(), 1);
      const start = new Date(first);
      start.setDate(1 - ((first.getDay() + 6) % 7));  // tuần bắt đầu từ thứ Hai
      const min = fromIso(inp.min);
      const max = fromIso(inp.max);
      let cells = '';
      for (let k = 0; k < 42; k++) {
        const d = new Date(start);
        d.setDate(start.getDate() + k);
        const v = iso(d);
        const off = (min && d < min) || (max && d > max);
        const cls = ['ui-day', d.getMonth() !== view.getMonth() ? 'is-out' : '', v === today ? 'is-today' : '',
          focus && v === iso(focus) ? 'is-active' : ''].filter(Boolean).join(' ');
        cells += `${k % 7 === 0 ? '<tr>' : ''}<td><button type="button" class="${cls}" data-d="${v}" tabindex="-1"` +
          ` aria-pressed="${!!sel && v === iso(sel)}"${off ? ' disabled' : ''} aria-label="${d.getDate()} ${MONTHS[d.getMonth()].toLowerCase()} ${d.getFullYear()}">` +
          `${d.getDate()}</button></td>${k % 7 === 6 ? '</tr>' : ''}`;
      }
      pop.innerHTML = `<div class="ui-cal-head">
          <button type="button" class="ui-cal-nav" data-m="-1" aria-label="Tháng trước">${icon('arrow-left')}</button>
          <span class="ui-cal-title" aria-live="polite">${MONTHS[view.getMonth()]}, ${view.getFullYear()}</span>
          <button type="button" class="ui-cal-nav" data-m="1" aria-label="Tháng sau">${icon('arrow-right')}</button></div>
        <table class="ui-cal-grid" role="grid"><thead><tr>${DAYS.map((d) => `<th scope="col">${d}</th>`).join('')}</tr></thead>
          <tbody>${cells}</tbody></table>
        <div class="ui-cal-foot"><button type="button" class="btn btn-ghost btn-sm" data-today>Hôm nay</button>
          <button type="button" class="btn btn-ghost btn-sm" data-clear>Xóa</button></div>`;
      const act = pop.querySelector('.ui-day.is-active');
      if (act) act.focus({ preventScroll: true });
    }
    function shiftFocus(days) {
      focus = new Date(focus);
      focus.setDate(focus.getDate() + days);
      view = new Date(focus.getFullYear(), focus.getMonth(), 1);
      renderCal();
    }
    function open() {
      if (inp.disabled) return;
      const pop = document.createElement('div');
      pop.className = 'ui-cal';
      pop.setAttribute('role', 'dialog');
      pop.setAttribute('aria-label', 'Chọn ngày');
      focus = fromIso(inp.value) || new Date();
      view = new Date(focus.getFullYear(), focus.getMonth(), 1);
      openPop(ui, pop);
      renderCal();
      placePop();
      pop.addEventListener('click', (e) => {
        const day = e.target.closest('[data-d]');
        const nav = e.target.closest('[data-m]');
        if (day && !day.disabled) { set(day.dataset.d); closePop(true); }
        else if (nav) { view = new Date(view.getFullYear(), view.getMonth() + Number(nav.dataset.m), 1); focus = new Date(view); renderCal(); }
        else if (e.target.closest('[data-today]')) { set(iso(new Date())); closePop(true); }
        else if (e.target.closest('[data-clear]')) { set(''); closePop(true); }
      });
      pop.addEventListener('keydown', (e) => {
        const onDay = e.target.closest && e.target.closest('[data-d]');
        if (e.key === 'Escape') closePop(true);
        else if (onDay && e.key === 'ArrowLeft') shiftFocus(-1);
        else if (onDay && e.key === 'ArrowRight') shiftFocus(1);
        else if (onDay && e.key === 'ArrowUp') shiftFocus(-7);
        else if (onDay && e.key === 'ArrowDown') shiftFocus(7);
        else if (onDay && (e.key === 'PageUp' || e.key === 'PageDown')) {
          focus = new Date(focus.getFullYear(), focus.getMonth() + (e.key === 'PageUp' ? -1 : 1), Math.min(focus.getDate(), 28));
          view = new Date(focus.getFullYear(), focus.getMonth(), 1);
          renderCal();
        } else return;
        e.preventDefault();
        e.stopPropagation();
      });
    }
    btn.addEventListener('click', () => { if (POP.owner === ui) closePop(true); else open(); });
    text.addEventListener('click', () => { if (POP.owner !== ui) open(); });
    inp.addEventListener('change', sync);
    inp.addEventListener('input', sync);
    inp.addEventListener('focus', () => text.focus());
    new MutationObserver(sync).observe(inp, { attributes: true, attributeFilter: ['disabled', 'hidden', 'min', 'max', 'value'] });
    sync();
  }

  /* ================================================================ gán .value bằng code: cập nhật phần tự vẽ */

  for (const [proto, props] of [[HTMLSelectElement.prototype, ['value', 'selectedIndex']], [HTMLInputElement.prototype, ['value']]]) {
    for (const prop of props) {
      const d = Object.getOwnPropertyDescriptor(proto, prop);
      Object.defineProperty(proto, prop, {
        configurable: true, enumerable: d.enumerable, get() { return d.get.call(this); },
        set(v) { d.set.call(this, v); if (this._ui) this._ui.sync(); }
      });
    }
  }

  function enhance(root) {
    if (!root || !root.querySelectorAll) return;
    if (root.matches && root.matches('select')) enhanceSelect(root);
    if (root.matches && root.matches('input[type="date"]')) enhanceDate(root);
    root.querySelectorAll('select').forEach(enhanceSelect);
    root.querySelectorAll('input[type="date"]').forEach(enhanceDate);
  }

  function start() {
    enhance(document.body);
    new MutationObserver((ms) => {
      for (const m of ms) m.addedNodes.forEach((n) => { if (n.nodeType === 1 && !n.classList.contains('ui-pop')) enhance(n); });
    }).observe(document.body, { childList: true, subtree: true });
  }
  if (document.body) start(); else document.addEventListener('DOMContentLoaded', start);

  window.DoanUI = { dialog, confirm: confirmBox, prompt: promptBox, alert: alertBox, enhance, closePop };
})();
