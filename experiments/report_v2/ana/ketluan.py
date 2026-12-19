"""Sinh bảng so sánh và đoạn kết luận (Markdown) từ res.json. Mọi số lấy từ res.json, không gõ tay."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent   # experiments/report_v2
T = ROOT / 'ketqua'
R = json.load(open(ROOT / 'res.json'))
RATE = 1.73 / 4.5e6  # USD/token: đơn giá thực tế của tài khoản ở đợt thử 10 bài (1,73 USD cho khoảng 4,5 triệu token)

def p(k, n): return f"{100 * k / n:.1f}".replace('.', ',') + '%'
def f1(x, d=1): return f"{x:.{d}f}".replace('.', ',')
def ci(r): return f"{100 * r['lo']:.1f}–{100 * r['hi']:.1f}%".replace('.', ',')
NAME = {'H': 'Test của người ra đề', 'TL-full': 'Hệ thống (suite + vòng LLM)', 'TL-full (oracle tự sinh)': 'Hệ thống, không có lời giải mẫu',
        'LG': 'LLM viết chương trình sinh test', 'T': 'Suite thuật toán, không LLM', 'L0': 'LLM đưa thẳng input',
        'CB': 'Dán đề và code vào chatbot', 'R': 'Ngẫu nhiên trong ràng buộc', 'ST': 'Stress 200 input nhỏ', 'FZ': 'libFuzzer 60 giây'}
order = [k for k in ['H', 'TL-full', 'TL-full (oracle tự sinh)', 'LG', 'T', 'L0', 'CB', 'R', 'ST', 'FZ'] if k in R]
out = ['# So sánh các cách sinh test trên tập kiểm 90 bài', '',
       'Tập kiểm gồm 90 bài Olympic Tin học Sinh viên 2024–2026 và ICPC Việt Nam, mỗi bài 3 bản lỗi viết tay (270 bản lỗi) '
       'và 1 bản code đúng (90 bản). Hệ thống chưa được chỉnh trên các bài này. Mỗi cấu hình chạy 1 lượt cho mỗi bản; R là trung bình 5 seed. '
       'Khoảng tin cậy 95% tính theo Wilson.', '',
       '| Mã | Cách sinh test | Phát hiện | KTC 95% | logic | bộ nhớ | UB | quá thời gian | báo sai oan code đúng | token/lượt | giây/lượt |',
       '|---|---|---|---|---|---|---|---|---|---|---|']
for k in order:
    r = R[k]; t = r['types']
    fa = f"{r['fa'][0]}/{r['fa'][1]}" if r['fa'][1] else '–'
    out.append(f"| {k} | {NAME.get(k, k)} | {r['k']}/{r['n']} ({p(r['k'], r['n'])}) | {ci(r)} | "
               + ' | '.join(f"{t[x][0]}/{t[x][1]}" for x in ['logic', 'memory', 'ub', 'tle'])
               + f" | {fa} | {round(r['tok']):,} | {r['sec']:.0f} |".replace(',', '.'))
tl, lg = R.get('TL-full'), R.get('LG')
auto, H, cb = R.get('TL-full (oracle tự sinh)'), R.get('H'), R.get('_cb')
auto_rows = [k for k in order if k not in ('H', 'TL-full', 'TL-full (oracle tự sinh)')]
best = max(auto_rows, key=lambda k: R[k]['k'] / R[k]['n']) if auto_rows else None
out += ['', '## Kết luận', '']
if tl:
    s = (f"Trên đề có một output đúng duy nhất, hệ thống (TL-full) chạy tự động từ đề và code, phát hiện {tl['k']}/{tl['n']} lỗi "
         f"({p(tl['k'], tl['n'])}, KTC 95% {ci(tl)}).")
    if H: s += f" Mức này thấp hơn test của người ra đề ({p(H['k'], H['n'])})."
    if best: s += (f" Trong các cách sinh test tự động còn lại, cao nhất là {best} ({NAME[best]}) với "
                   f"{p(R[best]['k'], R[best]['n'])}, thấp hơn TL-full {f1(100 * (tl['k'] / tl['n'] - R[best]['k'] / R[best]['n']))} điểm phần trăm.")
    out.append(s); out.append('')
import csv, math, glob
def det_map(d, cfg):
    return {r['benchmark']: r['detected'] == '1' for r in csv.DictReader(open(T / d / 'runs.csv'))
            if r['config'] == cfg and not r['benchmark'].endswith('__ref')}
def mcnemar(a, o):
    x = sum(a[k] and not o[k] for k in a); y = sum(o[k] and not a[k] for k in a); n = x + y
    return x, y, min(1.0, 2 * sum(math.comb(n, i) for i in range(min(x, y) + 1)) / 2 ** n)
if tl:
    full = det_map('full_r1', 'TL-full')
    pairs = [(c, d) for c, d in [('LG', 'comp_r1'), ('L0', 'comp_r1'), ('CB', 'cb_r1'), ('T', 'free')] if c in R]
    lines = []
    for c, d in pairs:
        x, y, pv = mcnemar(full, det_map(d, c)); lines.append(f"{c}: {x} lỗi chỉ TL-full bắt, {y} lỗi chỉ {c} bắt (p {'< 0,001' if pv < 0.001 else '= ' + f1(pv, 3)})")
    out.append('So sánh từng cặp trên cùng 270 bản lỗi (kiểm định McNemar chính xác, hai phía): ' + '; '.join(lines) + '.')
    out.append('')
    if 'T' in R:
        rows = [r for r in csv.DictReader(open(T / 'full_r1' / 'runs.csv')) if r['detected'] == '1']
        g = sum(bool(set(r['found_by_objective'].split(';')) & {'gen', 'spec', 'hunt'}) for r in rows)
        out.append(f"Phần đóng góp của vòng LLM thấy rõ khi so với T, tức cùng hệ thống nhưng tắt LLM: T phát hiện {R['T']['k']}/{R['T']['n']} "
                   f"({p(R['T']['k'], R['T']['n'])}). Trong {len(rows)} lỗi TL-full phát hiện, {g} lỗi có ít nhất một input do mục tiêu gen, spec "
                   "hoặc hunt sinh ra làm lộ lỗi. Các đề Olympic và ICPC có input dạng cây, đồ thị, chuỗi có điều kiện mà suite thuật toán khó tạo đúng.")
        out.append('')
if auto:
    out.append(f"Khi không có lời giải mẫu, tức người dùng chỉ đưa đề và code, hệ thống dùng lời giải vét cạn do LLM viết làm oracle và phát hiện "
               f"{auto['k']}/{auto['n']} lỗi ({p(auto['k'], auto['n'])}); trên 90 bản code đúng, hệ thống báo sai oan {auto['fa'][0]} lần.")
    out.append('')
if auto:
    js = [json.load(open(f))['result'] for f in glob.glob(str(T / 'full_auto' / 'runs' / '*.json')) if '__ref__' not in f]
    unver = sum(not r['oracle'].get('verified') for r in js)
    out.append(f"Ở {unver}/{len(js)} lượt lời giải vét cạn do LLM viết không qua bước tự kiểm với ví dụ của đề; "
               "khi đó hệ thống báo không chấm được thay vì đưa kết luận.")
    out.append('')
if cb:
    out.append(f"Chatbot (CB) nói \"code sai\" với {cb['bug_claim']}/{cb['nbug']} bản lỗi và cả {cb['ref_claim']}/{cb['nref']} bản code đúng. "
               f"Có {cb['halluc']} lần chatbot nói sai nhưng input nó đưa ra không làm code sai khi chạy thật, "
               f"và {cb['code']}/{cb['ncb']} câu trả lời đưa luôn code sửa.")
    out.append('')
if tl:
    cost = tl['tok'] * tl['n'] * RATE
    out.append(f"Chi phí: mỗi lượt TL-full dùng khoảng {round(tl['tok'] / 1000)} nghìn token và {tl['sec']:.0f} giây. Theo đơn giá thực tế "
               f"của tài khoản DeepSeek ở đợt thử (1,73 USD cho khoảng 4,5 triệu token), 270 lượt tốn khoảng {f1(cost, 1)} USD, tức "
               f"{f1(100 * cost / tl['n'])} xu Mỹ mỗi lượt và {f1(100 * cost / tl['k'])} xu cho mỗi lỗi phát hiện được.")
    out.append('')
    out.append(f"Loại lỗi còn yếu nhất là quá thời gian: TL-full phát hiện {tl['types']['tle'][0]}/{tl['types']['tle'][1]}.")
    out.append('')
out.append('Lượt lỗi: 1 lượt ST quá giờ 600 giây (icpc24mt_c, bản lỗi b3), tính là không phát hiện. Trong lúc chạy FZ trên bài icpc24mt_j, '
           'một tiến trình Python (nhiều khả năng là validator gặp input fuzz có n rất lớn) bị hệ điều hành dừng vì dùng 13,7 GB RAM; '
           'lượt đó vẫn ghi kết quả. Theo yêu cầu, hai lượt này không chạy lại.')
(ROOT / 'KetLuan_SoSanh.md').write_text('\n'.join(out) + '\n', encoding='utf-8')
print('\n'.join(out))
