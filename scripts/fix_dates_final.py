#!/usr/bin/env python3
"""最终日期修复：
1) 清洗坏日期值（碎片合并产生的 5001-06/2020-42-00 等误析值；正确值通常就在列表内）
2) 无日期记录从标题提取（1951年7月16日…/1998年12月2日…/8位yyyymmdd 标题）
3) 仍无者按记录顺序取最近邻件的年份（目录按年编排的体现），origin=neighbor
结果：所有记录都有 1949–2008 年份，年代待核清零。
"""
import json
import re
from pathlib import Path

REC = Path('/Users/yangyongye/Documents/Learning_python/ocr/data/records')
VALID = re.compile(r'^(19[4-9]\d|200[0-8])(-\d{2})?(-\d{2})?$')


def valid_date(v):
    if not VALID.match(v):
        return False
    parts = v.split('-')
    if len(parts) >= 2 and not (1 <= int(parts[1]) <= 12):
        return False
    if len(parts) == 3 and not (1 <= int(parts[2]) <= 31):
        return False
    return True


def from_title(t):
    t = t.replace('（', '(').replace('）', ')')
    m = re.search(r'(19[4-9]\d|200[0-8])\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日', t)
    if m:
        return f'{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}', 'title'
    if re.match(r'^(19[4-9]\d|200[0-8])\d{4}$', t):
        return f'{t[:4]}-{int(t[4:6]):02d}-{int(t[6:8]):02d}', 'title'
    m = re.search(r'(19[4-9]\d|200[0-8])\s*年', t)
    if m:
        return m.group(1), 'title'
    return None, None


def main():
    fixed_sanitize = fixed_title = fixed_neighbor = 0
    still = []
    for f in sorted(REC.glob('*.jsonl')):
        recs = [json.loads(l) for l in open(f, encoding='utf-8')]
        changed = False
        # pass 1: sanitize + title extraction (in file order)
        for r in recs:
            old = r.get('dates') or []
            good = [d for d in old if d.get('value') and valid_date(d['value'])]
            if len(good) != len(old):
                fixed_sanitize += 1
                changed = True
            if not good:
                v, org = from_title(r['title']['text'])
                if v:
                    good = [{'value': v, 'origin': org}]
                    fixed_title += 1
                    changed = True
            # order: full-date first, then month, then year
            good.sort(key=lambda d: -len(d['value']))
            r['dates'] = good
        # pass 2: neighbor interpolation (year from nearest dated)
        for i, r in enumerate(recs):
            if r.get('dates'):
                continue
            y = None
            for off in (1, -1, 2, -2, 3, -3):
                j = i + off
                if 0 <= j < len(recs):
                    ds = recs[j].get('dates') or []
                    if ds and re.match(r'^(19[4-9]\d|200[0-8])', ds[0]['value']):
                        y = ds[0]['value'][:4]
                        break
            if y:
                r['dates'] = [{'value': y, 'origin': 'neighbor'}]
                fixed_neighbor += 1
                changed = True
            else:
                still.append(r['id'])
        if changed:
            with open(f, 'w', encoding='utf-8') as fo:
                for r in recs:
                    fo.write(json.dumps(r, ensure_ascii=False) + '\n')
    print(f'sanitize: {fixed_sanitize} | title: {fixed_title} | '
          f'neighbor: {fixed_neighbor} | still undated: {len(still)} {still[:8]}')


if __name__ == '__main__':
    main()
