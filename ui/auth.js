/* Đăng nhập bằng email TDMU (dùng chung cho index.html và admin.html).
   Máy chủ bật đăng nhập (DOANTN_AUTH, mặc định bật) mà chưa có phiên → khung nhỏ che trang, chỉ nhận
   @student.tdmu.edu.vn và @tdmu.edu.vn. Đăng nhập xong tải lại trang để mọi phần lấy dữ liệu bằng phiên mới. */
(function () {
  'use strict';

  const DOMAINS = ['student.tdmu.edu.vn', 'tdmu.edu.vn'];
  const ROLE_VI = { student: 'Sinh viên', staff: 'Giảng viên', admin: 'Quản trị' };
  const state = { auth: false, user: null, ready: null };

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  async function post(path, body) {
    const res = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.ok === false) throw new Error(data.error || `Lỗi HTTP ${res.status}`);
    return data;
  }

  const when = (ts) => (ts ? new Date(ts * 1000).toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' }) : '—');
  const toneOf = (v) => (v === 'AC' ? 'success' : ['CE', 'JE', 'AC?', ''].includes(v || '') ? 'warning' : 'danger');

  /* Dòng bảng bài nộp (trang chấm: của mình; trang quản lý: mọi người). Danh sách mới nhất trước; ▲/▼ = số test qua
     tăng/giảm so với lần nộp trước cùng đề của cùng người. */
  function subRows(list, { email = false, action = 'Mở' } = {}) {
    return list.map((s, i) => {
      const prev = list.slice(i + 1).find((p) => p.problem === s.problem && p.email === s.email);
      const d = prev && s.total && prev.total === s.total ? s.passed - prev.passed : 0;
      const trend = d > 0 ? `<span class="trend tone-success" title="So với lần trước">▲${d}</span>`
        : d < 0 ? `<span class="trend tone-danger" title="So với lần trước">▼${-d}</span>` : '';
      return `<tr data-sid="${s.id}"><td>${when(s.ts)}</td>${email ? `<td>${esc(s.email)}</td>` : ''}<td>${esc(s.problem)}</td>
        <td><span class="sub-verdict tone-${toneOf(s.verdict)}">${esc(s.verdict || '?')}</span>${s.total ? ` ${s.passed}/${s.total}` : ''} ${trend}</td>
        <td class="num">${s.score ?? '—'}</td><td><button type="button" class="btn btn-ghost btn-sm sub-open">${esc(action)}</button></td></tr>`;
    }).join('');
  }

  function domainOk(email) {
    const m = /^[^@\s]+@([^@\s]+)$/.exec(String(email || '').trim().toLowerCase());
    return !!m && DOMAINS.includes(m[1]);
  }

  function dialog() {
    let dlg = document.getElementById('dlg-auth');
    if (dlg) return dlg;
    dlg = document.createElement('dialog');
    dlg.id = 'dlg-auth';
    dlg.className = 'dialog auth-dialog';
    dlg.setAttribute('aria-labelledby', 'auth-title');
    dlg.innerHTML = `
      <form id="auth-form" novalidate>
        <div class="auth-brand"><img src="assets/logo-clb-sang-tao-so.png" alt="" width="56" height="40" class="logo-light">
          <img src="assets/logo-clb-sang-tao-so-dark.png" alt="" width="56" height="40" class="logo-dark">
          <div><h2 id="auth-title" class="dialog-title">Trạm kiểm thử thuật toán</h2><p class="muted small">CLB Sáng tạo số · TDMU</p></div></div>
        <div class="segmented auth-mode" role="tablist" aria-label="Đăng nhập hoặc đăng ký">
          <button type="button" role="tab" data-mode="login" aria-selected="true">Đăng nhập</button>
          <button type="button" role="tab" data-mode="register" aria-selected="false">Đăng ký</button>
        </div>
        <div class="field" id="auth-name-field" hidden>
          <label for="auth-name">Họ tên</label>
          <input id="auth-name" type="text" autocomplete="name" maxlength="80">
        </div>
        <div class="field">
          <label for="auth-email">Email TDMU</label>
          <input id="auth-email" type="email" autocomplete="username" required placeholder="mssv@student.tdmu.edu.vn" spellcheck="false">
        </div>
        <div class="field">
          <label for="auth-password">Mật khẩu</label>
          <input id="auth-password" type="password" autocomplete="current-password" required minlength="8">
        </div>
        <p id="auth-error" class="callout callout-danger small" role="alert" hidden></p>
        <button type="submit" id="auth-submit" class="btn btn-primary auth-submit">Đăng nhập</button>
        <p class="hint">Chỉ nhận email <code>@student.tdmu.edu.vn</code> (sinh viên) hoặc <code>@tdmu.edu.vn</code> (giảng viên).</p>
      </form>`;
    document.body.appendChild(dlg);
    let mode = 'login';
    const setMode = (m) => {
      mode = m;
      dlg.querySelectorAll('[data-mode]').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.mode === m)));
      dlg.querySelector('#auth-name-field').hidden = m !== 'register';
      dlg.querySelector('#auth-submit').textContent = m === 'register' ? 'Tạo tài khoản' : 'Đăng nhập';
      dlg.querySelector('#auth-password').autocomplete = m === 'register' ? 'new-password' : 'current-password';
      dlg.querySelector('#auth-error').hidden = true;
    };
    dlg.querySelectorAll('[data-mode]').forEach((b) => b.addEventListener('click', () => setMode(b.dataset.mode)));
    dlg.addEventListener('cancel', (e) => e.preventDefault()); // chưa đăng nhập thì không đóng được
    dlg.querySelector('#auth-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const err = dlg.querySelector('#auth-error');
      const email = dlg.querySelector('#auth-email').value.trim();
      const password = dlg.querySelector('#auth-password').value;
      const fail = (msg) => { err.textContent = msg; err.hidden = false; };
      if (!domainOk(email)) return fail('Chỉ nhận email @student.tdmu.edu.vn hoặc @tdmu.edu.vn');
      if (password.length < 8) return fail('Mật khẩu tối thiểu 8 ký tự');
      const btn = dlg.querySelector('#auth-submit');
      btn.disabled = true;
      try {
        await post(`/api/auth/${mode}`, { email, password, name: dlg.querySelector('#auth-name').value });
        window.location.reload();
      } catch (ex) {
        fail(ex.message);
        btn.disabled = false;
      }
    });
    return dlg;
  }

  function show() {
    const dlg = dialog();
    if (!dlg.open) {
      if (typeof dlg.showModal === 'function') dlg.showModal(); else dlg.setAttribute('open', '');
    }
    setTimeout(() => dlg.querySelector('#auth-email').focus(), 0);
  }

  function renderUserBox() {
    const box = document.getElementById('user-box');
    if (!box) return;
    const u = state.user;
    if (!state.auth || !u) { box.hidden = true; box.innerHTML = ''; return; }
    const manage = u.perms.includes('stats') || u.perms.includes('problems');
    const here = /admin\.html$/.test(window.location.pathname);
    box.innerHTML = `<span class="user-chip" title="${esc(u.email)}"><span class="user-role">${esc(ROLE_VI[u.role] || u.role)}</span>${esc(u.name || u.email.split('@')[0])}</span>` +
      (manage && !here ? '<a class="btn btn-ghost btn-sm" href="admin.html">Quản lý</a>' : '') +
      (here ? '<a class="btn btn-ghost btn-sm" href="./">Trang chấm</a>' : '<button type="button" class="btn btn-ghost btn-sm" id="btn-history">Lịch sử</button>') +
      '<button type="button" class="btn btn-ghost btn-sm" id="btn-logout">Đăng xuất</button>';
    box.hidden = false;
    box.querySelector('#btn-logout').addEventListener('click', async () => {
      await post('/api/auth/logout').catch(() => {});
      window.location.href = './';
    });
  }

  async function init() {
    try {
      const res = await fetch('/api/auth/me');
      const data = await res.json();
      state.auth = !!data.auth;
      state.user = data.user || null;
    } catch (e) {
      state.auth = false; // máy chủ cũ / mất kết nối: trang tự báo lỗi như trước
    }
    renderUserBox();
    // nút thêm/tạo đề trên trang chấm chỉ cho Giảng viên, Quản trị
    document.documentElement.classList.toggle('no-problems-perm', state.auth && !(state.user && state.user.perms.includes('problems')));
    if (state.auth && !state.user) show();
    return state;
  }

  state.ready = document.readyState === 'loading'
    ? new Promise((r) => document.addEventListener('DOMContentLoaded', () => init().then(r)))
    : init();

  window.DoanAuth = { state, show, ROLE_VI, esc, post, when, subRows };
})();
