#!/usr/bin/env python3
"""语义归属二轮：对有 VLM 页面缓存的 missing_body 记录，跳过标题定位，
直接用 assign_body(own, next_title) 做整页语义归属切分。零 OCR 成本。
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
CACHE = Path('/Users/yangyongye/.hermes/profiles/literature/cache/scratch/vlm_pages')
PARATEXT = {'目录', '总目', '后记', '索引', '附录', '编后记', '出版说明', '再版说明',
            '修订说明', '凡例', '主要参考书目', '参考文献', '人名索引'}
HEADERS = {'中华人民共和国重要教育文献', '教育文献法令汇编', '重要教育文献'}
SHARDS = {'vol1_1949-1975': ROOT / 'data/run_out_1949',
          'vol3_1998-2002': ROOT / 'data/run_out_1998',
          'vol4_2003-2008': ROOT / 'data/run_out_2003'}
VOL_DOCX = {'vol1_1949-1975': '中华人民共和国重要教育文献1949-1975.docx',
            'vol3_1998-2002': '中华人民共和国重要教育文献1998-2002.docx',
            'vol4_2003-2008': '中华人民共和国重要教育文献2003-2008.docx'}
VOL_PDF = {}
for f in (ROOT / 'pdf').glob('*.pdf'):
    if '1949' in f.name:
        VOL_PDF['vol1_1949-1975'] = f
    elif '1998' in f.name:
        VOL_PDF['vol3_1998-2002'] = f
    elif '2003' in f.name:
        VOL_PDF['vol4_2003-2008'] = f
HB_PDF = {}
for f in (ROOT / '教育文献法令汇编word' / 'pdf').glob('*.pdf'):
    m = re.search(r'(19[45]\d|19[6-9]\d)', f.stem)
    if m:
        HB_PDF.setdefault(m.group(1), f)


def cached_lines(tag, p0):
    out = []
    for p in (p0, p0 + 1, p0 + 2):
        fp = CACHE / f'{tag}_{p}.vlm.txt'
        if not fp.exists():
            return None
        text = fp.read_text(encoding='utf-8')
        if text.startswith('GenerationResult(text='):
            i = text.find("text='")
            rest = text[i + 6:]
            j = rest.rfind("')")
            inner = rest[:j] if j > 0 else rest
            inner = inner.replace("\\'", "'").replace('\\"', '"')
            inner = inner.replace('\\n', '\n').replace('\\t', ' ')
            text = inner
        out += [x.strip() for x in text.splitlines() if x.strip()]
    return out


def pdf_page_for(r, unit):
    """返回 (tag, p0) 或 None"""
    a = r.get('anchor') or {}
    if unit == 'vol2_1976-1997':
        pp = a.get('printed_page')
        return ('vol2', pp - 1487 if pp else None)
    if unit in VOL_PDF:
        from docx import Document
        if not hasattr(pdf_page_for, '_cache'):
            pdf_page_for._cache = {}
        if unit not in pdf_page_for._cache:
            paras = [p.text for p in Document(
                ROOT / 'docx' / VOL_DOCX[unit]).paragraphs]
            offsets, acc = [], 0
            for t in paras:
                offsets.append(acc)
                acc += len(t) + 1
            marks = [(m.start(), int(m.group(1)))
                     for m in re.finditer(r'（原文第(\d+)页）', '\n'.join(paras))]
            shard = {}
            for fp in sorted(SHARDS[unit].glob('*.jsonl')):
                for line in open(fp, encoding='utf-8'):
                    rr = json.loads(line)
                    if rr.get('blocks'):
                        shard[int(rr['page'])] = ''.join(
                            b.get('text', '') for b in rr['blocks'])
            import bisect
            calib = []
            for pos, printed in marks:
                i = bisect.bisect_right(offsets, pos) - 1
                ctx = norm(paras[i][:30])
                if len(ctx) < 8:
                    continue
                for pg, txt in shard.items():
                    if ctx[:12] and ctx[:12] in norm(txt):
                        calib.append((printed, pg))
                        break
                if len(calib) >= 3:
                    break
            pdf_page_for._cache[unit] = (paras, offsets, marks, calib)
        paras, offsets, marks, calib = pdf_page_for._cache[unit]
        ti = a.get('title_idx')
        if ti is None or ti >= len(offsets) or len(calib) < 2:
            return None
        (pa, qa), (pb, qb) = calib[0], calib[-1]
        slope = (qb - qa) / max(1, pb - pa)
        inter = qa - slope * pa
        import bisect
        i = bisect.bisect_right(offsets, offsets[ti]) - 1
        printed = None
        for pos, pp in marks:
            if pos <= offsets[ti]:
                printed = pp
        if printed is None:
            return None
        return (unit[:6], max(1, int(round(printed * slope + inter))))
    if unit.startswith('hb_'):
        return (unit[:6], a.get('page'))
    return None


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
        if nt in HEADERS:
            continue
        if len(nt) >= 20:
            keys.add(nt[:20])
        elif len(nt) >= 8:
            keys.add(nt)
    P16 = {k[:16]: k for k in keys}

    n_ok = 0
    for unit, recs in units.items():
        changed = False
        for idx, r in enumerate(recs):
            if 'missing_body' not in (r.get('flags') or []):
                continue
            loc = pdf_page_for(r, unit)
            if loc is None or loc[1] is None:
                continue
            tag, p0 = loc
            lines = cached_lines(tag, p0)
            if not lines:
                continue
            own20 = norm(r['title']['text'])[:20]
            nxt = recs[idx + 1]['title']['text'] if idx + 1 < len(recs) else None
            # 翻转停止 + 早期相关性门槛（残缺标题专用，不用 assign_body）
            own_b = SS.bigrams(r['title']['text'])
            next_b = SS.bigrams(nxt) if nxt else None
            gate_ok = False
            body2 = []
            total = 0
            for l2 in lines[:400]:
                nl = norm(l2)
                if not nl:
                    continue
                if any(len(nl) >= 8 and nl.startswith(h[:12]) for h in HEADERS):
                    continue
                if re.match(r'^\d{1,3}$', l2) or re.match(r'^[#*\-=\|]+\s*$', l2):
                    continue
                lb = SS.bigrams(l2)
                s_own = 2 * len(lb & own_b) / max(1, len(lb) + len(own_b))
                s_next = (2 * len(lb & next_b) / max(1, len(lb) + len(next_b))) \
                    if next_b else 0.0
                if not body2 and not gate_ok:
                    pass
                if body2 and next_b and s_next > s_own and s_next >= 0.25:
                    break
                if len(body2) < 10 and s_own >= 0.3:
                    gate_ok = True
                if body2 and not gate_ok:
                    break  # 前10行都不相关 → 页面与标题不符，放弃
                body2.append(l2)
                total += len(l2)
                if total > 3500:
                    break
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
            if n < 300:
                continue
            r['body'] = {'paras': body2, 'n_chars': n}
            r['stub'] = False
            fl = r.setdefault('flags', [])
            fl[:] = [x for x in fl if x != 'missing_body']
            fl.append('body_recovered_vlm')
            n_ok += 1
            changed = True
            print(f'  回收 {r["id"]} | {n} 字 | {tag} p{p0}', flush=True)
        if changed:
            with open(REC / f'{unit}.jsonl', 'w', encoding='utf-8') as fo:
                for r in recs:
                    fo.write(json.dumps(r, ensure_ascii=False) + '\n')
    mb = 0
    for f in sorted(REC.glob('*.jsonl')):
        for l in open(f, encoding='utf-8'):
            if 'missing_body' in (json.loads(l).get('flags') or []):
                mb += 1
    print('TOTAL recovered:', n_ok, '| missing_body 剩余:', mb, flush=True)
    print('ALL-DONE', flush=True)


if __name__ == '__main__':
    main()
