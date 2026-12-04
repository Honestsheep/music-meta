# -*- coding: utf-8 -*-
"""文本归一化与通用小工具。

这一层不碰文件、不碰网络，纯函数，便于单测。
"""

import re
import unicodedata

CJK_RE = re.compile(r'[\u4e00-\u9fff]')

# 标题里这些括号注释不参与匹配：((Live)) （伴奏） [Remix] 【现场】
_BRACKET_RE = re.compile(r'\(.*?\)|（.*?）|\[.*?\]|【.*?】')
# 破折号后面跟这些词的，视为版本说明
_VERSION_RE = re.compile(
    r'\s*[-\u2013]\s*(acoustic|live|remix|version|ver|instrumental|伴奏|纯音乐).*$', re.I)
_FEAT_RE = re.compile(r'\s*(feat|ft)\.?\s.*$', re.I)
_NON_WORD_RE = re.compile(r'[\W_]+')
_ARTIST_SPLIT_RE = re.compile(r'\s*(?:/|;|&|、|,|feat\.?|ft\.?)\s*', re.I)
_TRACK_NO_RE = re.compile(r'^\s*\d{1,3}\s*[-.、_]\s*')


def norm(s):
    """标题/歌手归一化：小写、去括号注释、去 feat、只留字母数字与汉字。"""
    s = unicodedata.normalize('NFC', (s or '').lower())
    s = _BRACKET_RE.sub('', s)
    s = _VERSION_RE.sub('', s)
    s = _FEAT_RE.sub('', s)
    return _NON_WORD_RE.sub('', s)


def first_artist(a):
    """多位歌手取第一位，用于打分和查询。"""
    return _ARTIST_SPLIT_RE.split(a or '')[0].strip()


def split_artists(a):
    """拆出所有歌手名，用于歌手风格表的二级匹配。"""
    return [x.strip() for x in _ARTIST_SPLIT_RE.split(a or '') if x.strip()]


def strip_track_no(name):
    """去掉文件名前的音轨号：`03 - 晴天` -> `晴天`。"""
    return _TRACK_NO_RE.sub('', name or '').strip()


def pluck(obj, path, default=None):
    """按 `a.b.0.c` 取值，取不到返回 default。"""
    if not path:
        return obj
    cur = obj
    for part in str(path).split('.'):
        if cur is None:
            return default
        if part.isdigit():
            idx = int(part)
            cur = cur[idx] if isinstance(cur, (list, tuple)) and idx < len(cur) else None
        else:
            cur = cur.get(part) if isinstance(cur, dict) else None
    return default if cur is None else cur


def song_lang(title, artist):
    """按字符判断语种：出现汉字算 zh，否则算 non-zh。"""
    return 'zh' if CJK_RE.search('%s %s' % (title or '', artist or '')) else 'non-zh'


def any_contains(hay, needles):
    """needles 为空表示不限制；否则任一命中即可（不区分大小写）。"""
    if not needles:
        return True
    h = (hay or '').lower()
    return any(str(n).lower() in h for n in needles)
