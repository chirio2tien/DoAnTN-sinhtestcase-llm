/* TRẠM KIỂM THỬ — ingest đề CF thật qua /api/ingest; pipeline demo giữ mock. */

const PROBLEM = {
  title: '(chưa tải đề)',
  url: '',
  body: 'Nhập URL Codeforces rồi bấm TẢI ĐỀ — hoặc dán tay đề + sample bên dưới.',
  samples: [],
  constraints: 'input_format: []\n'
};

const SAMPLES = {
  cpp: {
    ext: 'cpp',
    buggy: `#include <bits/stdc++.h>
using namespace std;

int main() {
    int w;
    cin >> w;
    // sai: chấp nhận cả w=2 (1+1 nhưng 1 không chẵn)
    if (w % 2 == 0) cout << "YES\\n";
    else cout << "NO\\n";
    return 0;
}`,
    bugLine: 8,
    bugSnippet: 'if (w % 2 == 0)'
  },
  python: {
    ext: 'py',
    buggy: `w = int(input())
# sai: chấp nhận cả w=2
print("YES" if w % 2 == 0 else "NO")`,
    bugLine: 3,
    bugSnippet: 'w % 2 == 0'
  }
};

let lang = 'cpp';
let running = false;
let problemLoaded = false;

const $ = (id) => document.getElementById(id);
const buggyTa = $('code-buggy');
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

function setIngestStatus(msg, kind) {
  const el = $('ingest-status');
  if (!el) return;
  el.textContent = msg || '';
  el.className = 'ingest-status' + (kind ? ' ' + kind : '');
}

function setHudMode(text, live) {
  const el = $('hud-mode');
  if (!el) return;
  el.textContent = text;
  el.classList.toggle('live', !!live);
}

let stmtLang = 'en'; // en | vi

function applyProblem(p, via) {
  PROBLEM.title = p.title || 'Untitled';
  PROBLEM.url = p.source_url || $('cf-url').value.trim();
  PROBLEM.body = p.statement || '';
  PROBLEM.bodyVi = ''; // reset cache khi đề mới
  PROBLEM.samples = (p.samples || []).map((s) => ({
    input: s.input ?? s.input_text ?? '',
    output: s.output ?? s.output_text ?? ''
  }));
  PROBLEM.constraints = p.constraints_yaml || '';
  PROBLEM.rating = p.rating_hint;
  stmtLang = 'en';
  syncStmtLangButtons();
  renderProblem();
  problemLoaded = PROBLEM.samples.length > 0 || (PROBLEM.body && PROBLEM.body.length > 40);
  setHudMode(
    problemLoaded
      ? `INGEST // ${via || 'OK'} · ${PROBLEM.samples.length} SAMPLE`
      : 'INGEST // THIẾU SAMPLE',
    problemLoaded
  );
}

function syncStmtLangButtons() {
  const en = $('btn-stmt-en');
  const vi = $('btn-stmt-vi');
  if (!en || !vi) return;
  en.classList.toggle('active', stmtLang === 'en');
  vi.classList.toggle('active', stmtLang === 'vi');
}

function currentStatementText() {
  if (stmtLang === 'vi' && PROBLEM.bodyVi) return PROBLEM.bodyVi;
  return PROBLEM.body || '';
}

async function apiIngest(path, body) {
  const res = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok || !data.ok) {
    const err = new Error(data.error || `HTTP ${res.status}`);
    err.hint = data.hint;
    throw err;
  }
  return data;
}

function renderGutter(ta, gutter) {
  const n = ta.value.split('\n').length;
  gutter.textContent = Array.from({ length: n }, (_, i) => i + 1).join('\n');
}
function bindEditor(ta, gutter) {
  ta.addEventListener('input', () => renderGutter(ta, gutter));
  ta.addEventListener('scroll', () => { gutter.scrollTop = ta.scrollTop; });
}
bindEditor(buggyTa, $('gutter-buggy'));

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

function renderProblem() {
  $('problem-title').textContent = PROBLEM.title;
  const body = $('problem-body');
  const shown = currentStatementText();
  const junk = /^(window\.|function |gtag\(|var |let |const )/m.test((PROBLEM.body || '').trim());
  body.textContent = shown || '(trống)';
  body.classList.toggle('err', junk || !PROBLEM.body);
  body.classList.toggle('vi', stmtLang === 'vi');
  $('code-constraints').value = PROBLEM.constraints || 'input_format: []\n';
  syncStmtLangButtons();
  if (!PROBLEM.samples.length) {
    $('samples').innerHTML = '<div class="sample-item"><div class="lab">CHƯA CÓ SAMPLE</div><pre>—</pre></div>';
    return;
  }
  $('samples').innerHTML = PROBLEM.samples.map((s, i) => `
    <div class="sample-item">
      <div class="lab">SAMPLE #${i + 1} · INPUT</div>
      <pre>${escapeHtml(s.input)}</pre>
      <div class="lab">OUTPUT</div>
      <pre>${escapeHtml(s.output)}</pre>
    </div>`).join('');
}

async function showStatementVi() {
  if (!PROBLEM.body || PROBLEM.body.length < 20) {
    setIngestStatus('Hãy TẢI ĐỀ trước khi dịch.', 'err');
    return;
  }
  const btn = $('btn-stmt-vi');
  if (PROBLEM.bodyVi) {
    stmtLang = 'vi';
    renderProblem();
    setIngestStatus('Đang xem bản tiếng Việt (cache).', 'ok');
    return;
  }
  btn.disabled = true;
  const prev = btn.textContent;
  btn.textContent = 'ĐANG DỊCH…';
  setIngestStatus('Đang dịch STATEMENT sang tiếng Việt…', '');
  try {
    const data = await apiIngest('/api/translate/vi', { text: PROBLEM.body });
    PROBLEM.bodyVi = data.translated || '';
    stmtLang = 'vi';
    renderProblem();
    setIngestStatus(`Đã dịch (${data.via}) · TIẾNG VIỆT`, 'ok');
  } catch (e) {
    setIngestStatus(e.message || 'Dịch thất bại', 'err');
    stmtLang = 'en';
    syncStmtLangButtons();
  } finally {
    btn.textContent = prev;
    btn.disabled = false;
  }
}

$('btn-stmt-en')?.addEventListener('click', () => {
  stmtLang = 'en';
  renderProblem();
  setIngestStatus('STATEMENT · English', 'ok');
});
$('btn-stmt-vi')?.addEventListener('click', () => { showStatementVi(); });

function loadCode() {
  const s = SAMPLES[lang];
  buggyTa.value = s.buggy;
  $('title-buggy').textContent = `solution.${s.ext} — bản cần kiểm thử`;
  renderGutter(buggyTa, $('gutter-buggy'));
}

document.querySelectorAll('.lang-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    if (running) return;
    document.querySelectorAll('.lang-btn').forEach((b) => b.classList.remove('active'));
    btn.classList.add('active');
    lang = btn.dataset.lang;
    $('panel-pipeline').hidden = true;
    $('panel-results').hidden = true;
    loadCode();
  });
});

