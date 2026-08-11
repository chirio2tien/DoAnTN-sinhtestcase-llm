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
   CFG 3D — click node → hiện testcase gắn với nhánh đó
   ================================================================== */
const CFG = {
  nodes: [], group: null, renderer: null, camera: null, scene: null,
  started: false, selected: null, raycaster: null, pointer: null
};
const COL_UNCOVERED = 0xff4f5e;
const COL_COVERED = 0x00ff9c;
const COL_SELECT = 0xffb347;
const COL_EDGE = 0x14483a;

/* Mock: mỗi node = 1 nhánh CFG + testcase generator nhắm tới (hoặc đã phủ) */
const BRANCH_TESTS = [
  { branch: 'entry', line: 'main()', test: '8', note: 'điểm vào — sample #1' },
  { branch: 'read_w', line: 'cin >> w', test: '7', note: 'đọc input — sample #2' },
  { branch: 'cond_even', line: 'w % 2 == 0', test: '4', note: 'nhánh chẵn (true)' },
  { branch: 'cond_odd', line: 'w % 2 != 0', test: '3', note: 'nhánh lẻ (false)' },
  { branch: 'edge_w2', line: 'w == 2', test: '2', note: 'biên: hai nửa 1+1 — bug trigger' },
  { branch: 'edge_w1', line: 'w == 1', test: '1', note: 'biên min' },
  { branch: 'edge_max', line: 'w == 100', test: '100', note: 'biên max' },
  { branch: 'yes_path', line: 'cout YES', test: '8', note: 'đường in YES' },
  { branch: 'no_path', line: 'cout NO', test: '7', note: 'đường in NO' },
  { branch: 'boundary_99', line: 'w == 99', test: '99', note: 'sát max, lẻ' },
  { branch: 'boundary_98', line: 'w == 98', test: '98', note: 'sát max, chẵn hợp lệ' },
  { branch: 'mid_50', line: 'w == 50', test: '50', note: 'giá trị giữa miền' },
  { branch: 'mid_51', line: 'w == 51', test: '51', note: 'giá trị giữa, lẻ' },
  { branch: 'after_yes', line: 'return 0 (YES)', test: '10', note: 'sau nhánh YES' },
  { branch: 'after_no', line: 'return 0 (NO)', test: '9', note: 'sau nhánh NO' },
  { branch: 'unreach_a', line: 'dead? A', test: '(chưa sinh)', note: 'nhánh chưa phủ — generator sẽ nhắm' },
  { branch: 'unreach_b', line: 'dead? B', test: '(chưa sinh)', note: 'nhánh chưa phủ' },
  { branch: 'unreach_c', line: 'dead? C', test: '(chưa sinh)', note: 'nhánh chưa phủ' },
  { branch: 'exit', line: 'exit', test: '8', note: 'điểm thoát' },
  { branch: 'fallback', line: '—', test: '6', note: 'nhánh phụ' }
];

function showNodePanel(info, covered) {
  const panel = $('node-panel');
  panel.hidden = false;
  $('node-label').textContent = `NODE // ${info.branch}`;
  $('node-meta').textContent = `dòng: ${info.line}\n${info.note}`;
  $('node-test').textContent = info.test;
  const st = $('node-status');
  if (covered) {
    st.className = 'covered';
    st.textContent = 'ĐÃ PHỦ — testcase này đã kích hoạt nhánh trong sandbox.';
  } else {
    st.className = 'uncovered';
    st.textContent = 'CHƯA PHỦ — generator sẽ ưu tiên sinh test nhắm nhánh này.';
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

  const layers = [1, 3, 5, 5, 4, 2];
  const layerNodes = [];
  let seed = 7;
  let nodeIdx = 0;
  const rand = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };

  layers.forEach((count, li) => {
    const row = [];
    for (let i = 0; i < count; i++) {
      const geo = new THREE.SphereGeometry(0.14, 18, 18);
      const mat = new THREE.MeshPhongMaterial({
        color: COL_UNCOVERED,
        emissive: COL_UNCOVERED,
        emissiveIntensity: 0.35
      });
      const mesh = new THREE.Mesh(geo, mat);
      const spread = count > 1 ? (i / (count - 1) - 0.5) * 3.6 : 0;
      mesh.position.set(
        spread + (rand() - 0.5) * 0.5,
        2.1 - li * 0.85 + (rand() - 0.5) * 0.3,
        (rand() - 0.5) * 1.8
      );
      const info = BRANCH_TESTS[nodeIdx % BRANCH_TESTS.length];
      mesh.userData = { info, covered: false, idx: nodeIdx };
      nodeIdx += 1;
      group.add(mesh);
      row.push(mesh);
      CFG.nodes.push(mesh);
    }
    layerNodes.push(row);
  });

  const edgeMat = new THREE.LineBasicMaterial({ color: COL_EDGE, transparent: true, opacity: 0.85 });
  for (let li = 0; li < layerNodes.length - 1; li++) {
    layerNodes[li].forEach((from) => {
      const targets = layerNodes[li + 1].filter(() => rand() > 0.35);
      if (targets.length === 0) targets.push(layerNodes[li + 1][0]);
      targets.forEach((to) => {
        const geo = new THREE.BufferGeometry().setFromPoints([from.position, to.position]);
        group.add(new THREE.Line(geo, edgeMat));
      });
    });
  }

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
    camera.position.z = Math.max(4, Math.min(11, camera.position.z + e.deltaY * 0.004));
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

function coverCfg(percent) {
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
  if (name === 'sandbox' || name === 'oracle') return 't-sandbox';
  if (name === 'solver' || name === 'explainer') return 't-explainer';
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
    if (s.stage === 'sandbox' && typeof result.coverage_estimate === 'number') {
      $('cov-num').textContent = result.coverage_estimate + '%';
      $('cov-fill').style.width = result.coverage_estimate + '%';
      coverCfg(result.coverage_estimate);
    }
  }
  if (result.bugs && result.bugs.length) {
    setStage(5, 'running');
    const b0 = result.bugs[0];
    log('t-warn', `[oracle] !! ${b0.kind} @ stdin=${JSON.stringify(b0.input)} user=${b0.user} brute=${b0.brute}`);
    await sleep(reducedMotion ? 40 : 200);
  }
  setStage(6, 'done');
  if (typeof result.coverage_estimate === 'number') {
    $('cov-num').textContent = result.coverage_estimate + '%';
    $('cov-fill').style.width = result.coverage_estimate + '%';
    coverCfg(result.coverage_estimate);
  }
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
  $('panel-results').hidden = true;
  $('panel-pipeline').hidden = false;
  if (CFG.started) hideNodePanel();
  $('panel-pipeline').scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' });

  initCfg3d();
  coverCfg(0);
  setStage(0, 'running');
  log('t-static', '[web] gửi code + đề → backend /api/run ...');
  setHudMode('PIPELINE // RUNNING', false);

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

function showResults(result) {
  const bugs = result.bugs || [];
  const file = `solution.${SAMPLES[lang].ext}`;
  const gate = result.answer_gate || {};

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
