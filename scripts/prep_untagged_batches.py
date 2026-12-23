#!/usr/bin/env python3
"""为无主题记录生成 LLM 深标批次（llm_batches2/，每批40条）。"""
import json
from pathlib import Path

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
REC = ROOT / 'data' / 'records'
OUT = ROOT / 'data' / 'eval' / 'llm_batches2'
OUT.mkdir(parents=True, exist_ok=True)
for old in OUT.glob('*.jsonl'):
    old.unlink()

docs = []
for f in sorted(REC.glob('*.jsonl')):
    for line in open(f, encoding='utf-8'):
        r = json.loads(line)
        th = (r.get('themes') or {})
        if th.get('tags'):
            continue
        docs.append({
            'id': r['id'],
            't': r['title']['text'][:60],
            'g': r.get('genre') or '',
            'w': (r.get('wenhao') or [{}])[0].get('raw', ''),
            'c': r.get('book_category') or '',
            'x': ''.join(r['body']['paras'])[:350],
        })

n = 0
for i in range(0, len(docs), 40):
    n += 1
    part = docs[i:i + 40]
    with open(OUT / f'batch_{n:03d}.jsonl', 'w', encoding='utf-8') as fo:
        for d in part:
            fo.write(json.dumps(d, ensure_ascii=False) + '\n')
print(f'{len(docs)} 条无主题记录 → {n} 批 → {OUT}')
