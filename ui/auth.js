/* Đăng nhập bằng email TDMU (dùng chung cho index.html và admin.html).
   Máy chủ bật đăng nhập (DOANTN_AUTH, mặc định bật) mà chưa có phiên → khung nhỏ che trang, chỉ nhận
   @student.tdmu.edu.vn và @tdmu.edu.vn. Đăng nhập xong tải lại trang để mọi phần lấy dữ liệu bằng phiên mới. */
(function () {
  'use strict';

  const DOMAINS = ['student.tdmu.edu.vn', 'tdmu.edu.vn'];
  const ROLE_VI = { student: 'Sinh viên', staff: 'Giảng viên', admin: 'Quản trị' };
  const state = { auth: false, user: null, verify: false, ready: null };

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
      // so số test đúng trong bộ test cố định của đề, chỉ khi hai lần chấm cùng phiên bản bộ test (L08); bài nộp cũ
      // chưa có phiên bản: như trước, so khi cùng tổng số test
      const su = (x) => (x && x.summary && x.summary.suite) || null;
      const a = su(s), b = su(prev);
      const d = !prev ? 0 : a || b ? (a && b && a.version === b.version ? a.passed - b.passed : 0)
        : s.total && prev.total === s.total ? s.passed - prev.passed : 0;
      const tip = 'So với lần trước, cùng bộ test của đề';
      // ghi rõ mẫu số của phép so: "▲1" cạnh "21/22" sau "22/24" dễ đọc ngược (báo cáo 04/12, L08)
      const on = a && b ? (a.checked && a.checked === b.checked ? ` trên ${a.checked} test chung` : ' trên bộ test chung') : '';
      // lần trước AC, lần này lộ lỗi nhờ test vòng LLM: nói thẳng thay vì ▲/▼ (báo cáo 04/12, B10: "WA 64/67 ▲14"
      // ngay sau "AC 48/48" trông như tiến bộ)
      const llm = a && a.llm_tests && prev && prev.verdict === 'AC' && s.verdict !== 'AC' ? a.llm_tests : 0;
      const trend = llm ? `<span class="trend tone-danger" title="Lần trước đúng cả bộ test của đề; vòng LLM thêm test và tìm ra test sai">lộ lỗi sau vòng LLM (thêm ${llm} test)</span>`
        : d > 0 ? `<span class="trend tone-success" title="${tip}">▲${d}${on}</span>`
        : d < 0 ? `<span class="trend tone-danger" title="${tip}">▼${-d}${on}</span>` : '';
      // nhận xét của giảng viên (src/comments.py): GET /api/submissions của chính mình có comments, unseen
      const notes = s.comments ? ` <span class="badge ${s.unseen ? 'badge-warning' : 'badge-info'}" title="Nhận xét của giảng viên">` +
        `${s.unseen ? `${s.unseen} nhận xét mới` : `${s.comments} nhận xét`}</span>` : '';
      // bảng của giảng viên: một ô "người nộp · lúc", người nộp chỉ ghi phần trước @ (email đủ ở title, ô lọc vẫn tìm
      // theo email đủ). Hai cột riêng với email đủ đẩy cột Kết quả, Điểm ra ngoài khung ở cửa sổ 1150 px (L20)
      const first = email ? `<td title="${esc(s.email)}"><span class="sub-who">${esc(String(s.email).split('@')[0])}</span>` +
        `<br><span class="hint">${when(s.ts)}</span></td>` : `<td>${when(s.ts)}</td>`;
      return `<tr data-sid="${s.id}">${first}<td>${esc(s.problem)}${notes}</td>
        <td><span class="sub-verdict tone-${toneOf(s.verdict)}">${esc(s.verdict || '?')}</span>${s.total ? ` ${s.passed}/${s.total}` : ''} ${trend}</td>
        <td class="num">${s.score ?? '—'}</td><td><button type="button" class="btn btn-ghost btn-sm sub-open">${esc(action)}</button></td></tr>`;
    }).join('');
  }

  /* Bố cục trang chấm và trang Quản lý (06/12/2026): 'tabs' = thanh ngang hai hàng, 'scroll' = cuộn dọc như trước.
     Đã đăng nhập: theo tài khoản (chọn khi đăng ký hoặc bằng nút ở đầu trang). Tài khoản chưa chọn, hoặc máy chủ không
     bật đăng nhập: theo trình duyệt (localStorage). Chưa có gì: 'tabs'. Thẻ <script> trong <head> đặt sẵn data-layout từ
     localStorage để trang không nháy bố cục cũ trước khi biết tài khoản. */
  const LAYOUTS = ['tabs', 'scroll'];
  const layout = () => (document.documentElement.dataset.layout === 'scroll' ? 'scroll' : 'tabs');

  function setLayout(value, { save = false } = {}) {
    const v = LAYOUTS.includes(value) ? value : 'tabs';
    try { localStorage.setItem('doantn.layout', v); } catch (e) { /* storage bị chặn */ }
    const changed = document.documentElement.dataset.layout !== v;
    document.documentElement.dataset.layout = v;
    document.querySelectorAll('input[name="layout"]').forEach((r) => { r.checked = r.value === v; });
    if (save && state.auth && state.user) {
      post('/api/me/settings', { layout: v }).then((d) => { state.user = d.user; }).catch(() => { /* lần sau chọn lại */ });
    }
    if (changed) document.dispatchEvent(new CustomEvent('doantn:layout', { detail: v }));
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
        <p id="auth-info" class="callout callout-info small" hidden></p>
        <div class="field" id="auth-name-field" hidden>
          <label for="auth-name">Họ tên</label>
          <input id="auth-name" type="text" autocomplete="name" maxlength="80">
        </div>
        <div class="field" id="auth-email-field">
          <label for="auth-email">Email TDMU</label>
          <input id="auth-email" type="email" autocomplete="username" required placeholder="mssv@student.tdmu.edu.vn" spellcheck="false">
        </div>
        <div class="field" id="auth-code-field" hidden>
          <label for="auth-code">Mã 6 số trong mail</label>
          <input id="auth-code" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="[0-9]{6}" spellcheck="false">
        </div>
        <div class="field" id="auth-password-field">
          <label for="auth-password" id="auth-password-label">Mật khẩu</label>
          <input id="auth-password" type="password" autocomplete="current-password" required minlength="8">
        </div>
        <fieldset class="auth-layout" id="auth-layout-field" hidden>
          <legend>Giao diện trang chấm</legend>
          <label class="lay-card"><input type="radio" name="auth-layout" value="tabs">
            <span class="lay-prev lay-prev-tabs" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
            <span>Thanh ngang</span></label>
          <label class="lay-card"><input type="radio" name="auth-layout" value="scroll">
            <span class="lay-prev lay-prev-scroll" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
            <span>Cuộn dọc</span></label>
          <p class="hint">Đổi lại được bằng nút ở đầu trang.</p>
        </fieldset>
        <label class="auth-consent small" id="auth-consent-field" hidden>
          <input type="checkbox" id="auth-consent">
          <span>Tôi đã đọc <a href="privacy.html" target="_blank" rel="noopener">Dữ liệu của bạn</a>: hệ thống lưu bài nộp
            và có thể gửi đề, code cho nhà cung cấp LLM.</span>
        </label>
        <p id="auth-error" class="callout callout-danger small" role="alert" hidden></p>
        <button type="submit" id="auth-submit" class="btn btn-primary auth-submit">Đăng nhập</button>
        <div class="auth-links">
          <button type="button" class="btn-link" id="auth-forgot" hidden>Quên mật khẩu?</button>
          <button type="button" class="btn-link" id="auth-resend" hidden>Gửi lại mã</button>
          <button type="button" class="btn-link" id="auth-back" hidden>Quay lại đăng nhập</button>
        </div>
        <p class="hint" id="auth-hint">Chỉ nhận email <code>@student.tdmu.edu.vn</code> (sinh viên) hoặc <code>@tdmu.edu.vn</code> (giảng viên).</p>
      </form>`;
    document.body.appendChild(dlg);
    const q = (sel) => dlg.querySelector(sel);
    // login | register | verify (nhập mã xác minh) | reset (gửi mã quên mật khẩu) | reset2 (mã + mật khẩu mới)
    let mode = 'login';
    const SUBMIT = { login: 'Đăng nhập', register: 'Tạo tài khoản', verify: 'Xác nhận', reset: 'Gửi mã', reset2: 'Đặt mật khẩu mới' };
    const setMode = (m, info) => {
      mode = m;
      dlg.dataset.mode = m;
      const code = m === 'verify' || m === 'reset2';
      dlg.querySelectorAll('[data-mode]').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.mode === m)));
      q('.auth-mode').hidden = !(m === 'login' || m === 'register');
      q('#auth-name-field').hidden = m !== 'register';
      q('#auth-consent-field').hidden = m !== 'register';
      q('#auth-layout-field').hidden = m !== 'register';
      if (m === 'register') q(`input[name="auth-layout"][value="${layout()}"]`).checked = true;
      q('#auth-email-field').hidden = code;
      q('#auth-code-field').hidden = !code;
      q('#auth-password-field').hidden = m === 'verify' || m === 'reset';
      q('#auth-password-label').textContent = m === 'reset2' ? 'Mật khẩu mới' : 'Mật khẩu';
      q('#auth-password').autocomplete = m === 'login' ? 'current-password' : 'new-password';
      q('#auth-submit').textContent = SUBMIT[m];
      q('#auth-forgot').hidden = !(m === 'login' && state.verify);
      q('#auth-resend').hidden = !code;
      q('#auth-back').hidden = m === 'login' || m === 'register';
      q('#auth-hint').hidden = code;
      q('#auth-info').textContent = info || '';
      q('#auth-info').hidden = !info;
      q('#auth-error').hidden = true;
      if (code) { q('#auth-code').value = ''; setTimeout(() => q('#auth-code').focus(), 0); }
    };
    const fail = (msg) => { q('#auth-error').textContent = msg; q('#auth-error').hidden = false; };
    const email = () => q('#auth-email').value.trim();
    const mailInfo = (e) => `Đã gửi mã 6 số tới ${e}. Mở hộp thư (kể cả mục Spam), nhập mã để xác nhận đây là email của bạn.`;
    dlg.querySelectorAll('[data-mode]').forEach((b) => b.addEventListener('click', () => setMode(b.dataset.mode)));
    q('#auth-forgot').addEventListener('click', () => setMode('reset', 'Nhập email đã đăng ký, máy chủ gửi mã đặt lại mật khẩu.'));
    q('#auth-back').addEventListener('click', () => setMode('login'));
    q('#auth-resend').addEventListener('click', async () => {
      try {
        await post('/api/auth/resend', { email: email(), purpose: mode === 'verify' ? 'verify' : 'reset' });
        setMode(mode, mailInfo(email()));
      } catch (ex) { fail(ex.message); }
    });
    dlg.addEventListener('cancel', (e) => e.preventDefault()); // chưa đăng nhập thì không đóng được
    q('#auth-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const password = q('#auth-password').value;
      const code = q('#auth-code').value.replace(/\s/g, '');
      if (!domainOk(email())) return fail('Chỉ nhận email @student.tdmu.edu.vn hoặc @tdmu.edu.vn');
      if (['login', 'register', 'reset2'].includes(mode) && password.length < 8) return fail('Mật khẩu tối thiểu 8 ký tự');
      if (mode === 'register' && !q('#auth-consent').checked) return fail('Hãy đọc trang Dữ liệu của bạn và đánh dấu đồng ý');
      if ((mode === 'verify' || mode === 'reset2') && !/^\d{6}$/.test(code)) return fail('Mã gồm 6 chữ số');
      const btn = q('#auth-submit');
      btn.disabled = true;
      try {
        if (mode === 'reset') {
          await post('/api/auth/reset', { email: email() });
          setMode('reset2', `Nếu ${email()} đã đăng ký, mã đặt lại mật khẩu vừa được gửi tới hộp thư đó.`);
          return;
        }
        const path = { login: 'login', register: 'register', verify: 'verify', reset2: 'reset/confirm' }[mode];
        const lay = mode === 'register' ? q('input[name="auth-layout"]:checked').value : undefined;
        const data = await post(`/api/auth/${path}`, { email: email(), password, code, name: q('#auth-name').value,
          consent: mode === 'register' && q('#auth-consent').checked, layout: lay });
        if (lay) setLayout(lay);
        if (data.need_verify) { setMode('verify', mailInfo(data.email || email())); return; }
        window.location.reload();
      } catch (ex) {
        fail(ex.message);
      } finally {
        btn.disabled = false;
      }
    });
    setMode('login');
    return dlg;
  }

  function show() {
    const dlg = dialog();
    if (!dlg.open) {
      if (typeof dlg.showModal === 'function') dlg.showModal(); else dlg.setAttribute('open', '');
    }
    setTimeout(() => dlg.querySelector('#auth-email').focus(), 0);
  }

  // Biểu tượng Lucide (ui/vendor/lucide/icons.js); trang không nạp bộ biểu tượng thì chỉ còn chữ
  const icon = (name) => (window.DoanIcon ? window.DoanIcon(name) : '');
  const paintIcons = (root) => root.querySelectorAll('i[data-icon]').forEach((i) => { i.outerHTML = icon(i.dataset.icon); });

  function renderUserBox() {
    const box = document.getElementById('user-box');
    if (!box) return;
    const u = state.user;
    // nút chỉ dùng được khi đã đăng nhập (Lớp, Lộ trình, Lịch sử trên hàng điều hướng của trang chấm)
    document.querySelectorAll('[data-auth-only]').forEach((b) => { b.hidden = !(state.auth && u); });
    if (!state.auth || !u) { box.hidden = true; box.innerHTML = ''; return; }
    const manage = u.perms.includes('stats') || u.perms.includes('problems');
    const here = /((admin|privacy)\.html|\/quan-ly)$/.test(window.location.pathname);  // trang không phải trang chấm
    const privacy = /privacy\.html$/.test(window.location.pathname);
    // @tdmu.edu.vn chưa xác minh email: là Sinh viên tới khi Quản trị duyệt (src/auth.py trust_staff_email)
    const wait = u.staff_request ? ' <span class="badge badge-warning" title="Email chưa xác minh nên tài khoản đang là Sinh viên. Quản trị duyệt xong thì có quyền Giảng viên.">chờ duyệt Giảng viên</span>' : '';
    box.innerHTML = `<span class="user-chip" title="${esc(u.email)}"><span class="user-role">${esc(ROLE_VI[u.role] || u.role)}</span>${esc(u.name || u.email.split('@')[0])}${wait}</span>` +
      (manage && !here ? `<a class="btn btn-ghost btn-sm btn-ic" href="quan-ly" title="Quản lý">${icon('layout-dashboard')}<span class="btn-text">Quản lý</span></a>` : '') +
      (privacy ? '' : `<a class="btn btn-ghost btn-sm btn-ic" href="privacy.html" title="Dữ liệu của tôi">${icon('shield-check')}<span class="btn-text">Dữ liệu của tôi</span></a>`) +
      (here ? `<a class="btn btn-ghost btn-sm btn-ic" href="./" title="Trang chấm">${icon('house')}<span class="btn-text">Trang chấm</span></a>` : '') +
      `<button type="button" class="btn btn-ghost btn-sm btn-ic" id="btn-logout" title="Đăng xuất">${icon('log-out')}<span class="btn-text">Đăng xuất</span></button>`;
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
      state.verify = !!data.verify; // máy chủ gửi được mail: có xác minh email + quên mật khẩu
    } catch (e) {
      state.auth = false; // máy chủ cũ / mất kết nối: trang tự báo lỗi như trước
    }
    const header = document.querySelector('.site-header');
    if (header) paintIcons(header);
    if (state.user && LAYOUTS.includes(state.user.layout)) setLayout(state.user.layout);
    document.querySelectorAll('input[name="layout"]').forEach((r) => { r.checked = r.value === layout(); });
    document.querySelectorAll('input[name="layout"]').forEach((r) => {
      r.addEventListener('change', () => { if (r.checked) setLayout(r.value, { save: true }); });
    });
    renderUserBox();
    // nút thêm/tạo đề trên trang chấm chỉ cho Giảng viên, Quản trị
    document.documentElement.classList.toggle('no-problems-perm', state.auth && !(state.user && state.user.perms.includes('problems')));
    // khung có thể đã mở trước khi biết máy chủ gửi được mail (trang gặp 401 sớm): cập nhật nút Quên mật khẩu
    const dlg = document.getElementById('dlg-auth');
    if (dlg && dlg.dataset.mode === 'login') dlg.querySelector('#auth-forgot').hidden = !state.verify;
    // trang Dữ liệu của bạn đọc được khi chưa đăng nhập (người sắp đăng ký cần đọc trước)
    const optional = document.body && document.body.dataset.authOptional === '1';
    if (state.auth && !state.user && !optional) show();
    if (state.auth && state.user && !state.user.consent && !optional) askConsent();
    return state;
  }

  /* Tài khoản tạo trước khi có trang Dữ liệu của bạn: nhắc đọc và đồng ý một lần (không chặn dùng trang). */
  function askConsent() {
    if (document.getElementById('consent-bar')) return;
    const bar = document.createElement('div');
    bar.id = 'consent-bar';
    bar.className = 'callout callout-info consent-bar';
    bar.setAttribute('role', 'region');
    bar.setAttribute('aria-label', 'Chính sách dữ liệu');
    bar.innerHTML = '<p>Hệ thống lưu bài nộp của bạn và có thể gửi đề, code cho nhà cung cấp LLM. Đọc ' +
      '<a href="privacy.html">Dữ liệu của bạn</a> (lưu gì, giữ bao lâu, ai xem, cách tắt gửi code, cách xóa dữ liệu).</p>' +
      '<div class="callout-actions"><button type="button" class="btn btn-primary btn-sm" id="consent-ok">Tôi đã đọc và đồng ý</button></div>';
    const main = document.getElementById('main') || document.body;
    main.insertBefore(bar, main.firstChild);
    bar.querySelector('#consent-ok').addEventListener('click', async () => {
      try {
        const d = await post('/api/me/consent');
        state.user = d.user;
        bar.remove();
      } catch (e) { bar.querySelector('p').textContent = e.message; }
    });
  }

  state.ready = document.readyState === 'loading'
    ? new Promise((r) => document.addEventListener('DOMContentLoaded', () => init().then(r)))
    : init();

  window.DoanAuth = { state, show, ROLE_VI, esc, post, when, subRows, layout, setLayout };
})();
