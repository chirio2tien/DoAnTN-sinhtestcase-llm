/* Trang Dữ liệu của bạn (privacy.html): phần "Của bạn" khi đã đăng nhập — đồng ý chính sách, tắt gửi code cho LLM.
   API: POST /api/me/settings, POST /api/me/consent (scripts/serve_web.py). Xóa tài khoản do Quản trị làm. */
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
      // nơi lưu dữ liệu của máy chủ này (báo cáo kiểm thử 03/12/2026, L04: trước đây trang không nhắc tới Turso)
      $('pv-store').textContent = h.db === 'turso'
        ? 'Tài khoản, bài nộp, lượt chấm, hỏi đáp và nhật ký nằm trong cơ sở dữ liệu Turso (turso.tech), một dịch vụ cloud ' +
          `của bên thứ ba mà Quản trị thuê${h.db_region ? `, đặt ở vùng ${h.db_region}` : ''}. Máy chủ gửi và nhận dữ liệu ` +
          'với Turso qua HTTPS (mã hóa khi truyền). Turso giữ dữ liệu theo chính sách của họ; các thời hạn ở trên là ' +
          'lúc hệ thống này xóa dữ liệu khỏi cơ sở dữ liệu.'
        : 'Tài khoản, bài nộp, lượt chấm, hỏi đáp và nhật ký nằm trong một tệp cơ sở dữ liệu trên chính máy chủ này ' +
          '(SQLite), không gửi cho dịch vụ lưu trữ nào khác.';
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
  }

  init();
})();
