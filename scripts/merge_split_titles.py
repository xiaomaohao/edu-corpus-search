#!/usr/bin/env python3
"""标题跨记录断裂合并：missing 记录的截断标题 + 邻件标题 = 完整标题。
验证：拼接标题在缓存 VLM 页面文本中的 dice 命中须显著优于两部分单独命中。
合并后正文取二者较长者；仍缺正文的用完整标题重跑缓存页定位。
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import semantic_split as SS  # noqa: E402
from semantic_pass import cached_lines, pdf_page_for  # noqa: E402

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
REC = ROOT / 'data' / 'records'
PARATEXT = {'目录', '后记', '索引', '附录', '出版说明', '凡例', '参考文献', '人名索引'}
HEADERS = {'中华人民共和国重要教育文献', '教育文献法令汇编'}


def best_dice(title, lines):
    return max((SS.dice(title, l2) for l2 in lines[:200]), default=0.0)


def main():
    units = {}
    all_titles = []
    for f in sorted(REC.glob('*.jsonl')):
        recs = [json.loads(l) for l in open(f, encoding='utf-8')]
        units[f.stem] = recs
        all_titles += [x['title']['text'] for x in recs]
    keys = set()
    for t in all_titles:
        nt = norm_t = SS.ntext(t)
        if nt in HEADERS:
            continue
        if len(nt) >= 20:
            keys.add(nt[:20])
        elif len(nt) >= 8:
            keys.add(nt)
    P16 = {k[:16]: k for k in keys}

    merged = recovered = 0
    for unit, recs in units.items():
        changed = False
        idx = 0
        while idx < len(recs) - 1:
            r = recs[idx]
            n = recs[idx + 1]
            if 'missing_body' not in (r.get('flags') or []):
                idx += 1
                continue
            loc = pdf_page_for(r, unit)
            concat = r['title']['text'].rstrip() + n['title']['text'].lstrip()
            ok = False
            if loc and loc[1]:
                lines = cached_lines(loc[0], loc[1])
                if lines:
                    d_c = best_dice(concat, lines)
                    d_p = best_dice(r['title']['text'], lines)
                    d_n = best_dice(n['title']['text'], lines)
                    if d_c >= 0.5 and d_c >= max(d_p, d_n) + 0.12:
                        ok = True
            if not ok:
                # 无缓存启发式：前件空桩截断 + 后件非日期/机构行
                if r['body']['n_chars'] == 0 and len(r['title']['text']) <= 12 \
                        and not re.match(r'^[（(\d]', n['title']['text']) \
                        and len(n['title']['text']) >= 8:
                    ok = True
            if not ok:
                idx += 1
                continue
            # 合并
            r['title']['text'] = concat
            if n['body']['n_chars'] > r['body']['n_chars']:
                r['body'] = n['body']
            r.setdefault('note', '')
            r['note'] = (r['note'] + f'；标题断裂并入：{n["id"]}').strip('；')
            pfl = r.setdefault('flags', [])
            if n['body']['n_chars'] >= 300:
                pfl[:] = [x for x in pfl if x != 'missing_body']
                pfl.append('title_split_merged')
            del recs[idx + 1]
            merged += 1
            changed = True
            print(f'  合并 {r["id"]} ← {n["id"]} | 新标题: {concat[:40]}', flush=True)
            # 用完整标题重跑缓存页定位
            if 'missing_body' in (r.get('flags') or []):
                loc2 = pdf_page_for(r, unit)
                if loc2 and loc2[1]:
                    lines = cached_lines(loc2[0], loc2[1])
                    if lines:
                        own20 = SS.ntext(concat)[:20]
                        cands = sorted(((i2, SS.dice(concat, l2))
                                        for i2, l2 in enumerate(lines)
                                        if SS.dice(concat, l2) >= 0.4),
                                       key=lambda x: x[0])
                        body2 = None
                        for ci, _ in cands:
                            b_try = []
                            for l2 in lines[ci + 1:]:
                                nl = SS.ntext(l2)
                                if any(len(nl) >= 8 and nl.startswith(h[:12])
                                       for h in HEADERS):
                                    continue
                                if len(nl) >= 12 and P16.get(nl[:16]) \
                                        not in (None, own20):
                                    break
                                if re.match(r'^\d{1,3}$', l2):
                                    continue
                                b_try.append(l2)
                            if sum(len(x) for x in b_try) >= 300:
                                body2 = b_try
                                break
                        if body2:
                            r['body'] = {'paras': body2,
                                         'n_chars': sum(len(x) for x in body2)}
                            r['stub'] = False
                            pfl = r.setdefault('flags', [])
                            pfl[:] = [x for x in pfl if x != 'missing_body']
                            pfl.append('body_recovered_vlm')
                            recovered += 1
                            print(f'    → 正文回收 {len(body2)} 行', flush=True)
            continue  # 不递增：新合并记录可能再与后件断裂
        if changed:
            with open(REC / f'{unit}.jsonl', 'w', encoding='utf-8') as fo:
                for r in recs:
                    fo.write(json.dumps(r, ensure_ascii=False) + '\n')
    tot = sum(len(v) for v in units.values())
    mb = sum(1 for v in units.values() for r in v
             if 'missing_body' in (r.get('flags') or []))
    print('合并:', merged, '| 并后正文回收:', recovered, '| 记录总数:', tot,
          '| missing:', mb, flush=True)
    print('ALL-DONE', flush=True)


if __name__ == '__main__':
    main()
