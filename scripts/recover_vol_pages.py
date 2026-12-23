#!/usr/bin/env python3
"""四卷缺文定向恢复：DOCX 印本页码标记 → 分片反查校准 PDF 页 → tesseract 定向 OCR → 提取正文。"""
import json
import re
import subprocess
from difflib import SequenceMatcher
from pathlib import Path

from docx import Document
from hanziconv import HanziConv

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
REC = ROOT / 'data' / 'records'
CACHE = Path('/Users/yangyongye/.hermes/profiles/literature/cache/scratch/ocr_pages')
CACHE.mkdir(parents=True, exist_ok=True)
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
MARK = re.compile(r'（原文第(\d+)页）')


def norm(s):
    return re.sub(r'[\s\u3000，。、“”‘’《》()（）·.．\-—－－]', '',
                  HanziConv.toSimplified(s))


def shard_pages(d):
    pages = {}
    for fp in sorted(Path(d).glob('*.jsonl')):
        for line in open(fp, encoding='utf-8'):
            r = json.loads(line)
            if r.get('blocks'):
                pages[int(r['page'])] = ''.join(
                    b.get('text', '') for b in r['blocks'])
    return pages


def ocr_page(pdf, p, tag):
    txt = CACHE / f'{tag}_{p}.txt'
    if txt.exists():
        return txt.read_text(encoding='utf-8')
    png = CACHE / f'{tag}_{p}'
    subprocess.run(['pdftoppm', '-f', str(p), '-l', str(p), '-r', '150', '-png',
                    '-singlefile', str(pdf), str(png)], check=True,
                   capture_output=True, timeout=120)
    subprocess.run(['tesseract', str(png) + '.png', str(txt)[:-4], '-l', 'chi_sim'],
                   check=True, capture_output=True, timeout=300)
    import os
    if os.path.exists(str(png) + '.png'):
        os.remove(str(png) + '.png')
    return txt.read_text(encoding='utf-8')


def main():
    title_norms = set()
    allrec = []
    for f in sorted(REC.glob('*.jsonl')):
        for l in open(f, encoding='utf-8'):
            r = json.loads(l)
            allrec.append(r)
            title_norms.add(norm(r['title']['text'])[:20])
    for unit in ['vol1_1949-1975', 'vol3_1998-2002', 'vol4_2003-2008']:
        recs = [json.loads(l) for l in open(REC / f'{unit}.jsonl', encoding='utf-8')]
        rows = [r for r in recs if 'missing_body' in (r.get('flags') or [])
                and r['body']['n_chars'] < 30]
        if not rows:
            continue
        paras = [p.text for p in Document(ROOT / 'docx' / VOL_DOCX[unit]).paragraphs]
        shard = shard_pages(SHARDS[unit])
        pdf = VOL_PDF[unit]
        tag = unit[:6]
        # 校准：取 3 个标记，用标记前文字反查分片页
        marks = [(m.start(), int(m.group(1))) for m in MARK.finditer('\n'.join(paras))]
        # 位置→段落索引近似：用累计字符偏移
        offsets, acc = [], 0
        for i, t in enumerate(paras):
            offsets.append(acc)
            acc += len(t) + 1
        calib = []
        for pos, printed in marks:
            # 找 pos 所在段
            import bisect
            i = bisect.bisect_right(offsets, pos) - 1
            ctx = norm(paras[i][:30])
            if len(ctx) < 8:
                continue
            for pg, text in shard.items():
                if ctx[:12] and ctx[:12] in norm(text):
                    calib.append((printed, pg))
                    break
            if len(calib) >= 3:
                break
        if len(calib) < 2:
            print(unit, '校准失败', calib)
            continue
        (p1, q1), (p2, q2) = calib[0], calib[-1]
        slope = (q2 - q1) / max(1, (p2 - p1))
        print(unit, '校准:', calib, '斜率:', round(slope, 3))
        import bisect
        rec_changed = False
        recs_by_id = {x['id']: i for i, x in enumerate(recs)}
        for row in rows:
            r = recs[recs_by_id[row['id']]]
            own = norm(r['title']['text'])
            ti = r.get('anchor', {}).get('title_idx')
            if ti is None or ti >= len(paras):
                continue
            # 最近标记（前面）→ 印本页 → pdf 页
            pos_before = None
            printed = None
            for m in MARK.finditer('\n'.join(paras[:ti])):
                printed = int(m.group(1))
            if printed is None:
                continue
            pdfp = int(round(printed * slope)) + (q1 - int(p1 * slope))
            pdfp = max(1, pdfp)
            pages = sorted({pdfp, pdfp + 1, pdfp + 2, pdfp + 3})
            texts = {}
            for p in pages:
                try:
                    texts[p] = ocr_page(pdf, p, tag)
                except Exception:
                    pass
            lines = []
            for p in pages:
                for l2 in texts.get(p, '').splitlines():
                    if l2.strip():
                        lines.append(l2.strip())
            ti_line = None
            best_s = 0.0
            for i, l2 in enumerate(lines):
                s2 = SequenceMatcher(None, own[:20], norm(l2)[:20]).ratio()
                if s2 > best_s:
                    best_s, ti_line = s2, i
            if ti_line is None or best_s < 0.45:
                continue
            body = []
            for l2 in lines[ti_line + 1:]:
                nl = norm(l2)
                if len(nl) >= 6 and nl[:20] in title_norms:
                    break
                if re.match(r'^\d{1,3}$', l2) or '原文第' in l2:
                    continue
                body.append(l2)
                if len(body) > 300:
                    break
            if sum(len(b) for b in body) < 60:
                continue
            r['body'] = {'paras': body, 'n_chars': sum(len(b) for b in body)}
            r['stub'] = False
            fl = r.setdefault('flags', [])
            fl[:] = [x for x in fl if x != 'missing_body']
            fl.append('body_recovered_ocr')
            rec_changed = True
            print('  回收', r['id'], '|', len(body), '段')
        if rec_changed:
            with open(REC / f'{unit}.jsonl', 'w', encoding='utf-8') as fo:
                for r in recs:
                    fo.write(json.dumps(r, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
