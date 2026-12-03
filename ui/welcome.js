/* Thông báo hướng dẫn người mới trên trang chấm (docs/ke_hoach_san_pham.md mục 3.5): một hộp bật lên, không phải
   trang riêng. Hiện một lần cho mỗi tài khoản (cột users.welcome, POST /api/me/welcome: đổi máy trong phòng lab
   không hiện lại); tắt đăng nhập thì nhớ trong localStorage của trình duyệt. Nút "Hướng dẫn" trên đầu trang mở lại.
   Giảng viên / Quản trị thấy thêm phần quản lý lớp. Tăng VERSION khi nội dung đổi để mọi người thấy bản mới. */
(function () {
  'use strict';

  const VERSION = 1;
  const KEY = 'doantn.welcome';

  const STEPS = [
    { n: '01', title: 'Chọn đề', target: 'card-problem',
      text: 'Dán link Codeforces, chọn bài trong Bộ đề CLB, hoặc dán nguyên văn đề có ví dụ.' },
    { n: '02', title: 'Dán code, bấm Kiểm tra', target: 'card-code',
      text: 'C++, Python hoặc PyPy. Máy chấm tự sinh thêm test và so với lời giải tham chiếu.' },
    { n: '03', title: 'Đọc phản ví dụ', target: 'panel-results', tab: 'cx',
      text: 'Input làm code sai và dòng nghi lỗi. Đoán output đúng trước rồi mới xem, để tự tìm ra chỗ sai.' },
    { n: '04', title: 'Hỏi trợ giảng', target: 'panel-results', tab: 'learn',
      text: 'Tab "Hỏi & gợi ý": hỏi vì sao sai, mở gợi ý từng bậc. Trợ giảng không viết hộ code; lời giải chỉ mở ở bậc cuối (LG), sau 4 gợi ý.' }
  ];

  const STAFF = [
    ['Lớp học', 'tạo lớp, gửi mã lớp cho sinh viên nhập ở nút Lớp'],
    ['Bộ đề CLB', 'thêm đề kèm test và lời giải chuẩn (sinh viên chỉ xem được lời giải sau khi bài đạt AC)'],
    ['Lộ trình học', 'xếp bài theo chủ đề cho sinh viên đi lần lượt'],
    ['Tiến độ', 'nhóm lỗi hay mắc của lớp, ai cần hỗ trợ, tải CSV'],
    ['Kho ghi chú', 'duyệt ghi chú mà trợ giảng dùng khi trả lời']
  ];

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function seen(user) {
    if (user) return (user.welcome || 0) >= VERSION;
    try { return Number(localStorage.getItem(KEY) || 0) >= VERSION; } catch (e) { return true; } // storage bị chặn: không làm phiền
  }

  function markSeen(user) {
    if (user) {
      if ((user.welcome || 0) >= VERSION) return;
      user.welcome = VERSION;
      window.DoanAuth.post('/api/me/welcome', { version: VERSION }).catch(() => { /* lần sau hiện lại, không sao */ });
      return;
    }
    try { localStorage.setItem(KEY, String(VERSION)); } catch (e) { /* storage bị chặn */ }
  }

  function staffOf(user) {
    return !!(user && (user.perms || []).some((p) => p === 'problems' || p === 'stats'));
  }

  function build(user) {
    const dlg = document.createElement('dialog');
    dlg.id = 'dlg-welcome';
    dlg.className = 'dialog welcome-dialog';
    dlg.setAttribute('aria-labelledby', 'welcome-title');
    const name = user && user.name ? `, ${esc(user.name.split(' ').slice(-1)[0])}` : '';
    const staff = staffOf(user);
    dlg.innerHTML = `
      <div class="welcome-hero">
        <p class="welcome-kicker">Trạm kiểm thử thuật toán · CLB Sáng tạo số</p>
        <h2 id="welcome-title" class="welcome-title">Chào bạn${name}! Code sai ở đâu, trạm chỉ cho bạn thấy.</h2>
        <p class="welcome-lead">Nộp code là có input làm nó sai, dòng nghi lỗi và trợ giảng để hỏi. Trạm không giải hộ:
          bạn tự sửa, tự hiểu.</p>
      </div>
      <ol class="welcome-steps">
        ${STEPS.map((s, i) => `<li><button type="button" class="welcome-step" data-welcome-step="${i}">
          <span class="panel-num" aria-hidden="true">${s.n}</span>
          <span><strong>${esc(s.title)}</strong><span class="welcome-step-text">${esc(s.text)}</span></span>
        </button></li>`).join('')}
      </ol>
      ${staff ? `<section class="welcome-staff" aria-labelledby="welcome-staff-title">
        <h3 id="welcome-staff-title" class="sub-title">Dành cho giảng viên: trang <a href="quan-ly">Quản lý</a></h3>
        <ul>${STAFF.map(([t, d]) => `<li><strong>${esc(t)}</strong>: ${esc(d)}</li>`).join('')}</ul>
      </section>` : ''}
      <p class="hint welcome-foot">Mở lại lúc nào cũng được ở nút Hướng dẫn trên đầu trang.</p>
      <div class="dialog-actions">
        <button type="button" class="btn btn-ghost" data-welcome="close">Tự khám phá</button>
        <button type="button" class="btn btn-primary" data-welcome="demo">Thử ngay với ví dụ mẫu</button>
      </div>`;
    document.body.appendChild(dlg);
    dlg.addEventListener('close', () => markSeen(user));
    dlg.querySelector('[data-welcome="close"]').addEventListener('click', () => dlg.close());
    dlg.querySelector('[data-welcome="demo"]').addEventListener('click', () => {
      dlg.close();
      const demo = document.getElementById('btn-demo');
      if (demo) demo.click();
      go(STEPS[0]);
    });
    dlg.querySelectorAll('[data-welcome-step]').forEach((b) => b.addEventListener('click', () => {
      dlg.close();
      go(STEPS[Number(b.dataset.welcomeStep)]);
    }));
    return dlg;
  }

  /* Cuộn tới phần trang của bước đó và nháy viền. Chưa có kết quả (bước 3, 4) → về nút Kiểm tra. */
  function go(step) {
    let el = document.getElementById(step.target);
    if (step.tab && el && !el.hidden) {
      const tab = document.querySelector(`#rtabs [data-tab="${step.tab}"]`);
      if (tab && !tab.hidden) tab.click();
    } else if (!el || el.hidden) {
      el = document.getElementById('card-code');
    }
    if (!el) return;
    el.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
    el.classList.remove('welcome-flash');
    void el.offsetWidth; // chạy lại hiệu ứng khi bấm cùng bước hai lần
    el.classList.add('welcome-flash');
    setTimeout(() => el.classList.remove('welcome-flash'), 2400);
  }

  function open(user) {
    const old = document.getElementById('dlg-welcome');
    if (old) old.remove();
    const dlg = build(user);
    if (typeof dlg.showModal === 'function') dlg.showModal(); else dlg.setAttribute('open', '');
    dlg.querySelector('[data-welcome="demo"]').focus({ preventScroll: true }); // màn hẹp: giữ phần đầu hộp trong tầm nhìn
    dlg.scrollTop = 0;
  }

  async function init() {
    const auth = window.DoanAuth ? await window.DoanAuth.state.ready : { auth: false, user: null };
    if (auth.auth && !auth.user) return; // khung đăng nhập đang che trang
    const user = auth.auth ? auth.user : null;
    const btn = document.getElementById('btn-welcome');
    if (btn) {
      btn.hidden = false;
      btn.addEventListener('click', () => open(user));
    }
    if (!seen(user)) open(user);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
  window.DoanWelcome = { VERSION };
})();
