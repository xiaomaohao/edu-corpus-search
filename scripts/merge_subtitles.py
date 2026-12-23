#!/usr/bin/env python3
"""副标题记录并入前件：标题为日期/批准/社论类括号行的记录不是独立文献。
并入前件（note 记录），删除该记录（deleted_fragments.jsonl 可复查），随后重跑正文提取。
"""
import json
import re
from pathlib import Path

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
REC = ROOT / 'data' / 'records'
DL = ROOT / 'data/site_audit/deleted_fragments.jsonl'
SUBTITLE = re.compile(r'^[（(]\s*\d{4}\s*年.{4,}[）)]$')


def main():
    units = {}
    for f in sorted(REC.glob('*.jsonl')):
        units[f.stem] = [json.loads(l) for l in open(f, encoding='utf-8')]
    absorbed = []
    for unit, recs in units.items():
        drop_idx = []
        is_hb = unit.startswith('hb_')
        for i, r in enumerate(recs):
            if not SUBTITLE.match(r['title']['text'].strip()):
                continue
            if i == 0:
                continue
            prev = recs[i - 1]
            prev_needs = ('missing_body' in (prev.get('flags') or [])
                          or prev['body']['n_chars'] < 30)
            if r['body']['n_chars'] < 30:
                pass  # 空桩并入
            elif is_hb:
                continue  # 汇编日期锚点带正文=无标题文献，保留
            elif not prev_needs:
                continue  # 前件不缺正文，保持现状
            prev.setdefault('note', '')
            tag = f'副标题（并入）：{r["title"]["text"]}'
            if tag not in prev['note']:
                prev['note'] = (prev['note'] + '；' + tag).strip('；')
            if r['body']['n_chars'] > 0 and prev_needs:
                sub_line = r['title']['text'].strip()
                prev['body'] = {'paras': [sub_line] + r['body']['paras'],
                                'n_chars': len(sub_line) + r['body']['n_chars']}
                prev['stub'] = False
                pfl = prev.setdefault('flags', [])
                pfl[:] = [x for x in pfl if x != 'missing_body']
                pfl.append('body_absorbed_subtitle')
            absorbed.append({'id': r['id'], 'unit': unit,
                             'title': r['title']['text'],
                             'absorbed_into': prev['id'],
                             'reason': 'subtitle-absorbed'})
            drop_idx.append(i)
        if drop_idx:
            for i in sorted(drop_idx, reverse=True):
                del recs[i]
            with open(REC / f'{unit}.jsonl', 'w', encoding='utf-8') as fo:
                for r in recs:
                    fo.write(json.dumps(r, ensure_ascii=False) + '\n')
            print(f'{unit}: 并入删除 {len(drop_idx)} 条副标题记录')
    if absorbed:
        with open(DL, 'a', encoding='utf-8') as fo:
            for x in absorbed:
                fo.write(json.dumps(x, ensure_ascii=False) + '\n')
    total = sum(len(v) for v in units.values())
    print('并入总数:', len(absorbed), '| 当前记录总数:', total)


if __name__ == '__main__':
    main()
