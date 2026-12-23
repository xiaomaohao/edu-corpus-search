#!/usr/bin/env python3
"""发文单位清理引擎：
1) 同义归并（中华人民共和国X→X、中宣部→中央宣传部、团中央系→共青团中央 等）
2) 拼接串拆分（高等教育部教育部 / 教育部中华人民共和国卫生部 / 教育部、财政部）
3) 批转/转发/抄转链 → 提取首个行为主体（国务院转发教育部→国务院）
4) 讲话标题 → 人名提取进 speaker 字段，离开 issuers（马叙伦部长在…→马叙伦）
5) 标题碎片（纪要/公告/办法/《》/日期括注…）→ 删除
清洗前后值分布落盘 issuer_values_after.txt。
"""
import json
import re
from collections import Counter
from pathlib import Path

from hanziconv import HanziConv

ROOT = Path('/Users/yangyongye/Documents/Learning_python/ocr')
REC = ROOT / 'data' / 'records'

CANON = {
    '中华人民共和国': '', '中央人民政府': '',
    '中宣部': '中央宣传部', '中共中央宣传部': '中央宣传部',
    '中组部': '中央组织部', '中央办公厅': '中共中央办公厅',
    '中央综治委': '中央社会治安综合治理委员会',
    '中央综治办': '中央社会治安综合治理委员会办公室',
    '中央文明办': '中央精神文明建设指导委员会办公室',
    '团中央': '共青团中央', '青年团中央': '共青团中央',
    '青年团中央委员会': '共青团中央',
    '中国共产主义青年团中央委员会': '共青团中央',
    '中国新民主主义青年团中央委员会': '共青团中央',
    '中华全国总工会': '全国总工会',
    '中国教育工会': '全国教育工会', '教育工会全国委员会': '全国教育工会',
    '中国教育工会全国委员会': '全国教育工会', '教育工会': '全国教育工会',
    '中华全国工商业联合会': '全国工商联',
    '中华全国妇女联合会': '全国妇联', '全国妇女联合会': '全国妇联',
    '中华全国学生联合会': '全国学联',
    '体育运动委员会': '国家体委', '国家体育运动委员会': '国家体委',
    '体育总局': '国家体育总局',
    '科学技术部': '科技部', '国家科学技术委员会': '国家科委',
    '国家计划委员会': '国家计委', '国家发展计划委员会': '国家计委',
    '高教部': '高等教育部',
    '军委总政治部': '总政治部',
    '中国红十字总会': '中国红十字会总会',
    '国家外国专家局': '国家外专局', '国务院外国专家局': '国家外专局',
    '国务院侨办': '国务院侨务办公室',
    '国务院港澳办': '国务院港澳事务办公室',
    '中侨委': '华侨事务委员会',
    '劳动保障部': '劳动和社会保障部', '社会保障部': '劳动和社会保障部',
    '国家工商局': '国家工商行政管理局',
    '广电部': '广播电影电视部',
    '国家广电总局': '国家广电总局', '国家广播电影电视总局': '国家广电总局',
    '环保总局': '国家环境保护总局',
    '城乡建设部': '建设部',
    '国家禁毒委': '国家禁毒委员会',
    '国务院学位办': '国务院学位委员会办公室',
    '国家教委教育督导团': '国家教育督导团',
    '中央文革': '中央文革小组',
    '中国文改会': '中国文字改革委员会',
    '国家教育委员会': '国家教委',
    '国家民族事务委员会': '国家民委',
    '中央民族事务委员会': '国家民委',
    '国家语言文字工作委员会': '国家语委',
    '全国人民代表大会常务委员会': '全国人大常委会',
    '国家经济委员会': '国家经委',
    '国家计划生育委员会': '国家计生委',
    '人民银行': '中国人民银行',
    '国务院台湾事务办公室': '国务院台办',
    '国务院文教办公室': '国务院文教办公室',
}
DROP_LIST = {'中中共', '动劳', '家教国公办', '国公教家委办', '国科协国家教委、中',
             '各级党委'}
EXTRA = {
    '国轻工业部': ('iss', ['轻工业部']),
    '国科学技术委员会': ('iss', ['国家科委']),
    '国高等教育部': ('iss', ['高等教育部']),
    '转高等教育部': ('iss', ['高等教育部']),
    '对“教育部': ('iss', ['教育部']),
    '国教育部中国教育工会全国委员会': ('iss', ['教育部', '全国教育工会']),
    '教育部国务院人事局': ('iss', ['教育部', '国务院人事局']),
    '国务院文教办公室国家计委': ('iss', ['国务院文教办公室', '国家计委']),
    '教育部、财政部中国人民解放军总政治部、总后勤部':
        ('iss', ['教育部', '财政部', '总政治部', '总后勤部']),
    '中共中央、国务院': ('iss', ['中共中央', '国务院']),
    '高教部党委': ('iss', ['高等教育部党委']),
    '中华全国手工业生产合作社联合总社筹委会': ('iss', ['中华全国手工业生产合作社联合总社筹委会']),
}
CANON = {k: v for k, v in CANON.items() if v}