$('btn-fetch').addEventListener('click', async () => {
  const btn = $('btn-fetch');
  const url = $('cf-url').value.trim();
  if (!url) {
    setIngestStatus('Nhập URL Codeforces trước.', 'err');
    return;
  }
  btn.disabled = true;
  btn.textContent = 'ĐANG TẢI...';
  setIngestStatus('Đang fetch + parse đề…', '');
  setHudMode('INGEST // FETCHING', false);
  try {
    const data = await apiIngest('/api/ingest/url', { url });
    applyProblem(data.problem, 'URL');
    setIngestStatus(
      `OK · ${PROBLEM.title} · ${PROBLEM.samples.length} sample`,
      'ok'
    );
  } catch (e) {
    setIngestStatus((e.message || 'Lỗi tải đề') + (e.hint ? ' — ' + e.hint : ''), 'err');
    setHudMode('INGEST // FAIL → DÁN TAY', false);
    const box = $('paste-box');
    if (box) box.open = true;
  } finally {
    btn.textContent = 'TẢI ĐỀ';
    btn.disabled = false;
  }
});

$('btn-paste').addEventListener('click', async () => {
  const btn = $('btn-paste');
  const text = $('problem-paste').value;
  btn.disabled = true;
  setIngestStatus('Đang parse đề dán…', '');
  try {
    const data = await apiIngest('/api/ingest/paste', { text });
    applyProblem(data.problem, 'PASTE');
    setIngestStatus(
      `OK (dán tay) · ${PROBLEM.title} · ${PROBLEM.samples.length} sample`,
      'ok'
    );
  } catch (e) {
    setIngestStatus(e.message || 'Parse thất bại', 'err');
  } finally {
    btn.disabled = false;
  }
});

// Kiểm tra API sống; tự thử tải URL mặc định nếu có
(async () => {
  renderProblem();
  loadCode();
  try {
    const h = await fetch('/api/health').then((r) => r.json());
    if (h.ok) setHudMode('INGEST // API READY', true);
  } catch {
    setHudMode('INGEST // OFF (chạy serve_web.py)', false);
    setIngestStatus('Chưa có API — chạy: python scripts/serve_web.py', 'err');
  }
})();

/* ==================================================================
   CFG 3D — 1 node = 1 test đã sinh (số node = suite thật)
   ================================================================== */
const CFG = {
  nodes: [], group: null, renderer: null, camera: null, scene: null,
  started: false, selected: null, raycaster: null, pointer: null,
  tests: [], edgeMat: null, backMat: null, mode: 'tests'
};
const COL_UNCOVERED = 0xff4f5e;
const COL_COVERED = 0x00ff9c;
const COL_SELECT = 0xffb347;
const COL_EDGE = 0x14483a;
const COL_NEUTRAL = 0x00d0ff; // node CFG khi chưa có dữ liệu coverage
const COL_BACK = 0xffb347;    // cạnh quay lui của vòng lặp
const LEGEND_TESTS = $('cfg-legend')?.innerHTML || '';
const LEGEND_GRAPH = '<span class="c-err">đỏ: chưa phủ</span> · <span class="c-ok">xanh: đã phủ</span> · ' +
  '<span class="c-click">click node = dòng code</span>';

/** Màu gốc của node (để trả lại sau khi bỏ chọn). */
function baseColor(mesh) {
  return mesh.userData.color ?? (mesh.userData.covered ? COL_COVERED : COL_UNCOVERED);
}

function testToInfo(t) {
  const ok = !!t.ok;
  return {
    branch: `T${t.id}`,
    line: ok ? 'PASS vs oracle' : `BUG · ${t.kind || 'fail'}`,
    test: String(t.input ?? '').trim() || '(empty)',
    note: ok
      ? 'Test sinh bởi generator — user khớp brute.'
      : `Fail: user=${JSON.stringify(t.user ?? '')} brute=${JSON.stringify(t.brute ?? '')}`
  };
}

function showNodePanel(info, covered) {
  const panel = $('node-panel');
  panel.hidden = false;
  $('node-label').textContent = `NODE // ${info.branch}`;
  $('node-meta').textContent = `${info.line}\n${info.note}`;
  $('node-test').textContent = info.test;
  $('node-test-lab').textContent = info.testLabel || 'TESTCASE (STDIN)';
  const st = $('node-status');
  if (info.status) {
    st.className = info.status.cls;
    st.textContent = info.status.text;
  } else if (covered) {
    st.className = 'covered';
    st.textContent = 'PASS — user output khớp oracle trên test này.';
  } else {
    st.className = 'uncovered';
    st.textContent = 'FAIL/BUG — test này bắt lỗi (hoặc crash/timeout).';
  }
}

function hideNodePanel() {
  $('node-panel').hidden = true;
  if (CFG.selected) {
    const was = baseColor(CFG.selected);
    CFG.selected.material.color.setHex(was);
    CFG.selected.material.emissive.setHex(was);
    CFG.selected.scale.set(1, 1, 1);
    CFG.selected = null;
  }
}

function selectNode(mesh) {
  if (CFG.selected && CFG.selected !== mesh) {
    const was = baseColor(CFG.selected);
    CFG.selected.material.color.setHex(was);
    CFG.selected.material.emissive.setHex(was);
    CFG.selected.scale.set(1, 1, 1);
  }
  CFG.selected = mesh;
  mesh.material.color.setHex(COL_SELECT);
  mesh.material.emissive.setHex(COL_SELECT);
  mesh.material.emissiveIntensity = 0.7;
  mesh.scale.set(1.45, 1.45, 1.45);
  showNodePanel(mesh.userData.info, mesh.userData.covered);
}

function setCfgCount(n, unit = 'test') {
  const el = $('cfg-count');
  if (el) el.textContent = `${n} ${unit}`;
}

function setCfgMode(mode) {
  CFG.mode = mode;
  const el = $('cfg-legend');
  if (el) el.innerHTML = mode === 'graph' ? LEGEND_GRAPH : LEGEND_TESTS;
}

/** Chia N test thành các tầng CFG (tăng dần rồi thu). */
function layersForCount(n) {
  if (n <= 0) return [];
  if (n === 1) return [1];
  const layers = [];
  let left = n;
  let w = 1;
  let growing = true;
  while (left > 0) {
    const take = Math.min(w, left);
    layers.push(take);
    left -= take;
    if (growing) {
      if (w >= 5) growing = false;
      else w += 1;
    } else {
      w = Math.max(1, w - 1);
    }
  }
  return layers;
}

