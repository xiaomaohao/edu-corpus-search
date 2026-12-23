#!/usr/bin/env python3
"""文种补齐第二层：
1) 规则层：讲话/开幕词/闭幕词→讲话；公告/公报→公告；说明→说明；
   纯日期标题→继承最近有正文邻件的文种
2) 其余生成 LLM 批次（llm_batches4，40条/批）
"""
import json
import re
from collections import Counter
from pathlib import Path

from hanziconv import HanziConv

REC = Path('/Users/yangyongye/Documents/Learning_python/ocr/data/records')
OUT = Path('/Users/yangyongye/Documents/Learning_python/ocr/data/eval/llm_batches4')
OUT.mkdir(parents=True, exist_ok=True)
for old in OUT.glob('*.jsonl'):
    old.unlink()

stats = Counter()
pending = []
for f in sorted(REC.glob('*.jsonl')):
    recs = [json.loads(l) for l in open(f, encoding='utf-8')]
    changed = False
    for r in recs:
        if r.get('genre'):
            continue
        t = HanziConv.toSimplified(r['title']['text']).strip()
        g = None
        if re.search(r'(开幕词|闭幕词|讲话|发言稿|的发言)', t):
            g = '讲话'
        elif re.search(r'公告|公报', t):
            g = '公告'
        elif re.search(r'的说明|情况说明', t):
            g = '说明'
        elif re.search(r'简报$', t):
            g = '简报'
        if g:
            r['genre'] = g
            r.setdefault('flags', []).append('genre_rule2')
            stats['rule2_' + g] += 1
            changed = True
            continue
        pending.append(r)
    # neighbor pass for pure-date titles within same unit
    for i, r in enumerate(recs):
        if r.get('genre') or r not in pending:
            continue
        t = r['title']['text'].strip()
        if not re.match(r'^[（(]?\d{4}年\s*\d{1,2}月\s*\d{1,2}日[）)]?$', t):
            continue
        for off in (1, -1, 2, -2, 3, -3):
            j = i + off
            if 0 <= j < len(recs) and recs[j].get('genre') and recs[j]['body']['n_chars'] > 100:
                r['genre'] = recs[j]['genre']
                r.setdefault('flags', []).append('genre_neighbor')
                stats['neighbor'] += 1
                changed = True
                pending.remove(r)
                break
    if changed:
        with open(f, 'w', encoding='utf-8') as fo:
            for r in recs:
                fo.write(json.dumps(r, ensure_ascii=False) + '\n')

docs = [{'id': r['id'], 't': r['title']['text'][:60],
         'c': r.get('book_category') or '',
         'x': ''.join(r['body']['paras'])[:400]} for r in pending]
for i in range(0, len(docs), 40):
    part = docs[i:i + 40]
    with open(OUT / f'batch_{i // 40 + 1:03d}.jsonl', 'w', encoding='utf-8') as fo:
        for d in part:
            fo.write(json.dumps(d, ensure_ascii=False) + '\n')
print('stats:', dict(stats))
print('LLM pending:', len(docs), '→', len(list(OUT.glob("*.jsonl"))), '批')
still = sum(1 for f in REC.glob('*.jsonl') for l in open(f, encoding='utf-8')
            if not json.loads(l).get('genre'))
print('records still empty genre:', still)
