#!/usr/bin/env python3
"""清洗 body_recovered_vlm 的 GenerationResult 包装字符串：
解出内层 text → 真实换行 → 标题定位/语义切分 → 净化规则 → 重写正文。
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import semantic_split as SS  # noqa: E402
from semantic_split import ntext as norm  # noqa: E402

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
REC = ROOT / 'data' / 'records'
PARATEXT = {'目录', '总目', '后记', '索引', '附录', '编后记', '再版后记', '修订后记',
            '出版说明', '再版说明', '修订说明', '凡例', '主要参考书目', '参考文献',
            '人名索引', '内容索引', '附件目录', '征稿启事'}


def unwrap(s):
    if not s.startswith('GenerationResult(text='):
        return s
    i = s.find("text='")
    rest = s[i + 6:]
    j = rest.rfind("')")
    inner = rest[:j] if j > 0 else rest
    inner = inner.replace("\\'", "'").replace('\\"', '"')
    inner = inner.replace('\\n', '\n').replace('\\t', ' ').replace('\\\\', '\\')
    return inner


def main():
    units = {}
    all_titles = []
    for f in sorted(REC.glob('*.jsonl')):
        recs = [json.loads(l) for l in open(f, encoding='utf-8')]
        units[f.stem] = recs
        all_titles += [x['title']['text'] for x in recs]
    keys = set()
    for t in all_titles:
        nt = norm(t)
        if nt in ('中华人民共和国重要教育文献', '教育文献法令汇编', '重要教育文献'):
            continue  # 书名页眉不是文献标题
        if len(nt) >= 20:
            keys.add(nt[:20])
        elif len(nt) >= 8:
            keys.add(nt)
    P16 = {k[:16]: k for k in keys}
    HEADERS = {'中华人民共和国重要教育文献', '教育文献法令汇编', '重要教育文献'}

    fixed, still_bad = 0, []
    for unit, recs in units.items():
        changed = False
        for r in recs:
            fl = r.get('flags') or []
            if 'body_recovered_vlm' not in fl:
                continue
            body = r['body']['paras']
            text = unwrap(body[0] if len(body) == 1 else '\n'.join(body))
            lines = [x.strip() for x in text.splitlines() if x.strip()]
            own20 = norm(r['title']['text'])[:20]
            # 标题行候选：逐个试切，取首个产出≥300字的位置
            cands = []
            for i, l2 in enumerate(lines):
                s2 = SS.dice(r['title']['text'], l2)
                if s2 >= 0.4:
                    cands.append((i, s2))
            cands.sort(key=lambda x: x[0])
            body2 = None
            for ci, _ in cands:
                b_try = []
                for l2 in lines[ci + 1:]:
                    nl = norm(l2)
                    if any(nl.startswith(h[:12]) for h in HEADERS if len(nl) >= 8):
                        continue  # 页眉跳过
                    if len(nl) >= 12 and P16.get(nl[:16]) not in (None, own20):
                        break
                    if re.match(r'^\d{1,3}$', l2) or re.match(r'^[#*\-=\|]+\s*$', l2):
                        continue
                    b_try.append(l2)
                if sum(len(x) for x in b_try) >= 300:
                    body2 = b_try
                    break
            if body2 is None:
                ridx = recs.index(r)
                nxt = recs[ridx + 1]['title']['text'] if ridx + 1 < len(recs) else None
                body2, _ = SS.assign_body(lines, r['title']['text'], nxt, max_lines=400)
            # 净化
            cut = None
            for i, s in enumerate(body2):
                ns = norm(s)
                if len(ns) <= 10 and ns in PARATEXT and i > 20:
                    cut = i
                    break
                if len(ns) >= 16:
                    k = P16.get(ns[:16])
                    if k and k != own20 and SS.dice(s, k) >= 0.5:
                        cut = i
                        break
            if cut is not None and cut >= 10:
                body2 = body2[:cut]
            n = sum(len(x) for x in body2)
            if n < 80:
                # 回退：垃圾正文不入库，恢复 missing_body 如实标注
                r['body'] = {'paras': [], 'n_chars': 0}
                r['stub'] = True
                fl = r.setdefault('flags', [])
                fl[:] = [x for x in fl if x != 'body_recovered_vlm']
                if 'missing_body' not in fl:
                    fl.append('missing_body')
                still_bad.append((r['id'], n))
                changed = True
                continue
            r['body'] = {'paras': body2, 'n_chars': n}
            fixed += 1
            changed = True
        if changed:
            with open(REC / f'{unit}.jsonl', 'w', encoding='utf-8') as fo:
                for r in recs:
                    fo.write(json.dumps(r, ensure_ascii=False) + '\n')
    print('清洗修复:', fixed, '| 仍不合格:', len(still_bad))
    for x in still_bad:
        print('  ', x)
    mb = 0
    for f in sorted(REC.glob('*.jsonl')):
        for l in open(f, encoding='utf-8'):
            if 'missing_body' in (json.loads(l).get('flags') or []):
                mb += 1
    print('missing_body 剩余:', mb)


if __name__ == '__main__':
    main()
