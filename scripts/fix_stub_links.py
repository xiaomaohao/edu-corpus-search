#!/usr/bin/env python3
"""空正文记录处理：
- 模糊匹配同名/近名有正文记录（sim≥0.72 且年份±2，或 sim≥0.80）→ full_text_in
- 无匹配 → 标记 missing_body（如实待补）
"""
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

from hanziconv import HanziConv

REC = Path('/Users/yangyongye/Documents/Learning_python/ocr/data/records')


def norm(s):
    return re.sub(r'[\s\u3000，。、“”‘’《》()（）·.．\-—－－节录路]', '', HanziConv.toSimplified(s))


def yyear(r):
    for d in (r.get('dates') or []):
        v = d.get('value', '')
        if re.match(r'^(19[4-9]\d|200[0-8])', v):
            return int(v[:4])
        m = re.match(r'^(\d{4})-(\d{4})$', v)
        if m:
            return int(m.group(1))
    return None


def main():
    recs_all = []
    for f in sorted(REC.glob('*.jsonl')):
        for l in open(f, encoding='utf-8'):
            recs_all.append(json.loads(l))
    full = [r for r in recs_all if r['body']['n_chars'] > 200]
    stubs = [r for r in recs_all if r['body']['n_chars'] < 30]
    print('stubs:', len(stubs), '| full:', len(full))

    linked = missing = 0
    for unit in sorted({r['unit'] for r in stubs}):
        recs = [json.loads(l) for l in open(REC / f'{unit}.jsonl', encoding='utf-8')]
        changed = False
        for r in recs:
            if r['body']['n_chars'] >= 30:
                continue
            nt = norm(r['title']['text'])
            if len(nt) < 4:
                continue  # 纯日期/页码存根，无法判重
            ry = yyear(r)
            best, best_s = None, 0.0
            for cand in full:
                ct = norm(cand['title']['text'])
                s = SequenceMatcher(None, nt, ct).ratio()
                cy = yyear(cand)
                ok = s >= 0.80 or (s >= 0.72 and ry and cy and abs(ry - cy) <= 2)
                if ok and s > best_s:
                    best, best_s = cand, s
            if best:
                ids = [best['id']]
                r['full_text_in'] = ids
                r.setdefault('flags', []).append(f'stub_fulltext_link:{best["id"]}')
                linked += 1
            else:
                if 'missing_body' not in (r.get('flags') or []):
                    r.setdefault('flags', []).append('missing_body')
                missing += 1
            changed = True
        if changed:
            with open(REC / f'{unit}.jsonl', 'w', encoding='utf-8') as fo:
                for r in recs:
                    fo.write(json.dumps(r, ensure_ascii=False) + '\n')
    print('linked:', linked, '| missing:', missing)


if __name__ == '__main__':
    main()