function clearCfgNodes() {
  hideNodePanel();
  if (!CFG.group) return;
  while (CFG.group.children.length) {
    const ch = CFG.group.children[0];
    CFG.group.remove(ch);
    if (ch.geometry) ch.geometry.dispose();
    // edgeMat/backMat dùng chung — chỉ dispose material riêng của node
    if (ch.material && ch.material !== CFG.edgeMat && ch.material !== CFG.backMat) ch.material.dispose();
  }
  CFG.nodes = [];
}

/** Dựng lại graph: đúng bằng số test pipeline đã sinh. */
function rebuildCfgFromTests(tests) {
  initCfg3d();
  if (!CFG.group) return;
  const list = Array.isArray(tests) ? tests : [];
  CFG.tests = list;
  clearCfgNodes();
  setCfgMode('tests');
  setCfgCount(list.length);
  if (!list.length) return;

  const layers = layersForCount(list.length);
  const layerNodes = [];
  let seed = 7 + list.length * 13;
  const rand = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  let nodeIdx = 0;
  const depth = layers.length;

  layers.forEach((count, li) => {
    const row = [];
    for (let i = 0; i < count; i++) {
      const t = list[nodeIdx];
      const covered = !!t.ok;
      const col = covered ? COL_COVERED : COL_UNCOVERED;
      const geo = new THREE.SphereGeometry(0.14, 18, 18);
      const mat = new THREE.MeshPhongMaterial({
        color: col,
        emissive: col,
        emissiveIntensity: covered ? 0.55 : 0.35
      });
      const mesh = new THREE.Mesh(geo, mat);
      const spread = count > 1 ? (i / (count - 1) - 0.5) * 3.6 : 0;
      const ySpan = Math.max(0.55, 4.2 / Math.max(depth, 1));
      mesh.position.set(
        spread + (rand() - 0.5) * 0.45,
        2.0 - li * ySpan + (rand() - 0.5) * 0.25,
        (rand() - 0.5) * 1.6
      );
      mesh.userData = { info: testToInfo(t), covered, idx: nodeIdx, test: t };
      nodeIdx += 1;
      CFG.group.add(mesh);
      row.push(mesh);
      CFG.nodes.push(mesh);
    }
    layerNodes.push(row);
  });

  const edgeMat = CFG.edgeMat || new THREE.LineBasicMaterial({
    color: COL_EDGE, transparent: true, opacity: 0.85
  });
  CFG.edgeMat = edgeMat;
  for (let li = 0; li < layerNodes.length - 1; li++) {
    layerNodes[li].forEach((from) => {
      const targets = layerNodes[li + 1].filter(() => rand() > 0.35);
      if (!targets.length) targets.push(layerNodes[li + 1][0]);
      targets.forEach((to) => {
        const geo = new THREE.BufferGeometry().setFromPoints([from.position, to.position]);
        CFG.group.add(new THREE.Line(geo, edgeMat));
      });
    });
  }

  // Camera zoom theo số node
  if (CFG.camera) {
    CFG.camera.position.z = Math.min(11, Math.max(5.5, 5 + list.length * 0.12));
  }
}

/* CFG thật (libclang, result.cfg_graph): 1 node = 1 khối/điều kiện/vòng lặp của hàm.
   Tầng = đường dài nhất từ entry trên đồ thị đã bỏ cạnh 'back' (DAG) → luồng chảy từ trên xuống. */
function cfgLayers(fn) {
  const out = new Map();
  const indeg = new Map(fn.nodes.map((n) => [n.id, 0]));
  (fn.edges || []).forEach((e) => {
    if (e.label === 'back' || !indeg.has(e.src) || !indeg.has(e.dst)) return;
    if (!out.has(e.src)) out.set(e.src, []);
    out.get(e.src).push(e.dst);
    indeg.set(e.dst, indeg.get(e.dst) + 1);
  });
  const depth = new Map();
  const queue = fn.nodes.filter((n) => indeg.get(n.id) === 0).map((n) => n.id);
  queue.forEach((id) => depth.set(id, 0));
  while (queue.length) {
    const u = queue.shift();
    (out.get(u) || []).forEach((v) => {
      depth.set(v, Math.max(depth.get(v) ?? 0, depth.get(u) + 1));
      indeg.set(v, indeg.get(v) - 1);
      if (indeg.get(v) === 0) queue.push(v);
    });
  }
  let maxD = 0;
  fn.nodes.forEach((n) => { if (n.kind !== 'exit' && indeg.get(n.id) === 0) maxD = Math.max(maxD, depth.get(n.id)); });
  const layers = [];
  fn.nodes.forEach((n) => {
    // exit luôn ở đáy; node còn trong chu trình (goto) → tầng cuối
    const d = n.kind === 'exit' || indeg.get(n.id) > 0 ? maxD + 1 : depth.get(n.id);
    (layers[d] = layers[d] || []).push(n);
  });
  return layers.filter(Boolean);
}

function cfgCodeLines(start, end) {
  const lines = String(LAST_RUN.source || '').split('\n');
  const out = [];
  for (let no = start; no <= Math.min(end, start + 11); no++) {
    if (lines[no - 1] !== undefined) out.push(`${String(no).padStart(4)} | ${lines[no - 1]}`);
  }
  return out.join('\n');
}

function cfgNodeInfo(fn, n) {
  const span = n.end > n.start ? `${n.start}–${n.end}` : `${n.start}`;
  const status = n.covered === true
    ? { cls: 'covered', text: 'ĐÃ PHỦ — ít nhất một test chạy qua node này.' }
    : n.covered === false
      ? { cls: 'uncovered', text: 'CHƯA PHỦ — chưa test nào chạy tới node này.' }
      : { cls: '', text: 'Chưa có dữ liệu coverage cho node này.' };
  return {
    branch: `${fn.name} #${n.id}`,
    line: `${String(n.kind || '').toUpperCase()} · dòng ${span}`,
    note: n.label || '',
    test: cfgCodeLines(n.start, n.end) || n.label || '(trống)',
    testLabel: 'CODE (DÒNG NGUỒN)',
    status
  };
}

function cfgGeometry(kind) {
  if (kind === 'cond' || kind === 'loop') return new THREE.OctahedronGeometry(0.17);
  if (kind === 'block') return new THREE.BoxGeometry(0.2, 0.2, 0.2);
  return new THREE.SphereGeometry(0.14, 18, 18); // entry / exit
}

