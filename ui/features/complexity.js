/* Tính năng 'complexity' — đoán bậc trước, rồi xem số đo.
   1) Người học chọn "Bạn nghĩ code của bạn là…" O(1)…O(2^n) (hoặc bỏ qua).
   2) Lộ đồ thị log-log (SVG nội tuyến, có title/desc + bảng số đo thay thế), nhãn bậc khớp được, k, R²,
      huy hiệu trung thực (không phân biệt được bậc / ước lượng thô / có lần đo chạm giới hạn).
   3) Bảng ngân sách: với n lớn nhất của đề, bậc nào vừa 10^8 phép tính/giây × TL.
   TLE: khối "Vì sao chậm / hướng nhanh hơn" — chỉ nêu tên kỹ thuật và bậc cần đạt, không có code.
   Dữ liệu: result.complexity (chỉ C++), result.tle_profile, result.bugs[0].kind. */
(function () {
  'use strict';

  const esc = (s) => Tram.escapeHtml(s);
  const OPS_PER_SEC = 1e8;
  const SUP = { '-': '⁻', 0: '⁰', 1: '¹', 2: '²', 3: '³', 4: '⁴', 5: '⁵', 6: '⁶', 7: '⁷', 8: '⁸', 9: '⁹' };
  const sup = (n) => String(n).split('').map((c) => SUP[c] || c).join('');

  // Bậc theo thứ tự từ nhanh tới chậm; log10ops(N) = log10 số phép tính ở kích thước N.
  const CLASSES = [
    { key: 'O(1)', label: 'O(1)', log10ops: () => 0 },
    { key: 'O(log n)', label: 'O(log n)', log10ops: (N) => Math.log10(Math.max(1, Math.log2(Math.max(2, N)))) },
    { key: 'O(n)', label: 'O(n)', log10ops: (N) => Math.log10(N) },
    { key: 'O(n log n)', label: 'O(n log n)', log10ops: (N) => Math.log10(N) + Math.log10(Math.max(1, Math.log2(Math.max(2, N)))) },
    { key: 'O(n^2)', label: 'O(n²)', log10ops: (N) => 2 * Math.log10(N) },
    { key: 'O(n^3)', label: 'O(n³)', log10ops: (N) => 3 * Math.log10(N) },
    { key: 'O(2^n)', label: 'O(2ⁿ)', log10ops: (N) => N * Math.log10(2) }
  ];
  const idxOf = (key) => CLASSES.findIndex((c) => c.key === key);
  const normLabel = (l) => (l ? String(l).replace(/\?$/, '').trim() : null);

  // Kỹ thuật theo bậc cần đạt (chỉ tên — không code).
  const TECH = {
    'O(1)': ['công thức toán học đóng (đếm bằng công thức thay vì duyệt)'],
    'O(log n)': ['tìm kiếm nhị phân (trên mảng đã sắp xếp hoặc trên đáp án)', 'lũy thừa nhanh (chia đôi số mũ)'],
    'O(n)': ['mảng tiền tố / hậu tố tính trước (prefix sum) để lấy thông tin một đoạn trong O(1)',
      'hai con trỏ / cửa sổ trượt khi đoạn cần xét chỉ dịch về một phía',
      'mảng đếm tần suất hoặc bảng băm (unordered_map) thay cho đếm lại từ đầu',
      'quy hoạch động dùng lại kết quả bước trước thay vì tính lại'],
    'O(n log n)': ['sắp xếp rồi tìm kiếm nhị phân thay cho so từng cặp',
      'cấu trúc dữ liệu cho truy vấn đoạn (Fenwick tree, segment tree)',
      'set / map có thứ tự, hàng đợi ưu tiên (priority_queue)', 'chia để trị'],
    'O(n^2)': ['quy hoạch động trên bảng hai chiều', 'tiền xử lý tổng đoạn để bỏ bớt một vòng lặp'],
    'O(n^3)': ['quy hoạch động thay cho thử mọi tổ hợp'],
    'O(2^n)': ['quy hoạch động trên bitmask (khi n khoảng ≤ 20)', 'nhánh cận để cắt bớt trường hợp']
  };
  const CONSTANT_TIPS = ['nhập/xuất chậm (chưa tắt đồng bộ cin/cout, dùng endl trong vòng lặp)',
    'cấp phát lại vector/string bên trong vòng lặp', 'dùng map/set ở chỗ mảng thường là đủ'];

  let S = null;          // trạng thái lượt hiện tại
  let resizeObs = null;
  let uid = 0;

  /* ---------------- định dạng ---------------- */

  function fmtNum(x, d = 2) { return Number(x).toLocaleString('vi-VN', { maximumFractionDigits: d }); }
  function fmtInt(x) { return Number(x).toLocaleString('vi-VN'); }
  function fmtSec(s) {
    if (s == null || !Number.isFinite(Number(s))) return '—';
    const v = Number(s);
    if (v < 0.01) return `${fmtNum(v * 1000, 1)} ms`;
    if (v < 1) return `${Math.round(v * 1000)} ms`;
    if (v < 1000) return `${fmtNum(v, v < 10 ? 2 : 1)} s`;
    return `${fmtPow(Math.log10(v))} s`;
  }
  // 10^x dạng "3,2·10⁸" (HTML an toàn — chỉ chứa chữ số và ký tự cố định)
  function fmtPow(lg) {
    if (!Number.isFinite(lg)) return '∞';
    if (lg < 4) return fmtInt(Math.round(10 ** lg));
    let e = Math.floor(lg);
    let m = 10 ** (lg - e);
    if (m >= 9.95) { m = 1; e += 1; }
    const ms = fmtNum(m, 1);
    return ms === '1' ? `10${sup(e)}` : `${ms}·10${sup(e)}`;
  }
  function tickSec(lg) {
    const map = { '-4': '0,1 ms', '-3': '1 ms', '-2': '10 ms', '-1': '100 ms', 0: '1 s', 1: '10 s', 2: '100 s' };
    return map[lg] || `10${sup(lg)} s`;
  }
  function tickSize(lg) { return lg <= 2 ? String(10 ** lg) : `10${sup(lg)}`; }

  /* ---------------- dữ liệu ---------------- */

  function analyse(c, result) {
    const pts = (c.points || []).filter((p) => p && Number(p.size) > 0 && Number.isFinite(Number(p.seconds)))
      .map((p) => ({ size: Number(p.size), seconds: Math.max(1e-4, Number(p.seconds)), timedOut: !!p.timed_out }));
    const tl = Number(c.time_limit_s) || 2;
    const maxN = Number(c.max_n ?? c.max_size) || (pts.length ? pts[pts.length - 1].size : 0);
    const label = normLabel(c.label);
    const anyTimeout = pts.some((p) => p.timedOut);
    const b0 = (result.bugs || [])[0];
    return {
      pts, tl, maxN, label, anyTimeout,
      sizeVar: c.size_var || 'n',
      k: c.slope, r2: c.r2,
      predicted: c.predicted_seconds,
      tle: !!(b0 && b0.kind === 'tle') || (!b0 && c.verdict === 'tle_risk'),
      note: c.note || ''
    };
  }

  /* ---------------- bước 1: đoán ---------------- */

  function guessHtml(id) {
    const radios = CLASSES.map((cl, i) =>
      `<input type="radio" name="${id}-g" id="${id}-g${i}" value="${esc(cl.key)}"><label for="${id}-g${i}">${esc(cl.label)}</label>`).join('');
    return `<form class="f-complexity-guess" id="${id}-form" novalidate>
      <fieldset>
        <legend>Bạn nghĩ code của bạn là…</legend>
        <p class="muted small" id="${id}-gh">Đếm số vòng lặp lồng nhau theo <code>${esc(S.a.sizeVar)}</code> rồi chọn trước khi xem số đo.</p>
        <div class="segmented f-complexity-seg" aria-describedby="${id}-gh">${radios}</div>
      </fieldset>
      <div class="action-row">
        <button type="submit" class="btn btn-primary btn-sm">Xem số đo</button>
        <button type="button" class="btn btn-ghost btn-sm" data-cx-skip>Bỏ qua, xem luôn</button>
      </div>
    </form>`;
  }

  function feedbackHtml() {
    const g = S.guess;
    const m = S.a.label;
    if (!g) return '';
    const gl = CLASSES[idxOf(g)].label;
    if (!m) {
      return `<p class="callout callout-info small">Bạn đoán <strong>${esc(gl)}</strong>. Số đo chưa đủ để so: thời gian không tăng rõ theo kích thước. Hãy tự kiểm lại bằng cách đếm số lần vòng lặp trong cùng chạy khi <code>${esc(S.a.sizeVar)}</code> = ${fmtInt(S.a.maxN)}.</p>`;
    }
    const d = Math.abs(idxOf(g) - idxOf(m));
    const ml = CLASSES[idxOf(m)] ? CLASSES[idxOf(m)].label : m;
    if (d === 0) return `<p class="callout callout-success small"><span aria-hidden="true">✓ </span>Bạn đoán <strong>${esc(gl)}</strong> — khớp với số đo.</p>`;
    const near = (Math.min(idxOf(g), idxOf(m)) === 2 && d === 1)
      ? ' O(n) và O(n log n) chỉ lệch nhau một thừa số log n nên đo thời gian khó tách hai bậc này.' : '';
    return `<p class="callout ${d === 1 ? 'callout-info' : 'callout-warning'} small">Bạn đoán <strong>${esc(gl)}</strong>, số đo cho thấy <strong>${esc(ml)}</strong>.${near} Hãy tìm vòng lặp nào làm số phép tính tăng nhanh hơn bạn nghĩ.</p>`;
  }

  /* ---------------- bước 2: đồ thị log-log ---------------- */

  function chartModel(a) {
    const xs = a.pts.map((p) => p.size);
    const ys = a.pts.map((p) => p.seconds);
    const last = a.pts[a.pts.length - 1];
    let proj = null;
    if (a.predicted != null && Number.isFinite(Number(a.predicted)) && a.maxN > last.size) {
      const CAP = 1e5;
      proj = { size: a.maxN, seconds: Math.max(1e-4, Math.min(CAP, Number(a.predicted))), clipped: Number(a.predicted) > CAP };
      xs.push(proj.size); ys.push(proj.seconds);
    }
    ys.push(a.tl);
    const lx0 = Math.floor(Math.log10(Math.min(...xs)));
    let lx1 = Math.ceil(Math.log10(Math.max(...xs)));
    if (lx1 === lx0) lx1 += 1;
    const ly0 = Math.floor(Math.log10(Math.min(...ys)));
    let ly1 = Math.ceil(Math.log10(Math.max(...ys)) + 0.001);
    if (ly1 === ly0) ly1 += 1;
    return { lx0, lx1, ly0, ly1, last, proj };
  }

  function chartSvg(a, W, id) {
    const m = chartModel(a);
    const H = Math.round(Math.min(300, Math.max(220, W * 0.55)));
    const L = 64, R = 14, T = 14, B = 44;
    const px = (v) => L + (Math.log10(v) - m.lx0) / (m.lx1 - m.lx0) * (W - L - R);
    const py = (v) => T + (m.ly1 - Math.log10(v)) / (m.ly1 - m.ly0) * (H - T - B);
    const xStep = m.lx1 - m.lx0 > 7 ? 2 : 1;
    const yStep = m.ly1 - m.ly0 > 7 ? 2 : 1;
    let g = '';
    for (let e = m.ly0; e <= m.ly1; e += yStep) {
      const y = py(10 ** e).toFixed(1);
      g += `<line class="f-complexity-grid" x1="${L}" x2="${W - R}" y1="${y}" y2="${y}"/>` +
        `<text class="f-complexity-tick" x="${L - 6}" y="${y}" text-anchor="end" dominant-baseline="middle">${tickSec(e)}</text>`;
    }
    for (let e = m.lx0; e <= m.lx1; e += xStep) {
      const x = px(10 ** e).toFixed(1);
      g += `<line class="f-complexity-grid" x1="${x}" x2="${x}" y1="${T}" y2="${H - B}"/>` +
        `<text class="f-complexity-tick" x="${x}" y="${H - B + 16}" text-anchor="middle">${tickSize(e)}</text>`;
    }
    g += `<line class="f-complexity-axis" x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}"/>` +
      `<line class="f-complexity-axis" x1="${L}" x2="${L}" y1="${T}" y2="${H - B}"/>` +
      `<text class="f-complexity-axis-label" x="${(L + W - R) / 2}" y="${H - 6}" text-anchor="middle">kích thước ${esc(a.sizeVar)} (thang log)</text>`;
    // TL
    const yTL = py(a.tl).toFixed(1);
    g += `<line class="f-complexity-tl" x1="${L}" x2="${W - R}" y1="${yTL}" y2="${yTL}"/>` +
      `<text class="f-complexity-tl-label" x="${L + 6}" y="${Number(yTL) - 5}">giới hạn ${fmtNum(a.tl)} s</text>`;
    // đường nối điểm đo
    const path = a.pts.map((p, i) => `${i ? 'L' : 'M'}${px(p.size).toFixed(1)},${py(p.seconds).toFixed(1)}`).join(' ');
    g += `<path class="f-complexity-line" d="${path}"/>`;
    if (m.proj) {
      g += `<line class="f-complexity-proj-line" x1="${px(m.last.size).toFixed(1)}" y1="${py(m.last.seconds).toFixed(1)}" x2="${px(m.proj.size).toFixed(1)}" y2="${py(m.proj.seconds).toFixed(1)}"/>`;
    }
    a.pts.forEach((p) => {
      const x = px(p.size).toFixed(1), y = py(p.seconds).toFixed(1);
      const t = `${a.sizeVar} = ${fmtInt(p.size)}: ${fmtSec(p.seconds)}${p.timedOut ? ' (chạm giới hạn, dừng đo)' : ''}`;
      g += `<g class="f-complexity-pt${p.timedOut ? ' is-timeout' : ''}"><title>${esc(t)}</title>` +
        `<circle cx="${x}" cy="${y}" r="12" class="f-complexity-hit"/><circle cx="${x}" cy="${y}" r="5"/></g>`;
    });
    if (m.proj) {
      const x = px(m.proj.size), y = py(m.proj.seconds);
      const t = `Ngoại suy tới ${a.sizeVar} = ${fmtInt(m.proj.size)}: ${a.anyTimeout ? 'ít nhất ' : 'khoảng '}${fmtSec(a.predicted)}`;
      g += `<g class="f-complexity-proj"><title>${esc(t)}</title><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="12" class="f-complexity-hit"/>` +
        `<path d="M${x.toFixed(1)},${(y - 7).toFixed(1)} l7,7 l-7,7 l-7,-7 z"/></g>`;
      if (m.proj.clipped) g += `<text class="f-complexity-tick" x="${(x - 10).toFixed(1)}" y="${(y + 4).toFixed(1)}" text-anchor="end">↑ ngoài khung</text>`;
    }
    return `<svg class="f-complexity-svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-labelledby="${id}-svgt ${id}-svgd">` +
      `<title id="${id}-svgt">Thời gian chạy theo kích thước ${esc(a.sizeVar)}, hai trục thang log</title>` +
      `<desc id="${id}-svgd">${esc(chartDesc(a))}</desc>${g}</svg>`;
  }

  function chartDesc(a) {
    const first = a.pts[0], last = a.pts[a.pts.length - 1];
    let s = `${a.pts.length} lần đo, từ ${a.sizeVar} = ${fmtInt(first.size)} (${fmtSec(first.seconds)}) tới ${a.sizeVar} = ${fmtInt(last.size)} (${fmtSec(last.seconds)}${last.timedOut ? ', chạm giới hạn' : ''}). `;
    if (a.predicted != null && a.maxN > last.size) s += `Ngoại suy tới ${a.sizeVar} = ${fmtInt(a.maxN)}: ${a.anyTimeout ? 'ít nhất ' : 'khoảng '}${fmtSec(a.predicted)}. `;
    s += `Giới hạn thời gian ${fmtNum(a.tl)} s. Bảng số đo ở ngay dưới đồ thị.`;
    return s;
  }

  function legendHtml(a) {
    const sw = (inner) => `<svg class="f-complexity-sw" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" focusable="false">${inner}</svg>`;
    const items = [`${sw('<circle cx="8" cy="8" r="5" class="f-complexity-sw-pt"/>')} đo được`];
    if (a.anyTimeout) items.push(`${sw('<circle cx="8" cy="8" r="5" class="f-complexity-sw-to"/>')} chạm giới hạn — dừng đo`);
    if (a.predicted != null && a.pts.length && a.maxN > a.pts[a.pts.length - 1].size) {
      items.push(`${sw('<path d="M8,1 l7,7 l-7,7 l-7,-7 z" class="f-complexity-sw-proj"/>')} ngoại suy tới ${esc(a.sizeVar)} = ${fmtInt(a.maxN)}`);
    }
    items.push(`${sw('<line x1="0" x2="16" y1="8" y2="8" class="f-complexity-sw-tl"/>')} giới hạn thời gian`);
    return `<ul class="f-complexity-legend">${items.map((i) => `<li>${i}</li>`).join('')}</ul>`;
  }

  function tableHtml(a) {
    const rows = a.pts.map((p) => `<tr><td>${fmtInt(p.size)}</td><td>${fmtSec(p.seconds)}</td><td>${p.timedOut ? 'chạm giới hạn — dừng đo' : 'đo được'}</td></tr>`);
    if (a.predicted != null && a.pts.length && a.maxN > a.pts[a.pts.length - 1].size) {
      rows.push(`<tr><td>${fmtInt(a.maxN)}</td><td>${a.anyTimeout ? '≥ ' : '≈ '}${fmtSec(a.predicted)}</td><td>ngoại suy (không chạy thật)</td></tr>`);
    }
    return `<details class="f-complexity-table"><summary>Bảng số đo</summary><div class="table-scroll" tabindex="0" role="region" aria-label="Bảng số đo thời gian"><table class="table">
      <caption class="visually-hidden">Thời gian chạy theo kích thước ${esc(a.sizeVar)}</caption>
      <thead><tr><th scope="col">${esc(a.sizeVar)}</th><th scope="col">Thời gian</th><th scope="col">Ghi chú</th></tr></thead>
      <tbody>${rows.join('')}</tbody></table></div></details>`;
  }

  function fitHtml(a) {
    const ml = a.label && CLASSES[idxOf(a.label)] ? CLASSES[idxOf(a.label)].label : a.label;
    const badges = [];
    if (!a.label) badges.push('<span class="badge badge-warning"><span aria-hidden="true">! </span>không phân biệt được bậc: mọi lần chạy ≈ thời gian khởi động</span>');
    else if (a.r2 != null && Number(a.r2) < 0.9) badges.push('<span class="badge badge-warning"><span aria-hidden="true">! </span>ước lượng thô</span>');
    if (a.anyTimeout) badges.push('<span class="badge badge-info">có lần đo chạm giới hạn — số ngoại suy là cận dưới</span>');
    const kv = `<dl class="kv f-complexity-kv">
      <dt>Bậc khớp được</dt><dd>${a.label ? `<strong class="f-complexity-mono">${esc(ml)}</strong>` : '<strong>chưa suy được</strong>'}</dd>
      <dt>Hệ số mũ k</dt><dd>${a.k != null ? fmtNum(a.k, 3) : '—'} <span class="muted small">(độ dốc trên đồ thị log-log ≈ số mũ của ${esc(a.sizeVar)})</span></dd>
      <dt>${Tram.term('R²', 'R²')}</dt><dd>${a.r2 != null ? fmtNum(a.r2, 3) : '—'} <span class="muted small">(càng gần 1 thì các điểm càng thẳng hàng)</span></dd>
    </dl>`;
    return `${kv}${badges.length ? `<p class="f-complexity-badges">${badges.join(' ')}</p>` : ''}`;
  }

  /* ---------------- bước 3: ngân sách ---------------- */

  function budgetRows(a) {
    const lgBudget = Math.log10(OPS_PER_SEC * a.tl);
    return CLASSES.map((cl) => {
      const lg = cl.log10ops(Math.max(1, a.maxN));
      return { cl, lg, fits: lg <= lgBudget + 1e-9, ratio: 10 ** (lg - lgBudget) };
    });
  }

  function budgetHtml(a) {
    const lgBudget = Math.log10(OPS_PER_SEC * a.tl);
    const rows = budgetRows(a).map((r) => {
      const tags = [];
      if (a.label && r.cl.key === a.label) tags.push('<span class="badge badge-info">số đo</span>');
      if (S.guess && r.cl.key === S.guess) tags.push('<span class="badge">bạn đoán</span>');
      const st = r.fits
        ? '<span class="f-complexity-fit is-ok"><span aria-hidden="true">✓</span> vừa</span>'
        : `<span class="f-complexity-fit is-bad"><span aria-hidden="true">✗</span> vượt ${r.ratio >= 1e6 ? 'rất xa' : `~${fmtPow(Math.log10(r.ratio))} lần`}</span>`;
      return `<tr><th scope="row">${esc(r.cl.label)} ${tags.join(' ')}</th><td>${fmtPow(r.lg)}</td><td>${st}</td></tr>`;
    }).join('');
    return `<h4>Ngân sách phép tính</h4>
      <p class="small">Với <code>${esc(a.sizeVar)}</code> = ${fmtInt(a.maxN)} (lớn nhất theo đề) và quy ước khoảng 10${sup(8)} phép tính mỗi giây,
        ${fmtNum(a.tl)} s cho phép khoảng <strong>${fmtPow(lgBudget)}</strong> phép tính.</p>
      <div class="table-scroll" tabindex="0" role="region" aria-label="Bảng ngân sách phép tính"><table class="table f-complexity-budget">
        <caption class="visually-hidden">Số phép tính của từng bậc khi ${esc(a.sizeVar)} = ${fmtInt(a.maxN)} so với ngân sách</caption>
        <thead><tr><th scope="col">Bậc</th><th scope="col">Số phép tính</th><th scope="col">So với ngân sách</th></tr></thead>
        <tbody>${rows}</tbody></table></div>
      <p class="muted small">Hệ thống dùng TL = 2 s. Đây là ước lượng thô: hằng số thật của code có thể làm lệch khoảng 10 lần.</p>`;
  }

  /* ---------------- TLE: vì sao chậm / hướng nhanh hơn ---------------- */

  function slowHtml(a, result) {
    const why = [];
    const ml = a.label && CLASSES[idxOf(a.label)] ? CLASSES[idxOf(a.label)].label : null;
    why.push(ml ? `Thời gian đo được tăng theo <strong>${esc(ml)}</strong> (k ≈ ${fmtNum(a.k, 2)}).`
      : 'Chưa suy được bậc từ số đo (quá ít điểm vượt thời gian khởi động).');
    if (a.predicted != null) {
      const lgOps = Math.log10(Math.max(1e-9, Number(a.predicted)) * OPS_PER_SEC);
      const lgBudget = Math.log10(OPS_PER_SEC * a.tl);
      const times = 10 ** (lgOps - lgBudget);
      why.push(`Ngoại suy tới <code>${esc(a.sizeVar)}</code> = ${fmtInt(a.maxN)}: ${a.anyTimeout ? 'ít nhất' : 'khoảng'} ${fmtSec(a.predicted)}
        ≈ ${fmtPow(lgOps)} phép tính, trong khi ${fmtNum(a.tl)} s chỉ đủ khoảng ${fmtPow(lgBudget)}${times > 1.05 ? ` — cần nhanh hơn khoảng ${times >= 1e4 ? fmtPow(Math.log10(times)) : fmtNum(times, 1)} lần` : ''}.`);
      const row = a.label ? budgetRows(a)[idxOf(a.label)] : null;
      if (row && !row.fits) {
        why.push(`Tính theo bậc ${esc(ml)} ở bảng ngân sách: khoảng ${fmtPow(row.lg)} phép tính. Hai con số lệch nhau vì hằng số thật của code khác 1${a.anyTimeout ? ' và số ngoại suy chỉ là cận dưới' : ''}.`);
      }
    }
    const tp = result.tle_profile;
    if (tp && tp.line) {
      const hot = (tp.hot_lines || []).find((h) => h.line === tp.line) || (tp.hot_lines || [])[0];
      why.push(`Dòng chạy nhiều nhất: dòng ${esc(tp.line)}${hot && hot.hits ? ` — ${fmtInt(hot.hits)} lần` : ''}${tp.input_chars ? ` trên input đã thu nhỏ còn ${fmtInt(tp.input_chars)} ký tự` : ''}.`);
    }
    const rows = budgetRows(a);
    const cur = a.label ? idxOf(a.label) : CLASSES.length;
    let target = -1;
    for (let i = 0; i < Math.min(cur, CLASSES.length); i++) if (rows[i].fits) target = i;
    const how = [];
    let lead;
    if (target >= 0) {
      lead = `Để kịp <code>${esc(a.sizeVar)}</code> = ${fmtInt(a.maxN)} trong ${fmtNum(a.tl)} s, bậc <strong>${esc(CLASSES[target].label)}</strong> trở xuống là đủ${ml ? `, tức phải giảm bậc từ ${esc(ml)}` : ''}. Kỹ thuật thường dùng (chọn cái hợp với đề):`;
      const keys = [CLASSES[target].key];
      if (target > 0 && rows[target - 1].fits && target - 1 >= 2) keys.push(CLASSES[target - 1].key);
      if (a.label === 'O(2^n)') keys.push('O(2^n)');
      keys.forEach((k) => (TECH[k] || []).forEach((t) => { if (how.length < 6 && !how.includes(t)) how.push(t); }));
    } else if (cur < CLASSES.length && rows[cur].fits) {
      lead = `Bậc đo được (${esc(ml)}) đã vừa ngân sách — chỗ chậm có thể là hằng số lớn ở mỗi bước. Kiểm tra:`;
      CONSTANT_TIPS.forEach((t) => how.push(t));
    } else {
      lead = 'Hãy ước lượng số phép tính của từng vòng lặp ở bảng ngân sách phía trên và tìm bậc vừa giới hạn.';
    }
    return `<section class="f-complexity-slow" aria-labelledby="${S.id}-slow">
      <h4 id="${S.id}-slow">Vì sao chậm / hướng nhanh hơn</h4>
      <ul>${why.map((w) => `<li>${w}</li>`).join('')}</ul>
      <p class="small">${lead}</p>
      ${how.length ? `<ul>${how.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>` : ''}
      <p class="muted small">Hệ thống chỉ nêu tên kỹ thuật và bậc cần đạt, không viết code thay bạn.</p>
      <div class="chips"><button type="button" class="chip" data-cx-ask>Có cách nhanh hơn không?</button></div>
    </section>`;
  }

  /* ---------------- vẽ ---------------- */

  function drawChart() {
    if (!S) return;
    const host = S.slot.querySelector('.f-complexity-chart');
    if (!host) return;
    const W = Math.max(280, Math.floor(host.clientWidth || 480));
    if (S.chartW && Math.abs(S.chartW - W) < 24) return;
    S.chartW = W;
    host.innerHTML = chartSvg(S.a, W, S.id);
  }

  function revealHtml(a, result) {
    return `${feedbackHtml()}
      <div class="f-complexity-chart"></div>
      ${legendHtml(a)}
      ${tableHtml(a)}
      ${fitHtml(a)}
      ${budgetHtml(a)}
      ${a.tle ? slowHtml(a, result) : ''}`;
  }

  function render() {
    const { slot, a, result } = S;
    const intro = `<p class="small">Hệ thống chạy code của bạn với <code>${esc(a.sizeVar)}</code> tăng dần (×4 mỗi lần) và đo thời gian, rồi khớp đường thẳng trên đồ thị log-log.</p>`;
    if (!S.revealed) {
      slot.innerHTML = `<div class="f-complexity">${intro}${guessHtml(S.id)}</div>`;
      return;
    }
    slot.innerHTML = `<div class="f-complexity">${intro}<div class="f-complexity-reveal" id="${S.id}-rev" tabindex="-1">${revealHtml(a, result)}</div></div>`;
    S.chartW = 0;
    drawChart();
    if (resizeObs) resizeObs.disconnect();
    if (window.ResizeObserver) {
      resizeObs = new ResizeObserver(() => drawChart());
      resizeObs.observe(slot.querySelector('.f-complexity-chart'));
    }
  }

  function onClick(e) {
    if (!S) return;
    if (e.target.closest('[data-cx-skip]')) { doReveal(null); return; }
    if (e.target.closest('[data-cx-ask]')) { Tram.ask('Có cách nhanh hơn không?'); }
  }

  function onSubmit(e) {
    if (!S || !e.target.matches('.f-complexity-guess')) return;
    e.preventDefault();
    const sel = e.target.querySelector('input[type="radio"]:checked');
    if (!sel) {
      let err = e.target.querySelector('.f-complexity-err');
      if (!err) {
        e.target.insertAdjacentHTML('beforeend', '<p class="f-complexity-err small" role="alert">Chọn một bậc trước, hoặc bấm "Bỏ qua, xem luôn".</p>');
      }
      const first = e.target.querySelector('input[type="radio"]');
      if (first) first.focus();
      return;
    }
    doReveal(sel.value);
  }

  function doReveal(guess) {
    S.guess = guess;
    S.revealed = true;
    render();
    const rev = document.getElementById(`${S.id}-rev`);
    if (rev) rev.focus({ preventScroll: true });
    const ml = S.a.label && CLASSES[idxOf(S.a.label)] ? CLASSES[idxOf(S.a.label)].label : null;
    Tram.announce(ml ? `Số đo cho thấy bậc ${ml}.` : 'Số đo không phân biệt được bậc.');
  }

  Tram.register('complexity', {
    onResult(ctx) {
      const slot = Tram.slot('complexity');
      if (!slot) return;
      const result = ctx.result || {};
      if (!Tram.supports('complexity')) {
        slot.innerHTML = '<p class="muted small">Chưa hỗ trợ cho Python: hệ thống chỉ đo thời gian theo kích thước cho bài nộp C++.</p>';
        return;
      }
      const c = result.complexity;
      if (!c || typeof c !== 'object') return;
      const a = analyse(c, result);
      if (!a.pts.length) {
        slot.innerHTML = `<p class="muted small">Chưa đo được thời gian theo kích thước${c.note ? `: ${esc(c.note)}` : ''}.</p>`;
        return;
      }
      uid += 1;
      S = { slot, a, result, id: `fcx${uid}`, guess: null, revealed: false, chartW: 0 };
      if (!slot.dataset.cxBound) {
        slot.addEventListener('click', onClick);
        slot.addEventListener('submit', onSubmit);
        slot.dataset.cxBound = '1';
      }
      render();
    },
    onReset() {
      if (resizeObs) { resizeObs.disconnect(); resizeObs = null; }
      S = null;
    }
  });
})();
