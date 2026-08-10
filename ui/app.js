/* TRẠM KIỂM THỬ — demo UI hacker style (mock data, chưa nối backend).
   Khi pipeline Python hoàn thiện, các hàm mock sẽ được thay bằng
   lời gọi API (FastAPI) tới orchestrator. */

const SAMPLES = {
  cpp: {
    ext: 'cpp',
    buggy: `#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    vector<long long> a(n);
    for (int i = 0; i < n; i++) scanf("%lld", &a[i]);

    long long sum = 0;
    // tính tổng mảng
    for (int i = 0; i < n - 1; i++) sum += a[i];

    printf("%lld\\n", sum);
    return 0;
}`,
    ref: `#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    long long sum = 0;
    for (int i = 0; i < n; i++) {
        long long x;
        scanf("%lld", &x);
        sum += x;
    }
    printf("%lld\\n", sum);
    return 0;
}`,
    bugLine: 12,
    bugSnippet: 'for (int i = 0; i < n - 1; i++)'
  },
  python: {
    ext: 'py',
    buggy: `import sys

def main():
    data = sys.stdin.read().split()
    n = int(data[0])
    a = [int(x) for x in data[1:1 + n]]

    s = 0
    for i in range(n - 1):  # tính tổng mảng
        s += a[i]

    print(s)

main()`,
    ref: `import sys

def main():
    data = sys.stdin.read().split()
    n = int(data[0])
    a = [int(x) for x in data[1:1 + n]]
    print(sum(a))

main()`,
    bugLine: 9,
    bugSnippet: 'for i in range(n - 1):'
  }
};

const CONSTRAINTS = `input_format:
  - name: n
    type: int
    min: 1
    max: 100000
  - name: a
    type: int_array
    length: n
    min: -1000000000
    max: 1000000000`;

let lang = 'cpp';
let running = false;

const $ = (id) => document.getElementById(id);
const buggyTa = $('code-buggy');
const refTa = $('code-ref');
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ---------- Editor gutter ---------- */
function renderGutter(ta, gutter) {
  const n = ta.value.split('\n').length;
  gutter.textContent = Array.from({ length: n }, (_, i) => i + 1).join('\n');
}
function bindEditor(ta, gutter) {
  ta.addEventListener('input', () => renderGutter(ta, gutter));
  ta.addEventListener('scroll', () => { gutter.scrollTop = ta.scrollTop; });
}
bindEditor(buggyTa, $('gutter-buggy'));
bindEditor(refTa, $('gutter-ref'));

function loadSamples() {
  const s = SAMPLES[lang];
  buggyTa.value = s.buggy;
  refTa.value = s.ref;
  $('code-constraints').value = CONSTRAINTS;
  $('title-buggy').textContent = `buggy.${s.ext} — bản cần kiểm thử`;
  $('title-ref').textContent = `reference.${s.ext} — bản tham chiếu đúng`;
  renderGutter(buggyTa, $('gutter-buggy'));
  renderGutter(refTa, $('gutter-ref'));
}

document.querySelectorAll('.lang-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    if (running) return;
    document.querySelectorAll('.lang-btn').forEach((b) => b.classList.remove('active'));
    btn.classList.add('active');
    lang = btn.dataset.lang;
    $('panel-pipeline').hidden = true;
    $('panel-results').hidden = true;
    loadSamples();
  });
});

loadSamples();

/* ==================================================================
   CFG 3D — đồ thị luồng điều khiển bằng Three.js
   Kéo chuột: xoay · Lăn chuột: zoom · Node đỏ (chưa phủ) -> xanh (đã phủ)
   ================================================================== */
