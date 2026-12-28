/* Trang quản lý. Thiết kế lại 29/11/2026 (mockup đã duyệt): 12 mục gom thành các nhóm Lớp học, Nội dung, Hệ thống, bấm
   tên nhóm mới mở menu; một thanh lọc lớp + khoảng thời gian dùng chung cho các mục có data-filter. Mục hiện theo quyền
   của tài khoản (src/auth.py PERMS): Giảng viên thấy Lớp học và Nội dung; Quản trị thấy thêm Hệ thống. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const { esc, post } = window.DoanAuth;
  const ACTION_VI = { run: 'Chấm bài', ask: 'Hỏi đáp', translate: 'Dịch đề', login: 'Đăng nhập', register: 'Đăng ký',
    add_problem: 'Thêm đề', add_tests: 'Thêm test', delete_problem: 'Xóa đề', seed: 'Tạo bộ đề mẫu', user: 'Sửa người dùng', llm: 'Sửa máy LLM',
    roadmap: 'Sửa lộ trình', knowledge: 'Sửa kho ghi chú', class: 'Quản lý lớp', class_join: 'Vào lớp',
    report: 'Báo kết quả sai', report_resolve: 'Kết luận báo cáo', delete_user: 'Xóa tài khoản', privacy: 'Đổi cài đặt dữ liệu',
    reflect: 'Tự giải thích sau khi sửa', comment: 'Nhận xét bài nộp', llm_gen: 'Bộ sinh test LLM', explain: 'Giải thích lỗi' };
  const PURPOSE_VI = { llm_branch: 'Sinh test khó', brute: 'Viết lời giải', checker: 'Viết trình chấm', explain: 'Giải thích',
    scorer: 'Nhận xét', qa: 'Hỏi đáp', translate: 'Dịch đề', other: 'Khác' };
  const fmt = (n) => Number(n || 0).toLocaleString('vi-VN');
  const when = (ts) => (ts ? new Date(ts * 1000).toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' }) : '—');
  const S = { tab: null, users: [], activity: [], subs: [], me: null };
  const GROUP_VI = { sample: 'Ví dụ', small: 'Nhỏ', large: 'Lớn', max: 'Cận trên' };

  async function get(path) {
    const res = await fetch(path);
    const data = await res.json().catch(() => ({}));
    if (res.status === 401) window.DoanAuth.show();
    if (!res.ok || data.ok === false) throw new Error(data.error || `Lỗi HTTP ${res.status}`);
    return data;
  }

  function table(rows, cols) {
    if (!rows.length) return '<p class="hint">Chưa có dữ liệu.</p>';
    return `<table class="table adm-table"><tbody>${rows.map((r) => `<tr>${cols.map((c) => `<td${c.num ? ' class="num"' : ''}>${c.get(r)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  }

  /* ---------- Tổng quan ---------- */
  const isoDate = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const ROLE_VI = { student: 'sinh viên', staff: 'giảng viên', admin: 'quản trị' };

  /* Tổng quan theo khoảng ngày và vai trò (góp ý 17/11/2026: "Tổng quan cần lọc chi tiết hơn"). */
  async function loadOverview() {
    const span = $('ov-span').value;
    $('ov-custom').hidden = span !== 'custom';
    const params = new URLSearchParams();
    if (span === 'custom') {
      if ($('ov-from').value) params.set('from', $('ov-from').value);
      if ($('ov-to').value) params.set('to', $('ov-to').value);
    } else if (span !== '0') {
      params.set('from', isoDate(new Date(Date.now() - (Number(span) - 1) * 86400000)));
    }
    if ($('ov-role').value) params.set('role', $('ov-role').value);
    const d = await get(`/api/admin/overview${params.toString() ? `?${params}` : ''}`);
    const u = d.users || {};
    const r = d.range || {};
    const act = r.actions || {};
    const provs = Object.entries(r.providers || {});
    const who = r.role ? ` (${ROLE_VI[r.role] || r.role})` : '';
    const until = new Date(Math.min(r.until, Date.now() / 1000) * 1000);
    $('ov-note').textContent = `Số liệu dưới đây từ ${new Date(r.since * 1000).toLocaleDateString('vi-VN')} tới ${until.toLocaleDateString('vi-VN')}${who}. ` +
      'Người dùng, đang chấm và số đề là con số hiện tại.';
    const verdictN = Object.values(r.verdicts || {}).reduce((a, b) => a + b, 0);
    const tiles = [
      [fmt((u.student || 0) + (u.staff || 0) + (u.admin || 0)), 'người dùng', `${fmt(u.student)} SV · ${fmt(u.staff)} GV · ${fmt(u.admin)} QT · mới ${fmt(r.new_users)}`],
      [fmt(r.active), 'người hoạt động', `${fmt(act.run)} lượt chấm · ${fmt(act.ask)} câu hỏi · ${fmt(act.login)} đăng nhập`],
      [fmt(r.submissions), 'bài nộp', verdictN ? `${fmt((r.verdicts || {}).AC)} AC (${Math.round(100 * ((r.verdicts || {}).AC || 0) / verdictN)}%)` : ''],
      [fmt(r.tokens), 'token', `${fmt(r.llm_calls)} lời gọi LLM`],
      [`${d.jobs.running}/${d.jobs.workers}`, 'đang chấm', `${d.jobs.waiting} bài chờ`],
      [fmt(provs.length), 'máy LLM đã chạy', provs.map(([n, p]) => `${n} ${fmt(p.calls)}`).join(' · ') || 'chưa gọi'],
      [fmt(d.problems), 'đề trong kho', '']
    ];
    $('ov-tiles').innerHTML = tiles.map(([n, l, sub]) => `<li><span class="stat-num">${esc(n)}</span><span class="stat-lab">${esc(l)}</span>${sub ? `<span class="hint">${esc(sub)}</span>` : ''}</li>`).join('');
    const verdicts = Object.entries(r.verdicts || {}).sort((a, b) => b[1] - a[1]);
    $('ov-verdicts').innerHTML = table(verdicts, [{ get: (x) => esc(x[0]) }, { num: true, get: (x) => `${fmt(x[1])} bài` },
      { num: true, get: (x) => `${Math.round(100 * x[1] / verdictN)}%` }]);
    $('ov-probs').innerHTML = table(r.top_problems || [], [{ get: (x) => esc(x.problem) }, { num: true, get: (x) => `${fmt(x.n)} lượt` },
      { num: true, get: (x) => `${fmt(x.ac)} AC · ${fmt(x.people)} người` }]);
    $('ov-top').innerHTML = table(r.top_users || [], [
      { get: (x) => esc(x.email) }, { num: true, get: (x) => `${fmt(x.tokens)} token` }, { num: true, get: (x) => `${fmt(x.calls)} lượt` }]);
    // B14: hạn mức mỗi người mỗi ngày (src/auth.py llm_quota), tính từ 0 giờ giờ Việt Nam; Quản trị không giới hạn
    const lim = d.user_daily_tokens;
    $('ov-quota-title').textContent = `Token LLM hôm nay theo người (hạn mức ${lim ? `${fmt(lim)} token/người/ngày` : 'không giới hạn'}, Quản trị không giới hạn)`;
    $('ov-quota').innerHTML = table(d.user_quota || [], [
      { get: (x) => `${esc(x.email)} <span class="hint">${esc(ROLE_VI[x.role] || x.role)}</span>` },
      { num: true, get: (x) => `${fmt(x.tokens)} token` },
      { num: true, get: (x) => (x.limit ? `${Math.min(100, Math.round(100 * x.tokens / x.limit))}% hạn mức` : 'không giới hạn') },
      { num: true, get: (x) => `${fmt(x.calls)} lượt` }]);
    const purpose = Object.entries(r.tokens_by_purpose || {}).sort((a, b) => b[1] - a[1]);
    $('ov-purpose').innerHTML = table(purpose, [{ get: (x) => esc(PURPOSE_VI[x[0]] || x[0]) }, { num: true, get: (x) => fmt(x[1]) }]);
    $('ov-prov').innerHTML = table(provs, [{ get: (x) => esc(x[0]) }, { num: true, get: (x) => `${fmt(x[1].calls)} lời gọi` },
      { num: true, get: (x) => `${fmt(x[1].errors)} lỗi` }, { num: true, get: (x) => `${fmt(x[1].tokens)} token` },
      { num: true, get: (x) => (x[1].avg_ms ? `${(x[1].avg_ms / 1000).toFixed(1)} s/lời gọi` : '—') }]);
    await loadTraffic();
  }

  /* ---------- Lưu lượng chấm bài (GET /api/admin/traffic, src/traffic.py) ----------
     chờ = total (sinh viên đợi bao lâu) = xếp hàng (wait) + chấm (serve). */
  const secs = (v) => (v == null ? '—' : `${String(v).replace('.', ',')} s`);
  const p2 = (n) => String(n).padStart(2, '0');
  const dmy = (ts) => { const d = new Date(ts * 1000); return `${p2(d.getDate())}/${p2(d.getMonth() + 1)}`; };
  const hm = (ts) => { const d = new Date(ts * 1000); return `${p2(d.getHours())}:${p2(d.getMinutes())}`; };
  const BUCKET = {
    '5min': { unit: '5 phút', cap: 'Lượt chấm mỗi 5 phút', peak: 'khung 5 phút đông nhất', short: hm, long: (t) => `${dmy(t)} ${hm(t)}` },
    hour: { unit: 'giờ', cap: 'Lượt chấm mỗi giờ', peak: 'giờ cao điểm', short: hm, long: (t) => `${dmy(t)} ${hm(t)}` },
    day: { unit: 'ngày', cap: 'Lượt chấm mỗi ngày', peak: 'ngày cao điểm', short: dmy, long: dmy }
  };

  async function loadTraffic() {
    const pick = document.querySelector('input[name="tf-days"]:checked').value;
    const q = pick.startsWith('h') ? `hours=${pick.slice(1)}` : `days=${pick}`;
    $('tf-csv').href = `/api/admin/traffic.csv?${q}`;
    const d = await get(`/api/admin/traffic?${q}`);
    const k = BUCKET[d.bucket];
    const t = d.totals;
    $('tf-warn').innerHTML = (d.warnings || []).map((w) => `<p class="callout callout-warning small">${esc(w)}</p>`).join('');
    const tiles = [
      [fmt(t.runs), 'lượt chấm', `lúc đông nhất ${String(d.rate_peak).replace('.', ',')} lượt/phút (10 phút)`],
      [secs(t.total_p50), 'chờ p50', `p95 ${secs(t.total_p95)} · xếp hàng p95 ${secs(t.wait_p95)}`],
      [secs(t.serve_p50), 'chấm p50', `p95 ${secs(t.serve_p95)}`],
      [fmt(t.busy), 'lần máy đầy (503)', `${fmt(t.errors)} lượt lỗi · ${fmt(t.llm)} lượt có LLM`],
      [fmt(t.queue_max), 'hàng đợi dài nhất', `lúc này ${d.jobs.running}/${d.jobs.workers} đang chấm, ${d.jobs.waiting} chờ`],
      [d.peak ? k.long(d.peak.start) : '—', k.peak, d.peak ? `${fmt(d.peak.runs)} lượt` : 'chưa có lượt chấm']
    ];
    $('tf-tiles').innerHTML = tiles.map(([n, l, sub]) => `<li><span class="stat-num">${esc(n)}</span><span class="stat-lab">${esc(l)}</span><span class="hint">${esc(sub)}</span></li>`).join('');
    $('tf-cap').textContent = k.cap;
    $('tf-unit').textContent = `Bảng số liệu theo ${k.unit}`;
    drawTraffic(d.buckets, k);
    $('tf-table').innerHTML = `<table class="table adm-table"><thead><tr><th scope="col">Từ</th>
      <th scope="col" class="num">Lượt chấm</th><th scope="col" class="num">Chờ p50</th><th scope="col" class="num">Chờ p95</th>
      <th scope="col" class="num">Xếp hàng p95</th><th scope="col" class="num">Chấm p50</th><th scope="col" class="num">Chấm p95</th>
      <th scope="col" class="num">Máy đầy</th><th scope="col" class="num">Lỗi</th><th scope="col" class="num">Hàng đợi dài nhất</th></tr></thead><tbody>${
      d.buckets.filter((b) => b.runs || b.busy || b.errors).map((b) => `<tr><th scope="row">${esc(k.long(b.start))}</th>
        <td class="num">${fmt(b.runs)}</td><td class="num">${secs(b.total_p50)}</td><td class="num">${secs(b.total_p95)}</td>
        <td class="num">${secs(b.wait_p95)}</td><td class="num">${secs(b.serve_p50)}</td><td class="num">${secs(b.serve_p95)}</td>
        <td class="num">${fmt(b.busy)}</td><td class="num">${fmt(b.errors)}</td><td class="num">${fmt(b.queue_max)}</td></tr>`).join('') ||
      '<tr><td colspan="10">Chưa có lượt chấm trong khoảng này.</td></tr>'}</tbody></table>`;
  }

  /* Cột một màu (--chart-bar, đã kiểm bằng validate_palette sáng/tối): rộng tối đa 24 px, đầu cột bo 4 px, đáy vuông
     trên một đường gốc; lưới ngang mờ; rê chuột hoặc Tab vào cột hiện số của khung đó; bảng số liệu bên dưới. */
  function drawTraffic(buckets, k) {
    const box = $('tf-chart');
    const tip = $('tf-tip');
    tip.hidden = true;
    if (!buckets.some((b) => b.runs)) {
      box.innerHTML = '<p class="tf-empty">Chưa có lượt chấm trong khoảng này.</p>';
      return;
    }
    const W = Math.max(320, box.clientWidth || 640);
    const H = 220, L = 36, R = 8, T = 10, B = 24;
    const max = Math.max(...buckets.map((b) => b.runs));
    const step = max <= 4 ? 1 : Math.ceil(max / 4 / (max > 40 ? 10 : 1)) * (max > 40 ? 10 : 1);
    const top = Math.ceil(max / step) * step;
    const slot = (W - L - R) / buckets.length;
    const bw = Math.max(2, Math.min(24, slot - 2));
    const y = (v) => T + (H - T - B) * (1 - v / top);
    const every = Math.ceil(buckets.length / Math.max(2, Math.floor((W - L - R) / 56)));
    let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(k.cap)}: tối đa ${max} lượt trong một khung ${k.unit}; số liệu đầy đủ ở bảng bên dưới">`;
    for (let v = 0; v <= top; v += step) {
      svg += `<line class="${v ? 'tf-grid' : 'tf-base'}" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/>`;
      svg += `<text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
    }
    buckets.forEach((b, i) => {
      const x = L + i * slot + (slot - bw) / 2;
      const label = `${k.long(b.start)}: ${b.runs} lượt chấm`;
      svg += `<rect class="tf-hit" data-i="${i}" x="${L + i * slot}" y="${T}" width="${slot}" height="${H - T - B}" tabindex="0" aria-label="${esc(label)}"/>`;
      if (b.runs) {
        const h = Math.max(2, (H - T - B) - (y(b.runs) - T)), yt = y(b.runs), r = Math.min(4, bw / 2, h);
        svg += `<path class="tf-bar" d="M${x},${yt + h}V${yt + r}Q${x},${yt} ${x + r},${yt}H${x + bw - r}Q${x + bw},${yt} ${x + bw},${yt + r}V${yt + h}Z"/>`;
      } else {
        svg += '<path class="tf-bar" d=""/>';
      }
      if (i % every === 0) svg += `<text x="${L + i * slot + slot / 2}" y="${H - 6}" text-anchor="middle">${k.short(b.start)}</text>`;
    });
    box.innerHTML = svg + '</svg>';
    const show = (el) => {
      const b = buckets[Number(el.dataset.i)];
      tip.innerHTML = `<strong>${esc(k.long(b.start))}</strong>${fmt(b.runs)} lượt chấm` +
        `<br>chờ p50 ${secs(b.total_p50)} · p95 ${secs(b.total_p95)}<br>xếp hàng p95 ${secs(b.wait_p95)} · chấm p50 ${secs(b.serve_p50)}` +
        (b.busy ? `<br>${fmt(b.busy)} lần máy đầy` : '') + (b.errors ? `<br>${fmt(b.errors)} lượt lỗi` : '');
      tip.hidden = false;
      const r = el.getBoundingClientRect(), f = box.getBoundingClientRect();
      const left = Math.min(Math.max(0, r.left - f.left + r.width / 2 - 90), f.width - tip.offsetWidth);
      tip.style.left = `${left}px`;
    };
    box.querySelectorAll('.tf-hit').forEach((el) => {
      el.addEventListener('mouseenter', () => show(el));
      el.addEventListener('focus', () => show(el));
      el.addEventListener('mouseleave', () => { tip.hidden = true; });
      el.addEventListener('blur', () => { tip.hidden = true; });
    });
  }

  /* ---------- Máy LLM ---------- */
  async function loadLlm() {
    const d = await get('/api/admin/llm');
    $('llm-rows').innerHTML = d.providers.map((p) => `<tr data-name="${esc(p.name)}">
      <td><input type="checkbox" class="llm-on" aria-label="Bật ${esc(p.name)}" ${p.enabled ? 'checked' : ''}></td>
      <th scope="row">${esc(p.name)}<span class="hint"> ${esc(p.host)}</span>${p.cooldown_s ? ` <span class="badge badge-warning">nghỉ ${p.cooldown_s}s</span>` : ''}</th>
      <td><input type="text" class="llm-model" aria-label="Model của ${esc(p.name)}" value="${esc(p.model || '')}" data-saved="${esc(p.model || '')}"
          list="llm-models-${esc(p.name)}" placeholder="cần tên model" spellcheck="false"><datalist id="llm-models-${esc(p.name)}"></datalist>
        <button type="button" class="btn btn-ghost btn-sm llm-test">Thử kết nối</button> <span class="llm-check hint" aria-live="polite"></span></td>
      <td class="num">${fmt(p.inflight)}</td><td class="num">${fmt(p.calls)}</td>
      <td class="num">${p.errors ? `<strong class="text-danger">${fmt(p.errors)}</strong>` : '0'}</td>
      <td class="num">${fmt(p.tokens)}</td><td class="num">${p.avg_ms ? `${(p.avg_ms / 1000).toFixed(1)} s` : '—'}</td></tr>`).join('') ||
      '<tr><td colspan="8" class="hint">Chưa có API key nào trong .env của máy chủ (DEEPSEEK_API_KEY, OPENAI_API_KEY, ANTHROPIC_API_KEY…).</td></tr>';
    // hạn mức token (05/12/2026): 0 = không giới hạn; Quản trị luôn không giới hạn; tính lại từ 0 giờ giờ Việt Nam
    const lim = d.limits || {};
    $('lim-daily').value = lim.daily_tokens ?? 0;
    $('lim-user').value = lim.user_daily_tokens ?? 0;
    $('lim-note').textContent = `0 = không giới hạn. Quản trị không bị hai hạn mức này chặn.${(lim.saved || []).length ? '' : ' Đang dùng giá trị mặc định của máy chủ.'}`;
    $('llm-note').textContent = d.mode !== 'live' ? `Chế độ LLM: ${d.mode} (không gọi API thật).`
      : `${d.custom ? 'Theo cấu hình đã lưu' : 'Mặc định: một máy'}${d.daily_tokens ? ` · trần ${fmt(d.daily_tokens)} token/ngày, đã dùng ${fmt(d.used_today)}` : ''}`;
  }

  /* Danh sách model của máy (GET /models của chính máy đó) và Thử kết nối: một lời gọi ngắn trước khi lưu (báo cáo kiểm
     thử 03/12/2026, L21: gõ sai tên model làm hỏng mọi lượt chấm). */
  async function fillModels(row) {
    const list = row.querySelector('datalist');
    if (list.dataset.loaded) return;
    list.dataset.loaded = '1';
    try {
      const d = await get(`/api/admin/llm/models?name=${encodeURIComponent(row.dataset.name)}`);
      list.innerHTML = (d.models || []).map((m) => `<option value="${esc(m)}"></option>`).join('');
    } catch (e) { delete list.dataset.loaded; }
  }

  async function testLlm(row) {
    const model = row.querySelector('.llm-model').value.trim();
    const out = row.querySelector('.llm-check');
    out.textContent = 'Đang thử…';
    const r = model ? (await post('/api/admin/llm', { action: 'test', name: row.dataset.name, model })).result
      : { ok: false, error: 'chưa có tên model' };
    out.textContent = r.ok ? `${model}: được (${r.ms < 1000 ? `${r.ms} ms` : `${(r.ms / 1000).toFixed(1)} s`})` : `${model || row.dataset.name}: lỗi`;
    out.className = `llm-check hint${r.ok ? '' : ' text-danger'}`;
    out.title = r.error || '';
    return r;
  }

  async function saveLlm() {
    const rows = Array.from(document.querySelectorAll('#llm-rows tr[data-name]'));
    const enabled = rows.filter((r) => r.querySelector('.llm-on').checked).map((r) => r.dataset.name);
    const models = Object.fromEntries(rows.map((r) => [r.dataset.name, r.querySelector('.llm-model').value.trim()]));
    try {
      // máy đang bật mà đổi model: thử trước, lỗi thì không lưu gì
      for (const row of rows.filter((r) => enabled.includes(r.dataset.name)
        && r.querySelector('.llm-model').value.trim() !== r.querySelector('.llm-model').dataset.saved)) {
        const r = await testLlm(row);
        if (!r.ok) {
          $('llm-note').textContent = `Chưa lưu: máy ${row.dataset.name} không gọi được model “${models[row.dataset.name]}” (${r.error}).`;
          return;
        }
      }
      await post('/api/admin/llm', { enabled, models });
      await loadLlm();
      $('llm-note').textContent = `Đã lưu: ${enabled.length ? enabled.join(', ') : 'mặc định một máy'}.`;
    } catch (e) { $('llm-note').textContent = e.message; }
  }

  async function saveLimits() {
    const num = (id) => ($(id).value.trim() === '' ? null : Number($(id).value)); // ô trống: máy chủ báo lỗi, không hiểu là 0
    try {
      const r = await post('/api/admin/llm', { action: 'limits', daily_tokens: num('lim-daily'), user_daily_tokens: num('lim-user') });
      await loadLlm();
      $('lim-note').textContent = `Đã lưu: trần chung ${r.limits.daily_tokens ? fmt(r.limits.daily_tokens) : 'không giới hạn'}, ` +
        `mỗi người ${r.limits.user_daily_tokens ? fmt(r.limits.user_daily_tokens) : 'không giới hạn'} token/ngày. Có hiệu lực ngay.`;
    } catch (e) { $('lim-note').textContent = e.message; }
  }

  /* ---------- Tình trạng máy chủ: hai tầng (05/12/2026). Công khai là đúng những gì người ngoài đọc ở /api/health;
     chi tiết và trạng thái key ở /api/admin/health, chỉ Quản trị. Key thêm ở .env của máy chủ, web không ghi key. ---------- */
  const yes = (b) => (b ? 'có' : 'không');
  const dl = (rows) => rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(String(v))}</dd>`).join('');

  async function loadServer() {
    // X-Forwarded-For: máy chủ trả đúng bản người ngoài thấy qua Caddy, kể cả khi trang mở thẳng 127.0.0.1
    const [pub, d] = await Promise.all([fetch('/api/health', { headers: { 'X-Forwarded-For': '0.0.0.0' } }).then((r) => r.json()),
      get('/api/admin/health')]);
    $('sv-public').innerHTML = dl(Object.entries(pub).map(([k, v]) => [k, JSON.stringify(v)]));
    const sb = d.sandbox, t = d.tools, llm = d.llm, j = d.jobs;
    $('sv-private').innerHTML = dl([
      ['Sandbox', `${sb.mode}${sb.refused ? ' (từ chối chạy code)' : ''}`], ['DMOJ', yes(d.judge.dmoj)],
      ['LLM bật', yes(llm.available)], ['Đang bận', yes(d.busy)], ['Đăng nhập', yes(d.auth)],
      ['Vùng dữ liệu', d.db_region || '—'],
      ['Docker', `daemon ${yes(sb.daemon_up)}, image ${yes(sb.image_present)}`],
      ...(sb.jail_error ? [['Lỗi lồng cách ly', sb.jail_error]] : []),
      ['Worker', `${j.running}/${j.workers} đang chấm, ${j.waiting} chờ (hàng đợi ${j.queue})`],
      ['Công cụ', `g++ ${yes(t.gpp)}, clang++ ${yes(t.clangpp)}, llvm-cov ${yes(t.llvm_cov)}, libclang ${yes(t.libclang)}`],
      ['LLM', `${llm.mode}${llm.provider ? `, ${llm.provider} / ${llm.model || 'chưa có model'}` : ''}`],
      ...(llm.model_ignored ? [['Bỏ qua DOANTN_MODEL', llm.model_ignored]] : []),
      ['Token hôm nay', llm.daily_tokens ? `${fmt(llm.used_today)} / ${fmt(llm.daily_tokens)}` : 'không đặt trần'],
      ['Lời dặn LLM', llm.prompts], ['Cơ sở dữ liệu', d.db]]);
    // P6 (05/12/2026): máy khác (thường là máy phát triển) cũng ghi vào database này
    const other = Object.entries(d.db_shared || {});
    $('sv-shared').hidden = !other.length;
    $('sv-shared').textContent = other.length ? `Database này còn được máy ${other.map(([h, ts]) =>
      `${h} (lần cuối ${new Date(ts * 1000).toLocaleString('vi-VN')})`).join(', ')} dùng. Lượt chấm thử trên máy đó lẫn vào ` +
      'dữ liệu thật; cho máy phát triển một database riêng (deploy/README.md).' : '';
    $('sv-keys').innerHTML = d.keys.map((k) => `<tr data-name="${esc(k.name)}">
      <th scope="row">${esc(k.name)}${k.host ? `<span class="hint"> ${esc(k.host)}</span>` : ''}</th><td><code>${esc(k.env)}</code></td>
      <td>${k.set ? (k.tail ? `<code>…${esc(k.tail)}</code>` : 'đã đặt') : '<span class="hint">chưa đặt</span>'}</td>
      <td>${esc(k.model || '—')}</td>
      <td>${!k.set ? '—' : k.cooldown_s ? `<span class="badge badge-warning">nghỉ ${k.cooldown_s}s</span>` : k.enabled ? 'đang dùng' : 'không bật'}</td>
      <td class="num">${k.set ? fmt(k.tokens_today) : '—'}</td>
      <td>${k.set ? '<button type="button" class="btn btn-ghost btn-sm sv-ping">Gọi thử</button> <span class="sv-ping-out hint" aria-live="polite"></span>' : ''}</td></tr>`).join('');
  }

  async function pingKey(row) {
    const out = row.querySelector('.sv-ping-out');
    out.textContent = 'Đang gọi…';
    try {
      const r = (await post('/api/admin/health', { name: row.dataset.name })).result;
      out.textContent = r.ok ? `được, ${r.models} model (${r.ms < 1000 ? `${r.ms} ms` : `${(r.ms / 1000).toFixed(1)} s`})` : 'lỗi';
      out.className = `sv-ping-out hint${r.ok ? '' : ' text-danger'}`;
      out.title = r.error || '';
    } catch (e) { out.textContent = e.message; }
  }

  /* ---------- Người dùng ---------- */
  function renderUsers() {
    const q = $('usr-q').value.trim().toLowerCase();
    // tài khoản @tdmu.edu.vn chưa xác minh email đang chờ duyệt làm Giảng viên: đưa lên đầu (auth.trust_staff_email)
    const list = S.users.filter((u) => !q || `${u.email} ${u.name}`.toLowerCase().includes(q))
      .sort((a, b) => Number(!!b.staff_request) - Number(!!a.staff_request));
    const waiting = S.users.filter((u) => u.staff_request).length;
    $('usr-count').textContent = `${list.length}/${S.users.length} tài khoản` + (waiting ? ` · ${waiting} chờ duyệt Giảng viên` : '');
    $('usr-rows').innerHTML = list.map((u) => `<tr data-email="${esc(u.email)}"${u.disabled ? ' class="is-dim"' : ''}>
      <th scope="row">${esc(u.name || '—')}<span class="hint"> ${esc(u.email)}</span>${u.verified || !window.DoanAuth.state.verify ? '' : ' <span class="badge badge-warning" title="Chưa nhập mã gửi tới email">chưa xác minh</span>'}${u.staff_request
        ? ` <span class="badge badge-warning" title="Email @tdmu.edu.vn chưa được xác minh: chỉ là Sinh viên tới khi Quản trị duyệt. Hãy chắc đây là giảng viên thật trước khi duyệt.">chờ duyệt Giảng viên</span>
          <span class="usr-req"><button type="button" class="btn btn-secondary btn-sm usr-approve">Duyệt làm Giảng viên</button>
          <button type="button" class="btn btn-ghost btn-sm usr-deny">Từ chối</button></span>` : ''}</th>
      <td><select class="usr-role" aria-label="Vai trò của ${esc(u.email)}"${u.role === 'admin' ? ' disabled' : ''}>
        ${(u.role === 'admin' ? ['admin'] : ['student', 'staff']).map((r) => `<option value="${r}"${u.role === r ? ' selected' : ''}>${esc(window.DoanAuth.ROLE_VI[r])}</option>`).join('')}</select></td>
      <td class="num">${fmt(u.runs)}</td><td class="num">${fmt(u.tokens)}</td><td>${when(u.last_login)}</td><td>${when(u.last_seen || u.last_login)}</td>
      <td><input type="checkbox" class="usr-off" aria-label="Khóa ${esc(u.email)}" ${u.disabled ? 'checked' : ''}${u.role === 'admin' ? ' disabled' : ''}></td>
      <td>${u.role === 'admin' || u.email === S.me ? '' : `<button type="button" class="btn btn-ghost btn-sm usr-del" aria-label="Xóa tài khoản ${esc(u.email)}">Xóa</button>`}</td></tr>`).join('');
  }

  async function loadUsers() {
    S.users = (await get('/api/admin/users')).users;
    renderUsers();
  }

  async function updateUser(row, patch) {
    try {
      await post('/api/admin/users', { email: row.dataset.email, ...patch });
      await loadUsers();
    } catch (e) { DoanUI.alert(e.message); await loadUsers(); }
  }

  /* ---------- Kho đề (src/problemset.py): kho chung + kho riêng của từng giảng viên ---------- */
  const VIS_VI = { public: 'Kho chung', private: 'Kho riêng' };
  const metaOf = (pfx) => {
    const diff = $(`${pfx}-diff`).value;
    return { visibility: $(`${pfx}-vis`).value, description: $(`${pfx}-desc`).value, topic: $(`${pfx}-topic`).value,
      difficulty: diff ? Number(diff) : null, source: $(`${pfx}-src`).value };
  };

  function renderProblems() {
    const f = $('pb-filter').value;
    const q = $('pb-q').value.trim().toLowerCase();
    const list = (S.problems || []).filter((p) => (!f || (f === 'mine' ? p.mine : p.visibility === f && !(f === 'private' && p.mine)))
      && (!q || `${p.title} ${p.id} ${p.topic} ${p.owner || ''} ${p.description}`.toLowerCase().includes(q)));
    $('pb-count').textContent = list.length === (S.problems || []).length ? list.length : `${list.length}/${S.problems.length}`;
    $('pb-rows').innerHTML = list.map((p) => `<tr data-id="${esc(p.id)}"><th scope="row">${esc(p.title)}<span class="hint"> ${esc(p.id)}</span>${
        p.description ? `<span class="hint pb-desc">${esc(p.description)}</span>` : ''}</th>
      <td>${esc(VIS_VI[p.visibility] || p.visibility)}<span class="hint pb-desc">${p.mine ? 'của tôi' : p.owner ? esc(p.owner) : 'bộ đề có sẵn'}</span></td>
      <td>${esc(p.topic || '—')}${p.topic_from === 'roadmap' ? '<span class="hint" title="Chưa ghi chủ đề cho đề này: lấy tên chủ đề lộ trình chứa đề"> (theo lộ trình)</span>' : ''}${p.difficulty ? `<span class="hint"> · ${'★'.repeat(p.difficulty)}</span>` : ''}${p.source ? `<span class="hint pb-desc">${esc(p.source)}</span>` : ''}</td>
      <td class="num">${fmt(p.tests)}${p.club_tests ? `<span class="hint"> · ${fmt(p.club_tests)} CLB</span>` : ''}</td>
      <td class="pb-acts">${p.can_edit ? `<button type="button" class="btn btn-ghost btn-sm pb-edit">Sửa thông tin</button>
        <button type="button" class="btn btn-ghost btn-sm pb-tests">Thêm test</button>
        <button type="button" class="btn btn-ghost btn-sm pb-del">Xóa</button>` : '<span class="hint">chỉ người đăng sửa</span>'}</td></tr>`).join('') ||
      '<tr><td colspan="5" class="hint">Không có đề nào.</td></tr>';
    $('pb-topics').innerHTML = [...new Set((S.problems || []).map((p) => p.topic).filter(Boolean))].map((t) => `<option value="${esc(t)}">`).join('');
    // độ khó chỉ giảng viên đặt được (L23: cả kho để trống): nói rõ còn bao nhiêu đề mình sửa được mà chưa có
    const todo = (S.problems || []).filter((p) => p.can_edit && (!p.difficulty || !p.topic)).length;
    $('pb-missing').textContent = todo ? `${todo} đề bạn sửa được còn thiếu chủ đề hoặc độ khó: bấm Sửa thông tin để điền.` : '';
  }

  function editProblem(id) {
    const p = (S.problems || []).find((x) => x.id === id);
    if (!p) return;
    $('dlg-pb-title').textContent = `Thông tin đề: ${p.title}`;
    $('pbm-vis').value = p.visibility;
    $('pbm-desc').value = p.description || '';
    $('pbm-topic').value = p.topic || '';
    $('pbm-diff').value = p.difficulty ? String(p.difficulty) : '';
    $('pbm-src').value = p.source || '';
    $('pbm-note').textContent = '';
    $('pbm-form').dataset.id = id;
    $('dlg-pb').showModal();
  }

  async function saveProblemMeta(e) {
    e.preventDefault();
    try {
      await post('/api/admin/problems/meta', { id: $('pbm-form').dataset.id, ...metaOf('pbm') });
      $('dlg-pb').close();
      loadProblems();
    } catch (ex) { $('pbm-note').textContent = ex.message; }
  }

  async function loadProblems() {
    const d = await get('/api/problems');
    S.problems = d.problems;
    renderProblems();
    const seed = d.seed || {};
    $('pb-seed-note').textContent = seed.running ? `Đang tạo… ${seed.done || 0}/${seed.total || '?'}` : '';
    if (seed.running) setTimeout(loadProblems, 3000);
  }

  // file test → [{name, data: base64}] (zip giải nén ở máy chủ)
  function readFiles(list) {
    return Promise.all(Array.from(list || []).map((f) => new Promise((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => resolve({ name: f.webkitRelativePath || f.name, data: String(r.result).split(',')[1] || '' });
      r.onerror = () => reject(new Error(`Không đọc được ${f.name}`));
      r.readAsDataURL(f);
    })));
  }

  const mismatchNote = (out) => (out.reference_mismatch && out.reference_mismatch.length
    ? ` Lời giải tham chiếu in khác ${out.reference_mismatch.length} test CLB (${out.reference_mismatch.slice(0, 3).join(', ')}…): kiểm lại test hoặc đề nhiều đáp án.` : '');

  async function addTests(row, files) {
    const note = $('pb-row-note');
    note.textContent = `Đang gửi ${files.length} file vào ${row.dataset.id}…`;
    try {
      const out = await post('/api/admin/problems/tests', { id: row.dataset.id, tests: await readFiles(files) });
      note.textContent = `${row.dataset.id}: thêm ${fmt(out.added)} test` + (out.duplicates ? `, bỏ ${fmt(out.duplicates)} test trùng` : '') +
        `, gói có ${fmt(out.tests)} test.` + mismatchNote(out);
      loadProblems();
    } catch (ex) { note.textContent = ex.message; }
  }

  async function addProblem(e) {
    e.preventDefault();
    const note = $('pb-note');
    const btn = $('pb-add');
    btn.disabled = true;
    note.textContent = 'Đang đọc đề…';
    try {
      const prob = (await post('/api/ingest/paste', { text: $('pb-text').value })).problem;
      note.textContent = `Đọc được "${prob.title}" (${prob.samples.length} ví dụ). Đang kiểm lời giải và sinh test…`;
      const yaml = $('pb-yaml').value.trim();
      const tests = await readFiles($('pb-tests').files);
      if (!tests.length && !$('pb-ref').value.trim()) throw new Error('Cần lời giải đúng hoặc test của CLB');
      const out = await post('/api/packages/add', { problem: { ...prob, constraints_yaml: yaml || prob.constraints_yaml }, reference: $('pb-ref').value, tests,
        meta: metaOf('pb') });
      note.textContent = `Đã thêm "${out.problem || out.id}" vào ${(VIS_VI[(out.meta || {}).visibility] || 'kho đề').toLowerCase()}: ${fmt(out.tests)} test (${fmt(out.club_tests || 0)} của CLB, ${fmt(out.generated || 0)} máy sinh).` + mismatchNote(out);
      $('pb-form').reset();
      loadProblems();
    } catch (ex) { note.textContent = ex.message; } finally { btn.disabled = false; }
  }

  /* ---------- Lộ trình học (src/roadmap.py) ---------- */
  async function loadRoadmap() {
    const [d, p] = await Promise.all([get('/api/admin/roadmap'), get('/api/problems')]);
    S.rm = { topics: d.topics, skills: d.skills, pkgs: p.problems };
    $('rm-state').textContent = d.custom ? 'Đang dùng lộ trình giảng viên soạn.'
      : 'Đang dùng lộ trình mặc định: 24 bài benchmark, có trong Bộ đề CLB sau khi bấm "Tạo bộ đề mẫu".';
    $('rm-note').textContent = '';
    renderRoadmap();
  }

  // đọc ô nhập vào S.rm.topics (giữ chỗ trước khi vẽ lại); bài giữ đúng thứ tự đang hiện
  function rmCollect() {
    document.querySelectorAll('#rm-topics .rm-edit').forEach((el, i) => {
      Object.assign(S.rm.topics[i], {
        title: el.querySelector('.rm-t').value,
        note: el.querySelector('.rm-n').value,
        skills: Array.from(el.querySelectorAll('.rm-s:checked')).map((x) => x.value),
        problems: Array.from(el.querySelectorAll('.rm-p:checked')).map((x) => x.value)
      });
    });
  }

  function renderRoadmap() {
    const titles = Object.fromEntries(S.rm.pkgs.map((p) => [p.id, p.title]));
    const last = S.rm.topics.length - 1;
    $('rm-topics').innerHTML = S.rm.topics.map((t, i) => {
      const ids = [...t.problems, ...S.rm.pkgs.map((p) => p.id).filter((id) => !t.problems.includes(id))];
      const n = i + 1;
      return `<fieldset class="rm-edit"><legend>Chủ đề ${n}</legend>
        <div class="rm-edit-head"><label class="visually-hidden" for="rm-t-${n}">Tên chủ đề ${n}</label>
          <input type="text" id="rm-t-${n}" class="rm-t" maxlength="80" placeholder="Tên chủ đề" value="${esc(t.title)}">
          <button type="button" class="btn btn-ghost btn-sm" data-act="up" data-i="${i}" ${i ? '' : 'disabled'} aria-label="Đưa chủ đề ${n} lên">↑</button>
          <button type="button" class="btn btn-ghost btn-sm" data-act="down" data-i="${i}" ${i < last ? '' : 'disabled'} aria-label="Đưa chủ đề ${n} xuống">↓</button>
          <button type="button" class="btn btn-ghost btn-sm" data-act="del" data-i="${i}">Xóa</button></div>
        <label class="visually-hidden" for="rm-n-${n}">Ghi chú chủ đề ${n}</label>
        <textarea id="rm-n-${n}" class="rm-n" rows="2" maxlength="400" placeholder="Ghi chú cho sinh viên (tùy chọn)">${esc(t.note)}</textarea>
        <div class="rm-skills"><span class="hint">Luyện nhóm lỗi:</span>${Object.entries(S.rm.skills).map(([k, label]) =>
          `<label><input type="checkbox" class="rm-s" value="${esc(k)}" ${t.skills.includes(k) ? 'checked' : ''}> ${esc(label)}</label>`).join('')}</div>
        <details class="disclosure"><summary>Bài (${t.problems.length} đã chọn)</summary><div class="rm-pick">${ids.map((id) =>
          `<label><input type="checkbox" class="rm-p" value="${esc(id)}" ${t.problems.includes(id) ? 'checked' : ''}> ${esc(titles[id] || id)}` +
          `${titles[id] ? '' : ' <span class="text-danger">(chưa có trong bộ đề)</span>'}</label>`).join('') || '<span class="hint">Bộ đề CLB trống.</span>'}</div></details>
      </fieldset>`;
    }).join('') || '<p class="hint">Chưa có chủ đề nào.</p>';
  }

  function rmAct(e) {
    const b = e.target.closest('[data-act]');
    if (!b) return;
    rmCollect();
    const i = Number(b.dataset.i);
    const list = S.rm.topics;
    if (b.dataset.act === 'del') list.splice(i, 1);
    else {
      const j = b.dataset.act === 'up' ? i - 1 : i + 1;
      [list[i], list[j]] = [list[j], list[i]];
    }
    renderRoadmap();
  }

  async function saveRoadmap(reset) {
    const note = $('rm-note');
    if (reset && !(await DoanUI.confirm('Lộ trình đang soạn sẽ bị bỏ.', { title: 'Dùng lộ trình mặc định?', ok: 'Dùng mặc định', danger: true }))) return;
    if (!reset) rmCollect();
    try {
      const out = await post('/api/admin/roadmap', reset ? { reset: true } : { topics: S.rm.topics });
      await loadRoadmap();
      note.textContent = reset ? 'Đã quay về lộ trình mặc định.' : `Đã lưu ${out.topics.length} chủ đề.`;
    } catch (ex) { note.textContent = ex.message; }
  }

  /* ---------- Kho ghi chú cho hỏi đáp (src/explainer/knowledge.py) ---------- */
  const KB_LANG = { '': 'Mọi ngôn ngữ', cpp: 'Chỉ C++', python: 'Chỉ Python' };

  async function loadKnowledge() {
    if (!S.classes) await loadClasses().catch(() => { S.classes = []; });
    const sel = $('kb-scope');
    const cur = sel.value;
    sel.innerHTML = '<option value="">Kho chung</option>' + S.classes.filter((c) => !c.archived).map((c) =>
      `<option value="${c.id}">Lớp ${esc(c.name)}</option>`).join('');
    sel.value = S.classes.some((c) => String(c.id) === cur) ? cur : '';
    const cid = sel.value;
    const d = await get(`/api/admin/knowledge${cid ? `?class=${encodeURIComponent(cid)}` : ''}`);
    S.kb = { notes: d.notes, skills: d.skills, cls: cid, edit: d.can_edit !== false };
    const name = cid ? sel.options[sel.selectedIndex].textContent : '';
    $('kb-state').textContent = cid
      ? `Ghi chú của ${name}: ${d.notes.length}/${d.max} ghi chú. Sinh viên lớp này hỏi đáp thì trợ giảng tra các ghi chú này trước kho chung.`
      : `${d.custom ? 'Đang dùng kho đã sửa' : 'Đang dùng kho mặc định'}: ${d.notes.length} ghi chú.` +
        `${S.kb.edit ? '' : ' Chỉ Quản trị sửa kho chung; chọn một lớp ở ô Kho để viết ghi chú cho lớp đó.'}`;
    S.kb.suggest = d.suggestions || [];
    $('kb-add').hidden = !S.kb.edit;
    $('kb-save').hidden = !S.kb.edit;
    $('kb-reset').hidden = !S.kb.edit || !!cid;
    $('kb-note').textContent = '';
    renderKnowledge();
  }

  /* Gợi ý từ nhóm lỗi lớp hay mắc: giảng viên bấm Thêm thì ghi chú kho chung được chép vào ghi chú của lớp (chưa lưu). */
  function renderKbSuggest() {
    const taken = new Set(S.kb.notes.map((n) => n.id));
    const list = (S.kb.suggest || []).filter((s) => !taken.has(s.note.id));
    $('kb-suggest').innerHTML = !S.kb.cls ? '' : list.length ? `<div class="callout callout-info"><p><strong>Gợi ý từ lỗi của lớp
      (14 ngày gần nhất)</strong></p><ul class="kb-sug">${list.map((s) => `<li><span>${fmt(s.students)} sinh viên mắc
      <strong>${esc(s.label)}</strong>: chép ghi chú “${esc(s.note.title)}” của kho chung vào lớp để sửa cho hợp lớp mình.</span>
      <button type="button" class="btn btn-secondary btn-sm" data-kb-take="${esc(s.note.id)}">Thêm vào lớp</button></li>`).join('')}</ul></div>`
      : '<p class="hint">Chưa có gợi ý: lớp chưa có lỗi nào lặp lại trong 14 ngày (tính bài nộp vào bộ đề lớp), hoặc lớp đã có ghi chú cho các nhóm lỗi đó.</p>';
  }

  function kbCollect() {
    document.querySelectorAll('#kb-notes .rm-edit').forEach((el, i) => {
      Object.assign(S.kb.notes[i], {
        title: el.querySelector('.kb-t').value,
        lang: el.querySelector('.kb-l').value,
        keys: el.querySelector('.kb-k').value,
        body: el.querySelector('.kb-b').value,
        ask: el.querySelector('.kb-a').value,
        groups: Array.from(el.querySelectorAll('.kb-g:checked')).map((x) => x.value)
      });
    });
  }

  function renderKnowledge() {
    const last = S.kb.notes.length - 1;
    renderKbSuggest();
    $('kb-notes').innerHTML = S.kb.notes.map((t, i) => {
      const n = i + 1;
      return `<fieldset class="rm-edit"${S.kb.edit ? '' : ' disabled'}><legend>Ghi chú ${n}</legend>
        <div class="rm-edit-head"><label class="visually-hidden" for="kb-t-${n}">Tên ghi chú ${n}</label>
          <input type="text" id="kb-t-${n}" class="kb-t" maxlength="80" placeholder="Tên ghi chú" value="${esc(t.title)}">
          <label class="visually-hidden" for="kb-l-${n}">Ngôn ngữ ghi chú ${n}</label>
          <select id="kb-l-${n}" class="kb-l">${Object.entries(KB_LANG).map(([k, label]) =>
            `<option value="${esc(k)}" ${t.lang === k ? 'selected' : ''}>${esc(label)}</option>`).join('')}</select>
          <button type="button" class="btn btn-ghost btn-sm" data-act="up" data-i="${i}" ${i ? '' : 'disabled'} aria-label="Đưa ghi chú ${n} lên">↑</button>
          <button type="button" class="btn btn-ghost btn-sm" data-act="down" data-i="${i}" ${i < last ? '' : 'disabled'} aria-label="Đưa ghi chú ${n} xuống">↓</button>
          <button type="button" class="btn btn-ghost btn-sm" data-act="del" data-i="${i}">Xóa</button></div>
        <label class="visually-hidden" for="kb-b-${n}">Nội dung ghi chú ${n}</label>
        <textarea id="kb-b-${n}" class="kb-b" rows="4" maxlength="800" placeholder="Nội dung: kiến thức chung về kiểu lỗi, không viết lời giải">${esc(t.body)}</textarea>
        <label class="visually-hidden" for="kb-a-${n}">Câu tự kiểm tra ghi chú ${n}</label>
        <input type="text" id="kb-a-${n}" class="kb-a" maxlength="240" placeholder="Câu tự kiểm tra cho sinh viên (tùy chọn)" value="${esc(t.ask)}">
        <label class="visually-hidden" for="kb-k-${n}">Từ khóa ghi chú ${n}</label>
        <input type="text" id="kb-k-${n}" class="kb-k" maxlength="200" placeholder="Từ khóa để tra (không cần dấu), cách nhau bằng dấu cách" value="${esc(t.keys)}">
        <div class="rm-skills"><span class="hint">Dùng cho nhóm lỗi:</span>${Object.entries(S.kb.skills).map(([k, label]) =>
          `<label><input type="checkbox" class="kb-g" value="${esc(k)}" ${t.groups.includes(k) ? 'checked' : ''}> ${esc(label)}</label>`).join('')}</div>
      </fieldset>`;
    }).join('') || (S.kb.cls ? '<p class="hint">Lớp chưa có ghi chú riêng: trợ giảng dùng kho chung.</p>'
      : '<p class="hint">Kho trống: trợ giảng trả lời chỉ dựa trên bằng chứng của lượt chấm.</p>');
  }

  async function saveKnowledge(reset) {
    const note = $('kb-note');
    if (reset && !(await DoanUI.confirm('Kho ghi chú đang sửa sẽ bị bỏ.', { title: 'Dùng kho ghi chú mặc định?', ok: 'Dùng mặc định', danger: true }))) return;
    if (!reset) kbCollect();
    try {
      const body = reset ? { reset: true } : { notes: S.kb.notes };
      if (S.kb.cls) body.class = Number(S.kb.cls);
      const out = await post('/api/admin/knowledge', body);
      await loadKnowledge();
      note.textContent = reset ? 'Đã quay về kho mặc định.' : `Đã lưu ${out.notes.length} ghi chú${S.kb.cls ? ' của lớp' : ''}.`;
    } catch (ex) { note.textContent = ex.message; }
  }

  /* ---------- Bài nộp ---------- */
  function renderSubs() {
    const q = $('sub-q').value.trim().toLowerCase();
    const list = S.subs.filter((s) => !q || `${s.email} ${s.problem} ${s.verdict}`.toLowerCase().includes(q));
    $('sub-rows').innerHTML = window.DoanAuth.subRows(list, { email: true, action: 'Xem' }) ||
      '<tr><td colspan="5" class="hint">Chưa có bài nộp.</td></tr>';
  }

  /* ---------- Việc cần làm (src/dashboard.py todo) ---------- */
  const icon = (name, cls) => window.DoanIcon(name, cls);
  const initials = (name, email) => (name || email.split('@')[0]).trim().split(/\s+/).slice(-2).map((w) => w[0]).join('').toUpperCase();
  const avatar = (name, email) => `<span class="av" aria-hidden="true">${esc(initials(name, email))}</span>`;
  const who = (name, email) => esc(name || email.split('@')[0]);
  function ago(ts) {
    const s = Date.now() / 1000 - ts;
    if (s < 3600) return `${Math.max(1, Math.round(s / 60))} phút trước`;
    if (s < 86400) return `${Math.round(s / 3600)} giờ trước`;
    return s < 2 * 86400 ? 'hôm qua' : `${Math.floor(s / 86400)} ngày trước`;
  }

  function homeCard(c) {
    return `<section class="todo${c.urgent ? ' is-urgent' : ''}" aria-labelledby="todo-${c.key}">
      <div class="todo-ic">${icon(c.icon)}</div>
      <div class="todo-head"><h3 id="todo-${c.key}">${esc(c.title)}</h3><p>${esc(c.desc)}</p></div>
      <span class="todo-num" aria-label="${fmt(c.count)} mục">${fmt(c.count)}</span>
      <ul class="todo-list">${c.items.join('')}</ul>
      ${c.count > c.items.length ? `<button type="button" class="adm-link todo-more" data-go="${c.more}">Xem cả ${fmt(c.count)} ${icon('arrow-right')}</button>` : ''}
    </section>`;
  }

  const HOME_BOXES = ['home-todo', 'home-act', 'home-solved', 'home-due', 'home-groups'];

  async function loadHome() {
    // khung chờ trong lúc tải (báo cáo kiểm thử 03/12/2026, L18: trước đây là các ô trống, không biết đang tải hay
    // không có gì); lần tải lại theo bộ lọc giữ nội dung cũ tới khi có dữ liệu mới
    const pane = document.querySelector('[data-pane="home"]');
    pane.setAttribute('aria-busy', 'true');
    const skel = '<div class="skel" aria-hidden="true"><i></i><i></i></div>';
    HOME_BOXES.forEach((id) => { if (!$(id).innerHTML.trim()) $(id).innerHTML = skel; });
    let d;
    try {
      if (!S.classes) await loadClasses().catch(() => { S.classes = []; });
      const params = filterParams();
      d = await get(`/api/admin/todo${params.toString() ? `?${params}` : ''}`);
    } catch (e) {
      HOME_BOXES.forEach((id) => { if ($(id).querySelector('.skel')) $(id).innerHTML = ''; });
      throw e;
    } finally {
      pane.removeAttribute('aria-busy');
    }
    if (d.auth === false) {
      $('home-note').textContent = 'Máy chủ đang tắt đăng nhập nên không có lớp học và việc cần làm.';
      HOME_BOXES.forEach((id) => { $(id).innerHTML = ''; });
      return;
    }
    $('home-note').textContent = !d.students ? 'Chưa có sinh viên nào trong phạm vi này. Tạo lớp ở Lớp học › Quản lý lớp rồi phát mã cho sinh viên.' : '';
    const chip = (t) => `<span class="chip-s">${t}</span>`;
    const link = (label, attrs) => `<button type="button" class="adm-link" ${attrs}>${label} ${icon('arrow-right')}</button>`;
    const cards = [
      { key: 'reports', icon: 'flag', urgent: true, title: 'Báo kết quả sai chưa xem', more: 'reports', count: d.reports.count,
        desc: 'Sinh viên cho rằng hệ thống chấm sai. Kết luận giúp em biết nên sửa code hay không.',
        items: d.reports.items.map((r, i) => `<li>${avatar(r.name, r.email)}<span>${who(r.name, r.email)} · <b>${esc(r.problem || 'Đề không tên')}</b></span>` +
          `${chip(esc(ago(r.ts)))}<span class="todo-act"><button type="button" class="btn ${i ? 'btn-ghost' : 'btn-primary'} btn-sm" data-go="reports">${i ? 'Xem' : 'Xem và kết luận'}</button></span></li>`) },
      { key: 'stuck', icon: 'life-buoy', title: 'Bạn đang kẹt', more: 'progress', count: d.stuck.count,
        desc: `Nộp cùng một bài từ ${d.stuck.threshold} lần trở lên mà chưa AC.`,
        items: d.stuck.items.map((x) => `<li>${avatar(x.name, x.email)}<span><button type="button" class="adm-link" data-student="${esc(x.email)}">${who(x.name, x.email)}</button> · <b>${esc(x.title)}</b></span>` +
          `${chip(`${fmt(x.n)} lần`)}${x.help ? chip(x.help >= 5 ? 'đã xem lời giải' : `đã mở gợi ý ${x.help}`) : ''}` +
          `${x.asks ? chip(`${icon('message-circle')} hỏi trợ giảng`) : ''}<span class="todo-act">${link('Mở bài nộp', `data-sub="${esc(x.sid)}"`)}</span></li>`) },
      { key: 'idle', icon: 'moon-star', title: 'Lâu không thấy nộp bài', more: 'progress', count: d.idle.count,
        desc: `Không nộp gì trong ${d.idle.days} ngày, hoặc chưa nộp bài nào từ khi vào lớp.`,
        items: d.idle.items.map((x) => `<li>${avatar(x.name, x.email)}<span><button type="button" class="adm-link" data-student="${esc(x.email)}">${who(x.name, x.email)}</button></span>` +
          `${chip(x.days == null ? 'chưa nộp bài nào' : `lần cuối ${fmt(x.days)} ngày trước`)}<span class="todo-act">${link('Xem bạn này', `data-student="${esc(x.email)}"`)}</span></li>`) },
      { key: 'unhelpful', icon: 'message-square-warning', title: 'Trợ giảng bị đánh giá “Không ích”', more: 'learning', count: d.unhelpful.count,
        desc: 'Câu trả lời sai hay khó hiểu thì thêm ghi chú cho lớp ở Nội dung › Kho ghi chú.',
        items: d.unhelpful.items.map((a) => `<li><span>“${esc(a.question)}”</span>${chip(esc(QA_INTENT_VI[a.intent] || a.intent))}` +
          `<span class="todo-act">${link('Đọc câu trả lời', 'data-go="learning"')}</span></li>`) },
      { key: 'refl', icon: 'pen-line', title: 'Câu tự giải thích', more: 'learning', count: d.reflections.count,
        desc: 'Sau khi sửa được bài, sinh viên viết một câu: sai vì đâu, đã sửa gì. Câu nói sai nguyên nhân là chỗ nên trao đổi.',
        items: d.reflections.items.map((x) => `<li>${avatar(x.name, x.email)}<span>${who(x.name, x.email)} · <b>${esc(x.title)}</b>: “${esc(x.text)}”</span>` +
          `<span class="todo-act">${link('Xem', `data-sub="${esc(x.sid)}"`)}</span></li>`) }
    ];
    if (d.judge_errors) {
      cards.push({ key: 'je', icon: 'circle-alert', title: 'Bài nộp bị lỗi máy chấm', more: 'subs', count: d.judge_errors,
        desc: 'Máy chấm không chạy được lượt chấm (JE); sinh viên không nhận được kết quả.', items: [] });
    }
    if (d.llm && d.llm.errors) {
      cards.push({ key: 'llm', icon: 'cpu', title: 'Máy LLM lỗi trong 24 giờ', more: 'llm', count: d.llm.errors,
        desc: `${fmt(d.llm.errors)} / ${fmt(d.llm.calls)} lời gọi bị lỗi. Xem máy nào lỗi ở Hệ thống › Máy LLM.`, items: [] });
    }
    const open = cards.filter((c) => c.count);
    const done = cards.filter((c) => !c.count).map((c) => c.title.replace(/ chưa xem$/, ''));
    if (!d.judge_errors) done.push('không có bài nộp bị lỗi máy chấm');
    if (d.llm && !d.llm.errors) done.push(`Máy LLM chạy bình thường (${fmt(d.llm.calls)} lời gọi trong 24 giờ, không lỗi)`);
    $('home-todo').innerHTML = open.map(homeCard).join('') +
      (done.length ? `<p class="todo-done">${icon('circle-check')}<span><b>Không có việc:</b> ${esc(done.join(' · '))}</span></p>` : '');
    const hour = new Date().getHours();
    const cls = S.classes.find((c) => String(c.id) === $('f-class').value);
    $('home-hi').textContent = `Chào buổi ${hour < 11 ? 'sáng' : hour < 13 ? 'trưa' : hour < 18 ? 'chiều' : 'tối'}`;
    $('home-sub').innerHTML = open.length
      ? `${esc(cls ? `Lớp ${cls.name}` : 'Các lớp của bạn')} có <b>${fmt(open.length)} việc</b> cần xem. Việc gấp ở trên cùng.`
      : `${esc(cls ? `Lớp ${cls.name}` : 'Các lớp của bạn')} không có việc nào cần xem.`;
    const badge = $('nav-todo');
    badge.hidden = !open.length;
    badge.textContent = fmt(open.length);
    $('home-act-title').textContent = `Lớp ${spanLabel()}`;
    const a = d.activity;
    $('home-act').innerHTML = [[`${fmt(a.active)}/${fmt(d.students)}`, 'bạn có nộp bài'], [fmt(a.submissions), 'lượt nộp'],
      [fmt(a.asks), 'câu hỏi trợ giảng']].map(([n, l]) => `<div><b>${n}</b><span>${l}</span></div>`).join('');
    const bar = (n, of) => `<span class="bar" aria-hidden="true"><i style="width:${of ? Math.round((100 * n) / of) : 0}%"></i></span>`;
    $('home-solved').innerHTML = d.solved.map((p) => `<div class="prow"><span>${esc(p.title)}</span>${bar(p.ac, d.students)}` +
      `<span class="num">${fmt(p.ac)}/${fmt(d.students)}</span></div>`).join('') || '<p class="hint">Chưa giao đề nào cho lớp.</p>';
    $('home-due').innerHTML = d.due.map((p) => `<div class="krow"><span><b>${esc(p.title)}</b> · hạn ${esc(day(p.due))}</span>` +
      `<span>${fmt(p.ac)}/${fmt(d.students)} AC</span></div>`).join('') || (d.solved.some((p) => p.due)
      ? '<p class="hint">Không có bài nào sắp tới hạn.</p>'
      : '<p class="hint">Chưa có hạn nộp nào. Đặt hạn cho từng đề ở Lớp học › Quản lý lớp, nút Bộ đề lớp.</p>');
    $('home-groups-title').textContent = `Lỗi lớp hay mắc (${d.error_days} ngày)`;
    $('home-groups').innerHTML = d.groups.slice().sort((x, y) => y.students - x.students).slice(0, 4).map((g) =>
      `<div class="krow"><span>${esc(g.label)}</span><b>${fmt(g.students)} bạn</b></div>`).join('') || '<p class="hint">Chưa có lỗi nào.</p>';
  }

  /* ---------- Tiến độ (src/progress.py) ---------- */
  const NEED_VI = { stuck: 'kẹt', idle: 'ngừng nộp', never: 'chưa nộp bài nào' };

  async function loadProgress() {
    if (!S.classes) await loadClasses().catch(() => { S.classes = []; });
    const params = filterParams();
    const q = params.toString() ? `?${params}` : '';
    $('pg-csv').setAttribute('href', `/api/admin/progress.csv${q}`);
    const d = await get(`/api/admin/progress${q}`);
    $('pg-note').textContent = d.auth === false ? 'Máy chủ đang tắt đăng nhập nên không có dữ liệu theo sinh viên.'
      : !d.students.length ? 'Chưa có sinh viên nào trong phạm vi này. Tạo lớp ở Lớp học › Quản lý lớp rồi phát mã cho sinh viên.'
        : !(d.problems || []).length ? 'Chưa có đề nào trong bộ đề lớp: bạn chỉ thấy bài nộp vào các đề đã giao. Giao đề ở Lớp học › Quản lý lớp, nút Bộ đề lớp.'
        : d.truncated ? 'Số bài nộp vượt mức đọc của bảng; chọn một lớp để xem đủ.' : '';
    $('pg-groups-title').textContent = `Nhóm lỗi của lớp (${d.error_days || 14} ngày gần nhất) và ai cần hỗ trợ`;
    const total = d.students.length;
    $('pg-groups').innerHTML = (d.groups || []).map((g) =>
      `<li class="${g.students ? '' : 'is-zero'}" data-group="${esc(g.group)}" title="${esc(g.emails.join(', '))}"><span class="stat-num">${fmt(g.students)}</span><span class="stat-lab">${esc(g.label)}</span>` +
      `<span class="hint">${total ? `trên ${fmt(total)} sinh viên` : ''}</span></li>`).join('');
    // đang lọc ngày thì API chỉ đếm bài nộp trong khoảng đó: không có bài nộp chưa chắc là "chưa nộp bài nào"
    S.pgWin = params.has('from') || params.has('to');
    const never = S.pgWin ? 'không nộp trong khoảng này' : NEED_VI.never;
    $('pg-need').innerHTML = (d.need_help || []).map((n) => {
      const name = esc(n.name ? `${n.name} (${n.email})` : n.email);
      const why = n.why === 'stuck' ? `nộp từ ${d.stuck_submits} lần chưa AC: ${esc(n.problems.join(', '))}`
        : n.why === 'idle' ? `${fmt(n.days)} ngày chưa nộp bài` : never;
      return `<li><span class="badge badge-warning">${esc(n.why === 'never' ? never : NEED_VI[n.why] || n.why)}</span> ${name} · ${why}</li>`;
    }).join('') || '<li class="hint">Không có ai.</li>';
    ['pg-legend-n', 'pg-legend-n2'].forEach((id) => { $(id).textContent = fmt(d.stuck_submits); });
    S.pg = d;
    renderGrid();
  }

  /* Lưới sinh viên × bài (cách A, mockup m_e3): ô có nền nhạt + biểu tượng + số lần nộp, để in đen trắng hay người khó
     phân biệt màu vẫn đọc được (WCAG 1.4.1). Bấm ô mở thẻ chi tiết; tìm và lọc "chỉ hiện" chạy ngay trên trình duyệt. */
  function cellState(c, d) {
    if (!c) return 'none';
    if (c.status === 'ac') return 'ac';
    return c.n >= d.stuck_submits ? 'stuck' : 'tried';
  }
  const CELL_ICON = { ac: 'check', tried: 'x', stuck: 'circle-alert', none: 'minus' };
  const helpTag = (c) => (c.help >= 5 ? 'LG' : c.help ? `G${c.help}` : '');

  function cellLabel(c, d) {
    return `${c.status === 'ac' ? 'Đã AC' : 'Chưa AC'}, ${c.n} lần nộp${c.group ? `, lỗi gần nhất: ${d.skills[c.group] || c.group}` : ''}` +
      `${c.help ? `, ${c.help >= 5 ? 'đã xem lời giải' : `gợi ý bậc ${c.help}`}` : ''}${c.asks ? `, ${c.asks} câu hỏi trợ giảng` : ''}`;
  }

  // giảng viên / Quản trị vào lớp để thử: vẫn ở danh sách lớp, không vào số liệu (báo cáo 03/12/2026, L06)
  const TESTER_NOTE = ' <span class="hint">· tài khoản thử, không tính vào thống kê</span>';

  function renderGrid() {
    const d = S.pg;
    if (!d || d.auth === false) return;
    closePop();
    const probs = d.problems || [];
    const total = d.students.length;
    const ac = (key) => d.students.filter((st) => ((d.cells[st.email] || {})[key] || {}).status === 'ac').length;
    // Quản trị chưa chọn lớp: cột bài lấy theo lộ trình chung, không phải bộ đề lớp nào (L06)
    const src = d.source === 'roadmap' ? 'bài theo lộ trình chung' : 'bài trong bộ đề';
    $('pg-sum').textContent = `${fmt(total)} sinh viên · ${fmt(probs.filter((p) => p.assigned).length)} ${src}`;
    $('pg-head').innerHTML = `<tr><th scope="col" class="pg-who">Sinh viên</th>${probs.map((p) => {
      const n = ac(p.key);
      return `<th scope="col" class="pg-prob${p.assigned ? '' : ' is-extra'}" title="${esc(p.title)}${p.assigned ? '' : ' (ngoài bộ đề lớp)'}">` +
        `<span class="pg-pt">${esc(p.title)}</span>${p.due ? `<small>hạn ${esc(day(p.due))}</small>` : '<small>&nbsp;</small>'}` +
        `<span class="bar" aria-hidden="true"><i style="width:${total ? Math.round((100 * n) / total) : 0}%"></i></span>` +
        `<small>${fmt(n)}/${fmt(total)} AC</small></th>`;
    }).join('')}</tr>`;
    const q = $('pg-q').value.trim().toLowerCase();
    const show = $('pg-show').value;
    const idle = new Set((d.need_help || []).filter((n) => n.why !== 'stuck').map((n) => n.email));
    const none = S.pgWin ? 'Không nộp trong khoảng này' : 'Chưa nộp';
    const rows = d.students.filter((st) => {
      if (q && !`${st.name} ${st.email}`.toLowerCase().includes(q)) return false;
      const row = d.cells[st.email] || {};
      if (show === 'stuck') return Object.values(row).some((c) => cellState(c, d) === 'stuck');
      if (show === 'idle') return idle.has(st.email);
      return true;
    });
    $('pg-rows').innerHTML = rows.map((st) => {
      const row = d.cells[st.email] || {};
      const tds = probs.map((p) => {
        const c = row[p.key];
        const k = cellState(c, d);
        if (!c) return `<td><span class="pg-cell is-none" title="${none}">${icon('minus')}<span class="visually-hidden">${none}</span></span></td>`;
        const tag = helpTag(c);
        const label = cellLabel(c, d);
        return `<td><button type="button" class="pg-cell pg-btn is-${k}" data-status="${k}" data-sid="${esc(c.sid)}" data-email="${esc(st.email)}" data-key="${esc(p.key)}"` +
          ` title="${esc(label)}" aria-label="${esc(`${st.name || st.email}, ${p.title}: ${label}`)}">${icon(CELL_ICON[k])}<span class="pg-n">${fmt(c.n)}</span>` +
          `${tag ? `<sup>${tag}</sup>` : ''}${c.asks ? `<span class="pg-q">${icon('message-circle')}</span>` : ''}</button></td>`;
      }).join('');
      return `<tr><th scope="row" class="pg-who" title="${esc(st.email)}">${avatar(st.name, st.email)}` +
        `<button type="button" class="adm-link pg-name" data-student="${esc(st.email)}">${who(st.name, st.email)}</button>` +
        `<small>${st.last ? esc(ago(st.last)) : none.toLowerCase()}</small></th>${tds}</tr>`;
    }).join('') || `<tr><td colspan="${probs.length + 1}" class="hint">${d.students.length ? 'Không có bạn nào khớp.' : 'Chưa có dữ liệu.'}</td></tr>`;
  }

  function closePop() {
    const pop = $('pg-pop');
    if (pop.hidden) return;
    pop.hidden = true;
    const from = document.querySelector('.pg-btn.is-open');
    if (from) from.classList.remove('is-open');
  }

  function openPop(btn) {
    const d = S.pg;
    const st = d.students.find((x) => x.email === btn.dataset.email);
    const p = d.problems.find((x) => x.key === btn.dataset.key);
    const c = d.cells[st.email][p.key];
    const k = cellState(c, d);
    closePop();
    btn.classList.add('is-open');
    const pop = $('pg-pop');
    const facts = [
      c.status === 'ac' ? `Đã AC sau ${c.n} lần nộp` : `Chưa AC sau ${c.n} lần nộp${k === 'stuck' ? ' (đang kẹt)' : ''}`,
      c.group ? `Lỗi ở lần sai gần nhất: ${d.skills[c.group] || c.group}` : '',
      c.help ? (c.help >= 5 ? 'Đã xem lời giải' : `Đã mở gợi ý tới bậc ${c.help}`) : 'Chưa mở gợi ý nào',
      c.asks ? `Đã hỏi trợ giảng ${c.asks} câu` : ''
    ].filter(Boolean);
    pop.innerHTML = `<h3 id="pg-pop-h">${who(st.name, st.email)} · ${esc(p.title)}</h3>` +
      `<p><span class="pg-cell is-${k} pg-inline">${icon(CELL_ICON[k])}${fmt(c.n)} lần</span></p>` +
      `<ul>${facts.map((f) => `<li>${esc(f)}</li>`).join('')}</ul>` +
      `<div class="action-row"><button type="button" class="btn btn-primary btn-sm" data-sub="${esc(c.sid)}">Mở bài nộp gần nhất</button>` +
      `<button type="button" class="btn btn-secondary btn-sm" data-student="${esc(st.email)}">Trang của bạn này</button>` +
      `<button type="button" class="btn btn-ghost btn-sm" data-pop-close>Đóng</button></div>`;
    pop.hidden = false;
    const wrap = pop.parentElement.getBoundingClientRect();
    const r = btn.getBoundingClientRect();
    const w = pop.offsetWidth;
    let left = r.right - wrap.left + 8;
    if (left + w > wrap.width) left = Math.max(0, r.left - wrap.left - w - 8);
    if (wrap.width < 600) left = Math.max(0, Math.min(r.left - wrap.left, wrap.width - w));
    pop.style.left = `${left}px`;
    pop.style.top = `${r.top - wrap.top + (wrap.width < 600 ? r.height + 6 : 0)}px`;
    pop.querySelector('[data-sub]').focus();
  }

  /* ---------- Trang một sinh viên (src/dashboard.py student; mockup m_e5) ---------- */
  function openStudent(email) {
    S.student = email;
    show('student');
  }

  async function loadStudent() {
    if (!S.student) { show('progress'); return; }
    if (!S.classes) await loadClasses().catch(() => { S.classes = []; });
    const params = filterParams(false);
    params.set('email', S.student);
    // xóa trang của bạn trước khi tải: tải lỗi (403, mất mạng) thì không còn tên và ô nhận xét của bạn cũ để gửi nhầm
    S.stu = null;
    S.stuTarget = null;
    $('stu-cm-form').hidden = true;
    $('stu-flag').hidden = true;
    ['stu-name', 'stu-crumb', 'stu-av', 'stu-meta', 'stu-flag', 'stu-cm-for', 'stu-cm-note', 'stu-note']
      .forEach((id) => { $(id).textContent = ''; });
    ['stu-kpis', 'stu-cells', 'stu-timeline', 'stu-groups', 'stu-refl'].forEach((id) => { $(id).innerHTML = ''; });
    const want = S.student;
    const d = await get(`/api/admin/student?${params}`);
    if (S.student !== want) return;  // đã bấm sang bạn khác khi chờ: bỏ phản hồi cũ, không vẽ đè lên trang bạn mới
    if (d.auth === false) { $('stu-note').textContent = 'Máy chủ đang tắt đăng nhập nên không có dữ liệu theo sinh viên.'; return; }
    S.stu = d;
    const name = d.name || d.email.split('@')[0];
    $('stu-crumb').textContent = name;
    $('stu-av').textContent = initials(d.name, d.email);
    $('stu-name').textContent = name;
    $('stu-meta').textContent = `${d.email}${d.classes.length ? ` · ${d.classes.map((c) => c.name).join(', ')}` : ''}` +
      ` · ${d.last ? `lần nộp cuối ${ago(d.last)}` : 'chưa nộp bài nào'}`;
    $('stu-flag').hidden = !d.stuck.length;
    $('stu-flag').innerHTML = d.stuck.length ? `${icon('circle-alert')}<b>Đang kẹt ở ${esc(d.stuck.join(', '))}</b>` : '';
    $('stu-kpis').innerHTML = [[`${fmt(d.solved)}/${fmt(d.assigned)}`, 'bài đã AC'], [fmt(d.submissions), 'lần nộp'],
      [fmt(d.asks), 'câu hỏi trợ giảng'], [d.max_help >= 5 ? 'LG' : d.max_help ? `G${d.max_help}` : '—', 'gợi ý cao nhất đã mở']]
      .map(([n, l]) => `<li><b>${n}</b><span>${l}</span></li>`).join('');
    const th = { stuck_submits: d.threshold };
    $('stu-cells').innerHTML = d.problems.map((p) => {
      const c = p.cell;
      const k = cellState(c, th);
      const tag = c ? helpTag(c) : '';
      const inner = `${icon(CELL_ICON[k])}${c ? `<span class="pg-n">${fmt(c.n)}</span>` : ''}${tag ? `<sup>${tag}</sup>` : ''}` +
        `${c && c.asks ? `<span class="pg-q">${icon('message-circle')}</span>` : ''}`;
      const cell = c ? `<button type="button" class="pg-cell is-${k}" data-sub="${esc(c.sid)}" title="${esc(cellLabel(c, d))}"` +
        ` aria-label="${esc(`${p.title}: ${cellLabel(c, d)}. Mở bài nộp gần nhất`)}">${inner}</button>`
        : `<span class="pg-cell is-none" title="Chưa nộp">${inner}<span class="visually-hidden">Chưa nộp</span></span>`;
      return `<div class="stu-cell">${cell}<span>${esc(p.title)}</span></div>`;
    }).join('') || '<p class="hint">Lớp chưa có bài nào trong bộ đề.</p>';
    $('stu-timeline').innerHTML = d.timeline.map((t) => {
      const ok = t.verdict === 'AC';
      const extra = [t.hint ? (t.hint >= 5 ? 'đã xem lời giải' : `sau khi mở gợi ý ${t.hint}`) : '', t.asks ? `hỏi trợ giảng ${t.asks} câu` : '']
        .filter(Boolean).join(' · ');
      return `<li><time>${esc(when(t.ts))}</time><span class="stu-dot">${icon(ok ? 'check' : 'x')}</span>` +
        `<span><b>${esc(t.problem)}</b> · ${esc(t.verdict || '?')}${t.group ? ` · ${esc(t.group)}` : ''}` +
        `${extra ? `<small>${esc(extra)}</small>` : ''}</span><button type="button" class="adm-link" data-sub="${esc(t.id)}">Xem</button></li>`;
    }).join('') || '<li class="hint">Chưa có bài nộp nào vào đề của lớp.</li>';
    $('stu-groups').innerHTML = d.groups.map((g) => `<div class="krow"><span>${esc(g.label)}</span><b>${fmt(g.n)} lần</b></div>`).join('')
      || '<p class="hint">Chưa có lần nộp sai nào.</p>';
    $('stu-refl').innerHTML = d.reflections.map((r) => `<blockquote class="stu-quote"><b>${esc(r.title)}:</b> “${esc(r.text)}”` +
      ` <button type="button" class="adm-link" data-sub="${esc(r.sid)}">Xem</button></blockquote>`).join('') || '<p class="hint">Chưa có câu nào.</p>';
    // nhận xét gắn vào bài đang kẹt (bài nộp gần nhất của bài đó) nếu có, không thì vào bài nộp mới nhất
    const stuck = d.problems.find((p) => cellState(p.cell, th) === 'stuck');
    const last = d.timeline[0];
    S.stuTarget = stuck ? stuck.cell.sid : d.latest_sid;
    $('stu-cm-form').hidden = !S.stuTarget;
    $('stu-cm-for').textContent = stuck ? `Gắn vào bài đang kẹt: ${stuck.title} (lần nộp gần nhất). Sinh viên đọc khi mở bài này ở Lịch sử.`
      : last ? `Gắn vào bài nộp gần nhất: ${last.problem} (${when(last.ts)}). Sinh viên đọc khi mở bài này ở Lịch sử.` : '';
    $('stu-cm-note').textContent = '';
    $('stu-note').textContent = !d.latest_sid ? 'Bạn này chưa nộp bài nào vào đề của lớp nên chưa gửi được nhận xét.' : '';
  }

  /* ---------- Hiệu quả học tập (src/learning.py): số liệu cho buổi chạy thử với sinh viên ---------- */
  const QA_INTENT_VI = { why_wrong: 'Vì sao sai', explain_flow: 'Chạy tay', optimize: 'Tối ưu', general: 'Chung',
    boundary: 'Trường hợp biên', off_topic: 'Bị từ chối: ngoài phạm vi', prompt: 'Bị từ chối: hỏi lời dặn hệ thống',
    code_request: 'Xin code khi lời giải khóa', concept: 'Kiến thức thuật toán' };
  const pct = (a, b) => (b ? `${Math.round((100 * a) / b)}%` : '—');
  const num = (v) => (v == null ? '—' : Number(v).toLocaleString('vi-VN'));

  async function loadLearning() {
    if (!S.classes) await loadClasses().catch(() => { S.classes = []; });
    const params = filterParams();
    const q = params.toString() ? `?${params}` : '';
    $('lr-csv').setAttribute('href', `/api/admin/learning.csv${q}`);
    const d = await get(`/api/admin/learning${q}`);
    if (d.auth === false) {
      $('lr-note').textContent = 'Máy chủ đang tắt đăng nhập nên không có dữ liệu theo sinh viên.';
      ['lr-tiles', 'lr-groups', 'lr-help', 'lr-qa-rows', 'lr-bad', 'lr-refl', 'lr-bars'].forEach((id) => { $(id).innerHTML = ''; });
      $('lr-qa').textContent = '';
      return;
    }
    const o = d.outcome;
    const qa = d.qa;
    $('lr-note').textContent = !d.pairs ? 'Chưa có bài nộp nào của sinh viên trong phạm vi này.'
      : d.truncated ? 'Số bài nộp vượt mức đọc; chọn một lớp hoặc khoảng ngày hẹp hơn.' : '';
    $('lr-sum').textContent = `${fmt(d.students)} sinh viên · ${fmt(d.pairs)} cặp sinh viên × bài · ${fmt(o.trouble)} cặp từng sai`;
    // bốn số chính viết thành câu, kèm mẫu số (mockup m_e6)
    const tiles = [
      [pct(o.fixed_no_solution, o.trouble), `cặp từng sai đã tự sửa được, không xem lời giải (${fmt(o.fixed_no_solution)}/${fmt(o.trouble)})`,
        `không dùng trợ giúp nào: ${fmt(o.fixed_alone)}; sửa được tính cả sau khi xem lời giải: ${fmt(o.fixed)}`],
      [num(o.median_tries), 'lần nộp tới AC (trung vị)', `từ lần sai đầu tới AC: ${num(o.median_minutes)} phút`],
      [pct(qa.helpful, qa.voted), `câu trả lời trợ giảng được đánh giá Có ích (${fmt(qa.helpful)}/${fmt(qa.voted)})`,
        `${fmt(qa.unhelpful)} câu bị đánh dấu Không`],
      [fmt(o.reflected), 'câu tự giải thích sau khi sửa được bài', `${pct(o.reflected, o.fixed)} số cặp đã sửa được (${fmt(o.reflected)}/${fmt(o.fixed)})`]
    ];
    $('lr-tiles').innerHTML = tiles.map(([n, lab, sub]) =>
      `<li><b>${esc(n)}</b><span>${esc(lab)}</span><small>${esc(sub)}</small></li>`).join('');
    // thanh ba mức: tự sửa (không xem lời giải) / sửa sau khi xem lời giải / chưa sửa
    const seg = (n, of, k) => (of && n ? `<i class="lr-${k}" style="width:${(100 * n) / of}%"></i>` : '');
    const barRow = (label, g, strong) => `<div class="lr-row${strong ? ' is-all' : ''}"><span>${strong ? `<b>${esc(label)}</b>` : esc(label)}</span>` +
      `<span class="bar lr-bar" role="img" aria-label="${esc(`${label}: ${g.fixed_no_solution} tự sửa, ${g.fixed - g.fixed_no_solution} sửa sau khi xem lời giải, ${g.trouble - g.fixed} chưa sửa, trên ${g.trouble} cặp`)}">` +
      `${seg(g.fixed_no_solution, g.trouble, 'k1')}${seg(g.fixed - g.fixed_no_solution, g.trouble, 'k2')}${seg(g.trouble - g.fixed, g.trouble, 'k3')}</span>` +
      `<span class="num">${fmt(g.fixed_no_solution)}/${fmt(g.trouble)} tự sửa được</span></div>`;
    $('lr-bars').innerHTML = o.trouble ? barRow('Mọi nhóm lỗi', o, true) + d.groups.map((g) => barRow(g.label, g)).join('')
      : '<p class="hint">Chưa có cặp nào từng sai.</p>';
    const empty = (cols) => `<tr><td colspan="${cols}" class="hint">Chưa có dữ liệu.</td></tr>`;
    $('lr-groups').innerHTML = d.groups.map((g) => `<tr><th scope="row">${esc(g.label)}</th><td class="num">${fmt(g.trouble)}</td>` +
      `<td class="num">${fmt(g.fixed)} (${pct(g.fixed, g.trouble)})</td><td class="num">${fmt(g.fixed_no_solution)}</td>` +
      `<td class="num">${num(g.median_tries)}</td><td class="num">${num(g.median_minutes)}</td></tr>`).join('') || empty(6);
    $('lr-help').innerHTML = d.help.map((h) => `<tr><th scope="row">${esc(h.label)}</th><td class="num">${fmt(h.pairs)}</td>` +
      `<td class="num">${fmt(h.fixed)} (${pct(h.fixed, h.pairs)})</td></tr>`).join('');
    const why = Object.entries(qa.reasons).filter(([, n]) => n).map(([k, n]) => `${k ? d.reason_labels[k] : 'không nêu lý do'}: ${fmt(n)}`);
    $('lr-qa').textContent = !qa.answers ? 'Chưa có câu trả lời nào của trợ giảng trong phạm vi này.'
      : `${fmt(qa.answers)} câu trả lời, ${fmt(qa.voted)} câu được đánh giá (${pct(qa.voted, qa.answers)}): ` +
        `${fmt(qa.helpful)} có ích, ${fmt(qa.unhelpful)} không.${why.length ? ` Lý do chọn Không: ${why.join('; ')}.` : ''}`;
    const qaRow = (label, x) => `<tr><th scope="row">${esc(label)}</th><td class="num">${fmt(x.answers)}</td><td class="num">${fmt(x.voted)}</td>` +
      `<td class="num">${fmt(x.helpful)}</td><td class="num">${fmt(x.unhelpful)}</td></tr>`;
    $('lr-qa-rows').innerHTML = !qa.answers ? empty(5) : [...qa.by_intent.map((x) => qaRow(QA_INTENT_VI[x.intent] || x.intent, x)),
      ...qa.by_source.map((x) => qaRow(`Nguồn: ${x.label}`, x))].join('');
    $('lr-refl').innerHTML = (d.reflections || []).map((x) => `<blockquote class="stu-quote"><b>${esc(x.title)}:</b> “${esc(x.text)}”` +
      `<small>${x.label ? `${esc(x.label)} · ` : ''}${esc(x.email)} · ${when(x.ts)} · <button type="button" class="adm-link" data-lr-sub="${esc(x.sid)}">Xem bài nộp</button></small></blockquote>`).join('')
      || '<p class="hint">Chưa có câu nào.</p>';
    $('lr-bad').innerHTML = d.unhelpful.map((a) => `<fieldset class="rm-edit"><legend>${esc(a.problem || 'Đề không tên')} · ` +
      `${esc(QA_INTENT_VI[a.intent] || a.intent)} <span class="badge ${a.llm ? 'badge-info' : ''}">${a.llm ? 'LLM' : 'Tự động'}</span>` +
      `${a.reason ? ` <span class="badge badge-warning">${esc(d.reason_labels[a.reason] || a.reason)}</span>` : ''}</legend>` +
      `<p><span class="hint">${when(a.ts)} ·</span> <strong>Câu hỏi:</strong> ${esc(a.question)}</p>` +
      `<details><summary>Câu trả lời</summary><pre class="code-view rp-pre">${esc(a.answer)}</pre></details></fieldset>`).join('')
      || '<p class="hint">Chưa có câu nào.</p>';
  }

  /* ---------- Báo "kết quả chấm sai" (src/reports.py) ---------- */
  const RP_VI = { open: 'chờ xem', wrong: 'máy chấm sai', right: 'máy chấm đúng' };
  const RP_BADGE = { open: 'badge-warning', wrong: 'badge-danger', right: 'badge-success' };

  async function loadReports() {
    if (!S.classes) await loadClasses().catch(() => { S.classes = []; });
    const params = filterParams(false);
    const d = await get(`/api/admin/reports${params.toString() ? `?${params}` : ''}`);
    S.reports = d.reports || [];
    const c = d.counts || {};
    $('rp-counts').textContent = d.auth === false ? 'Máy chủ đang tắt đăng nhập nên không có báo cáo.'
      : `${c.days || 30} ngày gần nhất: ${fmt(c.open)} chờ xem, ${fmt(c.wrong)} máy chấm sai, ${fmt(c.right)} máy chấm đúng, trên ${fmt(c.runs)} lượt chấm.`;
    const pre = (t) => `<pre class="code-view rp-pre">${esc(t === '' || t == null ? '(trống)' : t)}</pre>`;
    $('rp-list').innerHTML = S.reports.map((r) => `<fieldset class="rm-edit" data-rid="${esc(r.id)}">
        <legend>${esc(r.problem || 'Đề không tên')} <span class="badge ${RP_BADGE[r.status] || ''}">${esc(RP_VI[r.status] || r.status)}</span></legend>
        <p class="hint">${esc(r.email)} · ${when(r.ts)}${r.resolved_by ? ` · ${esc(r.resolved_by)} kết luận ${when(r.resolved_ts)}` : ''}</p>
        <p><strong>Lý do của sinh viên:</strong> ${esc(r.reason)}</p>
        <div class="rp-io"><div><span class="hint">Input</span>${pre(r.input)}</div>
          <div><span class="hint">Output của sinh viên</span>${pre(r.user_out)}</div>
          <div><span class="hint">Output máy cho là đúng</span>${pre(r.expected)}</div></div>
        <label class="visually-hidden" for="rp-n-${esc(r.id)}">Ghi chú cho sinh viên</label>
        <input type="text" id="rp-n-${esc(r.id)}" class="rp-n" maxlength="500" placeholder="Ghi chú cho sinh viên (tùy chọn)" value="${esc(r.note || '')}">
        <div class="action-row">
          ${r.sid ? `<button type="button" class="btn btn-ghost btn-sm" data-rp="code" data-sid="${esc(r.sid)}">Xem code</button>` : ''}
          <button type="button" class="btn btn-secondary btn-sm" data-rp="wrong">Máy chấm sai</button>
          <button type="button" class="btn btn-secondary btn-sm" data-rp="right">Máy chấm đúng</button>
          ${r.status !== 'open' ? '<button type="button" class="btn btn-ghost btn-sm" data-rp="open">Mở lại</button>' : ''}
        </div></fieldset>`).join('') || '<p class="hint">Chưa có báo cáo nào.</p>';
  }

  async function reportAct(e) {
    const b = e.target.closest('[data-rp]');
    if (!b) return;
    const card = b.closest('[data-rid]');
    const note = $('rp-note');
    try {
      if (b.dataset.rp === 'code') { await showSub(b.dataset.sid); return; }
      const out = await post('/api/admin/reports', { id: Number(card.dataset.rid), status: b.dataset.rp, note: card.querySelector('.rp-n').value });
      await loadReports();
      note.textContent = b.dataset.rp !== 'wrong' ? 'Đã lưu kết luận.'
        : out.report.removed ? 'Đã lưu. Test đã bị loại khỏi kho test của đề.'
          : 'Đã lưu. Test này không nằm trong kho test (ví dụ của đề, input quá dài, hoặc lượt chấm không dùng kho) nên không có gì để loại.';
    } catch (ex) { note.textContent = ex.message; }
  }

  /* ---------- Lớp học (src/classroom.py) ---------- */
  async function loadClasses() {
    const d = await get('/api/admin/classes');
    S.classes = d.classes || [];
    S.clOpen = S.clOpen || {};
    S.clEdit = S.clEdit || {};
    if (d.auth === false) $('cl-note').textContent = 'Máy chủ đang tắt đăng nhập (DOANTN_AUTH=0) nên không có lớp học.';
    $('cl-form').hidden = d.auth === false;
    renderClasses();
  }

  function renderClasses() {
    $('cl-list').innerHTML = S.classes.map((c) => {
      const mem = S.clOpen[c.id];
      const list = !mem ? '' : `<ul class="cl-members">${mem.map((m) =>
        `<li><span>${esc(m.name ? `${m.name} · ` : '')}${esc(m.email)}${m.tester ? TESTER_NOTE : ''}</span>
          <button type="button" class="btn btn-ghost btn-sm" data-cl="remove" data-id="${c.id}" data-email="${esc(m.email)}">Xóa khỏi lớp</button></li>`).join('') ||
        '<li class="hint">Chưa có sinh viên nào vào lớp.</li>'}</ul>`;
      const ed = S.clEdit[c.id];
      return `<fieldset class="rm-edit cl-card${c.archived ? ' is-archived' : ''}"><legend>${esc(c.name)}${c.archived ? ' (đã lưu trữ)' : ''}</legend>
        <div class="cl-head"><span class="hint">Mã vào lớp</span> <code class="cl-code">${esc(c.code)}</code>
          <span class="hint">${fmt(c.members)} sinh viên${c.testers ? ` · ${fmt(c.testers)} tài khoản thử` : ''}
            · ${fmt(c.problems)} đề · tạo ${esc(day(c.created))}${S.me && S.me !== c.owner ? ` · ${esc(c.owner)}` : ''}</span></div>
        <div class="action-row">
          <button type="button" class="btn btn-secondary btn-sm" data-cl="members" data-id="${c.id}" aria-expanded="${mem ? 'true' : 'false'}">${mem ? 'Ẩn danh sách' : 'Danh sách'}</button>
          <button type="button" class="btn btn-secondary btn-sm" data-cl="set" data-id="${c.id}" aria-expanded="${ed ? 'true' : 'false'}">${ed ? 'Đóng bộ đề lớp' : 'Bộ đề lớp'}</button>
          <button type="button" class="btn btn-ghost btn-sm" data-cl="rename" data-id="${c.id}">Đổi tên</button>
          <button type="button" class="btn btn-ghost btn-sm" data-cl="new_code" data-id="${c.id}">Đổi mã</button>
          <button type="button" class="btn btn-ghost btn-sm" data-cl="${c.archived ? 'unarchive' : 'archive'}" data-id="${c.id}">${c.archived ? 'Mở lại' : 'Lưu trữ'}</button>
          <button type="button" class="btn btn-ghost btn-sm text-danger" data-cl="delete" data-id="${c.id}">Xóa lớp</button>
        </div>${list}${ed ? classSetHtml(c, ed) : ''}</fieldset>`;
    }).join('') || '<p class="hint">Chưa có lớp nào.</p>';
    const sel = $('f-class');
    const cur = sel.value || S.wantClass || '';
    // lớp trùng tên tạo trước khi chặn trùng (L19): thêm ngày tạo để phân biệt
    const twin = (c) => S.classes.some((o) => o.id !== c.id && o.name.trim().toLowerCase() === c.name.trim().toLowerCase());
    sel.innerHTML = '<option value="">Mọi lớp của tôi</option>' + S.classes.map((c) =>
      `<option value="${c.id}">${esc(c.name)}${twin(c) ? ` · tạo ${esc(day(c.created))}` : ''}${c.archived ? ' (đã lưu trữ)' : ''}</option>`).join('');
    sel.value = S.classes.some((c) => String(c.id) === cur) ? cur : '';
    S.wantClass = null;
  }

  /* Bộ đề lớp: giảng viên chọn đề từ kho (kho chung + kho riêng của mình), xếp thứ tự, đặt hạn theo dõi (không khóa nộp). */
  const day = (ts) => new Date(ts * 1000).toLocaleDateString('vi-VN');
  const isoDay = (ts) => {
    const d = new Date(ts * 1000);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  };

  function classSetHtml(c, ed) {
    const inSet = new Set(ed.map((p) => p.id));
    const bank = (S.bank || []).filter((p) => !inSet.has(p.id));
    const last = ed.length - 1;
    const rows = ed.map((p, i) => {
      const n = `${c.id}-${i}`;
      return `<li class="cl-prob" data-i="${i}"><span class="cl-prob-t">${i + 1}. ${esc(p.title || p.id)}<span class="hint"> ${esc(p.id)}</span></span>
        <label class="visually-hidden" for="cp-d-${n}">Hạn theo dõi của ${esc(p.title || p.id)}</label>
        <input type="date" id="cp-d-${n}" class="cp-due" value="${p.due ? isoDay(p.due) : ''}" title="Hạn theo dõi: quá hạn vẫn nộp được">
        <label class="visually-hidden" for="cp-n-${n}">Ghi chú cho lớp về ${esc(p.title || p.id)}</label>
        <input type="text" id="cp-n-${n}" class="cp-note" maxlength="200" placeholder="Ghi chú cho lớp (tùy chọn)" value="${esc(p.note || '')}">
        <span class="cl-prob-acts"><button type="button" class="btn btn-ghost btn-sm" data-cl="p-up" data-id="${c.id}" data-i="${i}" ${i ? '' : 'disabled'} aria-label="Đưa đề ${i + 1} lên">↑</button>
          <button type="button" class="btn btn-ghost btn-sm" data-cl="p-down" data-id="${c.id}" data-i="${i}" ${i < last ? '' : 'disabled'} aria-label="Đưa đề ${i + 1} xuống">↓</button>
          <button type="button" class="btn btn-ghost btn-sm" data-cl="p-del" data-id="${c.id}" data-i="${i}">Bỏ</button></span></li>`;
    }).join('');
    const opts = bank.map((p) => `<option value="${esc(p.id)}">${esc(p.title)}${p.visibility === 'private' ? ' (kho riêng)' : ''}${p.topic ? ` · ${esc(p.topic)}` : ''}</option>`).join('');
    return `<div class="cl-set" data-id="${c.id}"><h3 class="sub-title">Bộ đề lớp (${ed.length})</h3>
      <ol class="cl-probs">${rows || '<li class="hint">Chưa giao đề nào.</li>'}</ol>
      <div class="adm-bar"><label class="visually-hidden" for="cp-add-${c.id}">Thêm đề từ kho</label>
        <select id="cp-add-${c.id}" class="cp-add"><option value="">Thêm đề từ kho…</option>${opts}</select>
        <button type="button" class="btn btn-secondary btn-sm" data-cl="p-add" data-id="${c.id}">Thêm</button>
        <button type="button" class="btn btn-primary btn-sm" data-cl="p-save" data-id="${c.id}">Lưu bộ đề lớp</button></div></div>`;
  }

  /* Đọc hạn và ghi chú đang gõ dở vào S.clEdit trước khi vẽ lại (thêm, bỏ, đổi thứ tự không làm mất chữ đã gõ). */
  function syncClassSet(id) {
    const box = document.querySelector(`.cl-set[data-id="${id}"]`);
    if (!box) return;
    box.querySelectorAll('.cl-prob').forEach((li) => {
      const p = S.clEdit[id][Number(li.dataset.i)];
      const v = li.querySelector('.cp-due').value;
      p.due = v ? Math.floor(new Date(`${v}T23:59:59`).getTime() / 1000) : null;
      p.note = li.querySelector('.cp-note').value;
    });
  }

  async function classAct(e) {
    const b = e.target.closest('[data-cl]');
    if (!b) return;
    const id = Number(b.dataset.id);
    const act = b.dataset.cl;
    const cls = S.classes.find((c) => c.id === id);
    const note = $('cl-note');
    try {
      if (act === 'set') {
        if (S.clEdit[id]) delete S.clEdit[id];
        else {
          const [items, bank] = await Promise.all([get(`/api/classes/problems?id=${id}`), S.bank ? null : get('/api/problems')]);
          if (bank) S.bank = bank.problems || [];
          S.clEdit[id] = items.problems.map((p) => ({ id: p.id, title: p.title, due: p.due, note: p.note }));
        }
        renderClasses();
        return;
      }
      if (act.startsWith('p-')) {
        syncClassSet(id);
        const ed = S.clEdit[id];
        const i = Number(b.dataset.i);
        if (act === 'p-up' || act === 'p-down') {
          const j = act === 'p-up' ? i - 1 : i + 1;
          [ed[i], ed[j]] = [ed[j], ed[i]];
        } else if (act === 'p-del') ed.splice(i, 1);
        else if (act === 'p-add') {
          const pid = $(`cp-add-${id}`).value;
          const p = (S.bank || []).find((x) => x.id === pid);
          if (!p) { note.textContent = 'Chọn một đề trong danh sách trước khi bấm Thêm.'; return; }
          ed.push({ id: p.id, title: p.title, due: null, note: '' });
        } else if (act === 'p-save') {
          const out = await post('/api/admin/classes', { action: 'problems', id, problems: ed.map(({ id: pid, due, note: n }) => ({ id: pid, due, note: n })) });
          S.clEdit[id] = out.problems.map((p) => ({ id: p.id, title: p.title, due: p.due, note: p.note }));
          await loadClasses();
          note.textContent = `Đã lưu bộ đề lớp “${cls.name}”: ${out.problems.length} đề.`;
          return;
        }
        note.textContent = '';
        renderClasses();
        return;
      }
      if (act === 'members') {
        if (S.clOpen[id]) delete S.clOpen[id];
        else S.clOpen[id] = (await get(`/api/admin/classes/members?id=${id}`)).members;
        renderClasses();
        return;
      }
      const body = { action: act, id };
      if (act === 'rename') {
        const name = await DoanUI.prompt('Tên mới của lớp', cls.name, { ok: 'Đổi tên' });
        if (name === null) return;
        body.name = name;
      } else if (act === 'new_code') {
        if (!(await DoanUI.confirm(`Mã cũ ${cls.code} sẽ hết hiệu lực; sinh viên đã vào lớp không bị ảnh hưởng.`,
          { title: `Đổi mã vào lớp “${cls.name}”?`, ok: 'Đổi mã' }))) return;
      } else if (act === 'remove') {
        if (!(await DoanUI.confirm(`${b.dataset.email} sẽ không còn trong lớp “${cls.name}”.`,
          { title: 'Xóa sinh viên khỏi lớp?', ok: 'Xóa khỏi lớp', danger: true }))) return;
        body.email = b.dataset.email;
      } else if (act === 'delete') {
        if (!(await DoanUI.confirm(`Danh sách ${cls.members} sinh viên và bộ đề lớp bị xóa, mã vào lớp hết hiệu lực. ` +
          'Bài nộp của sinh viên vẫn giữ trong lịch sử của họ. Không hoàn tác được.',
          { title: `Xóa hẳn lớp “${cls.name}”?`, ok: 'Xóa lớp', danger: true }))) return;
        delete S.clEdit[id];
        delete S.clOpen[id];
      }
      await post('/api/admin/classes', body);
      if (act === 'remove') S.clOpen[id] = (await get(`/api/admin/classes/members?id=${id}`)).members;
      note.textContent = '';
      await loadClasses();
    } catch (ex) { note.textContent = ex.message; }
  }

  async function loadSubs() {
    if (!S.classes) await loadClasses().catch(() => { S.classes = []; });
    const cid = $('f-class').value;
    const d = await get('/api/admin/submissions' + (cid ? `?class=${encodeURIComponent(cid)}` : ''));
    S.subs = d.submissions || [];
    $('sub-problems').innerHTML = table(d.problems || [], [
      { get: (r) => esc(r.problem) }, { num: true, get: (r) => `${fmt(r.n)} lượt` },
      { num: true, get: (r) => `${fmt(r.solved)}/${fmt(r.people)} người AC` }]);
    $('sub-db').textContent = d.db === 'turso' ? 'Dữ liệu lưu trên Turso (cloud).' : 'Dữ liệu lưu trong SQLite trên máy chủ (data/doantn.db).';
    renderSubs();
  }

  /* Nhận xét bài nộp (src/comments.py): người viết hoặc Quản trị xóa được; bài của chính mình thì không có ô viết. */
  function renderComments(list) {
    $('dlg-sub-comments').innerHTML = list.map((c) => `<li class="cm-item"><p class="hint">${esc(c.author_name || c.author)} · ${when(c.ts)}` +
      `${c.seen ? ' · sinh viên đã đọc' : ''}</p><p class="cm-text">${esc(c.text)}</p>` +
      `${c.author === S.me || S.role === 'admin' ? `<button type="button" class="btn btn-ghost btn-sm text-danger" data-cm-del="${esc(c.id)}">Xóa</button>` : ''}</li>`).join('')
      || '<li class="hint">Chưa có nhận xét.</li>';
  }

  async function showSub(id) {
    const d = await get(`/api/submission?id=${encodeURIComponent(id)}`);
    const s = d.submission;
    S.subId = s.id;
    renderComments(d.comments || []);
    $('dlg-sub-cm-form').hidden = s.email === S.me;
    $('dlg-sub-cm-text').value = '';
    $('dlg-sub-cm-note').textContent = '';
    $('dlg-sub-title').textContent = s.problem;
    $('dlg-sub-meta').textContent = `${s.email} · ${when(s.ts)} · ${s.verdict || '?'}${s.total ? ` ${s.passed}/${s.total} test` : ''}` +
      `${s.score != null ? ` · ${s.score} điểm` : ''} · ${s.language}`;
    const refl = (s.summary && s.summary.reflection) || '';
    $('dlg-sub-reflect').hidden = !refl;
    $('dlg-sub-reflect').textContent = refl ? `Sinh viên tự giải thích sau khi sửa: “${refl}”` : '';
    const st = (s.summary && s.summary.subtasks) || [];
    $('dlg-sub-subtasks').innerHTML = table(st, [{ get: (r) => esc(GROUP_VI[r.group] || r.group) },
      { get: (r) => esc(r.verdict || ({ ok: 'AC', unchecked: 'chưa kiểm được', skipped: 'bỏ qua' }[r.status] || r.status || '')) }, { num: true, get: (r) => `${r.earned ?? '—'}/${r.points}` }]);
    $('dlg-sub-code').textContent = s.code;
    $('dlg-sub').showModal();
  }

  /* ---------- Nhật ký ---------- */
  function renderActivity() {
    const list = S.activity;
    $('act-rows').innerHTML = list.map((a) => `<tr><td>${when(a.ts)}</td><td>${esc(a.email || '—')}</td><td>${esc(ACTION_VI[a.action] || a.action)}</td>
      <td>${esc(a.detail || '')}</td><td class="num">${a.tokens ? fmt(a.tokens) : ''}</td><td class="num">${a.ms ? `${(a.ms / 1000).toFixed(1)} s` : ''}</td></tr>`).join('') ||
      '<tr><td colspan="6" class="hint">Chưa có hoạt động.</td></tr>';
  }

  /* Nhật ký lọc ở máy chủ theo mọi cột (góp ý 17/11/2026): người, vai trò, việc, ngày, chi tiết, token, thời gian. */
  async function loadActivity() {
    const params = new URLSearchParams({ limit: $('act-limit').value });
    [['email', 'act-email'], ['role', 'act-role'], ['action', 'act-action'], ['from', 'act-from'], ['to', 'act-to'],
      ['q', 'act-q'], ['min_s', 'act-slow']].forEach(([k, id]) => { const v = $(id).value.trim(); if (v) params.set(k, v); });
    if ($('act-tokens').checked) params.set('tokens', '1');
    let d;
    try { d = await get(`/api/admin/activity?${params}`); } catch (ex) { $('act-sum').textContent = ex.message; return; }
    S.activity = d.activity;
    const sel = $('act-action');
    const cur = sel.value;
    const counts = d.actions || {};
    const keys = Array.from(new Set([...Object.keys(counts), ...(cur ? [cur] : [])]))
      .sort((a, b) => (ACTION_VI[a] || a).localeCompare(ACTION_VI[b] || b, 'vi'));
    sel.innerHTML = '<option value="">Mọi việc</option>' + keys.map((k) =>
      `<option value="${esc(k)}">${esc(ACTION_VI[k] || k)} (${fmt(counts[k])})</option>`).join('');
    sel.value = cur;
    $('act-sum').textContent = `${fmt(d.total)} việc khớp${d.total > d.activity.length ? `, hiện ${fmt(d.activity.length)} mới nhất` : ''}` +
      `${d.tokens ? ` · ${fmt(d.tokens)} token` : ''}.` +
      // việc trước 04/12/2026 đếm cả câu trả lời LLM lấy từ cache, không tính lại được (L12)
      (d.old_tokens ? ` Trong đó ${fmt(d.old_tokens)} token của việc trước 04/12/2026 đếm theo cách cũ (gồm cả câu trả lời ` +
        'LLM lấy từ cache) và chưa tính lại, nên có thể lớn hơn số ở trang Người dùng.' : '');
    renderActivity();
  }

  /* ---------- tab ---------- */
  const LOAD = { home: loadHome, student: loadStudent, overview: loadOverview, subs: loadSubs, llm: loadLlm, server: loadServer, users: loadUsers, problems: loadProblems, roadmap: loadRoadmap,
    knowledge: loadKnowledge, classes: loadClasses, progress: loadProgress, learning: loadLearning, reports: loadReports,
    activity: loadActivity };

  /* Một dòng nói tab dùng để làm gì (góp ý 17/11/2026: nhiều tab, không biết tab nào làm gì). */
  const TAB_DESC = {
    home: '',
    student: '',
    overview: 'Cả hệ thống: người dùng, lượt chấm, token theo việc và lưu lượng chấm bài theo giờ.',
    subs: 'Bài nộp của sinh viên trong lớp bạn vào các đề của bộ đề lớp; bấm Xem để đọc code và kết quả.',
    progress: '',
    learning: '',
    reports: 'Sinh viên báo kết quả chấm sai: đọc input, output rồi kết luận máy chấm sai hay đúng.',
    classes: 'Tạo lớp, phát mã vào lớp, giao bộ đề lớp từ Kho đề, xem và xóa sinh viên, xóa lớp.',
    llm: 'Bật tắt từng máy LLM, đổi model, xem số lời gọi, lỗi và token của mỗi máy.',
    users: 'Đổi vai trò, khóa hoặc xóa tài khoản, duyệt tài khoản đang chờ làm Giảng viên.',
    problems: 'Kho chung và kho riêng: thêm đề kèm lời giải hoặc test, sửa thông tin, thêm test, xóa đề.',
    roadmap: 'Lộ trình chung: các chủ đề theo thứ tự nên học, mỗi chủ đề gồm vài đề trong kho.',
    knowledge: 'Ghi chú kiến thức trợ giảng tra trước khi trả lời: kho chung và ghi chú riêng của từng lớp.',
    activity: 'Các việc gần nhất trên hệ thống: đăng nhập, chấm bài, hỏi đáp, sửa đề, đổi quyền.'
  };

  /* ---------- Thanh lọc dùng chung: lớp + khoảng thời gian, nhớ trong trình duyệt này ---------- */
  const F_KEY = 'doantn.adminFilter';
  const isoLocal = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

  /** Tham số class, from, to cho API theo thanh lọc; dates=false: chỉ lớp (Bài nộp, Báo sai không lọc theo ngày). */
  function filterParams(dates = true) {
    const p = new URLSearchParams();
    if ($('f-class').value) p.set('class', $('f-class').value);
    if (!dates) return p;
    const span = $('f-span').value;
    if (span === 'custom') {
      if ($('f-from').value) p.set('from', $('f-from').value);
      if ($('f-to').value) p.set('to', $('f-to').value);
    } else if (span !== 'all') {
      const d = new Date();
      d.setDate(d.getDate() - Number(span) + 1);  // 7 ngày qua = hôm nay và 6 ngày trước
      p.set('from', isoLocal(d));
    }
    return p;
  }

  /** Nhãn khoảng đang lọc, cho tiêu đề ("trong 7 ngày qua"). */
  function spanLabel() {
    const span = $('f-span').value;
    if (span === 'all') return 'từ trước tới nay';
    if (span !== 'custom') return `trong ${span} ngày qua`;
    const [a, b] = [$('f-from').value, $('f-to').value].map((v) => (v ? v.split('-').reverse().join('/') : ''));
    return a && b ? `từ ${a} đến ${b}` : a ? `từ ${a}` : b ? `tới ${b}` : 'từ trước tới nay';
  }

  function saveFilter() {
    try {
      localStorage.setItem(F_KEY, JSON.stringify({ cls: $('f-class').value, span: $('f-span').value,
        from: $('f-from').value, to: $('f-to').value }));
    } catch (e) { /* storage bị chặn */ }
  }

  function restoreFilter() {
    let f = null;
    try { f = JSON.parse(localStorage.getItem(F_KEY) || 'null'); } catch (e) { /* storage bị chặn hoặc hỏng */ }
    if (!f) return;
    if (['all', '7', '30', 'custom'].includes(f.span)) $('f-span').value = f.span;
    $('f-from').value = f.from || '';
    $('f-to').value = f.to || '';
    S.wantClass = f.cls || null;  // lớp chỉ đặt được khi danh sách lớp đã tải (renderClasses)
  }

  function syncFilter() {
    const pane = document.querySelector(`.adm-pane[data-pane="${S.tab}"]`);
    const mode = pane ? pane.dataset.filter : '';
    $('adm-filter').hidden = !mode;
    document.querySelector('[data-filter-dates]').hidden = mode !== 'full';
    $('f-custom').hidden = mode !== 'full' || $('f-span').value !== 'custom';
  }

  /* ---------- Menu nhóm: bấm để mở, Esc / bấm ra ngoài / rời tiêu điểm để đóng ---------- */
  const paintIcons = (root) => root.querySelectorAll('i[data-icon]').forEach((i) => {
    i.outerHTML = window.DoanIcon(i.dataset.icon, i.dataset.cls);
  });

  function closeMenus() {
    document.querySelectorAll('#adm-nav .adm-top[aria-controls]').forEach((t) => {
      t.setAttribute('aria-expanded', 'false');
      $(t.getAttribute('aria-controls')).hidden = true;
    });
  }

  /* Bố cục thanh ngang (06/12/2026, html[data-layout="tabs"], chọn ở đầu trang hoặc khi đăng ký): bấm nhóm thì mở mục
     con lần trước của nhóm đó (chưa có thì mục đầu), các mục con hiện ở hàng #adm-subnav thay cho menu thả xuống. */
  const tabsLayout = () => document.documentElement.dataset.layout !== 'scroll';
  const lastInGroup = {};

  function pickGroup(group) {
    const items = Array.from(group.querySelectorAll('.adm-menu li:not([hidden]) [data-tab]'));
    const keep = items.find((b) => b.dataset.tab === lastInGroup[group.dataset.group]) || items[0];
    if (keep) show(keep.dataset.tab);
  }

  function renderSubnav(navTab) {
    const bar = $('adm-subnav');
    const group = document.querySelector(`#adm-nav .adm-group:has([data-tab="${navTab}"])`);
    const items = group && tabsLayout() ? Array.from(group.querySelectorAll('.adm-menu li:not([hidden]) [data-tab]')) : [];
    if (group) lastInGroup[group.dataset.group] = navTab;
    bar.innerHTML = items.map((b) => {
      const on = b.dataset.tab === navTab;
      return `<button type="button" role="tab" data-sub-tab="${b.dataset.tab}" aria-selected="${on}" tabindex="${on ? 0 : -1}"` +
        ` title="${esc(b.querySelector('small') ? b.querySelector('small').textContent : '')}">${esc(b.querySelector('b').textContent)}</button>`;
    }).join('');
    bar.hidden = !items.length;
  }

  function toggleMenu(top) {
    if (tabsLayout()) { closeMenus(); pickGroup(top.closest('.adm-group')); return; }
    const open = top.getAttribute('aria-expanded') !== 'true';
    closeMenus();
    if (!open) return;
    top.setAttribute('aria-expanded', 'true');
    const menu = $(top.getAttribute('aria-controls'));
    menu.hidden = false;
  }

  function show(tab) {
    S.tab = tab;
    $('adm-desc').textContent = TAB_DESC[tab] || '';
    $('adm-desc').hidden = !TAB_DESC[tab];
    const navTab = tab === 'student' ? 'progress' : tab;  // trang sinh viên mở từ Tiến độ
    document.querySelectorAll('#adm-nav [data-tab]').forEach((b) => {
      if (b.dataset.tab === navTab) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
    });
    document.querySelectorAll('#adm-nav .adm-group').forEach((g) => {
      g.classList.toggle('is-current', !!g.querySelector(`[data-tab="${navTab}"]`));
    });
    closeMenus();
    renderSubnav(navTab);
    document.querySelectorAll('.adm-pane').forEach((p) => { p.hidden = p.dataset.pane !== tab; });
    syncFilter();
    try { localStorage.setItem('doantn.adminTab', navTab); } catch (e) { /* storage bị chặn */ }
    $('adm-denied').hidden = true;
    LOAD[tab]().catch((e) => { $('adm-denied').textContent = e.message; $('adm-denied').hidden = false; });
  }

  async function init() {
    const st = await window.DoanAuth.state.ready;
    const perms = st.auth ? (st.user ? st.user.perms : []) : ['stats', 'problems', 'system', 'users', 'llm']; // không bật đăng nhập: máy chủ tự kiểm
    S.me = st.user && st.user.email;
    S.role = st.user && st.user.role;
    paintIcons(document);
    const tabs = Array.from(document.querySelectorAll('#adm-nav [data-tab]'));
    tabs.forEach((b) => { b.closest('li').hidden = !perms.includes(b.dataset.perm); });
    document.querySelectorAll('#adm-nav .adm-group').forEach((g) => {
      g.hidden = !g.querySelector('[data-tab]') || !Array.from(g.querySelectorAll('[data-tab]')).some((b) => !b.closest('li').hidden);
    });
    const usable = tabs.filter((b) => !b.closest('li').hidden).map((b) => b.dataset.tab);
    if (!usable.length) {
      $('adm-denied').textContent = st.user ? 'Tài khoản sinh viên không có quyền quản lý. Quay lại trang chấm.' : 'Hãy đăng nhập.';
      $('adm-denied').hidden = false;
      $('adm-nav').hidden = true;
      document.querySelectorAll('.adm-pane').forEach((p) => { p.hidden = true; });
      return;
    }
    let saved = null;
    try { saved = localStorage.getItem('doantn.adminTab'); } catch (e) { /* storage bị chặn */ }
    restoreFilter();
    $('adm-subnav').addEventListener('click', (e) => {
      const b = e.target.closest('[data-sub-tab]');
      if (b) show(b.dataset.subTab);
    });
    $('adm-subnav').addEventListener('keydown', (e) => {
      if (!['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
      const btns = Array.from($('adm-subnav').querySelectorAll('[data-sub-tab]'));
      const i = btns.indexOf(document.activeElement);
      if (i < 0) return;
      e.preventDefault();
      show(btns[(i + (e.key === 'ArrowRight' ? 1 : btns.length - 1)) % btns.length].dataset.subTab);
      $('adm-subnav').querySelector('[aria-selected="true"]').focus();
    });
    document.addEventListener('doantn:layout', () => { closeMenus(); if (S.tab) renderSubnav(S.tab === 'student' ? 'progress' : S.tab); });
    $('adm-nav').addEventListener('click', (e) => {
      if (e.target.closest('#adm-subnav')) return;
      const top = e.target.closest('.adm-top[aria-controls]');
      if (top) { toggleMenu(top); return; }
      const b = e.target.closest('[data-tab]');
      if (b) show(b.dataset.tab);
    });
    $('adm-nav').addEventListener('keydown', (e) => {
      const menu = e.target.closest('.adm-menu');
      if (e.key === 'Escape') {
        const open = document.querySelector('#adm-nav .adm-top[aria-expanded="true"]');
        if (open) { closeMenus(); open.focus(); }
        return;
      }
      const top = e.target.closest('.adm-top[aria-controls]');
      if (e.key === 'ArrowDown' && top) {  // mở menu và vào mục đầu
        e.preventDefault();
        if (top.getAttribute('aria-expanded') !== 'true') toggleMenu(top);
        const first = $(top.getAttribute('aria-controls')).querySelector('li:not([hidden]) [data-tab]');
        if (first) first.focus();
        return;
      }
      if (!menu || !['ArrowDown', 'ArrowUp'].includes(e.key)) return;
      e.preventDefault();
      const items = Array.from(menu.querySelectorAll('li:not([hidden]) [data-tab]'));
      const i = items.indexOf(e.target.closest('[data-tab]'));
      items[(i + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length].focus();
    });
    $('adm-nav').addEventListener('focusout', (e) => { if (!e.relatedTarget || !$('adm-nav').contains(e.relatedTarget)) closeMenus(); });
    document.addEventListener('click', (e) => { if (!e.target.closest('#adm-nav')) closeMenus(); });
    $('f-span').addEventListener('change', () => { if ($('f-span').value !== 'custom') { $('f-from').value = ''; $('f-to').value = ''; } });
    $('adm-filter').addEventListener('change', () => {
      saveFilter();
      syncFilter();
      if ($('f-span').value === 'custom' && !$('f-from').value && !$('f-to').value) return;  // chờ chọn ngày
      LOAD[S.tab]().catch((ex) => { $('adm-denied').textContent = ex.message; $('adm-denied').hidden = false; });
    });
    $('adm-filter').addEventListener('submit', (e) => e.preventDefault());
    $('llm-save').addEventListener('click', saveLlm);
    $('lim-save').addEventListener('click', saveLimits);
    $('sv-keys').addEventListener('click', (e) => { if (e.target.matches('.sv-ping')) pingKey(e.target.closest('tr')); });
    $('llm-rows').addEventListener('focusin', (e) => { if (e.target.matches('.llm-model')) fillModels(e.target.closest('tr')); });
    $('llm-rows').addEventListener('click', (e) => {
      if (e.target.closest('.llm-test')) testLlm(e.target.closest('tr')).catch((ex) => { $('llm-note').textContent = ex.message; });
    });
    $('sub-q').addEventListener('input', renderSubs);
    $('sub-rows').addEventListener('click', (e) => {
      const row = e.target.closest('tr[data-sid]');
      if (row && e.target.closest('.sub-open')) showSub(row.dataset.sid).catch((ex) => DoanUI.alert(ex.message));
    });
    $('usr-q').addEventListener('input', renderUsers);
    $('usr-rows').addEventListener('click', (e) => {
      const ok = e.target.closest('.usr-approve, .usr-deny');
      if (ok) updateUser(ok.closest('tr[data-email]'), { role: ok.classList.contains('usr-approve') ? 'staff' : 'student' });
    });
    $('usr-rows').addEventListener('click', async (e) => {
      const b = e.target.closest('.usr-del');
      if (!b) return;
      const email = b.closest('tr').dataset.email;
      if (!(await DoanUI.confirm(`Mọi dữ liệu của ${email} (bài nộp, lượt chấm, lớp đã vào, báo cáo, nhật ký) bị xóa. Không hoàn tác được.`,
        { title: 'Xóa tài khoản?', ok: 'Xóa tài khoản', danger: true }))) return;
      try {
        await post('/api/admin/users', { email, delete: true });
        await loadUsers();
      } catch (ex) { DoanUI.alert(ex.message); }
    });
    $('usr-rows').addEventListener('change', (e) => {
      const row = e.target.closest('tr[data-email]');
      if (e.target.classList.contains('usr-role')) updateUser(row, { role: e.target.value });
      if (e.target.classList.contains('usr-off')) updateUser(row, { disabled: e.target.checked });
    });
    $('pb-form').addEventListener('submit', addProblem);
    $('pb-filter').addEventListener('change', renderProblems);
    $('pb-q').addEventListener('input', renderProblems);
    $('pbm-form').addEventListener('submit', saveProblemMeta);
    $('pbm-cancel').addEventListener('click', () => $('dlg-pb').close());
    $('pb-rows').addEventListener('click', async (e) => {
      const row = e.target.closest('tr[data-id]');
      if (row && e.target.classList.contains('pb-edit')) { editProblem(row.dataset.id); return; }
      if (row && e.target.classList.contains('pb-tests')) {
        const pick = $('pb-more-tests');
        pick.value = '';
        pick.onchange = () => { if (pick.files.length) addTests(row, pick.files); };
        pick.click();
        return;
      }
      if (!row || !e.target.classList.contains('pb-del')) return;
      // đề đang nằm trong lộ trình học: nói rõ (báo cáo kiểm thử 03/12/2026, L05: lộ trình trỏ tới đề đã xóa)
      let topics = [];
      try {
        topics = ((await get('/api/admin/roadmap')).topics || []).filter((t) => (t.problems || []).includes(row.dataset.id))
          .map((t) => t.title);
      } catch (ex) { /* không đọc được lộ trình: vẫn hỏi như cũ */ }
      const inRoadmap = topics.length ? ` Đề đang nằm trong lộ trình học (chủ đề ${topics.join(', ')}): sinh viên sẽ thấy ` +
        'bài mờ "chưa có trong kho" tới khi đề được thêm lại hoặc lộ trình được sửa.' : '';
      if (!(await DoanUI.confirm(`Lớp đang được giao đề này cũng mất đề.${inRoadmap}`,
        { title: `Xóa đề ${row.dataset.id} khỏi kho?`, ok: 'Xóa đề', danger: true }))) return;
      try { await post('/api/admin/problems/delete', { id: row.dataset.id }); } catch (ex) { DoanUI.alert(ex.message); }
      loadProblems();
    });
    $('pb-seed').addEventListener('click', async () => {
      try { await post('/api/packages/seed'); } catch (ex) { $('pb-seed-note').textContent = ex.message; return; }
      loadProblems();
    });
    $('rm-topics').addEventListener('click', rmAct);
    $('rm-add').addEventListener('click', () => {
      rmCollect();
      S.rm.topics.push({ title: '', note: '', problems: [], skills: [] });
      renderRoadmap();
      const inputs = document.querySelectorAll('#rm-topics .rm-t');
      inputs[inputs.length - 1].focus();
    });
    $('rm-save').addEventListener('click', () => saveRoadmap(false));
    $('rm-reset').addEventListener('click', () => saveRoadmap(true));
    $('kb-notes').addEventListener('click', (e) => {
      const b = e.target.closest('[data-act]');
      if (!b) return;
      kbCollect();
      const i = Number(b.dataset.i);
      const list = S.kb.notes;
      if (b.dataset.act === 'del') list.splice(i, 1);
      else {
        const j = b.dataset.act === 'up' ? i - 1 : i + 1;
        [list[i], list[j]] = [list[j], list[i]];
      }
      renderKnowledge();
    });
    $('kb-scope').addEventListener('change', () => loadKnowledge().catch((ex) => { $('kb-note').textContent = ex.message; }));
    $('kb-suggest').addEventListener('click', (e) => {
      const b = e.target.closest('[data-kb-take]');
      const s = b && S.kb.suggest.find((x) => x.note.id === b.dataset.kbTake);
      if (!s) return;
      kbCollect();
      S.kb.notes.push({ ...s.note });
      renderKnowledge();
      $('kb-note').textContent = `Đã chép “${s.note.title}”. Sửa nếu cần rồi bấm Lưu.`;
    });
    $('kb-add').addEventListener('click', () => {
      kbCollect();
      S.kb.notes.push({ id: `gc-${Date.now().toString(36)}`, title: '', lang: '', keys: '', body: '', ask: '', groups: [] });
      renderKnowledge();
      const inputs = document.querySelectorAll('#kb-notes .kb-t');
      inputs[inputs.length - 1].focus();
    });
    $('dlg-sub-cm-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const text = $('dlg-sub-cm-text').value.trim();
      if (!text) { $('dlg-sub-cm-note').textContent = 'Viết nhận xét trước.'; $('dlg-sub-cm-text').focus(); return; }
      try {
        await post('/api/admin/comments', { sid: S.subId, text });
        renderComments((await get(`/api/submission?id=${encodeURIComponent(S.subId)}`)).comments || []);
        $('dlg-sub-cm-text').value = '';
        $('dlg-sub-cm-note').textContent = 'Đã gửi. Sinh viên thấy khi mở bài này ở Lịch sử.';
      } catch (ex) { $('dlg-sub-cm-note').textContent = ex.message; }
    });
    $('dlg-sub-comments').addEventListener('click', async (e) => {
      const b = e.target.closest('[data-cm-del]');
      if (!b || !(await DoanUI.confirm('Sinh viên sẽ không còn thấy nhận xét này.', { title: 'Xóa nhận xét?', ok: 'Xóa', danger: true }))) return;
      try {
        await post('/api/admin/comments', { id: Number(b.dataset.cmDel), delete: true });
        renderComments((await get(`/api/submission?id=${encodeURIComponent(S.subId)}`)).comments || []);
        $('dlg-sub-cm-note').textContent = 'Đã xóa nhận xét.';
      } catch (ex) { $('dlg-sub-cm-note').textContent = ex.message; }
    });
    $('lr-refl').addEventListener('click', (e) => {
      const b = e.target.closest('[data-lr-sub]');
      if (b) showSub(b.dataset.lrSub).catch((ex) => { $('lr-note').textContent = ex.message; });
    });
    $('tf-days').addEventListener('change', () => loadTraffic().catch((ex) => { $('tf-warn').textContent = ex.message; }));
    $('pg-rows').addEventListener('click', (e) => {
      const stu = e.target.closest('[data-student]');
      if (stu) { openStudent(stu.dataset.student); return; }
      const b = e.target.closest('.pg-btn');
      if (b) { e.stopPropagation(); if (b.classList.contains('is-open')) closePop(); else openPop(b); }
    });
    $('pg-pop').addEventListener('click', (e) => {
      const sub = e.target.closest('[data-sub]');
      if (sub) showSub(sub.dataset.sub).catch((ex) => { $('pg-note').textContent = ex.message; });
      const stu = e.target.closest('[data-student]');
      if (stu) { closePop(); openStudent(stu.dataset.student); }
      if (e.target.closest('[data-pop-close]')) {
        const from = document.querySelector('.pg-btn.is-open');
        closePop();
        if (from) from.focus();
      }
    });
    document.addEventListener('click', (e) => { if (!e.target.closest('#pg-pop')) closePop(); });
    document.addEventListener('keydown', (e) => {
      if (e.key !== 'Escape' || $('pg-pop').hidden || $('dlg-sub').open) return;
      const from = document.querySelector('.pg-btn.is-open');
      closePop();
      if (from) from.focus();
    });
    document.querySelector('[data-pane="student"]').addEventListener('click', (e) => {
      const go = e.target.closest('[data-go]');
      const sub = e.target.closest('[data-sub]');
      if (go) show(go.dataset.go);
      else if (sub) showSub(sub.dataset.sub).catch((ex) => { $('stu-note').textContent = ex.message; });
    });
    $('stu-cm-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const text = $('stu-cm-text').value.trim();
      if (!text) { $('stu-cm-note').textContent = 'Viết nhận xét trước.'; $('stu-cm-text').focus(); return; }
      if (!S.stuTarget) { $('stu-cm-note').textContent = 'Chưa tải được trang sinh viên này nên chưa gửi được nhận xét.'; return; }
      try {
        await post('/api/admin/comments', { sid: S.stuTarget, text });
        $('stu-cm-text').value = '';
        $('stu-cm-note').textContent = 'Đã gửi. Sinh viên thấy khi mở bài này ở Lịch sử.';
      } catch (ex) { $('stu-cm-note').textContent = ex.message; }
    });
    $('pg-q').addEventListener('input', renderGrid);
    $('pg-show').addEventListener('change', renderGrid);
    $('rp-list').addEventListener('click', reportAct);
    document.querySelector('[data-pane="home"]').addEventListener('click', (e) => {
      const go = e.target.closest('[data-go]');
      const sub = e.target.closest('[data-sub]');
      const stu = e.target.closest('[data-student]');
      if (stu) openStudent(stu.dataset.student);
      else if (go) show(go.dataset.go);
      else if (sub) showSub(sub.dataset.sub).catch((ex) => { $('home-note').textContent = ex.message; });
    });
    $('cl-list').addEventListener('click', classAct);
    $('cl-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        const out = await post('/api/admin/classes', { action: 'create', name: $('cl-name').value });
        $('cl-name').value = '';
        await loadClasses();
        $('cl-note').textContent = `Đã tạo lớp “${out.class.name}”. Mã vào lớp: ${out.class.code}`;
      } catch (ex) { $('cl-note').textContent = ex.message; }
    });
    $('kb-save').addEventListener('click', () => saveKnowledge(false));
    $('kb-reset').addEventListener('click', () => saveKnowledge(true));
    let actTimer = null;
    const actSoon = () => { clearTimeout(actTimer); actTimer = setTimeout(loadActivity, 300); };
    $('act-form').addEventListener('input', actSoon);
    $('act-form').addEventListener('change', actSoon);
    $('act-form').addEventListener('submit', (e) => e.preventDefault());
    $('act-form').addEventListener('reset', () => setTimeout(loadActivity, 0));
    $('act-reload').addEventListener('click', loadActivity);
    ['ov-span', 'ov-from', 'ov-to', 'ov-role'].forEach((id) => $(id).addEventListener('change', () =>
      loadOverview().catch((ex) => { $('ov-note').textContent = ex.message; })));
    show(usable.includes(saved) ? saved : usable[0]);
  }

  init();
})();
