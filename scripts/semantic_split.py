#!/usr/bin/env python3
"""语义切分工具：字符二元组 Dice 相似度。
assign_body(lines, own, next_title) → 从 lines 中截取属于 own 文档的正文：
逐行计算与 own / next_title 的语义相似度，归属翻转处即边界；
另支持"语义重定位"：在全文段落中找与标题最语义相近的位置。
"""

import re

from hanziconv import HanziConv

_STOP = re.compile(r'[\s\u3000，。、“”‘’《》()（）·.．\-—－－#*_`\[\]\d]')


def ntext(s):
    return _STOP.sub('', HanziConv.toSimplified(s))


def bigrams(s):
    s = ntext(s)
    return {s[i:i + 2] for i in range(len(s) - 1)} if len(s) >= 2 else {s}


def dice(a, b):
    A, B = bigrams(a), bigrams(b)
    if not A or not B:
        return 0.0
    inter = len(A & B)
    return 2 * inter / (len(A) + len(B))


def assign_body(lines, own_title, next_title=None, max_lines=400):
    """语义归属截取正文。返回 (body_lines, boundary_index)。"""
    own_b = bigrams(own_title)
    next_b = bigrams(next_title) if next_title else None
    body = []
    for i, line in enumerate(lines[:max_lines]):
        clean = l2 = line.strip()
        if not clean:
            continue
        if re.match(r'^\d{1,3}$', clean) or re.match(r'^[#*\-\|=\s]+$', clean):
            if body:
                continue
            else:
                continue
        lb = bigrams(clean)
        s_own = 2 * len(lb & own_b) / max(1, len(lb) + len(own_b))
        s_next = (2 * len(lb & next_b) / max(1, len(lb) + len(next_b))) if next_b else 0.0
        if body and next_b and s_next > s_own and s_next >= 0.25:
            # 语义翻转到下一篇
            return body, i
        if s_own >= 0.18 or not body:
            body.append(clean)
        elif body and s_own < 0.12 and s_next < 0.12:
            # 与两者都不相关且正文已非空 → 视为边界后的无关内容
            return body, i
        if len(body) >= max_lines:
            return body, i
    return body, len(lines)


def relocate(paras, title, threshold=0.5, prefix_hint=None):
    """语义重定位：返回与 title 语义最近的段落索引（-1 = 未找到）。"""
    tb = bigrams(title)
    hint = ntext(prefix_hint)[:10] if prefix_hint else None
    best, best_i, best_s = 0.0, -1, 0.0
    for i, t in enumerate(paras):
        quick = ntext(t)
        if hint and hint not in HanziConv.toSimplified(t):
            continue
        lb = bigrams(t)
        s = 2 * len(lb & tb) / max(1, len(lb) + len(tb))
        if s > best_s:
            best_s, best_i = s, i
    return (best_i if best_s >= threshold else -1), best_s
