/* Trang Dữ liệu của bạn (privacy.html): phần "Của bạn" khi đã đăng nhập — tắt gửi code cho LLM, tải về, xóa tài khoản.
   API: POST /api/me/settings, GET /api/me/export, POST /api/me/delete, POST /api/me/consent (scripts/serve_web.py). */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const { post, state } = window.DoanAuth;

  function render() {
    const u = state.user;
    $('pv-mine').hidden = !u;
    $('pv-login').hidden = !!u || !state.auth;
    if (!u) return;
    $('pv-private').checked = !!u.llm_private;
    const c = $('pv-consent');
    if (u.consent) {
      c.textContent = 'Bạn đã đồng ý chính sách này.';
    } else {
      c.innerHTML = 'Bạn chưa xác nhận đã đọc chính sách này. <button type="button" class="btn btn-secondary btn-sm" id="pv-agree">Tôi đã đọc và đồng ý</button>';
      $('pv-agree').addEventListener('click', async () => {
        try { state.user = (await post('/api/me/consent')).user; render(); } catch (e) { c.textContent = e.message; }
      });
    }
  }

  async function init() {
    await state.ready;
    try {
      const h = await (await fetch('/api/health')).json();
      if (h.llm && h.llm.provider) $('pv-provider').textContent = `máy chủ này đang dùng: ${h.llm.provider}`;
      if (h.llm && !h.llm.available) $('pv-provider').textContent = 'máy chủ này hiện chưa bật LLM';
    } catch (e) { /* giữ chữ mặc định */ }
    render();
    $('pv-private').addEventListener('change', async (e) => {
      const note = $('pv-private-note');
      try {
        state.user = (await post('/api/me/settings', { llm_private: e.target.checked })).user;
        note.textContent = state.user.llm_private
          ? 'Đã tắt: code của bạn không được gửi cho LLM từ lượt chấm và câu hỏi tiếp theo.'
          : 'Đã bật lại: hỏi đáp, giải thích và test LLM đọc code dùng được.';
      } catch (ex) {
        e.target.checked = !e.target.checked;
        note.textContent = ex.message;
      }
    });
    $('pv-delete').addEventListener('submit', async (e) => {
      e.preventDefault();
      const note = $('pv-delete-note');
      if (!window.confirm('Xóa tài khoản và mọi dữ liệu? Không hoàn tác được.')) return;
      try {
        await post('/api/me/delete', { password: $('pv-password').value });
        note.textContent = 'Đã xóa tài khoản và dữ liệu của bạn.';
        window.setTimeout(() => { window.location.href = './'; }, 1500);
      } catch (ex) { note.textContent = ex.message; }
    });
  }

  init();
})();
