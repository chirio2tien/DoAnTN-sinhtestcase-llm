"""Chỉ số cho Chương 4 (bản 90 bài): độ phủ, chi phí theo mục tiêu, đóng góp, độ trễ, định vị, theo nhóm."""
import csv, collections, math, json, statistics as st, yaml, glob, os
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent   # experiments/report_v2
T = ROOT / 'ketqua'
REPO = ROOT.parent.parent / 'benchmarks_v2'
def load(n): return list(csv.DictReader(open(T / n / 'runs.csv')))
def bugs(rows): return [r for r in rows if not r['benchmark'].endswith('__ref')]
G = collections.defaultdict(list)
for n in ['free', 'free_r', 'full_r1', 'comp_r1', 'cb_r1', 'full_auto']:
    for r in load(n):
        G[r['config'] + ('-auto' if r['oracle_mode'] == 'auto' else '')].append(r)
F = lambda v: float(v) if v not in ('', None) else None
OUT = {}
pid = lambda b: b.split('__')[0]
meta = {}
for d in REPO.iterdir():
    s = d / 'source.yaml'
    if s.exists():
        y = yaml.safe_load(open(s)); meta[d.name] = y
def grp(b):
    m = meta.get(pid(b), {}); c = m.get('contest', '')
    return ('OLP' if 'Olympic' in c or 'OLP' in c else 'ICPC'), m.get('difficulty')
tl = bugs(G['TL-full']); t = bugs(G['T']); lg = bugs(G['LG'])
# 1. theo nguồn và độ khó
print('== theo nhóm (TL-full / T / LG / H / CB / L0)')
for key in ['OLP', 'ICPC', 'easy', 'medium', 'hard']:
    line = []
    for c in ['TL-full', 'T', 'LG', 'H', 'CB', 'L0', 'TL-full-auto']:
        rs = [r for r in bugs(G[c]) if key in grp(r['benchmark'])]
        line.append(f"{c}={sum(r['detected']=='1' for r in rs)}/{len(rs)}")
    print(key, ' '.join(line))
# 2. độ phủ
def mean(xs): xs = [x for x in xs if x is not None]; return (sum(xs) / len(xs), len(xs)) if xs else (None, 0)
print('== độ phủ')
for c in ['T', 'TL-full', 'R', 'LG', 'H']:
    rs = bugs(G[c])
    print(c, 'branch before', mean([F(r['branch_cov_before_llm']) for r in rs]), 'final', mean([F(r['branch_cov_final']) for r in rs]),
          'bnd after suite', mean([F(r['boundary_percent_after_suite']) for r in rs]), 'final', mean([F(r['boundary_percent_final']) for r in rs]))
both = [(a, b) for a in t for b in tl if a['benchmark'] == b['benchmark']]
inc = sum(1 for a, b in both if F(b['branch_cov_final']) is not None and F(a['branch_cov_final']) is not None and F(b['branch_cov_final']) > F(a['branch_cov_final']) + 1e-9)
print('TL-full branch_final > T branch_final on', inc, 'of', len(both))
full100 = sum(1 for r in tl if F(r['branch_cov_before_llm']) == 100.0)
print('TL-full branch_before=100:', full100, '/', len(tl))
# 3. chi phí theo mục tiêu
print('== chi phí theo mục tiêu TL-full')
for o in ['gen', 'spec', 'hunt', 'branch', 'boundary', 'perf']:
    tg = sum(int(r[f'llm_{o}_targets'] or 0) for r in tl); ac = sum(int(r[f'llm_{o}_achieved'] or 0) for r in tl)
    ca = sum(int(r[f'llm_{o}_calls'] or 0) for r in tl); tk = sum(int(r[f'llm_{o}_tokens'] or 0) for r in tl)
    runs_with = sum(int(r[f'llm_{o}_calls'] or 0) > 0 for r in tl)
    fb = sum(o in (r['found_by_objective'] or '').split(';') or o in (r['found_by_objective'] or '').split(',') for r in tl)
    fs = sum(r['first_bug_stage'] == f'llm_{o}' for r in tl)
    print(f"{o:9} targets {tg:4} ach {ac:4} calls {ca:4} ({ca/len(tl):.2f}/lượt) tok {tk:8} ({tk/len(tl):7.0f}/lượt) lượt có gọi {runs_with:3} found_by {fb:3} first {fs:3}")