/** Dựng CFG thật: mỗi hàm một cột, node tô theo covered (nếu có). Trả về số node. */
function rebuildCfgFromGraph(graph) {
  initCfg3d();
  if (!CFG.group) return 0;
  const fns = (graph.functions || []).filter((f) => Array.isArray(f.nodes) && f.nodes.length);
  CFG.tests = [];
  clearCfgNodes();
  setCfgMode('graph');
  let seed = 11;
  const rand = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const placed = [];
  const posByFn = new Map(); // hàm → (id node → vị trí)
  let offsetX = 0;
  fns.forEach((fn) => {
    const layers = cfgLayers(fn);
    const width = Math.max(...layers.map((l) => l.length)) * 0.7;
    const byId = new Map();
    layers.forEach((layer, li) => layer.forEach((n, i) => {
      const p = { x: offsetX + width / 2 + (i - (layer.length - 1) / 2) * 0.7, y: -li * 0.6, z: (rand() - 0.5) * 0.9 };
      byId.set(n.id, p);
      placed.push({ fn, n, p });
    }));
    posByFn.set(fn, byId);
    offsetX += width + 0.9;
  });
  if (!placed.length) {
    setCfgCount(0, 'node CFG');
    return 0;
  }
  // Co giãn vào hộp 6.4 × 3.8 quanh tâm nhìn của camera (y = 0.4), camera cách cố định
  const xs = placed.map((o) => o.p.x), ys = placed.map((o) => o.p.y);
  const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
  const k = Math.min(1.3, 6.4 / Math.max(Math.max(...xs) - Math.min(...xs), 0.1),
    3.8 / Math.max(Math.max(...ys) - Math.min(...ys), 0.1));
  placed.forEach(({ fn, n, p }) => {
    const color = n.covered === true ? COL_COVERED : n.covered === false ? COL_UNCOVERED : COL_NEUTRAL;
    const mat = new THREE.MeshPhongMaterial({ color, emissive: color, emissiveIntensity: n.covered === false ? 0.35 : 0.55 });
    const mesh = new THREE.Mesh(cfgGeometry(n.kind), mat);
    mesh.position.set((p.x - cx) * k, (p.y - cy) * k + 0.4, p.z);
    p.v = mesh.position;
    mesh.userData = { info: cfgNodeInfo(fn, n), covered: n.covered === true, color };
    CFG.group.add(mesh);
    CFG.nodes.push(mesh);
  });
  CFG.edgeMat = CFG.edgeMat || new THREE.LineBasicMaterial({ color: COL_EDGE, transparent: true, opacity: 0.85 });
  CFG.backMat = CFG.backMat || new THREE.LineBasicMaterial({ color: COL_BACK, transparent: true, opacity: 0.55 });
  fns.forEach((fn) => {
    (fn.edges || []).forEach((e) => {
      const a = posByFn.get(fn).get(e.src), b = posByFn.get(fn).get(e.dst);
      if (!a || !b) return;
      const geo = new THREE.BufferGeometry().setFromPoints([a.v, b.v]);
      CFG.group.add(new THREE.Line(geo, e.label === 'back' ? CFG.backMat : CFG.edgeMat));
    });
  });
  setCfgCount(placed.length, `node CFG · ${fns.length} hàm`);
  if (CFG.camera) CFG.camera.position.z = 5.8;
  return placed.length;
}

/** CFG thật nếu backend gửi cfg_graph, ngược lại layout cũ "1 node = 1 test". */
function rebuildCfg(result) {
  if (result.cfg_graph && Array.isArray(result.cfg_graph.functions) && result.cfg_graph.functions.length) {
    const n = rebuildCfgFromGraph(result.cfg_graph);
    return `[cfg] ${n} node = CFG thật (libclang), màu theo coverage`;
  }
  if (Array.isArray(result.tests) && result.tests.length) {
    rebuildCfgFromTests(result.tests);
    return `[cfg] ${result.tests.length} node = ${result.tests.length} test đã sinh`;
  }
  return '';
}

function initCfg3d() {
  if (CFG.started || typeof THREE === 'undefined') return;
  CFG.started = true;

  const box = $('cfg3d');
  const W = box.clientWidth, H = box.clientHeight;

  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x060a0c, 6, 14);

  const camera = new THREE.PerspectiveCamera(50, W / H, 0.1, 100);
  camera.position.set(0, 0.4, 7);

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setSize(W, H);
  box.appendChild(renderer.domElement);

  scene.add(new THREE.AmbientLight(0xffffff, 0.55));
  const pt = new THREE.PointLight(0x00ff9c, 0.8);
  pt.position.set(4, 5, 6);
  scene.add(pt);

  const group = new THREE.Group();
  scene.add(group);

  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  CFG.raycaster = raycaster;
  CFG.pointer = pointer;

  let dragging = false, moved = false, px = 0, py = 0;

  function setPointer(clientX, clientY) {
    const rect = box.getBoundingClientRect();
    pointer.x = ((clientX - rect.left) / rect.width) * 2 - 1;
    pointer.y = -((clientY - rect.top) / rect.height) * 2 + 1;
  }

  function pickNode(clientX, clientY) {
    setPointer(clientX, clientY);
    raycaster.setFromCamera(pointer, camera);
    const hits = raycaster.intersectObjects(CFG.nodes);
    if (hits.length) selectNode(hits[0].object);
    else hideNodePanel();
  }

  box.addEventListener('mousedown', (e) => {
    dragging = true; moved = false; px = e.clientX; py = e.clientY;
  });
  window.addEventListener('mouseup', (e) => {
    if (dragging && !moved) pickNode(e.clientX, e.clientY);
    dragging = false;
  });
  window.addEventListener('mousemove', (e) => {
    if (!dragging) return;
    if (Math.abs(e.clientX - px) + Math.abs(e.clientY - py) > 4) moved = true;
    group.rotation.y += (e.clientX - px) * 0.006;
    group.rotation.x += (e.clientY - py) * 0.004;
    group.rotation.x = Math.max(-0.9, Math.min(0.9, group.rotation.x));
    px = e.clientX; py = e.clientY;
  });
  box.addEventListener('wheel', (e) => {
    e.preventDefault();
    camera.position.z = Math.max(4, Math.min(14, camera.position.z + e.deltaY * 0.004));
  }, { passive: false });

  box.addEventListener('touchstart', (e) => {
    dragging = true; moved = false;
    px = e.touches[0].clientX; py = e.touches[0].clientY;
  }, { passive: true });
  window.addEventListener('touchend', (e) => {
    if (dragging && !moved && e.changedTouches[0]) {
      pickNode(e.changedTouches[0].clientX, e.changedTouches[0].clientY);
    }
    dragging = false;
  });
  window.addEventListener('touchmove', (e) => {
    if (!dragging) return;
    const t = e.touches[0];
    if (Math.abs(t.clientX - px) + Math.abs(t.clientY - py) > 4) moved = true;
    group.rotation.y += (t.clientX - px) * 0.006;
    group.rotation.x += (t.clientY - py) * 0.004;
    px = t.clientX; py = t.clientY;
  }, { passive: true });

  window.addEventListener('resize', () => {
    const w = box.clientWidth, h = box.clientHeight;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  });

  $('node-close').addEventListener('click', hideNodePanel);

  CFG.group = group; CFG.renderer = renderer; CFG.camera = camera; CFG.scene = scene;

  (function animate() {
    requestAnimationFrame(animate);
    if (!dragging && !reducedMotion) group.rotation.y += 0.0028;
    renderer.render(scene, camera);
  })();
}

