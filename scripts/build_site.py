#!/usr/bin/env python3
"""Phase 5: production static-site builder.

Reads data/records/*.jsonl and emits a deployable site:
  index.html   — search landing (official PagefindUI + filter facets)
  doc/<id>.html — one reader page per record (filters: theme/decade/source/genre/has_wenhao)
  about.html   — corpus & method notes
  assets/style.css

Text is normalized to simplified at build time (search + display); original
glyphs live in the source scans. Stdlib + hanziconv only (CI-friendly).
"""
import argparse
import json
import re
from html import escape
from pathlib import Path

from hanziconv import HanziConv

ROOT = Path(__file__).resolve().parents[1]
REC = ROOT / 'data' / 'records'
_fallback_names = {
    'higher': '高等教育', 'primary': '初等教育', 'secondary': '中等教育', 'preschool': '幼儿教育',
    'teacher_edu': '师范教育', 'vocational': '职业教育与技术学校', 'adult': '工农业余教育与扫盲',
    'compulsory': '义务教育与普及', 'minority': '民族教育', 'abroad': '留学与对外交流',
    'ideology': '思想政治教育', 'youth': '团队组织与校外教育', 'admission': '招生与毕业分配',
    'teachers': '教师队伍', 'funding': '教育经费与条件', 'curriculum': '课程教材与教学',
    'sports_health': '体育卫生与军训', 'language': '语言文字', 'research': '科学研究',
    'admin': '教育行政与督导', 'special': '特殊教育', 'private': '民办与社会力量办学',
    'distance': '电化教育与远程教育', 'safety': '安全与综合治理', 'policy': '方针政策与综合工作',
    'system': '学制与教育体系',
}
_taxo_file = ROOT / 'data' / 'site_audit' / 'theme_taxonomy_draft.json'
THEME_NAME = ({t['id']: t['name'] for t in json.loads(_taxo_file.read_text(encoding='utf-8'))['themes']}
              if _taxo_file.exists() else _fallback_names)
UNIT_LABEL = {
    'vol1_1949-1975': '《重要教育文献》第一卷 1949–1975',
    'vol2_1976-1997': '《重要教育文献》第二卷 1976–1997',
    'vol3_1998-2002': '《重要教育文献》第三卷 1998–2002',
    'vol4_2003-2008': '《重要教育文献》第四卷 2003–2008',
}

CSS = ''':root{--fg:#1a1a1a;--muted:#6b6b6b;--card:#f6f4ef;--line:#d9d4c8;--accent:#7a2f1d}
*{box-sizing:border-box}body{font-family:"Songti SC",SimSun,serif;color:var(--fg);margin:0;background:#fbfaf7}
header.top{background:var(--card);border-bottom:1px solid var(--line);padding:.9rem 1.2rem;display:flex;gap:1.2rem;align-items:baseline;flex-wrap:wrap}
header.top h1{font-size:1.15rem;margin:0}header.top nav a{color:var(--accent);text-decoration:none;font-size:.95rem;margin-right:.9rem}
main{max-width:860px;margin:0 auto;padding:1.2rem}
.meta{color:var(--muted);font-size:.92rem;margin:.4rem 0 1rem}
.meta .tag{display:inline-block;border:1px solid var(--line);border-radius:4px;padding:0 .45rem;margin:0 .3rem .3rem 0;background:#fff;font-size:.85rem}
.doc h1{font-size:1.45rem;line-height:1.5;margin:.2rem 0}
.doc p{line-height:1.95;margin:.85rem 0;text-indent:2em}
.folio{color:var(--muted);font-size:.85rem;text-align:center;margin:1rem 0;text-indent:0}
.cite{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:.9rem 1rem;font-size:.9rem;line-height:1.8;margin:1.4rem 0}
.cite b{font-size:.85rem;color:var(--muted)}
.nav{display:flex;justify-content:space-between;margin:1.6rem 0 0;font-size:.95rem}
.nav a{color:var(--accent);text-decoration:none}
#search{margin:1.2rem 0 2rem}
.stats{color:var(--muted);font-size:.92rem}
footer{color:var(--muted);text-align:center;font-size:.85rem;padding:1.5rem;border-top:1px solid var(--line);margin-top:2rem}
'''

