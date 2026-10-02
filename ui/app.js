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
  const n = ta.value.split('\\n').length;
  gutter.textContent = Array.from({ length: n }, (_, i) => i + 1).join('\\n');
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
  tests: [], edgeMat: null
};
const COL_UNCOVERED = 0xff4f5e;
const COL_COVERED = 0x00ff9c;
const COL_SELECT = 0xffb347;
const COL_EDGE = 0x14483a;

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
  const st = $('node-status');
  if (covered) {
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
    const was = CFG.selected.userData.covered;
    CFG.selected.material.color.setHex(was ? COL_COVERED : COL_UNCOVERED);
    CFG.selected.material.emissive.setHex(was ? COL_COVERED : COL_UNCOVERED);
    CFG.selected.scale.set(1, 1, 1);
    CFG.selected = null;
  }
}

function selectNode(mesh) {
  if (CFG.selected && CFG.selected !== mesh) {
    const was = CFG.selected.userData.covered;
    CFG.selected.material.color.setHex(was ? COL_COVERED : COL_UNCOVERED);
    CFG.selected.material.emissive.setHex(was ? COL_COVERED : COL_UNCOVERED);
    CFG.selected.scale.set(1, 1, 1);
  }
  CFG.selected = mesh;
  mesh.material.color.setHex(COL_SELECT);
  mesh.material.emissive.setHex(COL_SELECT);
  mesh.material.emissiveIntensity = 0.7;
  mesh.scale.set(1.45, 1.45, 1.45);
  showNodePanel(mesh.userData.info, mesh.userData.covered);
}

function setCfgCount(n) {
  const el = $('cfg-count');
  if (el) el.textContent = `${n} test`;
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
    // edgeMat dùng chung — chỉ dispose material riêng của sphere
    if (ch.material && ch.material !== CFG.edgeMat) ch.material.dispose();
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

let LAST_RUN = { run_id: null, result: null };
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
  report: 6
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
      if (Array.isArray(result.tests) && result.tests.length) {
        rebuildCfgFromTests(result.tests);
        log('t-gen', `[cfg] ${result.tests.length} node = ${result.tests.length} test đã sinh`);
      }
    }
    if (s.stage === 'sandbox' && typeof result.coverage_estimate === 'number') {
      setCoverageUi(result);
      if (Array.isArray(result.tests) && result.tests.length) rebuildCfgFromTests(result.tests);
      else coverCfg(result.coverage_estimate);
    }
  }
  if (result.bugs && result.bugs.length) {
    setStage(5, 'running');
    const b0 = result.bugs[0];
    log('t-warn', `[oracle] !! ${b0.kind} @ stdin=${JSON.stringify(b0.input)} user=${b0.user} brute=${b0.brute}`);
    await sleep(reducedMotion ? 40 : 200);
  }
  setStage(6, 'done');
  if (Array.isArray(result.tests) && result.tests.length) {
    rebuildCfgFromTests(result.tests);
  }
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
    const data = await apiRun(buildRunPayload(false));
    LAST_RUN = { run_id: data.run_id, result: data.result };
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
          <div class="evi-title">COMPILER LOG · clang++ -O2 -std=c++17 (${escapeHtml(via)})</div>
          <div class="evi-body"><pre class="ce-pre">${escapeHtml(stderr)}</pre></div>
        </div>
      </div>
      <div class="chat"><div id="chat-box">
        <div class="msg llm"><span class="who">ICPC JUDGE</span>${escapeHtml(result.scorecard?.coach || result.explanation || 'CE')}</div>
      </div></div>
      ${renderGateHtml(gate)}`;
    $('panel-results').hidden = false;
    $('panel-results').scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' });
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
      <div class="chat"><div id="chat-box">
        <div class="msg llm"><span class="who">SYSTEM</span>
        Suite hiện tại không phát hiện lệch so với oracle.</div>
      </div></div>
      ${renderGateHtml(gate)}`;
  } else {
    $('bug-list').innerHTML = bugs.map((b, i) => `
      <div class="bug-item ${i === 0 ? 'active' : ''}" data-bug="${i}">
        <span class="bug-kind">[${escapeHtml((b.kind || 'bug').toUpperCase())}]</span>
        <h4>stdin ${escapeHtml(String(b.input).trim())}</h4>
        <p>${file} — user=${escapeHtml(String(b.user))} · brute=${escapeHtml(String(b.brute))}</p>
      </div>`).join('');

    const b0 = bugs[0];
    const expl = result.explanation || 'Không có giải thích.';
    $('bug-detail').innerHTML = `
      <h3>BUG #1 — ${escapeHtml(b0.kind || 'mismatch')}</h3>
      <p class="sub">${file} — differential testing vs brute-force đã verify sample</p>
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
      <div class="chat">
        <h4>// EXPLAINER</h4>
        <div id="chat-box">
          <div class="msg llm"><span class="who">EXPLAINER</span>${escapeHtml(expl)}</div>
        </div>
        <div class="chat-input">
          <input id="chat-text" type="text" placeholder="ghi chú thêm...">
          <button id="chat-send" type="button">GỬI</button>
        </div>
      </div>
      ${renderGateHtml(gate)}`;
  }

  $('panel-results').hidden = false;
  $('panel-results').scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' });

  const chatSend = $('chat-send');
  if (chatSend) {
    chatSend.addEventListener('click', sendChat);
    $('chat-text')?.addEventListener('keydown', (e) => { if (e.key === 'Enter') sendChat(); });
  }
  bindGateButtons(gate);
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

async function sendChat() {
  const input = $('chat-text');
  const text = input?.value.trim();
  if (!text) return;
  input.value = '';
  const box = $('chat-box');
  box.insertAdjacentHTML('beforeend',
    `<div class="msg user"><span class="who">USER</span>${escapeHtml(text)}</div>`);
  await sleep(400);
  const expl = LAST_RUN.result?.explanation || 'Chưa có explainer cho phiên này.';
  box.insertAdjacentHTML('beforeend',
    `<div class="msg llm"><span class="who">EXPLAINER</span>${escapeHtml(expl)}</div>`);
  box.scrollTop = box.scrollHeight;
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
