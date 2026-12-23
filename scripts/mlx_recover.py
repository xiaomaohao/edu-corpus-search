#!/usr/bin/env python3
"""MLX PaddleOCR-VL 1.8 定向恢复：missing_body 记录逐条渲染页面 → VLM 识别 → 截取正文。
vol2（无页码定位）跳过，单独处理。
"""
import json
import re
import subprocess
import sys
from difflib import SequenceMatcher
from pathlib import Path

from docx import Document
from hanziconv import HanziConv

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
REC = ROOT / 'data' / 'records'
CACHE = Path('/Users/yangyongye/.hermes/profiles/literature/cache/scratch/vlm_pages')
CACHE.mkdir(parents=True, exist_ok=True)
MODEL = 'mlx-community/PaddleOCR-VL-1.8-4bit'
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
MARK = re.compile(r'（原文第(\d+)页）')


def norm(s):
    s = HanziConv.toSimplified(s)
    s = re.sub(r'[#*_`>\|\[\]]', '', s)
    return re.sub(r'[\s\u3000，。、“”‘’《》()（）·.．\-—－－]', '', s)


def shard_pages(d):
    pages = {}
    for fp in sorted(Path(d).glob('*.jsonl')):
        for line in open(fp, encoding='utf-8'):
            r = json.loads(line)
            if r.get('blocks'):
                pages[int(r['page'])] = ''.join(
                    b.get('text', '') for b in r['blocks'])
    return pages


def render(pdf, p, tag):
    png = CACHE / f'{tag}_{p}'
    fp = Path(str(png) + '.png')
    if not fp.exists():
        subprocess.run(['pdftoppm', '-f', str(p), '-l', str(p), '-r', '150',
                        '-png', '-singlefile', str(pdf), str(png)], check=True,
                       capture_output=True, timeout=120)
    return str(fp)


