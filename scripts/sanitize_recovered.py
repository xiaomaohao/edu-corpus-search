#!/usr/bin/env python3
"""净化 body_recovered_* 记录的正文：截断越界的整书附属内容与他篇文献内容。
规则（取最早的命中位置截断）：
 1. 独立短行命中整书附属标题（目录/后记/索引/附录/出版说明…）
 2. 行首 16 字 norm 命中其他记录标题（P16 表）且 Dice≥0.5（另一篇文献）
 3. 目录行样式：编号标题行(三、…) 且短(<24字) 且下一行也是短编号/标题行 → 目录区块头
输出: data/site_audit/sanitize_report.json
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from semantic_split import dice, ntext as norm  # noqa: E402

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
REC = ROOT / 'data' / 'records'
PARATEXT = {'目录', '总目', '后记', '索引', '附录', '编后记', '再版后记', '修订后记',
            '出版说明', '再版说明', '修订说明', '凡例', '主要参考书目', '参考文献',
            '人名索引', '内容索引', '附件目录', '征稿启事', '目录一览表'}
SEC = re.compile(r'^[一二三四五六七八九十]+、')


def build_maps(all_titles):
    keys = set()
    for t in all_titles:
        nt = norm(t)
        if len(nt) >= 20:
            keys.add(nt[:20])
        elif len(nt) >= 8:
            keys.add(nt)
    return {k[:16]: k for k in keys}


def main():
    units = {}
    all_titles = []
    for f in sorted(REC.glob('*.jsonl')):
        recs = [json.loads(l) for l in open(f, encoding='utf-8')]
        units[f.stem] = recs
        all_titles += [x['title']['text'] for x in recs]
    P16 = build_maps(all_titles)

    report = []
    for unit, recs in units.items():
        changed = False
        for r in recs:
            fl = r.get('flags') or []
            if not any(x.startswith('body_recovered') for x in fl):
                continue
            own20 = norm(r['title']['text'])[:20]
            body = r['body']['paras']
            cut = None
            reason = None
            for i, s in enumerate(body):
                ns = norm(s)
                if not ns:
                    continue
                if len(ns) <= 10 and ns in PARATEXT and i > 20:
                    cut, reason = i, f'paratext:{s.strip()[:12]}'
                    break
                if len(ns) >= 16:
                    k = P16.get(ns[:16])
                    if k and k != own20 and dice(s, k) >= 0.5:
                        cut, reason = i, f'othertitle:{k[:14]}'
                        break
                # 目录区块头样式已弃用：会误伤同篇文献的章节标题（如通报的"一、基本情况"）
                pass
            if cut is None or cut < 10:
                continue
            new_body = body[:cut]
            if sum(len(x) for x in new_body) < 60:
                continue  # 截完就没了 → 不动，交由后续人工
            removed = r['body']['n_chars'] - sum(len(x) for x in new_body)
            r['body'] = {'paras': new_body, 'n_chars': sum(len(x) for x in new_body)}
            report.append({'id': r['id'], 'cut_at': cut, 'removed_chars': removed,
                           'reason': reason})
            changed = True
        if changed:
            with open(REC / f'{unit}.jsonl', 'w', encoding='utf-8') as fo:
                for r in recs:
                    fo.write(json.dumps(r, ensure_ascii=False) + '\n')
    print('净化记录数:', len(report))
    for x in report[:20]:
        print('  ', x['id'], '| 剪', x['removed_chars'], '字 |', x['reason'])
    with open(ROOT / 'data/site_audit/sanitize_report.json', 'w',
              encoding='utf-8') as fo:
        json.dump(report, fo, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
