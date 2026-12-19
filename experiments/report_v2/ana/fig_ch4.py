"""Hình 4.1: tỷ lệ phát hiện trên 270 bản lỗi theo cách sinh test, kèm khoảng Wilson 95%."""
import json, matplotlib
from pathlib import Path
matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams.update({'font.family': 'Liberation Serif', 'font.size': 11})
ROOT = Path(__file__).resolve().parent.parent
R = json.load(open(ROOT / 'res.json'))
NAME = {'H': 'H: test của người ra đề', 'TL-full': 'TL-full: hệ thống', 'TL-full (oracle tự sinh)': 'TL-full, oracle tự sinh',
        'LG': 'LG: LLM viết bộ sinh', 'L0': 'L0: LLM đưa input', 'CB': 'CB: hỏi chatbot', 'T': 'T: suite thuật toán',
        'R': 'R: ngẫu nhiên (5 seed)', 'ST': 'ST: stress test', 'FZ': 'FZ: libFuzzer'}
keys = sorted(NAME, key=lambda k: R[k]['k'] / R[k]['n'])
fig, ax = plt.subplots(figsize=(6.3, 3.6), dpi=200)
for i, k in enumerate(keys):
    v = R[k]; p = 100 * v['k'] / v['n']
    col = '#1f1f1f' if k == 'TL-full' else ('#8c8c8c' if k in ('H', 'TL-full (oracle tự sinh)') else '#c8c8c8')
    ax.barh(i, p, color=col, edgecolor='black', linewidth=0.6, height=0.65)
    ax.errorbar(p, i, xerr=[[p - 100 * v['lo']], [100 * v['hi'] - p]], color='black', capsize=2.5, linewidth=0.8)
    ax.text(100 * v['hi'] + 1.2, i, f"{p:.1f}".replace('.', ','), va='center', fontsize=10)
ax.set_yticks(range(len(keys))); ax.set_yticklabels([NAME[k] for k in keys])
ax.set_xlim(0, 108); ax.set_xlabel('Tỷ lệ bản lỗi được phát hiện (%)')
for s in ('top', 'right'): ax.spines[s].set_visible(False)
ax.grid(axis='x', color='#dddddd', linewidth=0.5); ax.set_axisbelow(True)
fig.tight_layout(); fig.savefig(ROOT / 'h4_sosanh.png')