def main():
    sys.path.insert(0, str(Path(__file__).parent))
    import semantic_split as SS  # noqa: E402

    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template
    from mlx_vlm.utils import load_config

    print('loading model...', flush=True)
    model, processor = load(MODEL, trust_remote_code=True)
    config = load_config(MODEL)
    print('model ready', flush=True)

    by_unit = {}
    title_keys = set()
    for f in sorted(REC.glob('*.jsonl')):
        for l in open(f, encoding='utf-8'):
            r = json.loads(l)
            nt = norm(r['title']['text'])
            if len(nt) >= 20:
                title_keys.add(nt[:20])
            elif len(nt) >= 8:
                title_keys.add(nt)
            if 'missing_body' in (r.get('flags') or []) and r['body']['n_chars'] < 30:
                by_unit.setdefault(r['unit'], []).append(r)

    P16 = {k[:16]: k for k in title_keys}
    total_ok = 0
    deferred = []
    for unit, rows in sorted(by_unit.items()):
        if unit == 'vol2_1976-1997':
            deferred += [(r['id'], r['title']['text'][:36]) for r in rows]
            continue
        is_vol = unit in VOL_PDF
        pdf = None
        slope = inter = 0.0
        paras = []
        offsets = []
        if is_vol:
            pdf = VOL_PDF[unit]
            paras = [p.text for p in Document(ROOT / 'docx' / VOL_DOCX[unit]).paragraphs]
            offsets, acc = [], 0
            for t in paras:
                offsets.append(acc)
                acc += len(t) + 1
            joined = '\n'.join(paras)
            marks = [(m.start(), int(m.group(1))) for m in MARK.finditer(joined)]
            shard = shard_pages(SHARDS[unit])
            import bisect
            calib = []
            for pos, printed in marks:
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
                print(unit, '校准失败', flush=True)
                deferred += [(r['id'], r['title']['text'][:36]) for r in rows]
                continue
            (pa, qa), (pb, qb) = calib[0], calib[-1]
            slope = (qb - qa) / max(1, pb - pa)
            inter = qa - slope * pa
        else:
            year = unit.replace('hb_', '').split('-')[0]
            pdf = HB_PDF.get(year)
            if pdf is None:
                deferred += [(r['id'], r['title']['text'][:36]) for r in rows]
                continue
        print(f'{unit}: {len(rows)} 条待恢复', flush=True)
        n_ok = 0
        recs = [json.loads(l) for l in open(REC / f'{unit}.jsonl', encoding='utf-8')]
        recs_by_id = {x['id']: i for i, x in enumerate(recs)}
        changed = False
        for row in rows:
            r = recs[recs_by_id[row['id']]]
            own = norm(r['title']['text'])
            own20 = own[:20] if len(own) >= 20 else own
            if is_vol:
                a = r.get('anchor') or {}
                ti = a.get('title_idx')
                if ti is None or ti >= len(offsets):
                    deferred.append((r['id'], r['title']['text'][:36]))
                    continue
                import bisect
                i = bisect.bisect_right(offsets, offsets[ti]) - 1
                printed = None
                for pos, pp in marks:
                    if pos <= offsets[ti]:
                        printed = pp
                if printed is None:
                    deferred.append((r['id'], r['title']['text'][:36]))
                    continue
                p0 = max(1, int(round(printed * slope + inter)))
            else:
                p0 = (r.get('anchor') or {}).get('page')
                if p0 is None:
                    deferred.append((r['id'], r['title']['text'][:36]))
                    continue
            pages = [p0, p0 + 1, p0 + 2]
            lines = []
            page_key = f'{unit[:6]}_{p0}'
            cache_txt = CACHE / f'{page_key}.vlm.txt'
            if cache_txt.exists():
                lines = [x.strip() for x in cache_txt.read_text(
                    encoding='utf-8').splitlines() if x.strip()]
            else:
                try:
                    for p in pages:
                        png = render(pdf, p, unit[:6])
                        formatted = apply_chat_template(processor, config, 'OCR:',
                                                        num_images=1)
                        out = generate(model, processor, formatted, [png],
                                       max_tokens=4000, verbose=False)
                        for l2 in str(out).splitlines():
                            if l2.strip():
                                lines.append(l2.strip())
                    cache_txt.write_text('\n'.join(lines), encoding='utf-8')
                except Exception as e:
                    print('  OCR-ERR', r['id'], type(e).__name__, str(e)[:120], flush=True)
                    deferred.append((r['id'], r['title']['text'][:36]))
                    continue
            # 优先：标题行定位 + 标题前缀截断（简单可靠）
            ti_line = None
            best_s = 0.0
            for i, l2 in enumerate(lines):
                s2 = SS.dice(r['title']['text'], l2)
                if s2 > best_s:
                    best_s, ti_line = s2, i
            if best_s >= 0.5:
                own20 = norm(r['title']['text'])[:20]
                body = []
                for l2 in lines[ti_line + 1:]:
                    nl = norm(l2)
                    if len(nl) >= 12 and P16.get(nl[:16]) not in (None, own20):
                        break  # 下一篇文献的标题
                    if re.match(r'^\d{1,3}$', l2) or re.match(r'^[#*\-\|=\s]+$', l2):
                        continue
                    body.append(l2)
                    if len(body) > 300:
                        break
            else:
                # 兜底：语义归属切分（标题行找不到时）
                ridx = recs_by_id[r['id']]
                next_title = recs[ridx + 1]['title']['text'] if ridx + 1 < len(recs) \
                    else None
                body, _ = SS.assign_body(lines, r['title']['text'], next_title,
                                         max_lines=300)
            if sum(len(b) for b in body) < 60:
                deferred.append((r['id'], r['title']['text'][:36]))
                continue
            r['body'] = {'paras': body, 'n_chars': sum(len(b) for b in body)}
            r['stub'] = False
            fl = r.setdefault('flags', [])
            fl[:] = [x for x in fl if x != 'missing_body']
            fl.append('body_recovered_vlm')
            changed = True
            n_ok += 1
            total_ok += 1
            print(f'  回收 {r["id"]} | {len(body)} 行', flush=True)
        if changed:
            with open(REC / f'{unit}.jsonl', 'w', encoding='utf-8') as fo:
                for r in recs:
                    fo.write(json.dumps(r, ensure_ascii=False) + '\n')
        print(f'{unit} 完成: 本轮回收 {n_ok} 条', flush=True)

    print('TOTAL recovered:', total_ok, '| deferred:', len(deferred), flush=True)
    with open(ROOT / 'data/site_audit/missing_body_deferred3.json', 'w',
              encoding='utf-8') as fo:
        json.dump(deferred, fo, ensure_ascii=False, indent=1)
    print('ALL-DONE', flush=True)


if __name__ == '__main__':
    main()