/** Fallback khi chưa có danh sách test: tô theo % coverage. */
function coverCfg(percent) {
  if (CFG.mode === 'graph') return; // CFG thật đã tô theo covered từng node
  if (CFG.tests.length) {
    CFG.nodes.forEach((m) => {
      const covered = !!m.userData.covered;
      if (CFG.selected === m) return;
      m.material.color.setHex(covered ? COL_COVERED : COL_UNCOVERED);
      m.material.emissive.setHex(covered ? COL_COVERED : COL_UNCOVERED);
      m.material.emissiveIntensity = covered ? 0.55 : 0.35;
    });
    return;
  }
  const k = Math.round((percent / 100) * CFG.nodes.length);
  CFG.nodes.forEach((m, i) => {
    const covered = i < k;
    m.userData.covered = covered;
    if (CFG.selected === m) return;
    m.material.color.setHex(covered ? COL_COVERED : COL_UNCOVERED);
    m.material.emissive.setHex(covered ? COL_COVERED : COL_UNCOVERED);
    m.material.emissiveIntensity = covered ? 0.55 : 0.35;
  });
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let LAST_RUN = { run_id: null, result: null, source: '' };
let CHAT_HISTORY = []; // [{role, content}] gửi kèm /api/ask cho câu hỏi nối tiếp
let chatBusy = false;
let LAST_PROTOCOL = [];

const STAGE_MAP = {
  ingest: 0,
  solver: 1,
  static: 2,
  gen: 3,
  generator: 3,
  sandbox: 4,
  oracle: 5,
  explainer: 6,
  answer_gate: 6,
  scorer: 6,
  judge: 6,
  report: 6,
  localize: 5,
  complexity: 4
};

function setStage(i, state) {
  document.querySelectorAll('.stage').forEach((el) => {
    const k = Number(el.dataset.stage);
    if (k < i) el.className = 'stage done';
    else if (k === i) el.className = 'stage ' + state;
    else el.className = 'stage';
  });
}

function log(cls, text) {
  const line = document.createElement('div');
  line.className = cls;
  line.textContent = text;
  $('console').appendChild(line);
  $('console').scrollTop = $('console').scrollHeight;
}

function stageClass(name) {
  if (name === 'sandbox' || name === 'oracle' || name === 'judge') return 't-sandbox';
  if (name === 'solver' || name === 'explainer' || name === 'scorer') return 't-explainer';
  if (name === 'gen' || name === 'generator') return 't-gen';
  if (name === 'answer_gate') return 't-warn';
  return 't-static';
}

function buildRunPayload(hint) {
  return {
    language: lang,
    code: buggyTa.value,
    reference: ($('code-reference')?.value || '').trim() || undefined,
    hint: !!hint,
    problem: {
      title: PROBLEM.title,
      statement: PROBLEM.body,
      samples: PROBLEM.samples,
      constraints_yaml: $('code-constraints').value || PROBLEM.constraints,
      source_url: PROBLEM.url || $('cf-url').value.trim()
    }
  };
}

async function apiRun(payload) {
  const res = await fetch('/api/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok || !data.ok) {
    const err = new Error(data.error || `HTTP ${res.status}`);
    err.hint = data.hint;
    err.detail = data.detail;
    throw err;
  }
  return data;
}

async function replayStages(result) {
  const stages = result.stages || [];
  for (const s of stages) {
    const st = STAGE_MAP[s.stage] ?? 4;
    setStage(st, 'running');
    await sleep(reducedMotion ? 40 : 220);
    log(stageClass(s.stage), `[${s.stage}] ${s.msg}`);
    if (s.stage === 'generator' || s.stage === 'gen') {
      const msg = rebuildCfg(result);
      if (msg) log('t-gen', msg);
    }
    if (s.stage === 'sandbox' && typeof result.coverage_estimate === 'number') {
      setCoverageUi(result);
      if (!rebuildCfg(result)) coverCfg(result.coverage_estimate);
    }
  }
  if (result.bugs && result.bugs.length) {
    setStage(5, 'running');
    const b0 = result.bugs[0];
    log('t-warn', `[oracle] !! ${b0.kind} @ stdin=${JSON.stringify(b0.input)} user=${b0.user} brute=${b0.brute}`);
    await sleep(reducedMotion ? 40 : 200);
  }
  setStage(6, 'done');
  rebuildCfg(result);
  if (typeof result.coverage_estimate === 'number') {
    setCoverageUi(result);
    coverCfg(result.coverage_estimate);
  }
}

function setCoverageUi(result) {
  const pct = result.coverage_estimate;
  const src = result.coverage_source || (result.coverage_llvm ? 'llvm-cov' : 'pass_rate');
  const label = $('cov-label');
  if (label) {
    label.textContent = src === 'llvm-cov' ? 'BRANCH COVERAGE' : 'PASS RATE (vs oracle)';
  }
  $('cov-num').textContent = pct + '%';
  $('cov-fill').style.width = pct + '%';
}

$('btn-run').addEventListener('click', async () => {
  if (running) return;
  if (!problemLoaded || !PROBLEM.samples.length) {
    alert('Hãy TẢI ĐỀ (có sample) trước khi chạy pipeline.');
    return;
  }
  if (!buggyTa.value.trim()) {
    alert('Code người dùng trống.');
    return;
  }
  running = true;
  $('btn-run').disabled = true;

  $('console').innerHTML = '';
  $('cov-num').textContent = '0%';
  $('cov-fill').style.width = '0%';
  if ($('cov-label')) $('cov-label').textContent = 'COVERAGE / PASS RATE';
  $('panel-results').hidden = true;
  if ($('scorecard')) $('scorecard').hidden = true;
  if ($('icpc-protocol')) $('icpc-protocol').hidden = true;
  $('panel-pipeline').hidden = false;
  if (CFG.started) hideNodePanel();
  $('panel-pipeline').scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' });

  initCfg3d();
  rebuildCfgFromTests([]); // chờ suite thật từ backend
  setCfgCount(0);
  setStage(0, 'running');
  log('t-static', '[icpc] nộp bài → compile → chấm test (/api/run) ...');
  setHudMode('ICPC JUDGE // RUNNING', false);

  try {
    const payload = buildRunPayload(false);
    const data = await apiRun(payload);
    LAST_RUN = { run_id: data.run_id, result: data.result, source: payload.code };
    await replayStages(data.result);
    showResults(data.result);
    setHudMode(`PIPELINE // OK · ${(data.result.bugs || []).length} BUG`, true);
  } catch (e) {
    log('t-warn', `[error] ${e.message || e}`);
    if (e.hint) log('t-static', `[hint] ${e.hint}`);
    setHudMode('PIPELINE // FAIL', false);
    setIngestStatus(e.message || 'Pipeline lỗi', 'err');
  } finally {
    running = false;
    $('btn-run').disabled = false;
  }
});

const DIM_LABELS = {
  correctness: 'Correctness',
  edge_cases: 'Edge cases',
  robustness: 'Robustness',
  contest_style: 'Contest style'
};

function renderIcpcProtocol(icpc) {
  const box = $('icpc-protocol');
  if (!box) return;
  if (!icpc || !Array.isArray(icpc.protocol)) {
    box.hidden = true;
    LAST_PROTOCOL = [];
    return;
  }
  box.hidden = false;
  LAST_PROTOCOL = icpc.protocol;
  const meta = $('icpc-proto-meta');
  if (meta) {
    meta.textContent = [
      `id=${icpc.submission_id || '—'}`,
      icpc.language || '',
      icpc.compiler || '',
      `${icpc.tests_passed ?? 0}/${icpc.tests_total ?? 0} AC`,
      icpc.source_sha256 ? `sha=${String(icpc.source_sha256).slice(0, 12)}` : null,
      icpc.executed_exact === false ? 'NOT-EXACT' : 'exact-source',
      `TL=${icpc.time_limit_ms || 2000}ms`,
      `ML=${icpc.memory_limit_mb || 256}MB`
    ].filter(Boolean).join(' · ');
  }
  const rows = icpc.protocol.map((p, idx) => {
    const v = (p.verdict || '?').toUpperCase();
    const cls = v.toLowerCase();
    const summary = p.name === 'compile'
      ? '(compile)'
      : [
          p.stdin ? `in:${p.stdin}` : null,
          p.expected ? `exp:${p.expected}` : (p.stdout ? `out:${p.stdout}` : null)
        ].filter(Boolean).join(' · ') || '—';
    return `<tr>
      <td>${escapeHtml(String(p.id))}</td>
      <td><span class="icpc-v ${cls}">${escapeHtml(v)}</span></td>
      <td class="icpc-summary">${escapeHtml(summary)}</td>
      <td><button type="button" class="btn-io-detail" data-proto-idx="${idx}">Chi tiết</button></td>
    </tr>`;
  }).join('');
  $('icpc-tbody').innerHTML = rows || '<tr><td colspan="4">Không có test</td></tr>';
}

function openIoDetail(idx) {
  const p = LAST_PROTOCOL[idx];
  const modal = $('io-modal');
  if (!p || !modal) return;
  const v = (p.verdict || '?').toUpperCase();
  $('io-modal-title').textContent = p.name === 'compile'
    ? 'Chi tiết biên dịch'
    : `Chi tiết test #${p.id}`;
  $('io-modal-meta').innerHTML =
    `<span class="icpc-v ${v.toLowerCase()}">${escapeHtml(v)}</span>` +
    (p.verdict_name ? ` <span class="muted">${escapeHtml(p.verdict_name)}</span>` : '') +
    (p.message ? ` · ${escapeHtml(String(p.message))}` : '');
  $('io-detail-in').textContent = String(p.stdin_full || p.stdin || p.message || '(empty)').trim() || '(empty)';
  $('io-detail-out').textContent = String(p.stdout_full || p.stdout || '—').trim() || '—';
  $('io-detail-exp').textContent = String(p.expected_full || p.expected || '').trim()
    || (String(p.verdict || '').toUpperCase() === 'JE' ? '(không có Expected — oracle thiếu)' : '—');
  modal.hidden = false;
  document.body.classList.add('io-modal-open');
}

function closeIoDetail() {
  const modal = $('io-modal');
  if (!modal) return;
  modal.hidden = true;
  document.body.classList.remove('io-modal-open');
}

function renderScorecard(scorecard) {
  const box = $('scorecard');
  if (!box) return;
  if (!scorecard) {
    box.hidden = true;
    return;
  }
  box.hidden = false;
  const v = scorecard.verdict || '—';
  $('sc-verdict').textContent = v;
  $('sc-verdict').className = 'scorecard-verdict v-' + String(v).toLowerCase();
  $('sc-total').textContent = `${scorecard.total ?? '—'}`;
  $('sc-label').textContent = scorecard.label || '—';
  const j = scorecard.judge || {};
  const meta = $('sc-judge-meta');
  if (meta) {
    const parts = [
      j.compiler || 'g++ -O2 -std=gnu++17 -pipe',
      (j.tests_total != null)
        ? `tests ${j.tests_passed ?? 0}/${j.tests_total}`
        : null,
      j.verdict_name || null
    ].filter(Boolean);
    meta.textContent = parts.join(' · ');
  }
  const dims = scorecard.dimensions || {};
  $('sc-dims').innerHTML = Object.keys(DIM_LABELS).map((key) => {
    const d = dims[key] || { score: 0, max: 1, note: '' };
    const pct = Math.max(0, Math.min(100, (100 * (d.score || 0)) / Math.max(d.max || 1, 1)));
    return `
      <div class="sc-dim">
        <div class="sc-dim-top">
          <span class="sc-dim-name">${DIM_LABELS[key]}</span>
          <span class="sc-dim-score">${escapeHtml(String(d.score))}/${escapeHtml(String(d.max))}</span>
        </div>
        <div class="sc-dim-bar"><div class="sc-dim-fill" style="width:${pct}%"></div></div>
        <div class="sc-dim-note">${escapeHtml(d.note || '')}</div>
      </div>`;
  }).join('');
  $('sc-coach').textContent = scorecard.coach || '';
}

function showResults(result) {
  CHAT_HISTORY = [];
  const bugs = result.bugs || [];
  const file = `solution.${SAMPLES[lang].ext}`;
  const gate = result.answer_gate || {};
  renderIcpcProtocol(result.icpc);
  renderScorecard(result.scorecard);

  // Compilation Error — hiện stderr Clang/lint
  const ce = result.compile_error || (bugs[0]?.kind === 'compile_error' ? {
    via: 'compiler',
    stderr: bugs[0].stderr || result.explanation || ''
  } : null);
  if (ce || (result.scorecard && result.scorecard.verdict === 'CE')) {
    const stderr = ce?.stderr || result.scorecard?.compile_stderr || result.explanation || '';
    const via = ce?.via || 'compiler';
    $('bug-list').innerHTML = `
      <div class="bug-item active">
        <span class="bug-kind">[CE]</span>
        <h4>Compilation Error</h4>
        <p>${file} — ${escapeHtml(via)} từ chối biên dịch</p>
      </div>`;
    $('bug-detail').innerHTML = `
      <h3>COMPILATION ERROR (CE)</h3>
      <p class="sub">Giống ICPC: compiler từ chối → dừng, không chạy test. Sửa cú pháp rồi nộp lại.</p>
      <div class="evidence">
        <div class="evi-card">
          <div class="evi-title">${via === 'lint' || via === 'no-compiler' ? 'JUDGE LOG' : 'COMPILER LOG'}${via === 'docker' || via === 'g++' ? ' · g++ -O2 -std=gnu++17' : ''} (${escapeHtml(via)})</div>
          <div class="evi-body"><pre class="ce-pre">${escapeHtml(stderr)}</pre></div>
        </div>
      </div>
      ${chatHtml('ICPC JUDGE', result.scorecard?.coach || result.explanation || 'CE')}
      ${renderGateHtml(gate)}`;
    $('panel-results').hidden = false;
    $('panel-results').scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' });
    bindChat();
    bindGateButtons(gate);
    return;
  }

  if (!bugs.length) {
    $('bug-list').innerHTML = `
      <div class="bug-item active">
        <span class="bug-kind">[OK]</span>
        <h4>Không tìm thấy mismatch</h4>
        <p>oracle=${result.oracle?.verified ? 'verified' : 'degraded'} · coverage~${result.coverage_estimate ?? '—'}%</p>
      </div>`;
    $('bug-detail').innerHTML = `
      <h3>KHÔNG CÓ BUG TRÊN BỘ TEST HIỆN TẠI</h3>
      <p class="sub">${escapeHtml(result.oracle?.note || '')}</p>
      ${insightCardsHtml(result)}
      ${chatHtml('SYSTEM', 'Suite hiện tại không phát hiện lệch so với oracle.')}
      ${renderGateHtml(gate)}`;
  } else {
    $('bug-list').innerHTML = bugs.map((b, i) => `
      <div class="bug-item ${i === 0 ? 'active' : ''}" data-bug="${i}">
        <span class="bug-kind">[${escapeHtml((b.kind || 'bug').toUpperCase())}]</span>
        <h4>stdin ${escapeHtml(String(b.input).trim())}</h4>
        <p>${file}${b.line ? ':' + b.line : ''} — user=${escapeHtml(String(b.user))} · brute=${escapeHtml(String(b.brute))}</p>
      </div>`).join('');

    const b0 = bugs[0];
    const expl = result.explanation || 'Không có giải thích.';
    $('bug-detail').innerHTML = `
      <h3>BUG #1 — ${escapeHtml(b0.kind || 'mismatch')}${b0.line ? ' · dòng ' + b0.line : ''}</h3>
      <p class="sub">${file} — differential testing vs ${result.config?.oracle_mode === 'reference' ? 'code tham chiếu' : 'brute-force đã verify sample'}</p>
      <div class="evidence">
        <div class="evi-card">
          <div class="evi-title">TESTCASE TÁI HIỆN (STDIN)</div>
          <div class="evi-body">${escapeHtml(String(b0.input).trim())}</div>
        </div>
        <div class="evi-card">
          <div class="evi-title">ĐỐI CHỨNG OUTPUT</div>
          <div class="evi-body">user code   -&gt; <span class="bad">${escapeHtml(String(b0.user))}</span>
brute-force -&gt; <span class="good">${escapeHtml(String(b0.brute))}</span></div>
        </div>
      </div>
      ${insightCardsHtml(result)}
      ${chatHtml('EXPLAINER', expl)}
      ${renderGateHtml(gate)}`;
  }

  $('panel-results').hidden = false;
  $('panel-results').scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' });

  bindChat();
  bindGateButtons(gate);
}

/** Thẻ bằng chứng thêm: định vị lỗi (sanitizer/SBFL), độ phức tạp thực nghiệm, LLM bù khoảng trống
 *  (theo loại mục tiêu) + độ phủ biên. */
function insightCardsHtml(result) {
  const cards = [];
  const loc = result.localization;
  if (loc) {
    const san = loc.sanitizer;
    const top = (loc.ranking || []).filter((r) => r.score > 0).slice(0, 5)
      .map((r) => `L${r.line} (${r.score})  ${r.code}`);
    cards.push(['ĐỊNH VỊ LỖI · SANITIZER / SBFL', [
      loc.line ? `→ dòng ${loc.line} [${loc.method}]: ${loc.code || ''}` : 'chưa định vị được dòng',
      san ? `${String(san.tool || '').toUpperCase()} ${san.kind}: ${san.message || ''}` : null,
      loc.tie_size > 1 ? `đồng hạng Ochiai ${loc.tie_size} dòng: ${(loc.tied_lines || []).join(', ')}` : null,
      ...top
    ].filter(Boolean).join('\n')]);
  }
  const cx = result.complexity;
  if (cx && (cx.points || []).length) {
    cards.push(['ĐỘ PHỨC TẠP (THỰC NGHIỆM)',
      `${cx.label ? `${cx.label} · k=${cx.slope} · R²=${cx.r2}` : 'chưa suy được bậc (thiếu điểm đo)'}\n` +
      `n=${cx.max_n}: ~${cx.predicted_seconds}s (TL ${cx.time_limit_s}s) → ${cx.verdict}`]);
  }
  const fill = result.llm_branch;
  const bd = result.boundary;
  const bdLine = bd && bd.percent_before != null
    ? `độ phủ biên ${bd.percent_before}% → ${bd.percent_after}% (${bd.eq_hit_after}/${bd.evaluated} điểm)`
    : bd ? `độ phủ biên: ${bd.note || 'không đo được'}` : null;
  if (fill) {
    const objs = Object.entries(fill.objectives || {}).map(([name, o]) =>
      `${name}: ${o.achieved}/${o.targets} đạt · ${o.calls} gọi · ${o.added_inputs} input` +
      (o.found_bug ? ' · LỘ LỖI' : '') + (o.note ? ` (${o.note})` : ''));
    cards.push(['LLM BÙ KHOẢNG TRỐNG', [
      `${fill.covered}/${fill.targets} mục tiêu · branch ${fill.percent_before}% → ${fill.percent_after}%`,
      bdLine,
      `${fill.llm_calls} lần gọi · ${fill.tokens} token · ${(fill.added_inputs || []).length} input mới`,
      ...objs
    ].filter(Boolean).join('\n')]);
  } else if (bdLine) {
    cards.push(['ĐỘ PHỦ BIÊN', bdLine]);
  }
  if (!cards.length) return '';
  return `<div class="evidence">${cards.map(([title, body]) => `
        <div class="evi-card">
          <div class="evi-title">${escapeHtml(title)}</div>
          <div class="evi-body">${escapeHtml(body)}</div>
        </div>`).join('')}
      </div>`;
}

function renderGateHtml(gate) {
  return `
    <div class="answer-gate" id="answer-gate">
      <h4>// ĐÁP ÁN &amp; GỢI Ý — ${gate.unlocked ? 'ĐÃ MỞ' : 'KHÓA'}</h4>
      <p class="gate-reason">${escapeHtml(gate.reason || '')}</p>
      <div class="gate-actions">
        <button type="button" id="btn-hint" class="btn-hint" ${gate.unlocked ? 'disabled' : ''}>CẦN GỢI Ý</button>
      </div>
      <div id="hint-box" class="hint-box" ${gate.unlocked && gate.hints?.length ? '' : 'hidden'}></div>
      <pre id="solution-box" class="solution-box" ${gate.unlocked && gate.solution ? '' : 'hidden'}></pre>
    </div>`;
}

function bindGateButtons(gate) {
  if (gate.unlocked) {
    fillGate(gate.reason, gate.hints || [], gate.solution || '');
  }
  $('btn-hint')?.addEventListener('click', async () => {
    const btn = $('btn-hint');
    btn.disabled = true;
    btn.textContent = 'ĐANG MỞ…';
    try {
      const res = await fetch('/api/hint', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ run_id: LAST_RUN.run_id })
      });
      const data = await res.json();
      if (!data.ok) throw new Error(data.error || 'hint fail');
      fillGate(data.reason, data.hints || [], data.solution || '');
    } catch (e) {
      setIngestStatus(e.message || 'Không mở được gợi ý', 'err');
      btn.disabled = false;
      btn.textContent = 'CẦN GỢI Ý';
    }
  });
}

