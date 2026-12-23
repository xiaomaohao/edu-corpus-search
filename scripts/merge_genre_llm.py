#!/usr/bin/env python3
"""Validate llm_out4 (genre) and merge into records (flag genre_from_llm)."""
import json
import glob
from collections import Counter
from pathlib import Path

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
OUT = ROOT / 'data/eval/llm_out4'
VALID = {'通知', '意见', '指示', '决定', '规定', '办法', '纪要', '报告', '讲话',
         '批复', '复函', '请示', '纲要', '方案', '章程', '条例', '计划', '规划',
         '标准', '决议', '命令', '通报', '批示', '通告', '函', '总结', '社论',
         '按语', '简报', '公告', '说明', '无'}

problems = []
genre_by_id = {}
for f in sorted(glob.glob(str(OUT / '*.out.jsonl'))):
    for l in open(f, encoding='utf-8'):
        l = l.strip()
        if not l:
            continue
        try:
            r = json.loads(l)
        except Exception:
            problems.append(f'{Path(f).name} bad json')
            continue
        g = r.get('genre')
        if g not in VALID:
            problems.append(f'{Path(f).name} invalid genre {g!r} ({r.get("id")})')
            continue
        if g != '无':
            genre_by_id[r['id']] = g
print('judged:', len(genre_by_id), '| problems:', len(problems))
for p in problems[:8]:
    print(' ', p)

REC = ROOT / 'data/records'
applied = 0
for f in sorted(REC.glob('*.jsonl')):
    recs = [json.loads(l) for l in open(f, encoding='utf-8')]
    changed = False
    for r in recs:
        if r.get('genre'):
            continue
        g = genre_by_id.get(r['id'])
        if g:
            r['genre'] = g
            r.setdefault('flags', []).append('genre_from_llm')
            applied += 1
            changed = True
    if changed:
        with open(f, 'w', encoding='utf-8') as fo:
            for r in recs:
                fo.write(json.dumps(r, ensure_ascii=False) + '\n')
vals = Counter()
total = 0
for f in sorted(REC.glob('*.jsonl')):
    for l in open(f, encoding='utf-8'):
        r = json.loads(l)
        total += 1
        vals[r.get('genre') or '(空)'] += 1
print(f'applied: {applied} | still empty: {vals.get("(空)", 0)}/{total}')
print('top:', vals.most_common(15))