print('found_by_objective raw sample', collections.Counter(r['found_by_objective'] for r in tl).most_common(12))
calls = [int(r['llm_calls'] or 0) for r in tl]; tok = [int(r['llm_tokens'] or 0) for r in tl]
print('calls mean', st.mean(calls), 'median', st.median(calls), 'max', max(calls), 'tok mean', st.mean(tok), 'median', st.median(tok), 'max', max(tok), 'sum', sum(tok))
mx = max(tl, key=lambda r: int(r['llm_tokens'] or 0)); print('max tok run', mx['benchmark'], mx['llm_calls'], mx['llm_tokens'])
cr = [F(r['context_reduction']) for r in tl if F(r['context_reduction'])]; print('context_reduction mean', st.mean(cr) if cr else None, len(cr), min(cr), max(cr))
print('first_bug_stage', collections.Counter(r['first_bug_stage'] for r in tl if r['detected'] == '1'))
print('T first_bug_stage', collections.Counter(r['first_bug_stage'] for r in t if r['detected'] == '1'))
# detected by LLM stage vs suite
pre = sum(r['detected'] == '1' and not r['first_bug_stage'].startswith('llm_') for r in tl)
print('TL-full detected before LLM loop', pre, 'via LLM', sum(r['detected'] == '1' and r['first_bug_stage'].startswith('llm_') for r in tl))
# 4. thời gian
for c in ['T', 'TL-full', 'LG', 'L0', 'CB', 'H', 'TL-full-auto']:
    rs = bugs(G[c]); s = [F(r['total_seconds']) for r in rs]; w = [F(r['wall_seconds']) for r in rs if F(r['wall_seconds'])]
    print('time', c, 'mean', round(st.mean(s), 1), 'median', round(st.median(s), 1), 'max', round(max(s), 1), 'wall mean', round(st.mean(w), 1) if w else None)
# 5. độ trễ
print('== độ trễ')
for c in ['T', 'TL-full', 'LG', 'L0', 'H', 'R']:
    rs = [r for r in bugs(G[c]) if r['detected'] == '1' and r['tests_before_first_bug'] != '']
    tb = [int(float(r['tests_before_first_bug'])) for r in rs]; sec = [F(r['seconds_to_first_bug']) for r in rs if F(r['seconds_to_first_bug']) is not None]
    print(c, len(rs), 'median tests', st.median(tb), 'mean', round(st.mean(tb), 1), 'median sec', round(st.median(sec), 2), 'p90 sec', round(sorted(sec)[int(.9 * len(sec)) - 1], 1), 'max', round(max(sec), 1))
same = [(a, b) for a, b in both if a['detected'] == '1' and b['detected'] == '1']
eq = sum(a['tests_before_first_bug'] == b['tests_before_first_bug'] for a, b in same)
print('both T&TL detect', len(same), 'same tests_before', eq)
only = [b for a, b in both if a['detected'] != '1' and b['detected'] == '1']
s2 = [F(b['seconds_to_first_bug']) for b in only]; print('TL-only', len(only), 'median sec', st.median(s2), 'max', max(s2), 'median tests', st.median([int(float(b['tests_before_first_bug'])) for b in only]))
# 6. định vị
print('== định vị')
for c in ['T', 'TL-full', 'LG', 'H']:
    rs = [r for r in bugs(G[c]) if r['detected'] == '1']
    m = collections.Counter(r['loc_method'] for r in rs)
    ok = collections.Counter((r['loc_method'], r['loc_line_ok']) for r in rs)
    h1b = sum(r['loc_hit1_best'] == '1' for r in rs); h1w = sum(r['loc_hit1_worst'] == '1' for r in rs)
    h3b = sum(r['loc_hit3_best'] == '1' for r in rs); h3w = sum(r['loc_hit3_worst'] == '1' for r in rs)
    h5b = sum(r['loc_hit5_best'] == '1' for r in rs); h5w = sum(r['loc_hit5_worst'] == '1' for r in rs)
    san = [r for r in rs if r['sanitizer_line_ok'] != '']; sok = sum(r['sanitizer_line_ok'] == '1' for r in san)
    ex = [F(r['exam_score']) for r in rs if F(r['exam_score']) is not None]
    print(c, len(rs), dict(m), dict(ok), 'hit1 b/w', h1b, h1w, 'hit3', h3b, h3w, 'hit5', h5b, h5w, 'san', sok, len(san), 'exam', round(st.mean(ex), 3) if ex else None, len(ex))
    for ty in ['logic', 'memory', 'ub', 'tle']:
        rr = [r for r in rs if r['bug_type'] == ty]
        print('   ', ty, len(rr), 'line_ok', sum(r['loc_line_ok'] == '1' for r in rr), 'hit3best', sum(r['loc_hit3_best'] == '1' for r in rr), 'meth', dict(collections.Counter(r['loc_method'] for r in rr)))
