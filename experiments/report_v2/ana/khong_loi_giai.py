"""Bảng 4.10: TL-full, LG, CB với oracle `auto` (không có lời giải mẫu): phát hiện theo loại lỗi, báo sai oan,
McNemar chính xác hai phía giữa TL-full và từng cấu hình, số lượt có lời giải vét cạn qua bước tự kiểm (cần JSON từng lượt)."""
import csv, glob, json, math
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent   # experiments/report_v2
T = ROOT / 'ketqua'
TYPES = ['logic', 'memory', 'ub', 'tle']
SRC = {'TL-full': 'full_auto', 'LG': 'comp_auto', 'CB': 'comp_auto'}

def rows(cfg):
    return [r for r in csv.DictReader(open(T / SRC[cfg] / 'runs.csv')) if r['config'] == cfg and r['oracle_mode'] == 'auto']

def mcnemar(b, c):
    n = b + c
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n) if n else 1.0

det = {}
for cfg in SRC:
    rs = rows(cfg)
    bug = [r for r in rs if not r['benchmark'].endswith('__ref')]
    ref = [r for r in rs if r['benchmark'].endswith('__ref')]
    det[cfg] = {r['benchmark']: r['detected'] == '1' for r in bug}
    by = ' '.join(f"{t} {sum(r['detected'] == '1' for r in bug if r['bug_type'] == t)}/{sum(r['bug_type'] == t for r in bug)}" for t in TYPES)
    k = sum(det[cfg].values())
    js = [json.load(open(f)) for f in glob.glob(str(T / SRC[cfg] / 'runs' / f'*__{cfg}__*.json'))]
    ver = sum(bool(j['result']['oracle'].get('verified')) for j in js if not j['benchmark'].endswith('__ref'))
    print(f"{cfg:8} phát hiện {k}/{len(bug)} ({100 * k / len(bug):.1f}%)  {by}  sai oan "
          f"{sum(r['any_failure'] == '1' for r in ref)}/{len(ref)}  vét cạn qua tự kiểm {ver if js else '?'}/{len(bug)}")
for cfg in ('LG', 'CB'):
    a, o = det['TL-full'], det[cfg]
    b = sum(a[x] and not o[x] for x in a); c = sum(o[x] and not a[x] for x in a)
    print(f"TL-full so với {cfg}: chỉ TL-full {b}, chỉ {cfg} {c}, McNemar p = {mcnemar(b, c):.2g}")
