#!/usr/bin/env python3
"""二阶段判定：对 370 条「页面命中但题名不符」分流。

对每条的命中页，找覆盖该页的记录，取「目录题在记录正文中的覆盖率」最高者：
  ≥0.5  → 已在库·记录题名损坏（记录正文含本文，题名是OCR坏行）→ 记录ID
  <0.5  → 分切遗漏·未建记录（同页其他文件有记录，本件漏建）
日期冲突误杀的 12 条 → 已在库·日期待核
"""
import json
import re
import sys
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

from hanziconv import HanziConv

sys.path.insert(0, str(Path(__file__).parent))
from verify_missing_docs import norm  # noqa: E402

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
AUD = ROOT / 'data' / 'site_audit'
SHARD_DIRS = {y: ROOT / 'data' / f'run_out_hbhb{y}' for y in
              ['1953', '1954', '1955', '1956', '1957', '1959', '1960', '1963']}
DOCX_FAS = {'1949': 'hb_1949-1952', '1958': 'hb_1958', '1961': 'hb_1961', '1962': 'hb_1962'}


def body_contain(ntitle, r):
    rb = norm(''.join(r['body']['paras']) + r['title']['text'])
    grams = [ntitle[i:i + 2] for i in range(len(ntitle) - 1)] or ['']
    return sum(1 for g in grams if g in rb) / len(grams)


def main():
    items = [json.loads(l) for l in open(AUD / 'missing_verification.jsonl',
                                         encoding='utf-8')]
    recs_by_unit = {}
    for f in (ROOT / 'data' / 'records').glob('*.jsonl'):
        unit = f.stem
        recs_by_unit[unit] = [json.loads(l) for l in open(f, encoding='utf-8')]

    def rec_key(unit, rid):
        return rid.rsplit('-', 1)[0].replace('hb', 'hb_') if unit.startswith('hb') else \
            'vol' + rid[3] + '_' + rid[3:]

    for x in items:
        v = x.get('verify') or {}
        if v.get('verdict') == '记录在·日期冲突误杀':
            x['verify']['final'] = '已在库·日期待核'
            continue
        if v.get('verdict') == '疑似在·弱匹配':
            x['verify']['final'] = '待人工·弱匹配'
            continue
        best_u = v.get('unit_id')
        if best_u is None:
            x['verify']['final'] = '待人工'
            continue
        unit_id = int(best_u) if str(best_u).isdigit() else best_u
        unit = x['unit']
        recs = recs_by_unit.get(x['unit'])
        if recs is None:
            x['verify']['final'] = '待人工'
            continue
        ntitle = norm(x['toc_title'])
        covering = []
        if unit.startswith('hb'):
            for r in recs:
                pages = r.get('pages') or []
                if pages and min(pages) - 1 <= int(unit_id) <= max(pages) + 1:
                    covering.append(r)
        else:
            anchored = sorted([(r['anchor'].get('title_idx', -1), r) for r in recs
                               if (r.get('anchor') or {}).get('title_idx') is not None])
            for (ti, r), (nti, _) in zip(anchored, anchored[1:] + [(10 ** 9, None)]):
                if 0 <= ti <= int(unit_id) < nti:
                    covering.append(r)
        best, best_c = None, 0.0
        for r in covering:
            c = body_contain(ntitle, r)
            if c > best_c:
                best, best_c = r, c
        if best is not None and best_c >= 0.5:
            x['verify']['final'] = '已在库·记录题名损坏'
            x['verify']['final_rec'] = best['id']
            x['verify']['final_contain'] = round(best_c, 2)
        else:
            x['verify']['final'] = '分切遗漏·未建记录'
            x['verify']['final_page'] = best_u

    with open(AUD / 'missing_verification.jsonl', 'w', encoding='utf-8') as fo:
        for x in items:
            fo.write(json.dumps(x, ensure_ascii=False) + '\n')

    cnt = {}
    for x in items:
        f = x['verify'].get('final')
        cnt[f] = cnt.get(f, 0) + 1
    print('FINAL:', json.dumps(cnt, ensure_ascii=False))
    per = {}
    for x in items:
        f_, vf = x['fascicle'], x['verify'].get('final', '')
        per.setdefault(f_, defaultdict(int))
        per[f_][vf] += 1
    for k in sorted(per):
        print(k, dict(per[k]))
    (AUD / 'missing_final_counts.json').write_text(json.dumps(cnt, ensure_ascii=False, indent=1),
                                                   encoding='utf-8')


if __name__ == '__main__':
    main()
