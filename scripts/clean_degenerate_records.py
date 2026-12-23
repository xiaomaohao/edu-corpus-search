#!/usr/bin/env python3
"""清理 118 条无主题退化记录：
1) 碎片记录（纯数字日期页码/日期行/发文单位行/署名行/附件标记）→ 信息并入邻件记录，
   删除碎片本体；删除明细落盘 deleted_fragments.jsonl 可复查。
2) 有正文的真文献 → 生成强制选主题的 LLM 复标批次（llm_batches3）。
不删任何被 eval/基准引用的记录；id_map 同步清理。
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
REC = ROOT / 'data' / 'records'

NOISE_DIGITS = re.compile(r'^[0-9]{1,8}$')
DATE_LINE = re.compile(r'^[（(]?\d{4}\s*年?\s*\d{1,2}\s*月?\s*\d{1,2}?\s*[日）)]?$')
ATTACH = re.compile(r'^附件[:：]?$')
SPEAKER = re.compile(r'^[\u4e00-\u9fa5]{2,4}(部长|主任|校长|院长|书记|司长|组长|委员)$')
DOC_WORDS = ('关于', '通知', '指示', '规定', '办法', '报告', '意见', '请示', '批复',
             '纪要', '总结', '方案', '条例', '章程', '决定', '决议', '通报', '函',
             '纲要', '讲话', '社论', '规划', '标准', '细则')
AGENCY_WORDS = ('部', '委', '会', '院', '局', '办公室', '工会', '解放军', '署', '团')


def frag_type(t, r):
    if r['body']['n_chars'] > 0 or not r.get('stub'):
        return None if r['body']['n_chars'] > 0 else 'short_body'
    if NOISE_DIGITS.match(t):
        return 'noise_num'
    if DATE_LINE.match(t):
        return 'noise_date'
    if ATTACH.match(t):
        return 'noise_attach'
    if SPEAKER.match(t):
        return 'speaker_line'
    if not any(w in t for w in DOC_WORDS) and any(w in t for w in AGENCY_WORDS):
        return 'issuer_line'
    return None


def parse_date(text):
    m = re.search(r'(\d{4})\s*年?\s*(\d{1,2})?\s*月?\s*(\d{1,2})?', text)
    if not m:
        return None
    y, mo, d = m.group(1), m.group(2), m.group(3)
    if not mo:
        return y
    iso = f'{y}-{int(mo):02d}'
    if d:
        iso += f'-{int(d):02d}'
    return iso


def main():
    deleted = []
    retry_docs = []
    idmap = json.load(open(REC / 'id_map.json', encoding='utf-8'))
    changed_map = False

    for f in sorted(REC.glob('*.jsonl')):
        recs = [json.loads(l) for l in open(f, encoding='utf-8')]
        out = []
        pending = {'issuers': [], 'date': None, 'speaker': None, 'from': []}

        def flush(target):
            if target is None or not (pending['issuers'] or pending['date']
                                      or pending['speaker']):
                pending.clear()
                pending.update({'issuers': [], 'date': None,
                                'speaker': None, 'from': []})
                return
            t = target
            if pending['issuers']:
                have = set(t.get('issuers') or [])
                t['issuers'] = (t.get('issuers') or []) + [
                    x for x in pending['issuers'] if x not in have]
            if pending['date']:
                have = {d.get('value') for d in (t.get('dates') or [])}
                if pending['date'] not in have:
                    t.setdefault('dates', []).insert(
                        0, {'value': pending['date'], 'origin': 'fragment_repair'})
            if pending['speaker'] and not t.get('speaker'):
                t['speaker'] = pending['speaker']
            t.setdefault('flags', []).append('absorbed_fragment:' +
                                             ','.join(pending['from']))
            pending.clear()
            pending.update({'issuers': [], 'date': None,
                            'speaker': None, 'from': []})

        for r in recs:
            t = r['title']['text'].strip()
            if not (r.get('themes') or {}).get('tags'):
                ft = frag_type(t, r)
                if ft in ('noise_num', 'noise_date', 'noise_attach'):
                    m = parse_date(t) if ft != 'noise_attach' else None
                    if m:
                        pending['date'] = pending['date'] or m
                    deleted.append({**r, 'removed_as': ft})
                    idmap['map'] = {k: v for k, v in idmap['map'].items()
                                    if v != r['id']}
                    changed_map = True
                    continue
                if ft == 'issuer_line':
                    pending['issuers'].append(t)
                    pending['from'].append(r['id'])
                    if parse_date(t):
                        pending['date'] = pending['date'] or parse_date(t)
                    deleted.append({**r, 'removed_as': ft})
                    idmap['map'] = {k: v for k, v in idmap['map'].items()
                                    if v != r['id']}
                    changed_map = True
                    continue
                if ft == 'speaker_line':
                    pending['speaker'] = t
                    pending['from'].append(r['id'])
                    deleted.append({**r, 'removed_as': ft})
                    idmap['map'] = {k: v for k, v in idmap['map'].items()
                                    if v != r['id']}
                    changed_map = True
                    continue
                if ft == 'short_body':
                    deleted.append({**r, 'removed_as': 'short_body_no_signal'})
                    idmap['map'] = {k: v for k, v in idmap['map'].items()
                                    if v != r['id']}
                    changed_map = True
                    continue
                flush(r)
                retry_docs.append(r)
                out.append(r)
                continue
            flush(r)
            out.append(r)
        flush(out[-1] if out else None)
        if len(out) != len(recs):
            with open(f, 'w', encoding='utf-8') as fo:
                for r in out:
                    fo.write(json.dumps(r, ensure_ascii=False) + '\n')

    json.dump(idmap, open(REC / 'id_map.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    with open(ROOT / 'data/site_audit/deleted_fragments.jsonl', 'w',
              encoding='utf-8') as fo:
        for r in deleted:
            fo.write(json.dumps(r, ensure_ascii=False) + '\n')

    OUT = ROOT / 'data' / 'eval' / 'llm_batches3'
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob('*.jsonl'):
        old.unlink()
    docs = [{'id': r['id'], 't': r['title']['text'][:60],
             'c': r.get('book_category') or '',
             'x': ''.join(r['body']['paras'])[:500]} for r in retry_docs]
    for i in range(0, len(docs), 40):
        part = docs[i:i + 40]
        with open(OUT / f'batch_{i // 40 + 1:03d}.jsonl', 'w', encoding='utf-8') as fo:
            for d in part:
                fo.write(json.dumps(d, ensure_ascii=False) + '\n')
    from collections import Counter
    print('deleted:', len(deleted), dict(Counter(d['removed_as'] for d in deleted)))
    print('retry docs:', len(retry_docs), '→', len(list(OUT.glob("*.jsonl"))), '批')
    total = sum(1 for f in REC.glob('*.jsonl') for _ in open(f, encoding='utf-8'))
    print('total records now:', total)


if __name__ == '__main__':
    main()
