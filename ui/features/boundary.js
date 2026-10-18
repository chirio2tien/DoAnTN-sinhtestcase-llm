/* Tính năng 'boundary' — checklist biên trong code của sinh viên, đọc từ result.boundary.details.
   Mỗi điểm biên là một phép so sánh (rel) hoặc phép chia (div) do bộ đo ghi lại qua mọi test đã sinh.
   Lời văn là gợi ý thiết kế test ("thử thiết kế input làm …"), không bao giờ khẳng định "lỗi ở đây". */
(function () {
  'use strict';

  const esc = (s) => Tram.escapeHtml(String(s ?? ''));
  const code = (s) => `<code>${esc(s)}</code>`;

  const STATUS = {
    eq: { mark: '✔', label: 'Hai vế từng bằng nhau', cls: 'is-eq' },
    near: { mark: '≈', label: 'Chỉ lệch 1, chưa từng bằng', cls: 'is-near' },
    never: { mark: '✖', label: 'Chưa từng bằng hoặc lệch 1', cls: 'is-never' },
    zero: { mark: '✔', label: 'Số chia từng bằng 0', cls: 'is-eq' },
    nonzero: { mark: '✖', label: 'Số chia chưa từng bằng 0', cls: 'is-never' },
    unreached: { mark: '—', label: 'Chưa chạy tới', cls: 'is-unreached' }
  };

  function fmtPct(x) {
    return x == null || Number.isNaN(Number(x)) ? null : `${String(Math.round(Number(x) * 10) / 10).replace('.', ',')}%`;
  }

  // Tách "L op R" ở toán tử quan hệ (hoặc / % với div) nằm ngoài ngoặc; trả null nếu không chắc.
  function split(expr, kind) {
    const s = String(expr || '');
    const ops = kind === 'div' ? ['/', '%'] : ['<=', '>=', '==', '!=', '<', '>'];
    let depth = 0;
    let found = null;
    for (let i = 0; i < s.length; i++) {
      const c = s[i];
      if ('([{'.includes(c)) { depth++; continue; }
      if (')]}'.includes(c)) { depth--; continue; }
      if (depth) continue;
      const two = s.slice(i, i + 2);
      if (kind !== 'div' && (two === '<<' || two === '>>' || two === '->')) { i++; continue; }
      const op = ops.find((o) => s.startsWith(o, i));
      if (!op) continue;
      if (kind !== 'div' && (op === '<' || op === '>') && (s[i + 1] === '=' )) continue;
      if (found) return null;   // nhiều toán tử ở cùng mức → không đoán
      found = { lhs: s.slice(0, i).trim(), op, rhs: s.slice(i + op.length).trim() };
      i += op.length - 1;
    }
    return found && found.lhs && found.rhs ? found : null;
  }

  function statusOf(d) {
    if (!d.eval) return 'unreached';
    if (d.kind === 'div') return d.zero ? 'zero' : 'nonzero';
    if (d.eq) return 'eq';
    return d.near ? 'near' : 'never';
  }

  function prompt(d, st) {
    const p = split(d.expr, d.kind);
    if (st === 'unreached') return `Chưa test nào chạy tới phép ${d.kind === 'div' ? 'chia' : 'so sánh'} này. Thử thiết kế input đi được tới dòng ${esc(d.line)} trước.`;
    if (d.kind === 'div') {
      const den = p ? code(p.rhs) : 'số chia';
      return st === 'zero'
        ? `Đã có test làm ${den} bằng ${code('0')}. Ở test đó chương trình xử lý ra sao — có đúng ý đề không?`
        : `Đề có cho phép ${den} bằng ${code('0')} không? Nếu có, thử thiết kế input như vậy; nếu không, ghi lại lý do.`;
    }
    const target = p ? `${code(p.lhs)} bằng ${code(p.rhs)}` : `hai vế của ${code(d.expr)} bằng nhau`;
    if (st === 'eq') return `Đã có test làm ${target}. Nếu đề có biên tương ứng, thử cả lệch 1 về mỗi phía.`;
    if (st === 'near') return `Test mới chỉ làm hai vế lệch nhau 1. Thử thiết kế input làm ${target}.`;
    return `Thử thiết kế input làm ${target}, rồi lệch 1 về mỗi phía.`;
  }

  function render(ctx) {
    const slot = Tram.slot('boundary');
    if (!slot) return;
    if (!Tram.supports('boundary')) {
      slot.innerHTML = '<p class="muted">Chưa hỗ trợ cho Python: độ phủ biên đo bằng cách cài bộ đếm vào từng phép so sánh của code C++.</p>';
      return;
    }
    const B = (ctx.result || {}).boundary;
    if (!B || typeof B !== 'object') { slot.innerHTML = ''; return; }   // lỗi biên dịch… → thẻ tự ẩn

    const caption = '<p class="f-boundary-caption small"><strong>Biên trong code bạn viết, không phải mọi biên của đề — 100% không có nghĩa là đúng.</strong> ' +
      'Mỗi điểm là một phép so sánh hoặc phép chia trong code; "chạm biên" nghĩa là có test làm hai vế bằng nhau (hoặc số chia bằng 0).</p>';
    const details = Array.isArray(B.details) ? B.details.filter((d) => d && Number.isInteger(d.line)) : null;
    const points = Number(B.points) || 0;

    if (!points && !(details && details.length)) {
      slot.innerHTML = `<div class="f-boundary">${caption}<p>${esc(B.note || 'Code không có phép so sánh hay phép chia nào đo được (hoặc bộ đo không chạy được ở lượt này).')}</p></div>`;
      return;
    }

    const counts = { eq: 0, near: 0, never: 0, unreached: 0 };
    const groups = new Map();
    (details || []).forEach((d) => {
      const st = statusOf(d);
      counts[st === 'zero' ? 'eq' : st === 'nonzero' ? 'never' : st]++;
      if (!groups.has(d.line)) groups.set(d.line, []);
      groups.get(d.line).push({ d, st });
    });

    const pct = fmtPct(B.percent_after);
    const nearPct = fmtPct(B.near_percent);
    const evaluated = Number(B.evaluated) || 0;
    const hit = B.eq_hit_after != null ? Number(B.eq_hit_after) : null;
    const meter = B.percent_after != null
      ? `<span class="f-boundary-meter" aria-hidden="true"><span style="width:${Math.max(0, Math.min(100, Number(B.percent_after)))}%"></span></span>` : '';
    const summary = `<div class="f-boundary-summary">` +
      `<p class="f-boundary-big">${meter}<span><strong>${pct || '—'}</strong> điểm biên đã chạm` +
      (hit != null && evaluated ? ` <span class="muted">(${esc(hit)}/${esc(evaluated)} điểm chạy tới)</span>` : '') + '</span></p>' +
      (nearPct ? `<p class="small">Phép so sánh từng có hai vế lệch đúng 1: <strong>${nearPct}</strong></p>` : '') +
      (details ? `<p class="small f-boundary-counts">` +
        `<span>${STATUS.eq.mark} ${counts.eq} đã chạm</span><span>${STATUS.near.mark} ${counts.near} chỉ lệch 1</span>` +
        `<span>${STATUS.never.mark} ${counts.never} chưa chạm</span><span>${STATUS.unreached.mark} ${counts.unreached} chưa chạy tới</span></p>` : '') +
      '</div>';

    let list = '';
    if (details && details.length) {
      const lines = String(ctx.source || '').replace(/\r\n?/g, '\n').split('\n');
      const items = [...groups.keys()].sort((a, b) => a - b).map((line) => {
        const src = String(lines[line - 1] || '').trim();
        const pts = groups.get(line).map(({ d, st }) => {
          const S = STATUS[st];
          return `<li class="f-boundary-pt ${S.cls}"><span class="f-boundary-mark" aria-hidden="true">${S.mark}</span>` +
            `<div><p><span class="f-boundary-status">${esc(S.label)}</span> · ${code(d.expr || '?')}` +
            `${d.col ? ` <span class="muted small">(cột ${esc(d.col)})</span>` : ''}</p>` +
            `<p class="f-boundary-prompt">${prompt(d, st)}</p></div></li>`;
        }).join('');
        return `<li class="f-boundary-line"><p class="f-boundary-lhead"><strong>Dòng ${esc(line)}</strong>` +
          (src ? ` <code class="f-boundary-src">${esc(src.length > 120 ? src.slice(0, 117) + '…' : src)}</code>` : '') + '</p>' +
          `<ul class="f-boundary-pts">${pts}</ul></li>`;
      }).join('');
      const more = points > details.length ? `<p class="small muted">Hiện ${esc(details.length)}/${esc(points)} điểm đầu tiên theo thứ tự trong code.</p>` : '';
      list = `<h4 class="f-boundary-h">Câu hỏi thiết kế test theo từng dòng</h4><ul class="f-boundary-lines">${items}</ul>${more}`;
    } else {
      list = '<p class="small muted">Lượt chấm này không kèm danh sách từng điểm biên — chỉ có số tổng hợp ở trên.</p>';
    }
    slot.innerHTML = `<div class="f-boundary">${summary}${caption}${list}</div>`;
  }

  Tram.register('boundary', {
    onResult(ctx) { render(ctx); },
    onReset() { const s = Tram.slot('boundary'); if (s) s.innerHTML = ''; }
  });
})();
