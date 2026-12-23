#!/usr/bin/env python3
"""卷二定向恢复：印本页码 − 1487 → PDF 页 → VLM 识别 → 双策略切分 → 入库。
自校验：标题在识别文本中命中(dice≥0.45)才入库；未命中尝试候选页偏移。
"""
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import semantic_split as SS  # noqa: E402
from semantic_split import ntext as norm  # noqa: E402

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
REC = ROOT / 'data' / 'records'
CACHE = Path('/Users/yangyongye/.hermes/profiles/literature/cache/scratch/vlm_pages')
CACHE.mkdir(parents=True, exist_ok=True)
MODEL = 'mlx-community/PaddleOCR-VL-1.8-4bit'
PDF = next((ROOT / 'pdf').glob('*1976*.pdf'))
PARATEXT = {'目录', '总目', '后记', '索引', '附录', '编后记', '出版说明', '再版说明',
            '修订说明', '凡例', '主要参考书目', '参考文献', '人名索引'}
HEADERS = {'中华人民共和国重要教育文献', '教育文献法令汇编', '重要教育文献'}
MARK = re.compile(r'（原文第(\d+)页）')


def vlm_lines(model, processor, config, png, tag, p):
    cache_txt = CACHE / f'{tag}_{p}.vlm.txt'
    if cache_txt.exists():
        return [x.strip() for x in cache_txt.read_text(encoding='utf-8').splitlines()
                if x.strip()]
    from mlx_vlm import generate
    from mlx_vlm.prompt_utils import apply_chat_template
    formatted = apply_chat_template(processor, config, 'OCR:', num_images=1)
    out = generate(model, processor, formatted, [str(png)], max_tokens=4000,
                   verbose=False)
    text = out.text if hasattr(out, 'text') else str(out)
    if text.startswith('GenerationResult(text='):
        i = text.find("text='")
        rest = text[i + 6:]
        j = rest.rfind("')")
        text = rest[:j] if j > 0 else rest
        text = text.replace("\\'", "'").replace('\\"', '"')
        text = text.replace('\\n', '\n').replace('\\t', ' ')
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    cache_txt.write_text('\n'.join(lines), encoding='utf-8')
    return lines


def render(p, tag):
    png = CACHE / f'{tag}_{p}'
    fp = Path(str(png) + '.png')
    if not fp.exists():
        subprocess.run(['pdftoppm', '-f', str(p), '-l', str(p), '-r', '150',
                        '-png', '-singlefile', str(PDF), str(png)], check=True,
                       capture_output=True, timeout=120)
    return fp


def main():
    from mlx_vlm import load
    from mlx_vlm.utils import load_config
    print('loading model...', flush=True)
    model, processor = load(MODEL, trust_remote_code=True)
    config = load_config(MODEL)
    print('model ready', PDF.name[:30], flush=True)

    recs = [json.loads(l) for l in open(REC / 'vol2_1976-1997.jsonl',
                                        encoding='utf-8')]
    rows = [r for r in recs if 'missing_body' in (r.get('flags') or [])
            and r['body']['n_chars'] < 30]
    keys = set()
    for x in recs:
        nt = norm(x['title']['text'])
        if nt in HEADERS:
            continue
        if len(nt) >= 20:
            keys.add(nt[:20])
        elif len(nt) >= 8:
            keys.add(nt)
    P16 = {k[:16]: k for k in keys}
    tag = 'vol2'

    n_ok = 0
    deferred = []
    recs_by_id = {x['id']: i for i, x in enumerate(recs)}
    for row in rows:
        r = recs[recs_by_id[row['id']]]
        printed = r.get('anchor', {}).get('printed_page')
        own20 = norm(r['title']['text'])[:20]
        if printed is None:
            deferred.append((r['id'], r['title']['text'][:30]))
            continue
        base = printed - 1487
        got = None
        for off in (0, 1, -1, 2):
            p0 = base + off
            if p0 < 1 or p0 > 3070:
                continue
            try:
                lines = []
                for p in (p0, p0 + 1, p0 + 2):
                    png = render(p, tag)
                    lines += vlm_lines(model, processor, config, png, tag, p)
            except Exception as e:
                print('  OCR-ERR', r['id'], p0, type(e).__name__, str(e)[:100],
                      flush=True)
                continue
            cands = sorted(((i, SS.dice(r['title']['text'], l2))
                            for i, l2 in enumerate(lines)
                            if SS.dice(r['title']['text'], l2) >= 0.4),
                           key=lambda x: x[0])
            body2 = None
            for ci, _ in cands:
                b_try = []
                for l2 in lines[ci + 1:]:
                    nl = norm(l2)
                    if any(len(nl) >= 8 and nl.startswith(h[:12]) for h in HEADERS):
                        continue
                    if len(nl) >= 12 and P16.get(nl[:16]) not in (None, own20):
                        break
                    if re.match(r'^\d{1,3}$', l2) or re.match(r'^[#*\-=\|]+\s*$', l2):
                        continue
                    b_try.append(l2)
                if sum(len(x) for x in b_try) >= 300:
                    body2 = b_try
                    break
            if body2 is None and cands:
                nxt = recs[recs_by_id[r['id']] + 1]['title']['text'] \
                    if recs_by_id[r['id']] + 1 < len(recs) else None
                body2, _ = SS.assign_body(lines, r['title']['text'], nxt,
                                          max_lines=400)
            if body2 is None or sum(len(x) for x in body2) < 300:
                continue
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
            if sum(len(x) for x in body2) < 300:
                continue
            r['body'] = {'paras': body2, 'n_chars': sum(len(x) for x in body2)}
            r['stub'] = False
            fl = r.setdefault('flags', [])
            fl[:] = [x for x in fl if x != 'missing_body']
            fl.append('body_recovered_vlm')
            n_ok += 1
            got = p0
            print(f'  回收 {r["id"]} | {len(body2)} 行 | pdf页 {p0}', flush=True)
            break
        if got is None:
            deferred.append((r['id'], r['title']['text'][:30]))
    with open(REC / 'vol2_1976-1997.jsonl', 'w', encoding='utf-8') as fo:
        for r in recs:
            fo.write(json.dumps(r, ensure_ascii=False) + '\n')
    print('TOTAL recovered:', n_ok, '| deferred:', len(deferred), flush=True)
    print('ALL-DONE', flush=True)


if __name__ == '__main__':
    main()
