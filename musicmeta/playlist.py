# -*- coding: utf-8 -*-
"""歌单规则判定与歌手风格表。

规则语义（README 里有同一份说明，改这里记得同步）：
  同一字段内的多个值是「或」，不同字段之间是「且」，空列表表示不限制。
"""

import csv
import os
import re

from .text import any_contains, split_artists, song_lang

_GENRE_SPLIT_RE = re.compile(r'[;；/]')


def rule_hit(info, path, rule):
    """一条规则是否命中这首歌。"""
    m = rule.get('match') or rule

    lang = (m.get('lang') or 'any').lower()
    if lang != 'any' and song_lang(info['title'], info['artist']) != lang:
        return False

    if 'genre_missing' in m:
        if bool(m['genre_missing']) != (not info.get('genre', '').strip()):
            return False

    if not any_contains(info.get('genre_all') or info.get('genre', ''), m.get('genre_any')):
        return False
    if not any_contains(info['artist'], m.get('artist_any')):
        return False
    if not any_contains(info['album'], m.get('album_any')):
        return False
    if not any_contains(info['title'], m.get('title_any')):
        return False
    if not any_contains(path, m.get('path_any')):
        return False

    if m.get('year_min') or m.get('year_max'):
        # 年份标签缺失时不纳入：宁可漏，不要猜
        if not str(info['year']).isdigit():
            return False
        low = int(m.get('year_min') or 0)
        high = int(m.get('year_max') or 9999)
        if not (low <= int(info['year']) <= high):
            return False

    excludes = (('exclude_genre_any', info.get('genre_all') or info.get('genre', '')),
                ('exclude_artist_any', info['artist']),
                ('exclude_title_any', info['title']),
                ('exclude_path_any', path))
    for key, field_value in excludes:
        needles = m.get(key)
        if needles and any_contains(field_value, needles):
            return False

    return True


def sort_key(field):
    """歌单内部排序；未知值排到最后。"""
    if field in ('artist', 'album', 'title'):
        return lambda r: (r['info'][field] or '\uffff', r['info']['title'])
    if field == 'year':
        return lambda r: (r['info']['year'] or '9999', r['info']['title'])
    return None


def load_artist_genres(path):
    """歌手风格表。CSV 两列：`歌手,风格`，风格用 ; ； / 分隔多个。

    这张表是使用者自己维护的补充数据，用来补库里 genre 标签普遍缺失的问题。
    """
    table = {}
    if not path or not os.path.exists(path):
        return table
    with open(path, encoding='utf-8-sig') as f:
        for row in csv.reader(f):
            if len(row) < 2 or not row[0].strip():
                continue
            name = row[0].strip().lower()
            if name in ('歌手', 'artist', 'name'):
                continue
            genres = [g.strip() for g in _GENRE_SPLIT_RE.split(row[1]) if g.strip()]
            if genres:
                table[name] = ' / '.join(genres).lower()
    return table


def artist_genres(table, artist):
    """两级匹配：先按完整歌手名，再按拆分后的主唱名。"""
    if not table or not artist:
        return ''
    full = artist.lower()
    if full in table:
        return table[full]
    for part in split_artists(full):
        if part in table:
            return table[part]
    return ''


def collect_songs(root, read_tags, table=None):
    """扫描整个曲库，返回 [{path, info}]，info 里补上 genre_all。

    大库首次扫描要几分钟，全在本地 IO，不涉及网络。
    """
    from .audio import walk_audio
    songs = []
    for path in walk_audio(root):
        info = read_tags(path)
        extra = artist_genres(table or {}, info['artist'])
        info['genre_all'] = ' / '.join(x for x in (info['genre'], extra) if x)
        songs.append({'path': path, 'info': info})
    return songs
