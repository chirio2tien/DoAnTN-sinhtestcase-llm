/* Tính năng 'heatmap' — bản đồ nghi ngờ trên code đã chấm (chỉ đọc).
   Nguồn dữ liệu (result): localization (Ochiai: ranking_full, spectrum ef/ep, tie_size, tied_lines, sanitizer),
   tle_profile (hot_lines đo trên input đã thu nhỏ), coverage_llvm.branches (số lần điều kiện đúng/sai).
   Không bao giờ gọi một dòng là "dòng lỗi": khi nhiều dòng đồng hạng, hiện cả nhóm. Màu luôn đi kèm chữ. */
(function () {
  'use strict';

  const esc = (s) => Tram.escapeHtml(String(s ?? ''));
  const escA = (s) => Tram.escapeAttr(String(s ?? ''));
  const MAX_NOTES = 12;          // số dòng có chú thích Ochiai tối đa (dòng điểm thấp hơn chỉ tô nền)
  const MAX_HOT = 5;

  let slot = null;
  let bound = false;
  let showTrivial = false;
  let lastCtx = null;

  /* ---------- tiện ích ---------- */

  function fmtInt(n) {
    return Number(n || 0).toLocaleString('vi-VN');
  }

  // "97 triệu", "12,5 nghìn", "1,1 tỉ" — đọc nhanh; số đầy đủ đi kèm trong ngoặc khi rút gọn
  function fmtCompact(n) {
    n = Number(n) || 0;
    const units = [[1e9, 'tỉ'], [1e6, 'triệu'], [1e3, 'nghìn']];
    for (const [v, name] of units) {
      if (n >= v) {
        const x = n / v;
        const s = x >= 100 ? Math.round(x).toString() : x.toFixed(1).replace(/\.0$/, '').replace('.', ',');
        return `${s} ${name}`;
      }
    }
    return fmtInt(n);
  }

  function fmtScore(s) {
    return (Number(s) || 0).toFixed(2).replace('.', ',');
  }

  // Dòng "tầm thường": chạy trong mọi test nên luôn đồng hạng, nhưng gần như không bao giờ là chỗ cần đọc kỹ
  const TRIVIAL = [
    /^$/,
    /^[{}();\s]*$/,
    /^#/,
    /^using\s+namespace\b/,
    /^return\s+0\s*;\s*}?$/,
    /^(?:int|signed|void)\s+main\s*\([^)]*\)\s*\{?$/,
    /^(?:std::)?ios(?:_base)?::sync_with_stdio\s*\(/,
    /^(?:std::)?c(?:in|out)\.tie\s*\(/,
    /^(?:(?:const|static|unsigned|signed|long|short|int|char|bool|double|float|size_t|(?:std::)?string|(?:std::)?vector<[^;=()]*>)\s+)+[A-Za-z_]\w*(?:\s*\[[^\]]*\])*(?:\s*,\s*[A-Za-z_]\w*(?:\s*\[[^\]]*\])*)*\s*;$/
  ];
  function isTrivial(code) {
    const t = String(code || '').replace(/\/\/.*$/, '').trim();
    return TRIVIAL.some((re) => re.test(t));
  }

  function changed() {
    return Tram.codeChangedSinceRun();
  }

  /* ---------- gom dữ liệu theo dòng ---------- */

  function collect(result, lines) {
    const L = result.localization || null;
    const n = lines.length;
    const valid = (x) => Number.isInteger(x) && x >= 1 && x <= n;
    const info = new Map();
    const at = (line) => {
      if (!info.has(line)) info.set(line, { line, notes: [], branches: [] });
      return info.get(line);
    };

    const model = { L, sbfl: false, maxScore: 0, tie: [], tieTrivial: [], tieScore: 0, failed: 0, passed: 0,
      sanitizer: null, tle: null, hot: [], maxHits: 0, branches: 0, info, hiddenScored: 0 };

    // Ochiai
    if (L && Array.isArray(L.ranking_full) && L.ranking_full.length) {
      const spec = new Map((L.spectrum || []).map((r) => [r[0], { ef: r[1], ep: r[2] }]));
      model.failed = Number(L.failed_total) || 0;
      model.passed = Number(L.passed_total) || 0;
      model.maxScore = Math.max(0, ...L.ranking_full.map((r) => Number(r[1]) || 0));
      model.sbfl = model.maxScore > 0;
      if (model.sbfl) {
        const tied = new Set((L.tie_size > 1 ? L.tied_lines || [] : []).filter(valid));
        model.tieScore = model.maxScore;
        let noted = 0;
        L.ranking_full.forEach(([line, score]) => {
          score = Number(score) || 0;
          if (!valid(line) || score <= 0) return;
          const trivial = isTrivial(lines[line - 1]);
          if (tied.has(line)) (trivial ? model.tieTrivial : model.tie).push(line);
          const rec = at(line);
          rec.trivial = trivial;
          rec.score = score;
          rec.spec = spec.get(line) || null;
          rec.tied = tied.has(line);
          rec.top = score === model.maxScore;
          if (trivial && !showTrivial) { if (rec.tied) rec.hiddenTie = true; model.hiddenScored++; return; }
          if (noted < MAX_NOTES) { rec.sbflNote = true; noted++; }
        });
      }
    }

    // Sanitizer: dòng dừng + các khung gọi
    // Cổng đoán trước còn đóng: chỗ sanitizer dừng và dòng nóng TLE là đáp án của câu đố → chưa vẽ
    const gated = !Tram.state.revealed;
    model.gated = gated;
    const san = gated ? null : ((L && L.sanitizer) || ((result.bugs || [])[0] || {}).sanitizer || null);
    if (san) {
      model.sanitizer = san;
      const frames = Array.isArray(san.frames) ? san.frames : [];
      if (valid(san.line)) at(san.line).crash = true;
      frames.forEach((f, i) => {
        if (!valid(f.line)) return;
        const rec = at(f.line);
        (rec.frames = rec.frames || []).push({ idx: i + 1, func: f.func || '?', col: f.col });
      });
    }

    // TLE: các dòng chạy nhiều nhất, thang log
    const T = gated ? null : result.tle_profile;
    if (T && Array.isArray(T.hot_lines) && T.hot_lines.length) {
      model.tle = T;
      model.hot = T.hot_lines.filter((h) => valid(h.line) && h.hits > 0).slice(0, MAX_HOT);
      model.maxHits = Math.max(1, ...model.hot.map((h) => h.hits));
      model.hot.forEach((h) => {
        const rec = at(h.line);
        rec.hits = h.hits;
        rec.hotRank = 1 + model.hot.filter((o) => o.hits > h.hits).length;   // cùng số lần → cùng hạng
      });
    }

    // Nhánh (T/F) từ llvm-cov
    const br = (result.coverage_llvm && Array.isArray(result.coverage_llvm.branches)) ? result.coverage_llvm.branches : [];
    br.forEach((b) => {
      if (!valid(b.line)) return;
      at(b.line).branches.push(b);
      model.branches++;
    });
    return model;
  }

  /* ---------- vẽ ---------- */

  function heatLevel(rec, model) {
    if (rec.score > 0 && model.maxScore > 0 && !(rec.trivial && !showTrivial)) return rec.score / model.maxScore;
    return 0;
  }

  function hotLevel(rec, model) {
    if (!rec.hits) return 0;
    return Math.log10(rec.hits + 1) / Math.log10(model.maxHits + 1);
  }

  function branchChips(list) {
    const multi = list.length > 1;
    return list.map((b) => {
      const t = Number(b.true_count) || 0;
      const f = Number(b.false_count) || 0;
      const where = multi && b.col ? `<span class="f-heatmap-col">cột ${esc(b.col)}</span>` : '';
      const chip = (letter, cnt, word) =>
        `<span class="f-heatmap-br${cnt === 0 ? ' is-zero' : ''}" title="Điều kiện ${word} ${fmtInt(cnt)} lần">` +
        `<b>${letter}</b> ${cnt === 0 ? '0 lần — chưa test nào' : `${esc(fmtCompact(cnt))} lần`}</span>`;
      return `<span class="f-heatmap-brgroup">${where}${chip('T', t, 'đúng')}${chip('F', f, 'sai')}</span>`;
    }).join('');
  }

  function noteHtml(rec, model, lines) {
    const parts = [];
    if (rec.crash) {
      const san = model.sanitizer;
      parts.push(`<span class="badge badge-danger">✖ Chương trình dừng ở đây${san.col ? ` (cột ${esc(san.col)})` : ''}</span>`);
    }
    if (rec.frames) {
      rec.frames.forEach((fr) => {
        if (fr.idx === 1 && rec.crash) return;
        parts.push(`<span class="badge">Khung gọi ${esc(fr.idx)}: <code>${esc(shortFunc(fr.func))}</code></span>`);
      });
    }
    if (rec.sbflNote) {
      if (rec.tied) parts.push(`<span class="badge badge-warning">${Tram.term('đồng hạng', 'đồng hạng')} ×${esc(model.L.tie_size)}</span>`);
      else if (rec.top) parts.push('<span class="badge badge-warning">điểm cao nhất</span>');
      parts.push(`<span class="badge">Ochiai ${esc(fmtScore(rec.score))}</span>`);
      if (rec.spec) {
        parts.push(`<span class="f-heatmap-spec">sai ${esc(rec.spec.ef)}/${esc(model.failed)} · đúng ${esc(rec.spec.ep)}/${esc(model.passed)}</span>`);
      }
    }
    if (rec.hits) {
      const pct = Math.max(4, Math.round(hotLevel(rec, model) * 100));
      parts.push(`<span class="badge badge-warning">${rec.hotRank === 1 ? 'chạy nhiều nhất' : `nóng thứ ${esc(rec.hotRank)}`}</span>` +
        `<span class="f-heatmap-hits"><span class="f-heatmap-meter" aria-hidden="true"><span style="width:${pct}%"></span></span>` +
        `${esc(fmtCompact(rec.hits))} lần${rec.hits >= 1000 ? ` <span class="muted">(${esc(fmtInt(rec.hits))})</span>` : ''}</span>`);
    }
    if (rec.branches.length) parts.push(`<span class="f-heatmap-brs"><span class="f-heatmap-brlabel">Nhánh:</span>${branchChips(rec.branches)}</span>`);

    const code = String(lines[rec.line - 1] || '').trim();
    const q = `Dòng ${rec.line}${code ? ` \`${code.slice(0, 80)}\`` : ''} chạy thế nào với input phản ví dụ, và giá trị ở đó có như mình nghĩ không?`;
    const dis = changed();
    const focus = rec.crash || rec.frames || rec.sbflNote || rec.hits;   // dòng chỉ có chip nhánh: không cần nút
    const actions = !focus ? '' : `<span class="f-heatmap-acts">` +
      `<button type="button" class="btn btn-ghost btn-sm" data-f-heatmap-ask="${escA(q)}">Hỏi về dòng ${esc(rec.line)}</button>` +
      `<button type="button" class="btn btn-ghost btn-sm" data-f-heatmap-open="${escA(rec.line)}"${dis ? ' aria-disabled="true"' : ''} ` +
      `title="${dis ? 'Code trong editor đã sửa sau lần chấm — nộp lại để mở đúng dòng' : `Chọn dòng ${escA(rec.line)} trong editor`}">Mở trong editor</button></span>`;
    return `<div class="f-heatmap-note" id="f-heatmap-note-${esc(rec.line)}"><span class="visually-hidden">Chú thích dòng ${esc(rec.line)}: </span>` +
      `<span class="f-heatmap-badges">${parts.join('')}</span>${actions}</div>`;
  }

  function shortFunc(f) {
    const s = String(f || '');
    const i = s.indexOf('(');
    return i > 0 ? s.slice(0, i) + '(…)' : s;
  }

  function hasNote(rec) {
    return !!(rec && (rec.crash || rec.frames || rec.sbflNote || rec.hits || rec.branches.length));
  }

  function lineButtons(nums) {
    return nums.map((n) => `<button type="button" class="f-heatmap-goto" data-f-heatmap-goto="${escA(n)}">dòng ${esc(n)}</button>`).join(', ');
  }

  function summaryHtml(model, lines, result) {
    const out = [];
    const L = model.L;
    if (model.sanitizer) {
      const s = model.sanitizer;
      const frames = (s.frames || []).filter((f) => f && f.line);
      out.push(`<div class="callout callout-danger f-heatmap-sum"><p><strong>${esc(toolName(s.tool))} dừng chương trình:</strong> ` +
        `${Tram.term(s.kind || 'ASan', s.kind || 'lỗi khi chạy')}${s.line ? ` ở ${lineButtons([s.line])}${s.col ? `, cột ${esc(s.col)}` : ''}` : ''}. ` +
        'Đây là chỗ chương trình truy cập sai, chưa chắc là chỗ tạo ra giá trị sai — hãy lần theo các khung gọi.</p>' +
        (frames.length ? `<ol class="f-heatmap-frames">${frames.map((f) =>
          `<li><code>${esc(shortFunc(f.func))}</code> — ${lineButtons([f.line])}</li>`).join('')}</ol>` : '') + '</div>');
    }
    if (model.sbfl) {
      const tieN = Number(L.tie_size) || 0;
      let txt = `Xếp hạng ${Tram.term('Ochiai', 'Ochiai')} từ ${esc(model.failed)} test sai và ${esc(model.passed)} test đúng: ` +
        'dòng chạy trong nhiều test sai mà ít test đúng thì điểm cao.';
      if (tieN > 1) {
        const shown = model.tie;
        const hid = model.tieTrivial;
        txt += ` <strong>${esc(tieN)} dòng ${Tram.term('đồng hạng', 'đồng hạng')}</strong> (cùng điểm ${esc(fmtScore(model.tieScore))}) — ` +
          'các test hiện có chưa đủ để tách riêng một dòng, nên đừng coi dòng nào trong nhóm là "dòng lỗi". ' +
          (shown.length ? `Đọc lại: ${lineButtons(shown)}.` : '') +
          (hid.length ? ` ${esc(hid.length)} dòng tầm thường cùng nhóm (${esc(hid.join(', '))}) ${showTrivial ? 'đang được hiện' : 'đang ẩn'}.` : '');
      } else {
        const top = L.ranking_full[0];
        txt += ` Điểm cao nhất: ${lineButtons([top[0]])} — chỗ nên đọc trước, không phải kết luận chắc chắn.`;
      }
      out.push(`<div class="callout callout-info f-heatmap-sum"><p>${txt}</p></div>`);
    } else if (L && L.method === 'sanitizer' && !model.failed && !model.gated) {
      out.push('<p class="small muted">Chưa xếp hạng Ochiai được: lần crash không cho ra test sai chạy xong để so sánh — dựa vào báo cáo sanitizer ở trên.</p>');
    }
    if (model.tle) {
      const T = model.tle;
      const top = model.hot[0];
      const trunc = Tram.truncated('tle_profile.input');
      out.push(`<div class="callout callout-warning f-heatmap-sum"><p><strong>Dòng chạy nhiều nhất:</strong> ` +
        (top ? `${lineButtons([top.line])} — ${esc(fmtCompact(top.hits))} lần` : '') +
        `, đo trên <strong>input đã thu nhỏ còn ${esc(fmtInt(T.input_chars))} ký tự</strong>` +
        (T.original_chars ? ` (input gây quá thời gian dài ${esc(fmtInt(T.original_chars))} ký tự)` : '') +
        '. Với input đầy đủ, số lần còn lớn hơn nhiều. Thanh bên cạnh dùng thang log.</p>' +
        (trunc ? `<p class="small"><a href="${escA(Tram.fullUrl('tle_profile.input'))}" download>Tải input đã thu nhỏ (${esc(fmtInt(trunc))} ký tự)</a></p>` : '') +
        '</div>');
    }
    if (!model.sbfl && !model.sanitizer && !model.tle) {
      const kind = ((result.bugs || [])[0] || {}).kind;
      const why = kind === 'no_expected'
        ? 'Chưa có kết quả đúng để so nên chưa biết test nào sai — chưa xếp hạng dòng nghi ngờ.'
        : (result.bugs || []).length ? 'Lượt chấm này không có dữ liệu xếp hạng dòng nghi ngờ.'
          : 'Không có test sai nên không có dòng nghi ngờ.';
      out.push(`<p>${esc(why)}${model.branches ? ' Chip T/F cho biết mỗi điều kiện đã đúng/sai bao nhiêu lần qua toàn bộ test — nhánh "0 lần" là chỗ chưa test nào đi vào.' : ''}</p>`);
    }
    return out.join('');
  }

  function toolName(t) {
    return t === 'ubsan' ? 'UBSan' : t === 'asan' ? 'ASan' : 'Sanitizer';
  }

  function legendHtml(model) {
    const items = [];
    if (model.sbfl) items.push('<li><span class="f-heatmap-key f-heatmap-key-heat" aria-hidden="true"></span>Nền đỏ đậm và vạch trái dày = điểm Ochiai cao (so với điểm cao nhất).</li>',
      '<li><span class="f-heatmap-spec">sai a/b · đúng c/d</span>: dòng chạy trong a trên b test sai và c trên d test đúng.</li>');
    if (model.tle) items.push('<li><span class="f-heatmap-key f-heatmap-key-hot" aria-hidden="true"></span>Nền vàng = dòng chạy nhiều (thang log).</li>');
    if (model.sanitizer) items.push('<li><span class="f-heatmap-key f-heatmap-key-crash" aria-hidden="true"></span>Vạch đỏ liền = nơi sanitizer dừng chương trình.</li>');
    if (model.branches) items.push('<li><b>T</b>/<b>F</b>: số lần điều kiện ở dòng đó đúng/sai qua mọi test.</li>');
    return items.length ? `<ul class="f-heatmap-legend small">${items.join('')}</ul>` : '';
  }

  function codeHtml(model, lines) {
    let html = '';
    lines.forEach((text, i) => {
      const n = i + 1;
      const rec = model.info.get(n);
      const cls = ['f-heatmap-line'];
      let style = '';
      if (rec) {
        const h = heatLevel(rec, model);
        const hot = hotLevel(rec, model);
        if (h > 0) { cls.push('is-heat'); style += `--s:${h.toFixed(3)};`; }
        if (hot > 0) { cls.push('is-hot'); style += `--h:${hot.toFixed(3)};`; }
        if (rec.crash) cls.push('is-crash');
        else if (rec.frames) cls.push('is-frame');
        if (rec.tied && rec.sbflNote) cls.push('is-tie');
      }
      html += `<div class="${cls.join(' ')}" data-line="${n}" id="f-heatmap-l${n}" tabindex="-1"${style ? ` style="${style}"` : ''}>` +
        `<span class="f-heatmap-ln">${n}</span><code class="f-heatmap-src">${esc(text) || ' '}</code></div>`;
      if (hasNote(rec)) html += noteHtml(rec, model, lines);
    });
    return html;
  }

  function render(ctx) {
    slot = Tram.slot('heatmap');
    if (!slot) return;
    bind();
    lastCtx = ctx;
    const result = ctx.result || {};
    if (!Tram.supports('heatmap')) {
      slot.innerHTML = '<p class="muted">Chưa hỗ trợ cho Python: bản đồ nghi ngờ cần đo độ phủ từng dòng của chương trình C++.</p>';
      return;
    }
    const source = String(ctx.source ?? (Tram.state.lastRun && Tram.state.lastRun.source) ?? '').replace(/\r\n?/g, '\n');
    const lines = source.split('\n');
    if (lines.length && lines[lines.length - 1] === '') lines.pop();
    const model = collect(result, lines);
    if (model.gated && !model.sbfl && !model.branches) {
      slot.innerHTML = '<p class="muted">Bản đồ sẽ hiện chỗ chương trình dừng hoặc chạy chậm sau khi bạn trả lời (hoặc bỏ qua) phần đoán ở thẻ Phản ví dụ.</p>';
      return;
    }
    if (!model.sbfl && !model.sanitizer && !model.tle && !model.branches) {
      slot.innerHTML = '';   // không có dữ liệu (lỗi biên dịch, chưa đo được độ phủ…) → thẻ tự ẩn
      return;
    }
    const toggle = (model.tieTrivial.length || model.hiddenScored)
      ? `<label class="check f-heatmap-toggle"><input type="checkbox" data-f-heatmap-trivial${showTrivial ? ' checked' : ''}> <span>Hiện cả dòng tầm thường (ngoặc, khai báo, <code>return 0</code>…)</span></label>`
      : '';
    slot.innerHTML = `<div class="f-heatmap">` +
      summaryHtml(model, lines, result) +
      `<p class="f-heatmap-changed callout callout-warning small" id="f-heatmap-changed"${changed() ? '' : ' hidden'}>` +
      'Code trong editor đã sửa sau lần chấm này — bản đồ vẫn là của code cũ; nút "Mở trong editor" tạm tắt. Nộp lại để cập nhật.</p>' +
      `<div class="f-heatmap-tools">${legendHtml(model)}${toggle}</div>` +
      `<div class="f-heatmap-scroll" role="region" aria-label="Code đã chấm, kèm chú thích từng dòng" tabindex="0">` +
      `<div class="f-heatmap-code">${codeHtml(model, lines)}</div></div></div>`;

    // cuộn khung code tới dòng đáng chú ý đầu tiên (không cuộn trang)
    const first = model.sanitizer && model.sanitizer.line ? model.sanitizer.line
      : model.sbfl ? (model.tie[0] || (model.L.ranking_full[0] || [])[0]) : model.hot.length ? model.hot[0].line : 0;
    if (first) scrollToLine(first, false);
  }

  function scrollToLine(n, focus) {
    const box = slot && slot.querySelector('.f-heatmap-scroll');
    const row = slot && slot.querySelector(`#f-heatmap-l${CSS.escape(String(n))}`);
    if (!box || !row) return;
    const top = row.offsetTop - box.clientHeight / 3;
    box.scrollTop = Math.max(0, top);
    if (focus) {
      row.classList.add('is-target');
      setTimeout(() => row.classList.remove('is-target'), 1600);
      row.focus({ preventScroll: true });
      const r = box.getBoundingClientRect();
      if (r.top < 0 || r.bottom > window.innerHeight) box.scrollIntoView({ block: 'nearest' });
    }
  }

  function syncChanged() {
    if (!slot) return;
    const dis = changed();
    const note = slot.querySelector('#f-heatmap-changed');
    if (note) note.hidden = !dis;
    slot.querySelectorAll('[data-f-heatmap-open]').forEach((b) => {
      if (dis) b.setAttribute('aria-disabled', 'true'); else b.removeAttribute('aria-disabled');
      b.title = dis ? 'Code trong editor đã sửa sau lần chấm — nộp lại để mở đúng dòng' : `Chọn dòng ${b.dataset.fHeatmapOpen} trong editor`;
    });
  }

  function bind() {
    if (bound || !slot) return;
    bound = true;
    slot.addEventListener('click', (e) => {
      const t = e.target;
      const go = t.closest('[data-f-heatmap-goto]');
      if (go) { scrollToLine(Number(go.dataset.fHeatmapGoto), true); return; }
      const ask = t.closest('[data-f-heatmap-ask]');
      if (ask) {
        Tram.ask(ask.dataset.fHeatmapAsk);
        const learn = document.getElementById('card-learn');
        if (learn) learn.scrollIntoView({ block: 'start' });
        Tram.announce('Đã gửi câu hỏi ở thẻ Hiểu lỗi.');
        return;
      }
      const open = t.closest('[data-f-heatmap-open]');
      if (open) {
        const n = Number(open.dataset.fHeatmapOpen);
        if (open.getAttribute('aria-disabled') === 'true' || !Tram.selectEditorLine(n)) {
          syncChanged();
          Tram.announce(`Code trong editor đã khác lần chấm nên không mở được dòng ${n}. Hãy nộp lại để cập nhật.`);
        }
      }
    });
    slot.addEventListener('change', (e) => {
      if (!e.target.matches('[data-f-heatmap-trivial]')) return;
      showTrivial = e.target.checked;
      if (lastCtx) render(lastCtx);
      const box = slot.querySelector('[data-f-heatmap-trivial]');
      if (box) box.focus();
      Tram.announce(showTrivial ? 'Đã hiện cả dòng tầm thường.' : 'Đã ẩn dòng tầm thường.');
    });
  }

  Tram.on('code-change', syncChanged);

  Tram.register('heatmap', {
    onResult(ctx) { render(ctx); },
    onReveal() { if (lastCtx) render(lastCtx); },
    onReset() { lastCtx = null; if (slot) slot.innerHTML = ''; }
  });
})();
