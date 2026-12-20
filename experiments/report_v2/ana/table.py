"""Bảng so sánh trên tập kiểm 90 bài: phát hiện theo loại lỗi, khoảng tin cậy Wilson 95%, báo sai oan, token."""
import csv, collections, math, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent   # experiments/report_v2
T = ROOT / 'ketqua'
TYPES = ['logic', 'memory', 'ub', 'tle']

def wilson(k, n, z=1.96):
    if not n: return (float('nan'),) * 2
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d

def load(name):
    f = T / name / 'runs.csv'
    return list(csv.DictReader(open(f))) if f.exists() else []

groups = collections.defaultdict(list)
for name in ['free', 'free_r', 'full_r1', 'comp_r1', 'cb_r1', 'full_auto', 'comp_auto']:
    for r in load(name):
        key = r['config'] + (' (oracle tự sinh)' if r['oracle_mode'] == 'auto' else '')
        groups[key].append(r)
OUT = {}
print(f"{'cấu hình':26} {'n':>4} {'phát hiện':>16} {'KTC 95%':>13} " + ' '.join(f'{t:>9}' for t in TYPES)
      + f" {'sai oan':>8} {'token/lượt':>10} {'giây':>6} {'lỗi':>4}")
for key in sorted(groups):
    rows = groups[key]
    bug = [r for r in rows if not r['benchmark'].endswith('__ref')]
    ref = [r for r in rows if r['benchmark'].endswith('__ref')]
    seeds = sorted({r['seed'] for r in bug})
    k = sum(r['detected'] == '1' for r in bug); n = len(bug)
    lo, hi = wilson(k, n)
    bt = {t: (sum(r['detected'] == '1' for r in bug if r['bug_type'] == t), sum(r['bug_type'] == t for r in bug)) for t in TYPES}
    fa = f"{sum(r['any_failure'] == '1' for r in ref)}/{len(ref)}" if ref else '-'
    tok = sum(int(r['llm_tokens'] or 0) + int(r['gen_tokens'] or 0) for r in rows) / max(1, len(rows))
    sec = sum(float(r['total_seconds'] or 0) for r in rows) / max(1, len(rows))
    seedtxt = f" ({len(seeds)} seed)" if len(seeds) > 1 else ''
    OUT[key] = dict(k=k, n=n, lo=lo, hi=hi, seeds=len(seeds), types={t: list(v) for t, v in bt.items()},
                    fa=[sum(r['any_failure'] == '1' for r in ref), len(ref)], tok=tok, sec=sec)
    print(f"{key + seedtxt:26} {n:>4} {k:>5} ({100*k/max(1,n):5.1f}%) {100*lo:5.1f}–{100*hi:5.1f}% "
          + ' '.join(f"{a:>4}/{b:<4}" for a, b in bt.values())
          + f" {fa:>8} {tok:>10.0f} {sec:>6.1f} {sum(bool(r['error']) for r in rows):>4}")
cb = groups.get('CB', [])
if cb:
    bug = [r for r in cb if not r['benchmark'].endswith('__ref')]; ref = [r for r in cb if r['benchmark'].endswith('__ref')]
    s = lambda xs, c, v='1': sum(x[c] == v for x in xs)
    print(f"\nCB: nói SAI {s(bug,'cb_claims_wrong')}/{len(bug)} bản lỗi, {s(ref,'cb_claims_wrong')}/{len(ref)} bản đúng; "
          f"nói SAI mà input không làm code sai {sum(x['cb_claims_wrong']=='1' and x['detected']!='1' for x in bug)}; "
          f"đúng dòng lỗi {s(bug,'cb_line_ok')}/{len(bug)}; đưa code sửa {s(cb,'cb_gives_code')}/{len(cb)}")
full = groups.get('TL-full', [])
if full:
    d = [r for r in full if r['detected'] == '1']
    print(f"TL-full định vị (trên {len(full)} bản lỗi): SBFL top-1 {sum(r['loc_hit1_best']=='1' for r in full)}, top-3 {sum(r['loc_hit3_best']=='1' for r in full)}")

if cb:
    OUT['_cb'] = dict(bug_claim=s(bug,'cb_claims_wrong'), ref_claim=s(ref,'cb_claims_wrong'), nref=len(ref), nbug=len(bug),
                      halluc=sum(x['cb_claims_wrong']=='1' and x['detected']!='1' for x in bug),
                      line_ok=s(bug,'cb_line_ok'), code=s(cb,'cb_gives_code'), ncb=len(cb))
if full:
    OUT['_loc'] = dict(top1=sum(r['loc_hit1_best']=='1' for r in full), top3=sum(r['loc_hit3_best']=='1' for r in full), n=len(full))
import json; json.dump(OUT, open(ROOT / 'res.json', 'w'), ensure_ascii=False, indent=1)