PREFIX_TOKENS = ['中华人民共和国', '中央人民政府']
SPEECH_RE = re.compile(
    r'(在.{0,30}(会议|大会|座谈会|研讨会|交流会|表彰大会|发布会|现场会|电视电话会议'
    r'|报告会|仪式|预备会)|讲话|发言|开幕词|闭幕词|总结讲话|总结报告|致.{0,8}的信'
    r'|闭幕会|开幕式)')
PERSON_RE = re.compile(
    r'^[·—\-—\s]*([\u4e00-\u9fa5]{1,4}(?:·[\u4e00-\u9fa5]{1,4}){0,2})'
    r'(?:同志|部长|副部长|副总理|总理|书记|主任|副主任|司长|组长|院长|副主任)?')
VERB_RE = re.compile(r'(转发|批转|抄转|抄发|印发|批复|颁发|发布|同意|批发|重申|检发|转)')
NOISE_RE = re.compile(
    r'(纪要|按语|社论|统计公报|招生规定|发展规划|行动计划|工作要点|发布）|印发）'
    r'|通过）|获奖|名录|名单|问答|简报|规划|纲要|章程|条例|办法|意见|细则|标准'
    r'|规定|通知|方案|公告|决议|决定|指示|通令|命令|摘要|要点|经验|情况汇报|工作汇报'
    r'|关于|实施方案|暂行规定|管理办法|实施细则|若干规定|若干问题的|若干意见|电视讲座'
    r'|广播电视讲座|升学考试体育|汇报提纲|讲话提纲|巡回报告|专题教育'
    r'|系列广播体操|广播体操|(座谈会|研讨会|交流会|表彰大会|汇报会|现场会|工作会议|'
    r'代表大会|工作会议纪要)$|会议的|大会上的|事业的成就|大团结|尊重|①|②|计划'
    r'|节录|工作报告|体会|情况$|(会议)$|通过$)', re.I)
JUNK_CHARS = '国·',


def simp(s):
    return HanziConv.toSimplified(s)


def build_known(names_all):
    """seed names; exclude compound strings (contain a shorter candidate inside),
    so junk concatenations get split instead of matching themselves."""
    cand = {k for k in (set(names_all) | set(CANON)) if len(k) >= 2}
    for a in list(cand):
        for p in PREFIX_TOKENS:
            if a.startswith(p) and len(a) > len(p):
                cand.add(a[len(p):])
    seeds = set()
    for a in cand:
        compound = False
        for b in cand:
            if b != a and len(b) >= 3 and b in a:
                compound = True
                break
        if not compound:
            seeds.add(a)
    return sorted(seeds, key=len, reverse=True)


def try_split_concat(s, known):
    """greedy known-name scan; return list of names if full cover, else None"""
    out, pos = [], 0
    failed = False
    while pos < len(s):
        hit = None
        for k in known:
            if s.startswith(k, pos):
                hit = k
                break
        if hit is None:
            if s[pos] in '国·、，,和与及中“”"对':
                # junk/separator char — skip only if next matches a name
                rest = s[pos + 1:]
                for k in known:
                    if rest.startswith(k):
                        hit = ''
                        break
                if hit is None:
                    failed = True
                    break
                pos += 1
                continue
            failed = True
            break
        if hit:
            out.append(hit)
        pos += len(hit) if hit else 1
    if failed or not out:
        return None
    leftover = re.sub('|'.join(map(re.escape, out)), '', s)
    leftover = re.sub(r'[、，,和与及国·\s]', '', leftover)
    if leftover:
        return None
    return out


