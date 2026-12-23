#!/usr/bin/env python3
"""Merge rule-pass + LLM-pass theme tags into final record tags (in place).

Policy (plan 阶段4):
  rule ∩ llm (shared id)            → status 'confirmed'
  llm-only ids                      → added, status 'llm'
  rule-only ids kept                → status 'rule'
  disjoint (llm ∩ rule = ∅, both non-empty) → status 'arbitration', both sets kept
  llm empty                         → keep rule tags; if rule also empty → 'none' (未分类)
Writes data/eval/llm_merge_stats.json. Usage: merge_themes.py [batch_glob_prefix]
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
REC = ROOT / 'data' / 'records'
LLM = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'data' / 'eval' / 'llm_out'
TAXO_IDS = {t['id'] for t in json.loads(
    (ROOT / 'data/site_audit/theme_taxonomy_draft.json').read_text(encoding='utf-8'))['themes']}

llm_tags = {}
files = sorted(LLM.glob('*.out.jsonl'))
for f in files:
    for line in open(f, encoding='utf-8'):
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        rid = r.get('id')
        conf = r.get('conf', 'med')
        if conf not in ('high', 'med', 'low'):
            conf = 'med'
        tags = [t for t in r.get('tags', []) if t in TAXO_IDS][:3]
        if rid:
            llm_tags[rid] = {'tags': tags, 'conf': conf, 'batch': f.name}

stats = Counter()
touched_units = set()
for f in sorted(REC.glob('*.jsonl')):
    recs = [json.loads(l) for l in open(f, encoding='utf-8')]
    changed = False
    for r in recs:
        rid = r['id']
        if rid not in llm_tags:
            continue
        # 保护：已有主题标签（LLM合并/规则）的记录不在本次合并范围
        if (r.get('themes') or {}).get('tags'):
            stats['skipped_has_tags'] += 1
            continue
        changed = True
        touched_units.add(f.stem)
        rule_ids = [t['id'] for t in (r.get('themes') or {}).get('tags', [])
                    if t.get('status') == 'rule']
        llm = llm_tags[rid]
        final, statuses = [], []
        shared = [t for t in rule_ids if t in llm['tags']]
        llm_only = [t for t in llm['tags'] if t not in rule_ids]
        rule_only = [t for t in rule_ids if t not in llm['tags']]
        if shared:
            statuses.append('confirmed')
        for t in llm['tags']:
            st = 'confirmed' if t in shared else 'llm'
            final.append({'id': t, 'status': st, 'conf': llm['conf']})
            statuses.append(st)
        for t in rule_only:
            final.append({'id': t, 'status': 'rule'})
        if rule_ids and llm['tags'] and not shared:
            statuses.append('arbitration')
        if not final:
            statuses.append('none')
        r['themes'] = {'taxonomy': r['themes'].get('taxonomy', 'v1.0-frozen'),
                       'tags': final, 'status': '+'.join(dict.fromkeys(statuses))}
        for st in statuses:
            stats[st] += 1
    if changed:
        with open(f, 'w', encoding='utf-8') as fo:
            for r in recs:
                fo.write(json.dumps(r, ensure_ascii=False) + '\n')

summary = {
    'llm_outputs': len(files), 'records_with_llm': len(llm_tags),
    'statuses': dict(stats), 'units_touched': sorted(touched_units),
    'per_tag': dict(Counter(t for rid in llm_tags for t in llm_tags[rid]['tags'])),
}
(ROOT / 'data/eval/llm_merge_stats.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                                     encoding='utf-8')
print(json.dumps({k: v for k, v in summary.items() if k != 'per_tag'}, ensure_ascii=False))
print('per_tag:', summary['per_tag'])
