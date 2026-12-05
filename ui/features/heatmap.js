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
        // dòng đứng đầu sau khi máy chủ phá hòa (theo nhánh); điểm Ochiai bằng nhau không đủ để gắn "cao nhất"
        const first = (L.ranking_full[0] || [])[0];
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
          rec.top = !(L.tie_size > 1) && line === first;
          if (trivial && !showTrivial) { if (rec.tied) rec.hiddenTie = true; model.hiddenScored++; return; }
          if (noted < MAX_NOTES) { rec.sbflNote = true; noted++; }
        });
      }
    }

    // Mọi test đều sai (✓ 0): điểm Ochiai mọi dòng chạy qua bằng nhau, tô cả chương trình chỉ gây rối. Bỏ tô theo
    // Ochiai; chỉ tô các dòng in mà số lần chạy khớp số giá trị in thừa (localization.output_check)
    const oc = L && L.output_check;
    // ✓ 0: luôn thay xếp hạng; đồng hạng lớn (L.flat) mà output chỉ ra được dòng: thay bằng các dòng đó
    model.noPass = model.sbfl && !!oc && (!model.passed || (!!L.flat && ((oc.suspects || []).length + (oc.value_suspects || []).length) > 0));
    if (model.noPass) {
      info.forEach((rec) => { rec.sbflNote = false; rec.score = 0; rec.tied = false; });
      [...(oc.suspects || []).map((x) => [x, 'extra']), ...(oc.value_suspects || []).map((x) => [x, 'value'])]
        .filter(([x]) => valid(x.line)).forEach(([x, kind]) => {
        const rec = at(x.line);
        rec.outSuspect = kind;
        rec.outBranch = x.branch || '';
        rec.score = model.maxScore;
      });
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
        `<span class="f-heatmap-br${cnt === 0 ? ' is-zero' : ''}" title="Điều kiện ${word} ${fmtInt(cnt)} lần${cnt === 0 ? ' — chưa test nào' : ''}">` +
        `<b>${letter}</b> ${esc(fmtCompact(cnt))}</span>`;
      return `<span class="f-heatmap-brgroup">${where}${chip('thỏa', t, 'thỏa')}${chip('không thỏa', f, 'không thỏa')}</span>`;
    }).join('');
  }

  function noteHtml(rec, model, lines) {
    const parts = [];
    if (rec.crash) {
      const san = model.sanitizer;
      parts.push(`<span class="badge badge-danger">✖ Dừng ở đây${san.col ? ` (cột ${esc(san.col)})` : ''}</span>`);
    }
    if (rec.frames) {
      rec.frames.forEach((fr) => {
        if (fr.idx === 1 && rec.crash) return;
        parts.push(`<span class="badge">#${esc(fr.idx)} <code>${esc(shortFunc(fr.func))}</code></span>`);
      });
    }
    if (rec.outSuspect) {
      const when = rec.outBranch ? ` khi điều kiện ${esc(rec.outBranch)}` : '';
      parts.push(rec.outSuspect === 'value'
        ? `<span class="badge badge-warning" title="Ở các test sai, số giá trị in sai bằng số lần chạy${when}">giá trị sai${when}</span>`
        : `<span class="badge badge-warning" title="Ở các test sai, số giá trị in thừa bằng số lần chạy${when}">khớp phần in thừa${when}</span>`);
    }
    if (rec.sbflNote) {
      if (rec.tied) parts.push(`<span class="badge badge-warning">${Tram.term('đồng hạng', 'đồng hạng')} ×${esc(model.L.tie_size)}</span>`);
      else if (rec.top) parts.push('<span class="badge badge-warning">cao nhất</span>');
      parts.push(`<span class="badge" title="Điểm nghi ngờ (Ochiai), từ 0 tới 1">${esc(fmtScore(rec.score))}</span>`);
      if (rec.spec) {  // bằng lời thay cho "✗ a/b · ✓ c/d" (báo cáo 05/12/2026, P8)
        parts.push(`<span class="f-heatmap-spec">chạy qua dòng này: ${esc(rec.spec.ef)}/${esc(model.failed)} test sai, ${esc(rec.spec.ep)}/${esc(model.passed)} test đúng</span>`);
      }
    }
    if (rec.hits) {
      const pct = Math.max(4, Math.round(hotLevel(rec, model) * 100));
      parts.push(`<span class="badge badge-warning">${rec.hotRank === 1 ? 'nhiều nhất' : `thứ ${esc(rec.hotRank)}`}</span>` +
        `<span class="f-heatmap-hits"><span class="f-heatmap-meter" aria-hidden="true"><span style="width:${pct}%"></span></span>` +
        `${esc(fmtCompact(rec.hits))} lần${rec.hits >= 1000 ? ` <span class="muted">(${esc(fmtInt(rec.hits))})</span>` : ''}</span>`);
    }
    if (rec.branches.length) parts.push(`<span class="f-heatmap-brs">${branchChips(rec.branches)}</span>`);

    const code = String(lines[rec.line - 1] || '').trim();
    const q = `Dòng ${rec.line}${code ? ` \`${code.slice(0, 80)}\`` : ''} chạy thế nào với input phản ví dụ, và giá trị ở đó có như mình nghĩ không?`;
    const dis = changed();
    const focus = rec.crash || rec.frames || rec.sbflNote || rec.outSuspect || rec.hits; // dòng chỉ có chip nhánh: không nút
    const actions = !focus ? '' : `<span class="f-heatmap-acts">` +
      `<button type="button" class="btn btn-ghost btn-sm" data-f-heatmap-ask="${escA(q)}" aria-label="Hỏi về dòng ${escA(rec.line)}">Hỏi</button>` +
      `<button type="button" class="btn btn-ghost btn-sm" data-f-heatmap-watch="${escA(rec.line)}" aria-label="Xem giá trị biến ở dòng ${escA(rec.line)}" ` +
      `title="Chạy code trên input của bạn và ghi giá trị biến mỗi lần tới dòng ${escA(rec.line)}">Xem giá trị</button>` +
      `<button type="button" class="btn btn-ghost btn-sm" data-f-heatmap-open="${escA(rec.line)}"${dis ? ' aria-disabled="true"' : ''} ` +
      `aria-label="Mở dòng ${escA(rec.line)} trong editor" title="${dis ? 'Đã sửa sau lượt chấm — nộp lại để mở đúng dòng' : `Chọn dòng ${escA(rec.line)} trong editor`}">Mở</button></span>`;
    return `<div class="f-heatmap-note" id="f-heatmap-note-${esc(rec.line)}"><span class="visually-hidden">Chú thích dòng ${esc(rec.line)}: </span>` +
      `<span class="f-heatmap-badges">${parts.join('')}</span>${actions}</div>`;
  }

  function shortFunc(f) {
    const s = String(f || '');
    const i = s.indexOf('(');
    return i > 0 ? s.slice(0, i) + '(…)' : s;
  }

  function hasNote(rec) {
    return !!(rec && (rec.crash || rec.frames || rec.sbflNote || rec.outSuspect || rec.hits || rec.branches.length));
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
      out.push(`<div class="f-heatmap-sum is-crash"><p><strong>${esc(toolName(s.tool))}:</strong> ` +
        `${Tram.term(s.kind || 'ASan', s.kind || 'lỗi khi chạy')}${s.line ? ` ở ${lineButtons([s.line])}${s.col ? `, cột ${esc(s.col)}` : ''}` : ''} ` +
        '<span class="muted">(chỗ dừng, chưa chắc là chỗ gây lỗi)</span></p>' +
        (frames.length ? `<ol class="f-heatmap-frames">${frames.map((f) =>
          `<li><code>${esc(shortFunc(f.func))}</code> — ${lineButtons([f.line])}</li>`).join('')}</ol>` : '') + '</div>');
    }
    if (model.noPass) out.push(noPassHtml(model, L.output_check));
    if (model.sbfl && !model.noPass) {
      const tieN = Number(L.tie_size) || 0;
      // công thức Ochiai nằm trong ô giải thích của nút ⓘ (glossary sbfl), không nằm trên dòng chữ
      let txt = `<span class="muted">${esc(model.failed)} test sai, ${esc(model.passed)} test đúng ${Tram.term('Ochiai', 'ⓘ')}</span> `;
      if (tieN > 1) {
        const shown = model.tie;
        const hid = model.tieTrivial;
        txt += `<strong>${esc(tieN)} dòng ${Tram.term('đồng hạng', 'đồng hạng')}</strong>, chưa tách được dòng lỗi` +
          (shown.length ? `: ${lineButtons(shown)}` : '') +
          (hid.length ? ` <span class="muted">(+${esc(hid.length)} dòng ít nghi ngờ${showTrivial ? '' : ', đang ẩn'})</span>` : '');
      } else {
        const top = L.ranking_full[0];
        txt += `Nghi ngờ nhất: ${lineButtons([top[0]])} <span class="muted">(chưa chắc chắn)</span>`;
      }
      out.push(`<div class="f-heatmap-sum"><p>${txt}</p></div>`);
    }
    if (model.tle) {
      const T = model.tle;
      const top = model.hot[0];
      const trunc = Tram.truncated('tle_profile.input');
      out.push(`<div class="f-heatmap-sum"><p><strong>Chạy nhiều nhất:</strong> ` +
        (top ? `${lineButtons([top.line])} — ${esc(fmtCompact(top.hits))} lần` : '') +
        ` <span class="muted" title="${T.original_chars ? `Input gây quá thời gian dài ${escA(fmtInt(T.original_chars))} ký tự; ` : ''}với input đầy đủ số lần còn lớn hơn">(input thu nhỏ, ${esc(fmtInt(T.input_chars))} ký tự)</span></p>` +
        (trunc ? `<p class="small"><a href="${escA(Tram.fullUrl('tle_profile.input'))}" download>Tải input thu nhỏ (${esc(fmtInt(trunc))} ký tự)</a></p>` : '') +
        '</div>');
    }
    if (!model.sbfl && !model.sanitizer && !model.tle) {
      const kind = ((result.bugs || [])[0] || {}).kind;
      // máy chủ ghi lý do khi không đo được đường đi của test sai (orchestrator: localization.note)
      const why = kind === 'no_expected' ? 'Chưa xếp hạng: thiếu kết quả đúng'
        : (result.localization || {}).note ? `Chưa xếp hạng: ${(result.localization || {}).note}. Bấm Kiểm tra để chấm lại.`
          : (result.bugs || []).length ? 'Không có dữ liệu xếp hạng' : 'Không có test sai';
      out.push(`<p class="muted small">${esc(why)}</p>`);
    }
    return out.join('');
  }

  /* Mọi test đều sai (✓ 0, góp ý 18/11/2026 "dòng nghi ngờ đưa ra không đúng trọng tâm"): không có test đúng để so nên
     Ochiai cho mọi dòng chạy qua cùng điểm. Nói thẳng điều đó, rồi dựa vào output (localization.output_check). */
  function noPassHtml(model, oc) {
    const why = Number(model.passed)
      ? `<p><strong>${esc(model.L.tie_size)} dòng ${Tram.term('đồng hạng', 'đồng hạng')}</strong> (${esc(model.failed)} test sai, ` +
        `${esc(model.passed)} test đúng): test đúng cũng chạy qua các dòng mà test sai chạy, nên ${Tram.term('Ochiai', 'Ochiai')} không ` +
        'tách được dòng nào. Xem output trước.</p>'
      : `<p><strong>Mọi test đều sai</strong> (${esc(model.failed)} test sai, không test nào đúng): không có test đúng để so, nên ` +
        `${Tram.term('Ochiai', 'Ochiai')} cho mọi dòng chạy qua cùng điểm. Xếp hạng dòng không chỉ ra được chỗ sai; xem output trước.</p>`;
    const parts = [why];
    const where = (list) => list.map((x) => `${lineButtons([x.line])}${x.branch ? ` (khi điều kiện ${esc(x.branch)})` : ''}`).join(', ');
    const sus = (oc.suspects || []).map((x) => x.line);
    if (sus.length) {
      parts.push(`<p>Bạn <strong>in thừa</strong> giá trị ở ${esc(oc.extra)}/${esc(oc.tests)} test sai. Số giá trị thừa khớp ` +
        `đúng số lần chạy của ${lineButtons(sus)}: xem dòng in nào in thứ đề không yêu cầu (in để dò lỗi, in trong vòng lặp, ` +
        'in thêm dấu cách hay số phụ).</p>');
    } else if (oc.extra) {
      parts.push(`<p>Bạn <strong>in thừa</strong> giá trị ở ${esc(oc.extra)}/${esc(oc.tests)} test sai: kiểm tra các lệnh in.</p>`);
    } else if (oc.missing) {
      parts.push(`<p>Bạn <strong>in thiếu</strong> giá trị ở ${esc(oc.missing)}/${esc(oc.tests)} test sai: kiểm tra vòng lặp in ` +
        'kết quả và điều kiện làm bỏ qua lệnh in.</p>');
    } else if ((oc.value_suspects || []).length) {
      parts.push(`<p>Bạn in <strong>đúng số giá trị nhưng sai giá trị</strong>. Ở các test sai, số giá trị sai khớp đúng số lần ` +
        `chạy của ${where(oc.value_suspects)}: các giá trị sai đều do chỗ này in. Xem giá trị nó in được tính từ đâu ` +
        '(biến đã cập nhật đủ chưa, thứ tự các lệnh).</p>');
    } else if (oc.same_count) {
      parts.push('<p>Bạn in <strong>đúng số giá trị</strong> nhưng sai giá trị ở mọi test: lỗi nằm ở phần tính toán mà mọi ' +
        'input đều đi qua (đọc input, khởi tạo, công thức). So từng bước với test nhỏ nhất ở tab Phản ví dụ.</p>');
    }
    const ex = oc.example;
    if (ex && (ex.extra || []).length) {
      parts.push(`<p class="small">Ví dụ, input <code>${esc(ex.input.trim().replace(/\n/g, ' ↵ '))}</code>: bạn in ` +
        `<code>${esc(ex.user.trim())}</code>, kết quả đúng <code>${esc(ex.expected.trim())}</code> → thừa ` +
        `${ex.extra.map((t) => `<code>${esc(t.value)}</code> (giá trị thứ ${esc(t.pos)})`).join(', ')}.</p>`);
    }
    if (ex && ex.wrong) {
      parts.push(`<p class="small">Ví dụ, input <code>${esc(ex.input.trim().replace(/\n/g, ' ↵ '))}</code>: giá trị thứ ` +
        `${esc(ex.wrong.pos)} bạn in <code>${esc(ex.wrong.user)}</code>, đúng là <code>${esc(ex.wrong.expected)}</code> ` +
        `(sai ${esc(ex.wrong.count)}/${esc(ex.wrong.of)} giá trị).</p>`);
    }
    return `<div class="f-heatmap-sum is-crash">${parts.join('')}</div>`;
  }

  function toolName(t) {
    return t === 'ubsan' ? 'UBSan' : t === 'asan' ? 'ASan' : t === 'python' ? 'Python' : 'Sanitizer';
  }

  function legendHtml(model) {
    const items = [];
    // mỗi dòng đã ghi "chạy qua dòng này: … test sai, … test đúng" bằng lời, chú giải không cần ký hiệu ✗/✓ (P8)
    if (model.sbfl) items.push('<li title="Nền đỏ đậm, vạch trái dày: điểm nghi ngờ (Ochiai) cao"><span class="f-heatmap-key f-heatmap-key-heat" aria-hidden="true"></span>nghi ngờ cao</li>');
    if (model.tle) items.push('<li title="Nền vàng, thang log"><span class="f-heatmap-key f-heatmap-key-hot" aria-hidden="true"></span>chạy nhiều</li>');
    if (model.sanitizer) items.push('<li title="Nơi sanitizer dừng chương trình"><span class="f-heatmap-key f-heatmap-key-crash" aria-hidden="true"></span>chỗ dừng</li>');
    if (model.branches) items.push('<li title="Đo bằng llvm-cov trên mọi lần chạy của bộ test, kể cả test lớn, nên khác số test của Ochiai"><b>thỏa</b> / <b>không thỏa</b>: số lần điều kiện được thỏa hay không (mọi lần chạy, kể cả test lớn)</li>');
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
    const source = String(ctx.source ?? (Tram.state.lastRun && Tram.state.lastRun.source) ?? '').replace(/\r\n?/g, '\n');
    const lines = source.split('\n');
    if (lines.length && lines[lines.length - 1] === '') lines.pop();
    const model = collect(result, lines);
    if (model.gated && !model.sbfl && !model.branches) {
      slot.innerHTML = '<div class="masked">Đoán trước để xem</div>';
      return;
    }
    if (!model.sbfl && !model.sanitizer && !model.tle) {
      // không có test sai, crash hay TLE (bài đúng, lỗi biên dịch…) thì không có dòng nào để nghi: thẻ tự ẩn. Trước đây
      // bài đúng vẫn hiện chip "T 90 F 956" của các điều kiện, người dùng đọc F là "test sai"
      slot.innerHTML = '';
      return;
    }
    const toggle = (model.tieTrivial.length || model.hiddenScored)
      ? `<label class="check f-heatmap-toggle" title="Ngoặc, khai báo, return 0…"><input type="checkbox" data-f-heatmap-trivial${showTrivial ? ' checked' : ''}> <span>Hiện cả các dòng ít nghi ngờ</span></label>`
      : '';
    slot.innerHTML = `<div class="f-heatmap">` +
      summaryHtml(model, lines, result) +
      `<p class="f-heatmap-changed callout callout-warning small" id="f-heatmap-changed"${changed() ? '' : ' hidden'}>` +
      'Đã sửa sau lượt chấm — nộp lại để cập nhật.</p>' +
      `<div class="f-heatmap-tools">${legendHtml(model)}${toggle}</div>` +
      `<div class="f-heatmap-scroll" role="region" aria-label="Code đã chấm, kèm chú thích từng dòng" tabindex="0">` +
      `<div class="f-heatmap-code">${codeHtml(model, lines)}</div></div></div>`;

    // cuộn khung code tới dòng đáng chú ý đầu tiên (không cuộn trang)
    const first = model.sanitizer && model.sanitizer.line ? model.sanitizer.line
      : model.noPass ? ((model.L.output_check.suspects || [])[0] || {}).line || 0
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
      b.title = dis ? 'Đã sửa sau lượt chấm — nộp lại để mở đúng dòng' : `Chọn dòng ${b.dataset.fHeatmapOpen} trong editor`;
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
      const watchBtn = t.closest('[data-f-heatmap-watch]');
      if (watchBtn) { Tram.emit('watch-line', { line: Number(watchBtn.dataset.fHeatmapWatch) }); return; }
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
      Tram.announce(showTrivial ? 'Đã hiện cả các dòng ít nghi ngờ.' : 'Đã ẩn các dòng ít nghi ngờ.');
    });
  }

  Tram.on('code-change', syncChanged);

  Tram.register('heatmap', {
    onResult(ctx) { render(ctx); },
    // mở đáp án thay lastRun.result bằng bản đầy đủ (có ví dụ output_check): vẽ lại trên bản đó, không phải bản đang ẩn
    onReveal() { if (lastCtx) render({ ...lastCtx, result: (Tram.state.lastRun && Tram.state.lastRun.result) || lastCtx.result }); },
    onReset() { lastCtx = null; if (slot) slot.innerHTML = ''; }
  });
})();