function fillGate(reason, hints, solution) {
  const box = $('hint-box');
  const sol = $('solution-box');
  if (box) {
    box.hidden = false;
    box.innerHTML = `<p class="gate-reason">${escapeHtml(reason || '')}</p>` +
      (hints || []).map((h, i) => `<div class="hint-line">${i + 1}) ${escapeHtml(h)}</div>`).join('');
  }
  if (sol && solution) {
    sol.hidden = false;
    sol.textContent = solution;
  }
  const btn = $('btn-hint');
  if (btn) {
    btn.disabled = true;
    btn.textContent = 'ĐÃ MỞ';
  }
}

/* ---------- Hỏi đáp (/api/ask): trả lời dựa trên bằng chứng của lượt chạy ---------- */
const INTENT_VI = {
  why_wrong: 'TẠI SAO SAI',
  explain_flow: 'LUỒNG XỬ LÝ',
  optimize: 'TỐI ƯU',
  general: 'TỔNG QUAN'
};

function escapeAttr(s) {
  return escapeHtml(s).replace(/"/g, '&quot;');
}

function chatHtml(who, firstMsg) {
  return `
      <div class="chat">
        <h4>// EXPLAINER — HỎI ĐÁP</h4>
        <div id="chat-box">
          <div class="msg llm"><span class="who">${escapeHtml(who)}</span>${escapeHtml(firstMsg)}</div>
        </div>
        <div class="chat-input">
          <input id="chat-text" type="text"
                 placeholder="hỏi: tại sao sai? · luồng hàm main như thế nào? · tối ưu được không? · dòng 12...">
          <button id="chat-send" type="button">GỬI</button>
        </div>
      </div>`;
}

function bindChat() {
  $('chat-send')?.addEventListener('click', sendChat);
  $('chat-text')?.addEventListener('keydown', (e) => { if (e.key === 'Enter') sendChat(); });
}

function qaBubble(data) {
  const src = String(LAST_RUN.source || '').split('\n');
  const chips = (data.focus_lines || []).map((ln) =>
    `<span class="focus-chip" title="${escapeAttr((src[ln - 1] || '').trim())}">dòng ${escapeHtml(String(ln))}</span>`
  ).join('');
  const who = `EXPLAINER · ${INTENT_VI[data.intent] || data.intent || '?'} · ${data.llm ? 'LLM' : 'OFFLINE'}`;
  return `<div class="msg llm"><span class="who">${escapeHtml(who)}</span>` +
    `<div class="qa-text">${escapeHtml(data.answer || '')}</div>` +
    (chips ? `<div class="focus-chips">${chips}</div>` : '') +
    `<details class="qa-evi"><summary>bằng chứng (JSON)</summary>` +
    `<pre>${escapeHtml(JSON.stringify(data.evidence || {}, null, 2))}</pre></details></div>`;
}

async function sendChat() {
  const input = $('chat-text');
  const text = input?.value.trim();
  if (!text || chatBusy) return;
  input.value = '';
  const box = $('chat-box');
  const btn = $('chat-send');
  box.insertAdjacentHTML('beforeend',
    `<div class="msg user"><span class="who">USER</span>${escapeHtml(text)}</div>`);
  const pending = document.createElement('div');
  pending.className = 'msg llm pending';
  pending.innerHTML = '<span class="who">EXPLAINER</span>đang phân tích bằng chứng';
  box.appendChild(pending);
  box.scrollTop = box.scrollHeight;
  chatBusy = true;
  if (btn) btn.disabled = true;
  try {
    if (!LAST_RUN.run_id) throw new Error('Chưa có lượt chạy — hãy NỘP BÀI trước.');
    const data = await apiIngest('/api/ask', {
      run_id: LAST_RUN.run_id,
      question: text,
      history: CHAT_HISTORY.slice(-6)
    });
    pending.outerHTML = qaBubble(data);
    CHAT_HISTORY.push({ role: 'user', content: text }, { role: 'assistant', content: data.answer || '' });
  } catch (e) {
    pending.className = 'msg llm err';
    pending.innerHTML = `<span class="who">EXPLAINER</span>${escapeHtml(e.message || 'Lỗi hỏi đáp')}`;
  } finally {
    chatBusy = false;
    if (btn) btn.disabled = false;
    box.scrollTop = box.scrollHeight;
  }
}

document.addEventListener('click', (e) => {
  const btn = e.target.closest?.('.btn-io-detail');
  if (btn) {
    const idx = Number(btn.getAttribute('data-proto-idx'));
    if (!Number.isNaN(idx)) openIoDetail(idx);
    return;
  }
  if (e.target.closest?.('[data-close-io]')) closeIoDetail();
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closeIoDetail();
});
