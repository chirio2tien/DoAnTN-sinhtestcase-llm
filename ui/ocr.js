/* Đọc chữ từ ảnh đề ngay trên trình duyệt bằng Tesseract.js (mã nguồn mở, Apache-2.0, ui/vendor/tesseract). Ảnh không gửi
   đi đâu. Tesseract đọc sai số mũ (10^5 thành 109), dấu ≤ (thành <) và dính các số cách nhau trong ví dụ, nên phần đó tự
   làm từ điểm ảnh: tách từng dòng thành các cụm cột, tìm cụm nâng cao / hạ thấp / dấu ≤ ≥, đọc riêng, xóa khỏi ảnh rồi mới
   đọc phần còn lại và chèn chúng vào đúng chỗ theo tọa độ. window.DoanOcr.read(canvas, báo tiến độ) → chuỗi. */
(function () {
  'use strict';
  const DIR = 'vendor/tesseract/';
  let engine = null; // thư viện + dữ liệu chữ (~9 MB) chỉ tải khi quét ảnh lần đầu

  function loadScript(src) {
    return new Promise((ok, fail) => {
      const s = document.createElement('script');
      s.src = src;
      s.onload = ok;
      s.onerror = () => fail(new Error('Không tải được bộ đọc ảnh. Kiểm tra mạng rồi thử lại.'));
      document.head.appendChild(s);
    });
  }

  function start() {
    if (!engine) {
      engine = (async () => {
        if (!window.Tesseract) await loadScript(DIR + 'tesseract.min.js');
        const base = new URL(DIR, document.baseURI).href;
        return window.Tesseract.createWorker(['vie', 'eng'], 1, { workerPath: base + 'worker.min.js', corePath: base, langPath: base });
      })();
      engine.catch(() => { engine = null; });
    }
    return engine;
  }

  /* Ảnh xám, chữ đen nền trắng; ngưỡng Otsu theo cả ảnh */
  function binarize(cv) {
    const { width: w, height: h } = cv;
    const px = cv.getContext('2d').getImageData(0, 0, w, h).data;
    const g = new Uint8Array(w * h);
    const hist = new Array(256).fill(0);
    for (let i = 0; i < g.length; i++) {
      g[i] = (px[4 * i] * 77 + px[4 * i + 1] * 150 + px[4 * i + 2] * 29) >> 8;
      hist[g[i]]++;
    }
    let sum = 0;
    hist.forEach((n, v) => { sum += n * v; });
    let nb = 0, sb = 0, best = -1, cut = 128;
    for (let t = 0; t < 256; t++) {
      nb += hist[t];
      sb += t * hist[t];
      if (!nb || nb === g.length) continue;
      const d = sb / nb - (sum - sb) / (g.length - nb);
      const v = nb * (g.length - nb) * d * d;
      if (v > best) { best = v; cut = t; }
    }
    const invert = hist.slice(0, cut + 1).reduce((a, b) => a + b, 0) > g.length / 2; // ảnh nền tối
    const ink = new Uint8Array(w * h);
    for (let i = 0; i < g.length; i++) ink[i] = (g[i] <= cut) !== invert ? 1 : 0;
    return { w, h, ink, invert };
  }

  /* Các cụm cột có mực trong khung, trái sang phải: {x0, x1, y0, y1} (x1, y1 không tính) */
  function glyphs(im, box) {
    const out = [];
    let cur = null;
    for (let x = Math.max(0, box.x0); x <= Math.min(im.w, box.x1); x++) {
      let top = -1, bot = -1;
      if (x < Math.min(im.w, box.x1)) {
        for (let y = box.y0; y < box.y1; y++) if (im.ink[y * im.w + x]) { if (top < 0) top = y; bot = y + 1; }
      }
      if (top < 0) { if (cur) { out.push(cur); cur = null; } continue; }
      if (!cur) cur = { x0: x, x1: x + 1, y0: top, y1: bot };
      else { cur.x1 = x + 1; cur.y0 = Math.min(cur.y0, top); cur.y1 = Math.max(cur.y1, bot); }
    }
    return out;
  }

  const median = (a) => [...a].sort((x, y) => x - y)[a.length >> 1];

  function rowSpan(im, g, y) {
    let a = -1, b = -1, n = 0;
    for (let x = g.x0; x < g.x1; x++) if (im.ink[y * im.w + x]) { if (a < 0) a = x; b = x; n++; }
    return { a, b, n };
  }

  /* '<=' / '>=' khi cụm gồm một dấu nhọn và một gạch ngang rời bên dưới */
  function compare(im, g, H) {
    const w = g.x1 - g.x0;
    if (w < 0.35 * H || g.y1 - g.y0 < 0.45 * H) return null;
    let y = g.y1 - 1;
    while (y > g.y0 && rowSpan(im, g, y).n >= 0.8 * w) y--;
    if (y === g.y1 - 1) return null; // không có gạch
    const joined = rowSpan(im, g, y).n > 0; // ảnh nhỏ: gạch dính vào phần trên
    while (y > g.y0 && !rowSpan(im, g, y).n) y--;
    if (y - g.y0 < 0.3 * H) return null; // dấu =
    const top = rowSpan(im, g, g.y0 + 1), mid = rowSpan(im, g, (g.y0 + y) >> 1), bot = rowSpan(im, g, y - 1);
    if (mid.a < 0 || top.a < 0 || bot.a < 0) return null;
    if (mid.a - g.x0 < 0.25 * w && top.a - g.x0 > 0.4 * w && bot.a - g.x0 > 0.4 * w) return '<=';
    if (g.x1 - mid.b < 0.3 * w && g.x1 - top.b > 0.4 * w && g.x1 - bot.b > 0.4 * w && !joined) return '>='; // dính thì dễ lẫn với số 2
    return null;
  }

  /* Cụm đặc biệt của một dòng: {kind: 'sup' | 'sub' | 'cmp', box, text?} */
  function specials(im, line) {
    const gs = glyphs(im, line);
    if (gs.length < 2) return [];
    const base = median(gs.map((g) => g.y1));
    const tall = gs.map((g) => base - g.y0).filter((v) => v > 0).sort((a, b) => a - b);
    const mid = tall[tall.length >> 1] || 1;
    const H = Math.min(tall[Math.floor(tall.length * 0.85)] || mid, 1.45 * mid); // chiều cao chữ số; dấu tiếng Việt không kéo cao thêm
    const out = [];
    let run = null;
    // chỉ số dưới chỉ đứng sau tên biến một chữ (a_1, |a_i|); ảnh nghiêng làm nhiều chữ khác trông như nằm thấp
    const single = (i) => gs[i].x1 - gs[i].x0 > 0.3 * H
      && (i === 0 || gs[i].x0 - gs[i - 1].x1 > 0.25 * H || gs[i - 1].x1 - gs[i - 1].x0 < 0.3 * H);
    gs.forEach((g, i) => {
      const cmp = compare(im, g, H);
      if (cmp) { out.push({ kind: 'cmp', box: g, text: cmp }); run = null; return; }
      const h = g.y1 - g.y0;
      const near = i > 0 && g.x0 - gs[i - 1].x1 < 0.3 * H;
      const kind = !near || h < 0.4 * H || h > 0.9 * H ? null
        : g.y1 < base - 0.25 * H && g.y0 < base - 0.75 * H ? 'sup'
          : g.y1 > base + 0.1 * H && g.y0 > base - 0.55 * H && ((run && run.kind === 'sub') || single(i - 1)) ? 'sub' : null;
      if (!kind) { run = null; return; }
      if (run && run.kind === kind) { run.box = { x0: run.box.x0, x1: g.x1, y0: Math.min(run.box.y0, g.y0), y1: Math.max(run.box.y1, g.y1) }; return; }
      run = { kind, box: { ...g } };
      out.push(run);
    });
    return out;
  }

  function crop(cv, b, invert) {
    const k = 48 / (b.y1 - b.y0), m = 24;
    const c = document.createElement('canvas');
    c.width = Math.round((b.x1 - b.x0) * k) + 2 * m;
    c.height = 48 + 2 * m;
    const ctx = c.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, c.width, c.height);
    if (invert) ctx.filter = 'invert(1)';
    ctx.drawImage(cv, b.x0, b.y0, b.x1 - b.x0, b.y1 - b.y0, m, m, (b.x1 - b.x0) * k, 48);
    return c;
  }

  const linesOf = (data) => (data.blocks || []).flatMap((b) => b.paragraphs.flatMap((p) => p.lines));

  /* Ghép chữ của một dòng. Tesseract hay bỏ mất dấu cách (dính số trong ví dụ, dính chữ cạnh chỗ vừa xóa) nên dấu cách
     lấy lại theo khoảng trống thật giữa các nét. im đã xóa các cụm đặc biệt. */
  function lineText(im, line, marks) {
    const gs = glyphs(im, line.bbox);
    const H = gs.length ? median(gs.map((g) => g.y1 - g.y0)) : 1;
    const cuts = marks.map((m) => (m.box.x0 + m.box.x1) / 2);
    gs.forEach((g, i) => { if (i && g.x0 - gs[i - 1].x1 > 0.33 * H) cuts.push((g.x0 + gs[i - 1].x1) / 2); });
    const items = [];
    line.words.forEach((w) => {
      let part = null;
      const symbols = w.symbols && w.symbols.length ? w.symbols : [w];
      const own = gs.filter((g) => (g.x0 + g.x1) / 2 > w.bbox.x0 && (g.x0 + g.x1) / 2 < w.bbox.x1);
      symbols.forEach((sy, k) => {
        const ink = glyphs(im, { ...sy.bbox, y0: line.bbox.y0, y1: line.bbox.y1 }); // khung của Tesseract có khi lấn sang ký tự bên
        const at = own.length === symbols.length ? own[k] : ink.length ? ink.reduce((m, g) => (g.x1 - g.x0 > m.x1 - m.x0 ? g : m)) : sy.bbox;
        const mid = (at.x0 + at.x1) / 2;
        if (!part || cuts.some((c) => c > part.mid && c < mid)) {
          part = { x: at.x0, text: '' };
          items.push(part);
        }
        part.text += sy.text;
        part.end = at.x1;
        part.mid = mid;
      });
    });
    marks.forEach((m) => items.push({ x: m.box.x0, end: m.box.x1, mark: m.kind, text: { sup: '^', sub: '_', cmp: '' }[m.kind] + m.text }));
    items.sort((a, b) => a.x - b.x);
    return items.map((it, i) => {
      if (!i) return it.text;
      const prev = items[i - 1];
      const script = (t) => t.mark === 'sup' || t.mark === 'sub';
      return (script(it) || (script(prev) && it.x - prev.end < 0.4 * H) ? '' : ' ') + it.text;
    }).join('');
  }

  async function read(src, progress) {
    const say = progress || (() => {});
    say('Đang tải bộ đọc ảnh (lần đầu khoảng 9 MB)…');
    const worker = await start();
    say('Đang đọc chữ…');
    // chữ nhỏ (ảnh chụp màn hình): phóng to để số mũ cách rời chữ bên cạnh
    const k = Math.min(3, 2400 / src.width, Math.sqrt(24e6 / (src.width * src.height))); // ảnh điện thoại thu nhỏ, ảnh dài tối đa 24 triệu điểm
    const cv = document.createElement('canvas');
    cv.width = Math.round(src.width * k);
    cv.height = Math.round(src.height * k);
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(src, 0, 0, cv.width, cv.height);
    const im = binarize(cv);
    await worker.setParameters({ tessedit_pageseg_mode: '3', tessedit_char_whitelist: '' });
    const first = (await worker.recognize(cv, {}, { text: true, blocks: true })).data;
    const marks = [];
    for (const line of linesOf(first)) {
      for (const m of specials(im, line.bbox)) {
        if (m.kind !== 'cmp') {
          await worker.setParameters({ tessedit_pageseg_mode: '7', tessedit_char_whitelist: m.kind === 'sup' ? '0123456789' : '0123456789ijkmn' });
          m.text = (await worker.recognize(crop(cv, m.box, im.invert))).data.text.replace(/\s/g, '');
        }
        if (m.text) marks.push(m); // đọc không ra: để nguyên cho lượt sau, không xóa
      }
    }
    ctx.fillStyle = im.invert ? '#000' : '#fff';
    marks.forEach(({ box: b }) => ctx.fillRect(b.x0 - 1, b.y0 - 1, b.x1 - b.x0 + 2, b.y1 - b.y0 + 2));
    marks.forEach(({ box: b }) => { for (let y = b.y0; y < b.y1; y++) im.ink.fill(0, y * im.w + b.x0, y * im.w + b.x1); });
    await worker.setParameters({ tessedit_pageseg_mode: '3', tessedit_char_whitelist: '' });
    const second = marks.length ? (await worker.recognize(cv, {}, { text: true, blocks: true })).data : first;
    const left = new Set(marks);
    return linesOf(second).map((line) => {
      const mine = [...left].filter(({ box: b }) => (b.y0 + b.y1) / 2 > line.bbox.y0 - 0.3 * (line.bbox.y1 - line.bbox.y0) && (b.y0 + b.y1) / 2 < line.bbox.y1 + 0.3 * (line.bbox.y1 - line.bbox.y0));
      mine.forEach((m) => left.delete(m));
      return lineText(im, line, mine);
    }).join('\n').trim();
  }

  window.DoanOcr = { read };
})();
