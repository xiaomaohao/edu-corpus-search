#!/usr/bin/env python3
"""Fix two OCR-misread byline years (9→8) in compilation shard records.

hb1963-000074: 1863-07-10 → 1963-07-10   (fascicle year 1963)
hb1955-000037: 1855-05-13 → 1955-05-13   (fascicle year 1955)
Corrects the primary date value and the same misread year inside body text;
adds a flag documenting the correction.
"""
import json
from pathlib import Path

REC = Path('/Users/yangyongye/Documents/Learning_python/ocr/data/records')
FIXES = {'hb1963-000074': ('1863', '1963', 'hb_1963'),
         'hb1955-000037': ('1855', '1955', 'hb_1955')}

for rid, (oldy, newy, unit) in FIXES.items():
    f = REC / f'{unit}.jsonl'
    recs = [json.loads(l) for l in open(f, encoding='utf-8')]
    hit = False
    for r in recs:
        if r['id'] != rid:
            continue
        hit = True
        d = r['dates'][0]
        assert d['value'].startswith(oldy), f'unexpected {rid} date {d}'
        d['value'] = newy + d['value'][4:]
        r.setdefault('flags', []).append(f'date_year_ocr_fixed:{oldy}->{newy}')
        n_body = 0
        r['body']['paras'] = [
            (lambda q: q)(p) if oldy + '年' not in p else p.replace(oldy + '年', newy + '年', 1)
            for p in r['body']['paras']]
        n_body = sum(1 for p in r['body']['paras'] if newy + '年' in p)
        print(f"{rid}: date -> {d['value']} | body 含订正年份段落 {n_body}")
    assert hit, f'{rid} not found in {f}'
    with open(f, 'w', encoding='utf-8') as fo:
        for r in recs:
            fo.write(json.dumps(r, ensure_ascii=False) + '\n')
print('done')
