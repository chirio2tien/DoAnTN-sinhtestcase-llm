/* Tính năng 'glossary' — từ điển thuật ngữ, tiếng Việt trước. Ghi đè Tram.term(key, label) để mỗi thuật ngữ
   (nhãn verdict, loại lỗi sanitizer…) thành một nút mở ô định nghĩa (Esc đóng, focus về lại nút); nút "Thuật ngữ"
   ở header mở toàn bộ danh sách trong một <dialog>. Chỉ định nghĩa — không có cách sửa. */
(function () {
  'use strict';
  const T = window.Tram;
  if (!T) return;
  const esc = T.escapeHtml;

  // [id, nhãn hiển thị, tên gốc/diễn giải, định nghĩa, các khóa khác]
  const GROUPS = [
    ['Kết quả chấm', [
      ['AC', 'AC', 'Accepted — Đúng', 'Chương trình in đúng kết quả ở mọi test đã chạy, trong giới hạn thời gian và bộ nhớ. Test chỉ chứng minh được code sai, không chứng minh được code đúng: vẫn có thể còn input chưa được thử.', ['AC?']],
      ['WA', 'WA', 'Wrong Answer — Sai kết quả', 'Chương trình chạy xong trong giới hạn nhưng in ra khác kết quả đúng ở ít nhất một test.'],
      ['RE', 'RE', 'Runtime Error — Lỗi khi chạy', 'Chương trình dừng bất thường trước khi in xong: mã thoát khác 0, bị hệ điều hành dừng vì truy cập bộ nhớ sai, hoặc bị ASan/UBSan phát hiện lỗi. Máy chấm DMOJ ghi là RTE.', ['RTE']],
      ['TLE', 'TLE', 'Time Limit Exceeded — Quá thời gian', 'Chương trình không chạy xong trong giới hạn thời gian của test (ghi ở đầu đề, ví dụ 4A Watermelon 1 giây; đề không ghi thì máy chấm dùng 2 giây). Nguyên nhân thường gặp: số phép tính tăng quá nhanh theo kích thước input, hoặc vòng lặp không dừng.'],
      ['MLE', 'MLE', 'Memory Limit Exceeded — Vượt giới hạn bộ nhớ', 'Chương trình dùng nhiều bộ nhớ hơn giới hạn của đề (ghi ở đầu đề; đề không ghi thì 256 MB).'],
      ['OLE', 'OLE', 'Output Limit Exceeded — In quá nhiều', 'Chương trình in ra nhiều dữ liệu hơn mức máy chấm cho phép.'],
      ['IR', 'IR', 'Invalid Return — Mã thoát khác 0', 'Nhãn của máy chấm DMOJ khi chương trình kết thúc với mã thoát khác 0. Thuộc nhóm lỗi khi chạy.'],
      ['CE', 'CE', 'Compilation Error — Lỗi biên dịch', 'Trình biên dịch không dịch được mã nguồn nên chưa test nào được chạy. Thông báo của trình biên dịch cho biết dòng và lý do.'],
      ['JE', 'JE', 'Judge Error — Không phải lỗi của bạn', 'Không phải lỗi của bạn: hệ thống không có kết quả đúng cho test này nên không chấm được đúng hay sai. Code của bạn ở test đó có thể đúng, cũng có thể sai.'],
      ['IE', 'IE', 'Internal Error — Lỗi máy chấm', 'Máy chấm gặp sự cố trong lúc chấm. Không phải lỗi của bạn; kết quả chính thức của lượt này chưa dùng được.'],
      ['PARTIAL', 'PARTIAL', 'Partial — Còn test sai', 'Chương trình đúng một phần test nhưng còn ít nhất một test sai. Bài chỉ được tính đúng khi qua mọi test.']
    ]],
    ['Lỗi khi chạy', [
      ['asan', 'ASan', 'AddressSanitizer', 'Công cụ của trình biên dịch (cờ -fsanitize=address) chèn thêm kiểm tra vào chương trình để bắt truy cập bộ nhớ sai ngay lúc nó xảy ra, kèm dòng code và chuỗi lời gọi hàm.', ['addresssanitizer']],
      ['ubsan', 'UBSan', 'UndefinedBehaviorSanitizer', 'Công cụ của trình biên dịch (cờ -fsanitize=undefined) bắt các hành vi không xác định của C++ lúc chạy, ví dụ tràn số nguyên có dấu, chia cho 0, chỉ số ngoài mảng.', ['undefinedbehaviorsanitizer', 'undefined_behavior']],
      ['buffer-overflow', 'heap/stack-buffer-overflow', 'Đọc/ghi ngoài mảng', 'Chương trình đọc hoặc ghi vào ô nhớ nằm ngoài vùng của một mảng. stack-buffer-overflow: mảng cục bộ trong hàm; heap-buffer-overflow: vùng cấp phát động (vector, new); global-buffer-overflow: mảng khai báo ngoài mọi hàm. ASan báo loại lỗi này.', ['heap-buffer-overflow', 'stack-buffer-overflow', 'global-buffer-overflow']],
      ['signed-integer-overflow', 'signed-integer-overflow', 'Tràn số nguyên có dấu', 'Phép tính trên số nguyên có dấu (int, long long) cho kết quả vượt khỏi miền giá trị của kiểu. Trong C++ đây là hành vi không xác định: chương trình có thể in số âm lạ hoặc chạy khác nhau giữa các máy. UBSan báo loại lỗi này.'],
      ['out-of-bounds-index', 'out-of-bounds-index', 'Chỉ số ngoài mảng', 'Biểu thức a[i] có i nằm ngoài đoạn [0, kích thước − 1] của một mảng có kích thước cố định. UBSan báo lỗi này khi biết kích thước mảng lúc biên dịch.', ['out-of-bounds']],
      ['division-by-zero', 'division by zero', 'Chia cho 0', 'Phép chia hoặc lấy dư (/, %) có số chia bằng 0. Với số nguyên, chương trình thường bị dừng ngay và báo lỗi khi chạy.', ['integer-divide-by-zero', 'divide-by-zero', 'chia cho 0']],
      ['IndexError', 'IndexError', 'Chỉ số ngoài list (Python)', 'Python dừng chương trình khi a[i] có i ngoài đoạn [−len(a), len(a) − 1]. Traceback cho biết dòng và chuỗi lời gọi hàm dẫn tới đó.', ['indexerror']],
      ['ZeroDivisionError', 'ZeroDivisionError', 'Chia cho 0 (Python)', 'Python dừng chương trình khi số chia của /, // hoặc % bằng 0.', ['zerodivisionerror']],
      ['RecursionError', 'RecursionError', 'Đệ quy quá sâu (Python)', 'Số tầng gọi hàm lồng nhau vượt giới hạn của Python (mặc định 1000, đổi bằng sys.setrecursionlimit). Thường do điều kiện dừng không bao giờ đúng, hoặc bài cần viết lại bằng vòng lặp.', ['recursionerror']],
      ['stack-overflow', 'stack-overflow', 'Tràn stack', 'Vùng nhớ stack dành cho lời gọi hàm và biến cục bộ bị dùng hết, thường do đệ quy quá sâu hoặc mảng cục bộ quá lớn.'],
      ['heap-use-after-free', 'heap-use-after-free', 'Dùng vùng nhớ đã giải phóng', 'Chương trình đọc hoặc ghi vào vùng nhớ đã được trả lại (delete, free, hoặc vector đã cấp phát lại). ASan báo loại lỗi này.'],
      ['SEGV', 'SEGV', 'Segmentation fault — Truy cập bộ nhớ không hợp lệ', 'Chương trình truy cập một địa chỉ bộ nhớ không được phép, ví dụ qua con trỏ rỗng hoặc chỉ số mảng vượt rất xa. Hệ điều hành dừng chương trình ngay.', ['null-dereference', 'segfault']]
    ]],
    ['Kiểm thử và phân tích', [
      ['phan-vi-du', 'Phản ví dụ', 'Counterexample', 'Một input cụ thể làm code của bạn in sai, chạy lỗi hoặc chạy quá thời gian. Đây là bằng chứng code sai.', ['phản ví dụ', 'counterexample']],
      ['test-bien', 'Test biên', 'Boundary test', 'Test đặt giá trị sát giới hạn: nhỏ nhất, lớn nhất, hai vế của một phép so sánh bằng nhau hoặc chỉ lệch 1.', ['test biên', 'boundary test']],
      ['do-phu-nhanh', 'Độ phủ nhánh', 'Branch coverage', 'Tỉ lệ nhánh của các lệnh rẽ nhánh (if, vòng lặp, ?:) đã được ít nhất một test đi qua, tính riêng nhánh đúng (T) và nhánh sai (F). Nhánh chưa test nào đi qua là phần code chưa được kiểm tra.', ['độ phủ nhánh', 'branch coverage']],
      ['do-phu-bien', 'Độ phủ biên', 'Boundary coverage', 'Với mỗi phép so sánh (a < b, a <= b…) trong code: đã có test làm hai vế bằng nhau, hoặc chỉ lệch 1, hay chưa. Lỗi lệch một (off-by-one) hay nằm ở các điểm này. Đạt 100% không có nghĩa là code đúng.', ['độ phủ biên', 'boundary coverage']],
      ['sbfl', 'SBFL/Ochiai', 'Spectrum-Based Fault Localization', 'Cách chấm điểm nghi ngờ cho từng dòng dựa trên số test sai (ef) và số test đúng (ep) đã chạy qua dòng đó. Công thức Ochiai: ef / √((ef + nf) · (ef + ep)), với nf là số test sai không chạy qua dòng. Điểm cao chỉ là nghi ngờ, không khẳng định dòng đó có lỗi.', ['ochiai', 'sbfl-ochiai', 'sbfl/ochiai']],
      ['diem-subtask', 'Điểm subtask', 'Subtask scoring', 'Test chia thành nhóm: ví dụ trong đề, test nhỏ, test vừa, test ở cận trên của đề. Mỗi nhóm có điểm riêng, tổng 100, và chỉ được điểm khi đúng mọi test của nhóm. Sai ví dụ trong đề thì cả lượt 0 điểm, dù các nhóm khác đúng. Điểm chỉ để tự đánh giá, không dùng để chấm bài.', ['điểm subtask', 'subtask']],
      ['dong-hang', 'Đồng hạng', 'Tie', 'Nhiều dòng có cùng điểm nghi ngờ vì được đúng cùng một nhóm test chạy qua. Khi đó hệ thống không phân biệt được dòng nào gây lỗi; cần xem cả nhóm.', ['đồng hạng', 'tie']],
      ['big-o', 'O-lớn', 'Big-O notation', 'Cách mô tả số phép tính tăng theo kích thước input n, bỏ qua hằng số: O(n) tăng tuyến tính, O(n²) tăng gấp 4 khi n gấp đôi. Ước lượng thường dùng: khoảng 10⁸ phép tính đơn giản mỗi giây.', ['o-lớn', 'o lớn', 'big o', 'độ phức tạp']],
      ['r2', 'R²', 'Hệ số xác định', 'Đo mức các điểm thời gian đo được nằm sát đường ước lượng, từ 0 đến 1. R² gần 1: ước lượng bậc tăng đáng tin; dưới 0,9: chỉ là ước lượng thô.', ['r^2', 'r2']],
      ['oracle', 'Oracle', 'Lời giải chuẩn để so', 'Chương trình dùng làm chuẩn để tính kết quả đúng của mỗi test: lời giải chuẩn của bộ đề, lời giải tham chiếu bạn dán, hoặc lời giải brute force. Chỉ được dùng khi đã khớp mọi ví dụ của đề (đã kiểm chứng).'],
      ['brute-force', 'Brute force', 'Vét cạn', 'Cách giải thử mọi khả năng: dễ viết đúng nhưng chậm. Hệ thống chạy nó trên input nhỏ để có kết quả đúng mà so.', ['brute force', 'vét cạn']],
      ['suite', 'Suite thuật toán', 'Bộ test tự sinh', 'Bộ test do bộ sinh của hệ thống tạo theo ràng buộc đầu vào, không dùng LLM: giá trị biên, input ngẫu nhiên nhỏ và input lớn nhất.', ['suite thuật toán', 'suite']],
      ['vong-llm', 'Vòng LLM', 'LLM gap-filling loop', 'Vòng sinh thêm test bằng mô hình ngôn ngữ: LLM xem các nhánh code chưa được test nào đi qua rồi đề xuất input mới nhắm vào chúng. Chỉ chạy khi bạn bấm “Sinh thêm test khó bằng LLM”.', ['vòng llm']]
    ]]
  ];

  const BY_ID = Object.create(null);
  const INDEX = Object.create(null);
  const norm = (s) => String(s ?? '').normalize('NFC').trim().toLowerCase();
  GROUPS.forEach(([group, items]) => {
    items.forEach(([id, label, full, def, aliases]) => {
      const e = { id, label, full, def, group };
      BY_ID[id] = e;
      [id, label, ...(aliases || [])].forEach((k) => { INDEX[norm(k)] = e; });
    });
  });
  const lookup = (key, label) => INDEX[norm(key)] || INDEX[norm(label)] || null;

  /* ---------- Tram.term: nút thuật ngữ ---------- */

  T.term = function term(key, label) {
    const text = label ?? key;
    const e = lookup(key, label);
    if (!e) return esc(text);
    return `<button type="button" class="term f-glossary-term" data-term="${T.escapeAttr(e.id)}" aria-expanded="false" ` +
      `aria-controls="f-glossary-pop">${esc(text)}<span class="visually-hidden"> (giải thích)</span></button>`;
  };

  /* ---------- ô định nghĩa (popover) ---------- */

  let pop = null;
  let trigger = null;

  function ensurePop() {
    if (pop) return pop;
    pop = document.createElement('div');
    pop.id = 'f-glossary-pop';
    pop.className = 'f-glossary-pop';
    pop.setAttribute('role', 'dialog');
    pop.setAttribute('aria-labelledby', 'f-glossary-pop-title');
    pop.tabIndex = -1;
    pop.hidden = true;
    pop.addEventListener('click', (ev) => {
      const act = ev.target.closest('[data-act]');
      if (!act) return;
      if (act.dataset.act === 'close') closePop(true);
      else if (act.dataset.act === 'all') {
        const id = pop.dataset.term;
        const back = trigger;
        closePop(false);
        openDialog(id, back);
      }
    });
    // Tab ra khỏi ô định nghĩa: đóng và trả focus về nút thuật ngữ
    pop.addEventListener('keydown', (ev) => {
      if (ev.key !== 'Tab') return;
      const btns = Array.from(pop.querySelectorAll('button'));
      const first = btns[0];
      const last = btns[btns.length - 1];
      const a = document.activeElement;
      if ((!ev.shiftKey && a === last) || (ev.shiftKey && (a === first || a === pop))) {
        ev.preventDefault();
        closePop(true);
      }
    });
    pop.addEventListener('focusout', (ev) => {
      const to = ev.relatedTarget;
      if (to && !pop.contains(to) && to !== trigger) closePop(false);
    });
    return pop;
  }

  function place() {
    if (!pop || pop.hidden || !trigger) return;
    if (!trigger.isConnected) { closePop(false); return; }
    const r = trigger.getBoundingClientRect();
    const vw = document.documentElement.clientWidth;
    const vh = window.innerHeight;
    const w = pop.offsetWidth;
    const h = pop.offsetHeight;
    const left = Math.max(16, Math.min(r.left, vw - w - 16));
    let top = r.bottom + 6;
    if (top + h > vh - 8 && r.top - h - 6 > 8) top = r.top - h - 6;
    pop.style.left = `${Math.round(left)}px`;
    pop.style.top = `${Math.round(top)}px`;
  }

  function openPop(btn) {
    const e = BY_ID[btn.dataset.term];
    if (!e) return;
    ensurePop();
    if (trigger && trigger !== btn) trigger.setAttribute('aria-expanded', 'false');
    const host = btn.closest('dialog[open]') || document.body;
    if (pop.parentNode !== host) host.appendChild(pop);
    trigger = btn;
    pop.dataset.term = e.id;
    pop.innerHTML =
      `<p id="f-glossary-pop-title" class="f-glossary-pop-title"><strong>${esc(e.label)}</strong>` +
        `<span class="f-glossary-pop-full"> · ${esc(e.full)}</span></p>` +
      `<p class="f-glossary-pop-def">${esc(e.def)}</p>` +
      '<div class="f-glossary-pop-actions">' +
        (document.getElementById('f-glossary-dlg') && host !== document.getElementById('f-glossary-dlg')
          ? '<button type="button" class="btn btn-ghost btn-sm" data-act="all">Mọi thuật ngữ</button>' : '') +
        '<button type="button" class="btn btn-ghost btn-sm" data-act="close">Đóng</button>' +
      '</div>';
    pop.hidden = false;
    btn.setAttribute('aria-expanded', 'true');
    place();
    pop.focus({ preventScroll: true });
  }

  function closePop(returnFocus) {
    if (!pop || pop.hidden) return;
    const focusWasInside = pop.contains(document.activeElement);
    pop.hidden = true;
    const t = trigger;
    trigger = null;
    if (t) {
      t.setAttribute('aria-expanded', 'false');
      if ((returnFocus || focusWasInside) && t.isConnected) t.focus();
    }
  }

  document.addEventListener('click', (ev) => {
    const btn = ev.target.closest && ev.target.closest('.f-glossary-term');
    if (btn) {
      if (trigger === btn && pop && !pop.hidden) closePop(true);
      else openPop(btn);
      return;
    }
    if (pop && !pop.hidden && !pop.contains(ev.target)) closePop(false);
  });
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape' && pop && !pop.hidden) {
      ev.preventDefault();
      ev.stopPropagation(); // không đóng luôn <dialog> chứa nút
      closePop(true);
    }
  }, true);
  window.addEventListener('scroll', place, { passive: true, capture: true });
  window.addEventListener('resize', place);

  /* ---------- danh sách đầy đủ trong <dialog> ---------- */

  let dlg = null;
  let dlgBack = null;

  function buildDialog() {
    dlg = document.createElement('dialog');
    dlg.id = 'f-glossary-dlg';
    dlg.className = 'dialog f-glossary-dlg';
    dlg.setAttribute('aria-labelledby', 'f-glossary-dlg-title');
    dlg.innerHTML =
      '<div class="f-glossary-dlg-head">' +
        '<h2 id="f-glossary-dlg-title" class="dialog-title">Thuật ngữ</h2>' +
        '<button type="button" class="btn btn-ghost btn-sm" data-dlg-close>Đóng</button>' +
      '</div>' +
      '<div class="f-glossary-dlg-body">' +
      GROUPS.map(([group, items], gi) => `<section aria-labelledby="f-glossary-g${gi}"><h3 id="f-glossary-g${gi}" class="f-glossary-group">${esc(group)}</h3><dl class="f-glossary-list">` +
        items.map(([id, label, full, def]) => `<div class="f-glossary-entry" id="f-glossary-e-${esc(id)}" tabindex="-1">` +
          `<dt><strong>${esc(label)}</strong> <span class="f-glossary-full">${esc(full)}</span></dt><dd>${esc(def)}</dd></div>`).join('') +
        '</dl></section>').join('') +
      '</div>';
    dlg.addEventListener('click', (ev) => {
      if (ev.target.closest('[data-dlg-close]') || ev.target === dlg) dlg.close();
    });
    dlg.addEventListener('close', () => {
      const back = dlgBack;
      dlgBack = null;
      if (back && back.isConnected) back.focus();
    });
    document.body.appendChild(dlg);
  }

  function openDialog(id, back) {
    if (!dlg) buildDialog();
    if (dlg.open) return;
    dlgBack = back || document.activeElement;
    dlg.showModal();
    const entry = id && document.getElementById(`f-glossary-e-${id}`);
    dlg.querySelectorAll('.f-glossary-entry.is-current').forEach((el) => el.classList.remove('is-current'));
    if (entry) {
      entry.classList.add('is-current');
      entry.focus();
      entry.scrollIntoView({ block: 'center' });
    } else {
      dlg.querySelector('[data-dlg-close]').focus();
    }
  }

  function initHeaderButton() {
    const btn = document.getElementById('btn-glossary');
    if (!btn) return;
    buildDialog();
    btn.hidden = false;
    btn.setAttribute('aria-haspopup', 'dialog');
    btn.addEventListener('click', () => openDialog(null, btn));
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initHeaderButton);
  else initHeaderButton();

  T.register('glossary', {
    onReset() { closePop(false); }
  });
})();
