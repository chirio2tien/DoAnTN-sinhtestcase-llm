"""Trải phẳng tập kiểm (mọi bài benchmarks_v2 ngoài 10 bài phát triển) và tạo bản đúng <pid>__ref."""
import shutil, sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'scripts'))
import bench_v2
DEV = {'icpc24_k','icpc25_d','icpc25_f','icpc26_k','olp24_kc1','olp24_kc2','olp25_kc3','olp26_ct1','olp26_kc1','olp26_kc2'}
def _passed(pid):
    log = Path(sys.argv[1]) / 'chk' / f'{pid}.log'
    return log.is_file() and '1/1 bài đạt' in log.read_text(encoding='utf-8')
T = Path(sys.argv[1]); root = REPO / 'benchmarks_v2'
tmp = T / 'all'; shutil.rmtree(tmp, ignore_errors=True)
made = bench_v2.materialize(root, tmp)
for sub in ('bench', 'bench_ref'):
    (T / sub).mkdir(exist_ok=True)
n = 0
for d in made:
    pid = d.name.split('__')[0]
    if pid in DEV or not _passed(pid):
        continue
    dst = T / 'bench' / d.name
    if not dst.exists():
        shutil.copytree(d, dst); n += 1
    ref = T / 'bench_ref' / f'{pid}__ref'
    if not ref.exists():
        shutil.copytree(d, ref)
        shutil.copy2(ref / 'reference.cpp', ref / 'buggy.cpp')
        (ref / 'bug.yaml').write_text('type: none\nbug_lines: []\norigin: reference\n'
                                      'description: Bản đúng (reference.cpp) dùng để đếm báo sai oan.\n', encoding='utf-8')
shutil.rmtree(tmp)
print('bản lỗi mới', n, '| tổng bản lỗi', len(list((T/'bench').iterdir())), '| bản đúng', len(list((T/'bench_ref').iterdir())))
