#!/usr/bin/env python3
"""Phase 4a: rule-based theme初标 over all records (taxonomy v1.0-frozen).

Evidence-weighted keyword matching: title hits (weight 3) + first ~900 chars of
body (weight 1). Theme assigned when title-hit OR >=2 body hits. Tags carry
evidence and status='rule'. Updates records in place; writes coverage stats.

Run: env -u PYTHONPATH -u VIRTUAL_ENV /usr/local/bin/python3 scripts/tag_themes_rule.py
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from mine_theme_vocab import simp, THEMES  # noqa: E402

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
REC = ROOT / 'data' / 'records'
AUD = ROOT / 'data' / 'site_audit'
TAXO = json.loads((AUD / 'theme_taxonomy_draft.json').read_text(encoding='utf-8'))
TAXO_VERSION = TAXO['version']

# keyword → theme reverse index (on normalized simplified text)
KW = []
for t in TAXO['themes']:
    for kw in t['keywords']:
        KW.append((simp(kw), t['id']))
# longer keywords first so overlapping hits register on the specific theme
KW.sort(key=lambda x: -len(x[0]))


def norm(s):
    return re.sub(r'[\s\u3000，。、“”‘’《》()（）·.．\-——]', '', simp(s))


import re  # noqa: E402


def tag_record(r):
    title_n = norm(r['title']['text'])
    body_n = norm(''.join(r['body']['paras'])[:1000])
    scores = Counter()
    evidence = {}
    for kw, tid in KW:
        if kw in title_n:
            scores[tid] += 3
            evidence.setdefault(tid, []).append('title:' + kw)
    for kw, tid in KW:
        c = body_n.count(kw)
        if c:
            scores[tid] += min(c, 3)
            evidence.setdefault(tid, []).append(f'body:{kw}x{c}')
    tags = []
    for tid, sc in scores.most_common(4):
        if sc >= 3:
            tags.append({'id': tid, 'score': sc,
                         'evidence': 'title' if any(e.startswith('title') for e in evidence[tid]) else 'body',
                         'status': 'rule'})
    return tags


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only-untagged', action='store_true',
                    help='只处理无标签记录（tags 为空），保留其余记录已合并的主题不变')
    args = ap.parse_args()
    units = sorted(REC.glob('*.jsonl'))
    per_unit = {}
    overall = Counter()
    n = 0
    for f in units:
        recs = [json.loads(l) for l in open(f, encoding='utf-8')]
        tagged = untagged = 0
        tag_count_dist = Counter()
        changed = False
        for r in recs:
            th = r.get('themes') or {}
            if args.only_untagged and th.get('tags'):
                # 保留已合并/确认的主题（规则初标不得覆盖 LLM 标签）
                overall['skipped_tagged'] += 1
                continue
            tags = tag_record(r)
            r['themes'] = {'taxonomy': TAXO_VERSION, 'tags': tags,
                           'status': 'rule-pass' if tags else 'pending-llm'}
            changed = True
            if tags:
                tagged += 1
                tag_count_dist[len(tags)] += 1
                overall['tagged'] += 1
            else:
                untagged += 1
                overall['untagged'] += 1
            n += 1
            overall['records'] += 1
        if changed:
            with open(f, 'w', encoding='utf-8') as fo:
                for r in recs:
                    fo.write(json.dumps(r, ensure_ascii=False) + '\n')
        per_unit[f.stem] = {'records': len(recs), 'tagged': tagged, 'untagged': untagged,
                            'multi_tag': sum(v for k, v in tag_count_dist.items() if k >= 2)}
        print(f"{f.stem}: 新初标 {tagged} 未覆盖 {untagged}")
    # per-theme distribution
    theme_dist = Counter()
    for f in units:
        for l in open(f, encoding='utf-8'):
            r = json.loads(l)
            for t in (r.get('themes') or {}).get('tags', []):
                theme_dist[t['id']] += 1
    AUD.joinpath('theme_rule_stats.json').write_text(json.dumps({
        'taxonomy': TAXO_VERSION, 'units': per_unit,
        'coverage': f"{overall['tagged']}/{overall['records']} = {overall['tagged'] / overall['records']:.1%}",
        'theme_distribution': dict(theme_dist.most_common()),
    }, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f"TOTAL coverage: {overall['tagged']}/{overall['records']} = {overall['tagged'] / overall['records']:.1%} "
          f"(untagged {overall['untagged']} → LLM pass)")
    print('top themes:', theme_dist.most_common(8))
    print('written theme_rule_stats.json')


if __name__ == '__main__':
    main()