const CFG = { nodes: [], group: null, renderer: null, camera: null, scene: null, started: false };
const COL_UNCOVERED = 0xff4f5e;
const COL_COVERED = 0x00ff9c;
const COL_EDGE = 0x14483a;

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

  /* Sinh CFG giả lập: 6 tầng như các mức rẽ nhánh, node nối tầng kế */
  const layers = [1, 3, 5, 5, 4, 2];
  const layerNodes = [];
  let seed = 7;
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

  /* Tương tác: kéo xoay + lăn zoom */
  let dragging = false, px = 0, py = 0;
  box.addEventListener('mousedown', (e) => { dragging = true; px = e.clientX; py = e.clientY; });
  window.addEventListener('mouseup', () => { dragging = false; });
  window.addEventListener('mousemove', (e) => {
    if (!dragging) return;
    group.rotation.y += (e.clientX - px) * 0.006;
    group.rotation.x += (e.clientY - py) * 0.004;
    group.rotation.x = Math.max(-0.9, Math.min(0.9, group.rotation.x));
    px = e.clientX; py = e.clientY;
  });
  box.addEventListener('wheel', (e) => {
    e.preventDefault();
    camera.position.z = Math.max(4, Math.min(11, camera.position.z + e.deltaY * 0.004));
  }, { passive: false });

  /* Chạm trên mobile */
  box.addEventListener('touchstart', (e) => { dragging = true; px = e.touches[0].clientX; py = e.touches[0].clientY; }, { passive: true });
  window.addEventListener('touchend', () => { dragging = false; });
  window.addEventListener('touchmove', (e) => {
    if (!dragging) return;
    group.rotation.y += (e.touches[0].clientX - px) * 0.006;
    group.rotation.x += (e.touches[0].clientY - py) * 0.004;
    px = e.touches[0].clientX; py = e.touches[0].clientY;
  }, { passive: true });

  window.addEventListener('resize', () => {
    const w = box.clientWidth, h = box.clientHeight;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  });

  CFG.group = group; CFG.renderer = renderer; CFG.camera = camera; CFG.scene = scene;

  (function animate() {
    requestAnimationFrame(animate);
    if (!dragging && !reducedMotion) group.rotation.y += 0.0028;
    renderer.render(scene, camera);
  })();
}

/* Tô màu k% node đầu thành "đã phủ" */
function coverCfg(percent) {
  const k = Math.round((percent / 100) * CFG.nodes.length);
  CFG.nodes.forEach((m, i) => {
    const covered = i < k;
    m.material.color.setHex(covered ? COL_COVERED : COL_UNCOVERED);
    m.material.emissive.setHex(covered ? COL_COVERED : COL_UNCOVERED);
    m.material.emissiveIntensity = covered ? 0.55 : 0.35;
  });
}

/* ---------- Mô phỏng pipeline ---------- */
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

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

function steps() {
  const s = SAMPLES[lang];
  const file = `buggy.${s.ext}`;
  return [
    { d: 500, st: 0, cls: 't-static',    t: `[static]    phân tích ${file} :: dựng AST/CFG — 14 nút, 3 nhánh điều kiện` },
    { d: 800, st: 0, cls: 't-static',    t: '[static]    hằng số/ngưỡng trích được: {1, 100000, ±10^9}' },
    { d: 700, st: 1, cls: 't-gen',       t: '[gen]       sinh 6 test biên :: n=1 | n=2 | n=100000 | a=±10^9 | a=[0...]' },
    { d: 900, st: 2, cls: 't-sandbox',   t: '[sandbox]   compile + sanitizer + coverage ...... OK (1.2s)', cov: 0 },
    { d: 900, st: 2, cls: 't-sandbox',   t: '[sandbox]   vòng 1 :: 6 test biên -> coverage 66%', cov: 66 },
    { d: 900, st: 1, cls: 't-gen',       t: `[gen]       nhánh chưa phủ @ dòng ${s.bugLine} -> điều chỉnh tham số generator` },
    { d: 900, st: 2, cls: 't-sandbox',   t: '[sandbox]   vòng 2 :: +8 test -> coverage 83%', cov: 83 },
    { d: 900, st: 2, cls: 't-sandbox',   t: '[sandbox]   vòng 3 :: +5 test sát ngưỡng -> coverage 91%', cov: 91 },
    { d: 800, st: 3, cls: 't-warn',      t: '[oracle]    !! OUTPUT MISMATCH @ test #4 (n=1) :: buggy=0 | reference=5' },
    { d: 800, st: 3, cls: 't-oracle',    t: '[oracle]    thu nhỏ testcase ...... bản tối thiểu: n=1, a=[5]' },
    { d: 900, st: 4, cls: 't-explainer', t: '[explainer] gửi bằng chứng cho LLM (1 lời gọi API) ...... nhận giải thích' },
    { d: 500, st: 4, cls: 't-explainer', t: '[report]    1 BUG LOGIC — báo cáo sẵn sàng @ [03]' }
  ];
}

