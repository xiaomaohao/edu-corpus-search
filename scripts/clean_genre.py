#!/usr/bin/env python3
"""文种清理：135 个值归并到标准公文文种（~23 个）+ 空

值按标题尾部回填（关于…的通知/办法/意见…）。
"""
import json
import re
from collections import Counter
from pathlib import Path

from hanziconv import HanziConv

REC = Path('/Users/yangyongye/Documents/Learning_python/ocr/data/records')

GENRES = ['通知', '意见', '指示', '决定', '规定', '办法', '纪要', '报告', '讲话',
          '批复', '复函', '请示', '纲要', '方案', '章程', '条例', '计划', '规划',
          '标准', '决议', '命令', '通报', '批示', '通告', '函', '总结']

# 变体 → 规范文种
MERGE = {}
for g in ['联合通知', '补充通知', '紧急通知', '两项通知', '规定的通知', '意见的通知',
          '请示的通知', '讲话的通知', '问题的通知', '事项的通知', '說明的通知',
          '说明的通知', '通告', '培训通知']:
    MERGE[g] = '通知'
for g in ['若干意见', '几点意见', '实施意见', '指导意见', '补充意见', '处理意见',
          '原则意见', '安排意见', '若干原则意见', '儿点意见']:
    MERGE[g] = '意见'
for g in ['联合指示', '几点指示', '幾項指示', '领导的指示', '几项指示']:
    MERGE[g] = '指示'
for g in ['联合决定', '方针的决定']:
    MERGE[g] = '决定'
for g in ['暂行规定', '若干规定', '几项规定', '补充规定', '有关规定', '试行规定',
          '若干暂行规定', '原则规定', '暫行规定']:
    MERGE[g] = '规定'
for g in ['暂行办法', '实施办法', '试行办法', '处理办法', '暫行办法', '調整办法',
          '调整办法']:
    MERGE[g] = '办法'
MERGE.update({'会议纪要': '纪要'})
for g in ['情况报告', '視察报告', '视察报告', '政府工作报告', '工作报告', '方针的报告',
          '意见的报告', '调查报告', '总结报告', '总結报告', '总结', '请示报告']:
    MERGE[g] = '报告'
MERGE.update({'总结讲话': '讲话', '请示报告': '请示', '工作细则': '办法',
              '实施细则': '办法'})


def canon_genre(v):
    s = HanziConv.toSimplified(v).strip()
    if s in MERGE:
        return MERGE[s]
    if s in GENRES:
        return s
    # 未listed但含标准词（如 教学计划→计划）
    for g in sorted(GENRES, key=len, reverse=True):
        if g in s:
            return g
    return s


def from_title(title):
    t = HanziConv.toSimplified(title)
    t = re.sub(r'[（(][^）)]*[）)]$', '', t).strip()
    for g in sorted(GENRES, key=len, reverse=True):
        # 标题尾部或"的X"结构
        if re.search(r'的' + g + r'$', t) or t.endswith(g):
            return g
    return None


def main():
    stats = Counter()
    for f in sorted(REC.glob('*.jsonl')):
        recs = [json.loads(l) for l in open(f, encoding='utf-8')]
        changed = False
        for r in recs:
            g = r.get('genre')
            if g:
                ng = canon_genre(g)
                if ng != g:
                    r['genre'] = ng
                    r.setdefault('flags', []).append(f'genre_merged:{g}')
                    stats['merged'] += 1
                    changed = True
            else:
                ng = from_title(r['title']['text'])
                if ng:
                    r['genre'] = ng
                    r.setdefault('flags', []).append('genre_from_title')
                    stats['backfilled'] += 1
                    changed = True
                else:
                    stats['still_empty'] += 1
        if changed:
            with open(f, 'w', encoding='utf-8') as fo:
                for r in recs:
                    fo.write(json.dumps(r, ensure_ascii=False) + '\n')
    vals = Counter()
    for f in sorted(REC.glob('*.jsonl')):
        for l in open(f, encoding='utf-8'):
            vals[json.loads(l).get('genre') or '(空)'] += 1
    print('stats:', dict(stats))
    print('distinct:', len(vals))
    print('top:', vals.most_common(28))


if __name__ == '__main__':
    main()