cb = bugs(G['CB'])
for ty in ['logic', 'memory', 'ub', 'tle']:
    rr = [r for r in cb if r['bug_type'] == ty]; print('CB line_ok', ty, sum(r['cb_line_ok'] == '1' for r in rr), len(rr))
# CB line_ok vs TL loc on same bug
tlm = {r['benchmark']: r for r in tl}
a = sum(1 for r in cb if r['cb_line_ok'] == '1' and tlm[r['benchmark']]['loc_line_ok'] == '1'); b = sum(1 for r in cb if r['cb_line_ok'] == '1')
c = sum(1 for r in cb if tlm[r['benchmark']]['loc_line_ok'] == '1')
print('CB line ok', b, 'TL loc_line_ok', c, 'both', a, 'TL hit3best', sum(r['loc_hit3_best'] == '1' for r in tl), 'TL loc_line_ok or hit3', sum(r['loc_line_ok'] == '1' or r['loc_hit3_best'] == '1' for r in tl))
# 7. độ phức tạp
print('complexity verdicts TL', collections.Counter(r['complexity_verdict'] for r in tl).most_common(6))
# 8. McNemar exact
def mcn(b, c):
    n = b + c
    if n == 0: return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) * 0.5 ** n)
print('== McNemar TL-full vs X (b=TL only, c=X only)')
for c in ['H', 'LG', 'L0', 'CB', 'T', 'ST', 'FZ', 'TL-full-auto']:
    x = {r['benchmark']: r['detected'] == '1' for r in bugs(G[c])}
    b_ = sum(1 for r in tl if r['detected'] == '1' and not x[r['benchmark']]); c_ = sum(1 for r in tl if r['detected'] != '1' and x[r['benchmark']])
    print(c, b_, c_, '%.2e' % mcn(b_, c_))
# 9. TL-full misses
miss = [r for r in tl if r['detected'] != '1']
print('TL misses', len(miss), collections.Counter(r['bug_type'] for r in miss), 'any_failure among misses', sum(r['any_failure'] == '1' for r in miss), collections.Counter(r['failure_kinds'] for r in miss).most_common(5))
print('TL misses that H catches', sum(1 for r in miss if {x['benchmark']: x['detected'] for x in bugs(G['H'])}[r['benchmark']] == '1'))
# union TL|LG
lgm = {r['benchmark']: r['detected'] == '1' for r in lg}
print('TL|LG', sum(r['detected'] == '1' or lgm[r['benchmark']] for r in tl))
# 10. auto oracle details
au = G['TL-full-auto']; ab = bugs(au); ar = [r for r in au if r['benchmark'].endswith('__ref')]
print('auto errors', sum(bool(r['error']) for r in au), 'detected_kind JE?', collections.Counter(r['failure_kinds'] for r in ab if r['detected'] != '1').most_common(5))
print('auto ref failure kinds', [(r['benchmark'], r['failure_kinds']) for r in ar if r['any_failure'] == '1'])
for ty in ['logic','memory','ub','tle']:
    print('auto', ty, sum(r['detected']=='1' for r in ab if r['bug_type']==ty), sum(r['bug_type']==ty for r in ab))
