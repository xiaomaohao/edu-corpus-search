#!/usr/bin/env python3
"""汇编缺文定向 OCR：按记录 anchor.page 渲染 PDF 页 → tesseract → 正文提取。"""
import json
import re
import subprocess
from difflib import SequenceMatcher
from pathlib import Path

from hanziconv import HanziConv

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
REC = ROOT / 'data' / 'records'
CACHE = Path('/Users/yangyongye/.hermes/profiles/literature/cache/scratch/ocr_pages')
CACHE.mkdir(parents=True, exist_ok=True)
YEAR_PDF = {}
for f in (ROOT / '教育文献法令汇编word' / 'pdf').glob('*.pdf'):
    m = re.search(r'(19[45]\d|19[6-9]\d|19\d\d)', f.stem)
    if m:
        YEAR_PDF[m.group(1)] = f


def norm(s):
    return re.sub(r'[\s\u3000，。、“”‘’《》()（）·.．\-—－－]', '',
                  HanziConv.toSimplified(s))


def ocr_pages(pdf, pages, tag):
    texts = {}
    for p in pages:
        txt = CACHE / f'{tag}_{p}.txt'
        if txt.exists():
            texts[p] = txt.read_text(encoding='utf-8')
            continue
        png = CACHE / f'{tag}_{p}'
        subprocess.run(['pdftoppm', '-f', str(p), '-l', str(p), '-r', '150',
                        '-png', '-singlefile', str(pdf), str(png)],
                       check=True, capture_output=True, timeout=120)
        subprocess.run(['tesseract', str(png) + '.png', str(txt)[:-4], '-l', 'chi_sim'],
                       check=True, capture_output=True, timeout=300)
        try:
            os.remove(str(png) + '.png')
        except NameError:
            pass
        import os
        if os.path.exists(str(png) + '.png'):
            os.remove(str(png) + '.png')
        texts[p] = txt.read_text(encoding='utf-8')
    return texts


import os  # noqa: E402

def main():
    rows = []
    for f in sorted(REC.glob('*.jsonl')):
        for l in open(f, encoding='utf-8'):
            r = json.loads(l)
            if 'missing_body' in (r.get('flags') or []) and r['body']['n_chars'] < 30:
                rows.append(r)
    print('missing_body records:', len(rows))
    done = 0
    for r in rows:
        unit = r['unit']
        year = unit.replace('hb_', '').split('-')[0]
        pdf = YEAR_PDF.get(year)
        a = r.get('anchor') or {}
        pg = a.get('page')
        if not pdf or pg is None:
            continue
        nt = norm(r['title']['text'])
        pages = sorted({pg, pg + 1, pg + 2})
        texts = ocr_pages(pdf, pages, f'{unit}_{r["id"]}')
        # 定位标题后取正文
        all_text = '\n'.join(texts[p] for p in pages)
        lines = [l2.strip() for l2 in all_text.splitlines() if l2.strip()]
        ti = None
        best_s = 0.0
        for i, l2 in enumerate(lines):
            s = SequenceMatcher(None, nt, norm(l2)).ratio()
            if s > best_s:
                best_s, ti = s, i
        if ti is None or best_s < 0.55:
            continue
        body = []
        for l2 in lines[ti + 1:]:
            nl = norm(l2)
            if len(nl) >= 6 and any(nl == norm(x['title']['text']) for x in rows):
                break
            if re.match(r'^\d{1,3}$', l2):
                continue
            body.append(l2)
        if len(''.join(body)) < 50:
            continue
        r['body'] = {'paras': body, 'n_chars': sum(len(p) for p in body)}
        r['stub'] = False
        fl = r.setdefault('flags', [])
        fl[:] = [x for x in fl if x != 'missing_body']
        fl.append('body_recovered_ocr')
        done += 1
    for f in sorted(REC.glob('*.jsonl')):
        recs = [json.loads(l) for l in open(f, encoding='utf-8')]
        if not any('body_recovered_ocr' in (x.get('flags') or []) for x in recs):
            continue
        with open(f, 'w', encoding='utf-8') as fo:
            for r in recs:
                fo.write(json.dumps(r, ensure_ascii=False) + '\n')
    print('ocr recovered:', done)
    left = [r['id'] for r in rows if 'missing_body' in (r.get('flags') or [])]
    print('still missing:', len(left), left[:10])


if __name__ == '__main__':
    main()
