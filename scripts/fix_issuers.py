#!/usr/bin/env python3
"""Canonicalize issuers + boost extraction from title prefixes (records in place).

- repair split pieces (中华人民共 / 和国教育部 → 教育部)
- 国务院批转X → 国务院 (the 通知's issuer is 国务院)
- 中华人民共和国教育部 → 教育部
- records without issuers: longest-match issuer whitelist on title head
  (up to 3, must appear before the 关于/发布/颁发… boundary)
"""
import json
import re
from pathlib import Path

REC = Path('/Users/yangyongye/Documents/Learning_python/ocr/data/records')
sys_path = Path(__file__).parent
import sys  # noqa: E402

sys.path.insert(0, str(sys_path))
from mine_theme_vocab import simp  # noqa: E402

WHITELIST = sorted([
    '中共中央宣传部', '中共中央', '中央宣传部', '国务院办公厅', '国务院', '政务院',
    '政务院文化教育委员会', '国家教育委员会', '国家教委', '教育部', '高等教育部',
    '共青团中央', '团中央', '全国总工会', '全国人大教科文卫委员会', '全国人大常委会',
    '中央人民政府', '文化部', '卫生部', '财政部', '劳动部', '人事部', '国家体委',
    '国家民委', '国家计委', '内务部', '铁道部', '轻工业部', '农业部', '林业部',
    '建筑工程部', '第二机械工业部', '国家科委', '国家物价局', '国家出版局',
], key=len, reverse=True)


def canonical(piece):
    p = simp(piece).strip().strip('，。、 ')
    if not p:
        return None
    if p.startswith('国务院批转'):
        return '国务院'
    p = re.sub(r'^中华人民共和国', '', p)
    if p in ('中华人民共', '中华人民共和国', '国教育部', '和国教育部'):
        return '教育部'
    if p.startswith('批转') or p.startswith('转发'):
        return None
    return p


def canon_issuers(iss):
    out = []
    for piece in iss:
        c = canonical(piece)
        if c and c not in out:
            out.append(c)
    return out[:3]


def boost_from_title(title):
    t = simp(title)
    found = []
    boundary = len(t)
    m = re.search(r'关于|发布|颁发|印发|批转|颁布|公布|下达|通知|指示|决定|意见|对', t)
    if m:
        boundary = m.start()
    head = t[:boundary] if boundary > 0 else t
    rest_start = boundary
    pos = 0
    while True:
        hit = None
        for w in WHITELIST:
            idx = head.find(w, pos)
            if idx != -1 and (hit is None or idx < hit[0]):
                hit = (idx, w)
        if hit is None:
            break
        idx, w = hit
        if idx > 0 and head[idx - 1] not in '，、与和及':
            break
        if w not in found:
            found.append(w)
        pos = idx + len(w)
        if len(found) >= 3:
            break
    # issuers must occupy the title head (allow trailing 份/等 words)
    if found and head.strip('，、和与及 ').rstrip('等').endswith(found[-1]):
        return found
    return []


def main():
    fixed = boosted = still = 0
    for f in sorted(REC.glob('*.jsonl')):
        recs = [json.loads(l) for l in open(f, encoding='utf-8')]
        changed = False
        for r in recs:
            iss = r.get('issuers')
            if iss:
                new = canon_issuers(iss)
                if new != iss:
                    r['issuers'] = new
                    fixed += 1
                    changed = True
                    continue
                continue
            got = boost_from_title(r['title']['text'])
            if got:
                r['issuers'] = got
                boosted += 1
                changed = True
            else:
                still += 1
        if changed:
            with open(f, 'w', encoding='utf-8') as fo:
                for r in recs:
                    fo.write(json.dumps(r, ensure_ascii=False) + '\n')
    total_with = 0
    for f in sorted(REC.glob('*.jsonl')):
        for line in open(f, encoding='utf-8'):
            if json.loads(line).get('issuers'):
                total_with += 1
    print(f'canonical-fixed: {fixed} | title-boosted: {boosted} | 仍无: {still} | '
          f'coverage now: {total_with}/5684 = {total_with / 5684:.0%}')


if __name__ == '__main__':
    main()