$('btn-run').addEventListener('click', async () => {
  if (running) return;
  running = true;
  $('btn-run').disabled = true;

  $('console').innerHTML = '';
  $('cov-num').textContent = '0%';
  $('cov-fill').style.width = '0%';
  $('panel-results').hidden = true;
  $('panel-pipeline').hidden = false;
  $('panel-pipeline').scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' });

  initCfg3d();
  coverCfg(0);

  for (const step of steps()) {
    setStage(step.st, 'running');
    await sleep(step.d);
    log(step.cls, step.t);
    if (typeof step.cov === 'number' && step.cov > 0) {
      $('cov-num').textContent = step.cov + '%';
      $('cov-fill').style.width = step.cov + '%';
      coverCfg(step.cov);
    }
  }

  setStage(5, 'done');
  showResults();
  running = false;
  $('btn-run').disabled = false;
});

/* ---------- Kết quả + hỏi đáp ---------- */
function showResults() {
  const s = SAMPLES[lang];
  const file = `buggy.${s.ext}`;

  $('bug-list').innerHTML = `
    <div class="bug-item active">
      <span class="bug-kind">[LOGIC // OFF-BY-ONE]</span>
      <h4>Bỏ sót phần tử cuối mảng</h4>
      <p>${file} :: dòng ${s.bugLine} — test tối thiểu n=1</p>
    </div>`;

  $('bug-detail').innerHTML = `
    <h3>BUG #1 — BỎ SÓT PHẦN TỬ CUỐI KHI TÍNH TỔNG</h3>
    <p class="sub">${file}, dòng ${s.bugLine}: <code>${s.bugSnippet}</code> — phát hiện bởi differential testing</p>

    <div class="evidence">
      <div class="evi-card">
        <div class="evi-title">TESTCASE TÁI HIỆN (STDIN)</div>
        <div class="evi-body">1
5</div>
      </div>
      <div class="evi-card">
        <div class="evi-title">ĐỐI CHỨNG OUTPUT</div>
        <div class="evi-body">buggy      -> <span class="bad">0</span>
reference  -> <span class="good">5</span></div>
      </div>
    </div>

    <div class="chat">
      <h4>// LLM EXPLAINER — HỎI ĐÁP THEO NGỮ CẢNH BUG</h4>
      <div id="chat-box">
        <div class="msg llm">
          <span class="who">LLM :: EXPLAINER</span>
          Vòng lặp ở dòng ${s.bugLine} dừng sớm một bước (<code>${s.bugSnippet}</code>) nên phần tử
          cuối của mảng không bao giờ được cộng vào tổng. Với testcase tối thiểu
          <code>n=1, a=[5]</code>, vòng lặp không chạy lần nào — chương trình in 0 thay vì 5.
          Cách sửa: cho vòng lặp chạy đủ n phần tử.
        </div>
      </div>
      <div class="chat-input">
        <input id="chat-text" type="text" placeholder="hỏi thêm về bug này... (vd: vì sao test n=1 phát hiện được?)">
        <button id="chat-send" type="button">GỬI</button>
      </div>
    </div>`;

  $('panel-results').hidden = false;

  $('chat-send').addEventListener('click', sendChat);
  $('chat-text').addEventListener('keydown', (e) => { if (e.key === 'Enter') sendChat(); });
}

async function sendChat() {
  const input = $('chat-text');
  const text = input.value.trim();
  if (!text) return;
  input.value = '';

  const box = $('chat-box');
  box.insertAdjacentHTML('beforeend',
    `<div class="msg user"><span class="who">USER</span>${text.replace(/</g, '&lt;')}</div>`);

  await sleep(700);
  box.insertAdjacentHTML('beforeend',
    `<div class="msg llm"><span class="who">LLM :: EXPLAINER</span>
     Đây là bản demo giao diện nên hỏi đáp chưa nối API. Khi lớp explainer hoàn thiện
     (Tuần 11–12), câu hỏi sẽ được gửi kèm toàn bộ bằng chứng của bug
     (testcase, diff output, nhánh CFG) tới LLM để trả lời đúng ngữ cảnh.</div>`);
  box.parentElement.scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'end' });
}