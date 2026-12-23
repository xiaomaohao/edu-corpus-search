#!/usr/bin/env python3
"""Validate an llm_out* directory, merge (protected), and report theme coverage."""
import json
import glob
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
OUTDIR = ROOT / (sys.argv[1] if len(sys.argv) > 1 else 'data/eval/llm_out2')
VALID = {t['id'] for t in json.load(
    open(ROOT / 'data/site_audit/theme_taxonomy_draft.json', encoding='utf-8'))['themes']}

total_lines = 0
problems = []
for f in sorted(glob.glob(str(OUTDIR / '*.out.jsonl'))):
    ids_in = [json.loads(l)['id'] for l in open(f, encoding='utf-8')]
    n = 0
    for l in open(f, encoding='utf-8'):
        l = l.strip()
        if not l:
            continue
        r = json.loads(l)
        n += 1
        tags = r.get('tags')
        if not isinstance(tags, list) or len(tags) > 3:
            problems.append(f"{Path(f).name} bad tags {r.get('id')}")
        bad = [t for t in (tags or []) if t not in VALID]
        if bad:
            problems.append(f'{Path(f).name} invalid {bad}')
    if n != len(ids_in):
        problems.append(f'{Path(f).name} 行数 {n}!={len(ids_in)}')
    total_lines += n
print('outputs:', len(glob.glob(str(OUTDIR / '*.out.jsonl'))),
      '| lines:', total_lines, '| problems:', len(problems))
for p in problems[:6]:
    print(' ', p)

r = subprocess.run(['env', '-u', 'PYTHONPATH', '-u', 'VIRTUAL_ENV',
                    '/usr/local/bin/python3', 'scripts/merge_themes.py',
                    str(OUTDIR)],
                   capture_output=True, text=True, cwd=str(ROOT))
print('--- merge ---')
print(r.stdout[-600:] or r.stderr[-400:])
r2 = subprocess.run(['env', '-u', 'PYTHONPATH', '-u', 'VIRTUAL_ENV',
                     '/usr/local/bin/python3', 'scripts/theme_stats.py'],
                    capture_output=True, text=True, cwd=str(ROOT))
print('--- stats ---')
print(r2.stdout[:600] or r2.stderr[-400:])