def resolve_one(v, known, stats):
    s = simp(v).replace('衞', '卫').strip(' \t·.。、，,;；:：()（）[]【】《》-——“”"')
    if not s:
        return None
    if s in DROP_LIST:
        stats['dropped'] += 1
        return None
    if s in EXTRA:
        stats['extra'] += 1
        return EXTRA[s]
    for p in PREFIX_TOKENS:
        s = s.replace(p, '')
    # date-paren titles: extract agencies from inside the paren chunk
    mdp = re.search(r'[（(]\s*((19|20)\d{2}年[^）)]{0,40})[）)]?\s*$', s) or \
        re.search(r'^[（(]\s*((19|20)\d{2}年[^）)]{0,40})[）)]?\s*$', s)
    if mdp:
        chunk = re.sub(r'^(19|20)\d{2}年\s*\d{0,2}月?\s*\d{0,2}日?\s*', '', mdp.group(1))
        chunk = re.sub(r'(发布|印发|颁发|公布|通过|同意|送|发|。)\\s*$', '', chunk)
        found = [k for k in known if k in chunk]
        if found:
            stats['dateparen'] += 1
            return ('iss', [CANON.get(k, k) for k in found])
    # speech person → speaker (head / after-职务 / tail name)
    if SPEECH_RE.search(s) or re.search(r'(同志|部长|副部长|副总理|总理)', s) and \
            re.search(r'在(第一|第二|第三|第四|第五|第?九|第?十|全国|中央|19\d\d|各省)', s):
        p = None
        mh = re.match(r'^[\u4e00-\u9fa5]{0,6}?([\u4e00-\u9fa5]{2,4})'
                      r'(?=同志|部长|副部长|副总理|总理|在)', s)
        if mh:
            cand = mh.group(1)
            if cand not in ('问题', '教育', '发展', '改革', '工作', '建设', '研究',
                            '情况', '报告', '精神', '事业', '任务', '方针', '人民',
                            '全国', '支持', '全面', '推进', '扎实', '努力', '满足'):
                p = cand
        if not p:
            ma = re.search(r'(?:副部长|副主任|部长|主任)([\u4e00-\u9fa5]{2,4})'
                           r'(?:同志|在|证书|$)', s)
            if ma:
                p = ma.group(1)
        if p:
            stats['speaker'] += 1
            return ('speaker', p)
        stats['dropped'] += 1
        return None
    m2 = re.search(r'([\u4e00-\u9fa5]{2,3})(部长|副部长|同志)$', s)
    if m2 and '在' not in s[-6:]:
        stats['speaker'] += 1
        return ('speaker', m2.group(1))
    ma2 = re.search(r'(?:副部长|副主任|部长)([\u4e00-\u9fa5]{2,3})$', s)
    if ma2 and not re.search(r'(部|委|办|院|局|署|会|团|组|司)$', ma2.group(1)):
        stats['speaker'] += 1
        return ('speaker', ma2.group(1))
    # verb chains → first actor (对+recipient also implies actor head)
    if VERB_RE.search(s) or re.match(r'^[\u4e00-\u9fa5]{2,8}对.{1,12}(省委|省委|人委|办公厅|委)', s):
        head = None
        for k in known:
            if s.startswith(k):
                head = k
                break
        if head:
            stats['actor'] += 1
            return ('iss', [CANON.get(head, head)])
        stats['dropped'] += 1
        return None
    # concat split / prefix fold (only if genuine restructure)
    parts = try_split_concat(s, known)
    if parts and (len(parts) >= 2 or parts[0] != s):
        stats['split'] += 1
        return ('iss', [CANON.get(x, x) for x in parts])
    # date-paren fragment: strip leading/trailing date parens and retry names
    s3 = re.sub(r'^[（(]\s*(19|20)\d{2}年[^）)]{0,40}', '', s)
    s3 = re.sub(r'[（(]\s*(19|20)\d{2}年[^）)]{0,40}$', '', s3)
    if s3 and s3 != s:
        parts = try_split_concat(s3, known)
        if parts:
            stats['dateparen'] += 1
            return ('iss', [CANON.get(x, x) for x in parts])
    # alias exact
    if s in CANON:
        stats['alias'] += 1
        return ('iss', [CANON[s]])
    # validity: must contain an agency-suffix char
    if not re.search(r'(部|委|办|院|局|署|会|团|组|联|社|馆|台|工会|军委|解放军'
                     r'|党委|党组|小组|协会|学会|联合会|基金会|管委会|办公室)', s):
        stats['dropped'] += 1
        return None
    if NOISE_RE.search(s) or len(s) < 3:
        stats['dropped'] += 1
        return None
    return ('iss', [s])


def main():
    recs_by_unit = {}
    for f in sorted(REC.glob('*.jsonl')):
        recs_by_unit[f.stem] = [json.loads(l) for l in open(f, encoding='utf-8')]
    names_all = set()
    for recs in recs_by_unit.values():
        for r in recs:
            names_all.update(simp(x) for x in (r.get('issuers') or []))
    known = build_known(names_all)

    stats = Counter()
    speakers = 0
    for f, recs in recs_by_unit.items():
        changed = False
        for r in recs:
            iss = r.get('issuers') or []
            if not iss:
                continue
            out = []
            for v in iss:
                res = resolve_one(v, known, stats)
                if res is None:
                    changed = True
                    continue
                kind, val = res
                if kind == 'speaker':
                    if not r.get('speaker'):
                        r['speaker'] = val
                        speakers += 1
                    changed = True
                    continue
                for x in val:
                    if x and x not in out:
                        out.append(x)
                if [x for x in val if x] != [v]:
                    changed = True
            if out != iss:
                changed = True
            r['issuers'] = out[:4]
        if changed:
            with open(REC / f'{f}.jsonl', 'w', encoding='utf-8') as fo:
                for r in recs:
                    fo.write(json.dumps(r, ensure_ascii=False) + '\n')

    vals = Counter()
    for f in sorted(REC.glob('*.jsonl')):
        for l in open(f, encoding='utf-8'):
            r = json.loads(l)
            for x in (r.get('issuers') or []):
                vals[x] += 1
    with open(ROOT / 'data/site_audit/issuer_values_after.txt', 'w',
              encoding='utf-8') as fo:
        for v, c in vals.most_common():
            fo.write(f'{c}\t{v}\n')
    print('stats:', dict(stats), '| speakers set:', speakers)
    print('distinct issuers: 733 ->', len(vals))
    print('top:', vals.most_common(12))


if __name__ == '__main__':
    main()