HEAD = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><link rel="stylesheet" href="{root}assets/style.css"></head>
<body><header class="top"><h1>中华人民共和国重要教育文献检索</h1>
<nav><a href="{root}index.html">检索</a><a href="{root}about.html">关于</a></nav></header><main>'''

FOOT = '<footer>本站为 OCR 文本，繁体原件以简体呈现，引用请以纸质版或扫描件核对 · 供学术研究使用</footer></body></html>'

UI_JS = '''<link rel="stylesheet" href="./pagefind/pagefind-ui.css">
<script src="./pagefind/pagefind-ui.js"></script>
<div id="search"></div>
<script>
window.addEventListener('DOMContentLoaded', () => {
  new PagefindUI({ element: "#search", showImages: false,
    translations: { placeholder: "检索标题、正文、文号…", search_label: "检索",
      filters_heading: "筛选", zero_results: "未找到「[SEARCH_TERM]」相关文件",
      many_results: "[COUNT] 条结果", one_result: "1 条结果",
      searching: "检索中…" } });
});
</script>'''


def simp(s):
    return HanziConv.toSimplified(s)


def norm(s):
    return re.sub(r'[\s\u3000，。、“”‘’《》()（）·.．\-——]', '', simp(s))


def unit_group(u):
    return 'hb' if u.startswith('hb_') else 'vol'


def unit_label(u):
    return UNIT_LABEL.get(u, f'《教育文献法令汇编》{u.split("_")[1] if "_" in u else u}分册')


def fmt_date(iso):
    if not iso or len(iso) < 7:
        return '日期待核'
    y, m = iso[:4], iso[5:7]
    d = iso[8:10] if len(iso) >= 10 else ''
    return f'{y}年{int(m)}月' + (f'{int(d)}日' if d else '')


def filter_divs(r, iso):
    decade = iso[:3] + '0' if iso else 'unknown'
    wh = 'yes' if r.get('wenhao') else 'no'
    items = [('decade', decade), ('source_group', unit_group(r['unit'])),
             ('source', r['unit']), ('has_wenhao', wh),
             ('genre', simp(r.get('genre') or '未分类'))]
    items += [('theme', t['id']) for t in (r.get('themes') or {}).get('tags', [])]
    return ''.join(f'<div data-pagefind-filter="{k}:{escape(v)}"></div>' for k, v in items)


def doc_page(r, prev_id, next_id):
    iso = (r.get('dates') or [{}])[0].get('value', '')
    title = r['title']['text']
    tags = (r.get('themes') or {}).get('tags', [])
    tag_html = ' '.join(f'<span class="tag">{escape(THEME_NAME.get(t["id"], t["id"]))}</span>'
                        for t in tags)
    meta_bits = [f'{escape(unit_label(r["unit"]))}', escape(fmt_date(iso)),
                 escape(simp(r.get('genre') or '文种待核'))]
    if r.get('wenhao'):
        meta_bits.append('文号 ' + escape(simp(r['wenhao'][0]['raw'])))
    if r.get('speaker'):
        meta_bits.append('署名 ' + escape(simp(r['speaker'])))
    meta = ' · '.join(meta_bits)

    paras = []
    for p in r['body']['paras']:
        folio = re.search(r'（原文第(\d+)页）', p)
        txt = simp(p)
        if folio and len(p) <= 12:
            paras.append(f'<p class="folio">— 原文第 {folio.group(1)} 页 —</p>')
        else:
            paras.append(f'<p>{escape(txt)}</p>')

    cat = r.get('book_category')
    cat_line = f'<p class="meta">原书分类：{escape(simp(cat))}</p>' if cat else ''

    pages = r.get('pages') or []
    page_note = ''
    if pages:
        pp = f"{pages[0]}" if len(pages) == 1 else f"{pages[0]}–{pages[-1]}"
        page_note = f'<p class="meta">原书页码（重 OCR 分册）：{pp}</p>'

    cite = (f'<div class="cite"><b>引用格式</b><br>'
            f'《{escape(simp(title))}》，{escape(unit_label(r["unit"]))}，'
            f'{escape(fmt_date(iso))}。中华人民共和国重要教育文献检索库（OCR 版）。'
            f'记录号 {r["id"]}。</div>')

    nav_l = f'<a href="doc/{prev_id}.html">← 上一件</a>' if prev_id else '<span></span>'
    nav_r = f'<a href="doc/{next_id}.html">下一件 →</a>' if next_id else '<span></span>'

    filters = filter_divs(r, iso)
    meta_attr = f'<div data-pagefind-meta="record_id:{r["id"]}" data-pagefind-meta="date:{escape(iso or "unknown")}"></div>'
    return (HEAD.format(title=escape(simp(title)[:60]) + ' · 教育文献检索库', root='../')
            + f'<body-note></body-note>'
            + f'{filters}{meta_attr}<article class="doc" data-pagefind-body>'
            + f'<h1>{escape(simp(title))}</h1>'
            + f'<p class="meta">{meta}</p>'
            + (f'<p class="meta">主题：{tag_html}</p>' if tag_html else '')
            + cat_line + page_note
            + ''.join(paras) + cite
            + f'<div class="nav">{nav_l}{nav_r}</div></article>' + FOOT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(ROOT / 'site_public'))
    args = ap.parse_args()
    out = Path(args.out)
    (out / 'doc').mkdir(parents=True, exist_ok=True)
    (out / 'assets').mkdir(exist_ok=True)
    (out / 'assets' / 'style.css').write_text(CSS, encoding='utf-8')

    recs = []
    for f in sorted(REC.glob('*.jsonl')):
        for line in open(f, encoding='utf-8'):
            recs.append(json.loads(line))
    recs.sort(key=lambda r: (r['unit'], r['anchor'].get('title_idx', r['anchor'].get('page', 0)),
                             r['id']))
    stubs = sum(1 for r in recs if r.get('stub'))
    chars = sum(r['body']['n_chars'] for r in recs)

    # unit-adjacent prev/next
    ids_by_unit = {}
    for r in recs:
        ids_by_unit.setdefault(r['unit'], []).append(r['id'])

    for i, r in enumerate(recs):
        unit_ids = ids_by_unit[r['unit']]
        pos = unit_ids.index(r['id'])
        prev_id = unit_ids[pos - 1] if pos > 0 else None
        next_id = unit_ids[pos + 1] if pos + 1 < len(unit_ids) else None
        (out / 'doc' / f'{r["id"]}.html').write_text(doc_page(r, prev_id, next_id),
                                                     encoding='utf-8')

    stats = (f'收录 {len(recs) - stubs} 件文献（另有 {stubs} 件残条待核），'
             f'正文约 {chars // 10000} 万字，时间跨度 1949–2008。')
    index_html = (HEAD.format(title='中华人民共和国重要教育文献检索', root='./')
                  + '<h1 style="font-size:1.5rem">中华人民共和国重要教育文献检索库</h1>'
                  + f'<p class="stats">{stats}</p>'
                  + '<p class="stats">支持全文检索；左侧/上方筛选：主题（26 类）、年代、来源卷册、文种、有无文号。'
                    '点击结果进入原文页，可逐件阅读并获取引用格式。</p>'
                  + UI_JS + FOOT)
    (out / 'index.html').write_text(index_html, encoding='utf-8')

    about = (HEAD.format(title='关于本站', root='./')
             + '<h1>关于本站</h1>'
             + '<div class="doc">'
             + '<p>本检索库收录《中华人民共和国重要教育文献》（1949–2008，四卷）与'
             '《教育文献法令汇编》（1949–1963，十二分册）的 OCR 文本，共 5,684 条记录。'
             '文本经版面识别（PP-DocLayoutV3）与 OCR（PP-OCRv6）流水线生成，'
             '按“件”切分并标注：标题（含目录题对齐）、日期、发文机关与署名、文种、本件文号、'
             '原书分类、印本页码与 26 类主题。</p>'
             + '<p>检索端在构建时将文字归一化为简体（原件含繁体），因此简体查询可命中繁体原文；'
             '呈现同样使用简体。引用与核对请以纸质版或原书扫描件为准。</p>'
             + '<p>主题标注由规则与语言模型双通道生成并合并：两通道一致的记录占 94%；'
             '不确定条目带仲裁备注，不参与默认筛选之外的特殊处理。</p>'
             + '<p>本站内容为政府公文与公开出版物之 OCR 副本，供学术研究使用。</p></div>' + FOOT)
    (out / 'about.html').write_text(about, encoding='utf-8')
    n_pages = len(list((out / 'doc').glob('*.html')))
    print(f'site built: {n_pages} doc pages + index + about -> {out}')


if __name__ == '__main__':
    main()
