# -*- coding: utf-8 -*-
"""候选打分。

只做一件事：给定「我方歌名 + 歌手」和「候选项名 + 歌手」，返回一个分数。
分数越高越可信，低于 title_min 直接判 0。
"""

import difflib

from .text import first_artist, norm


def title_similarity(a, b):
    """归一化之后的字符级相似度。"""
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def artist_match(artist, candidate):
    """歌手命中：完全相等、包含关系都算。空值不算命中。"""
    a, b = norm(first_artist(artist)), norm(candidate)
    if not a or not b:
        return False
    return a == b or a in b or b in a


def score(item_title, item_artist, title, artist, title_min=0.6, artist_bonus=0.2):
    """候选总分 = 标题相似度 + 歌手命中加分；标题不到阈值直接 0。"""
    st = norm(item_title)
    if not st:
        return 0.0
    sim = difflib.SequenceMatcher(None, norm(title), st).ratio()
    if sim < title_min:
        return 0.0
    return sim + (artist_bonus if artist_match(artist, item_artist) else 0.0)


def pick_best(items, title, artist, get_title, get_artist,
              title_min=0.6, artist_bonus=0.2):
    """在候选列表里挑分最高的一项，返回 (item, score)。全不达标返回 (None, 0)。"""
    best, best_score = None, 0.0
    for it in items or []:
        sc = score(get_title(it) or '', get_artist(it) or '',
                   title, artist, title_min, artist_bonus)
        if sc > best_score:
            best, best_score = it, sc
    return best, best_score
