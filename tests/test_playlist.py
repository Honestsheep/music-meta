# -*- coding: utf-8 -*-
"""playlist 层：规则判定语义、歌手风格表。"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from musicmeta.playlist import artist_genres, load_artist_genres, rule_hit, sort_key
from musicmeta.text import song_lang


def info(**kw):
    base = {'title': '', 'artist': '', 'album': '', 'year': '', 'genre': '',
            'genre_all': '', 'duration': 0, 'has_lyric': False, 'has_cover': False}
    base.update(kw)
    base['genre_all'] = base['genre_all'] or base['genre']
    return base


class RuleHitTest(unittest.TestCase):
    def test_empty_rule_matches_everything(self):
        self.assertTrue(rule_hit(info(title='x'), '/a/b.mp3', {}))

    def test_lang_zh(self):
        song = info(title='晴天', artist='周杰伦')
        self.assertTrue(rule_hit(song, '/p', {'lang': 'zh'}))
        self.assertFalse(rule_hit(song, '/p', {'lang': 'non-zh'}))

    def test_lang_any_by_default(self):
        self.assertTrue(rule_hit(info(title='Yesterday'), '/p', {'name': 'x'}))

    def test_genre_any_is_or(self):
        song = info(genre='Pop / Rock')
        self.assertTrue(rule_hit(song, '/p', {'genre_any': ['jazz', 'rock']}))
        self.assertFalse(rule_hit(song, '/p', {'genre_any': ['jazz', 'classical']}))

    def test_fields_are_and(self):
        song = info(title='晴天', artist='周杰伦', genre='流行')
        self.assertTrue(rule_hit(song, '/p', {'title_any': ['晴天'], 'artist_any': ['周杰伦']}))
        self.assertFalse(rule_hit(song, '/p', {'title_any': ['晴天'], 'artist_any': ['陈奕迅']}))

    def test_path_any(self):
        self.assertTrue(rule_hit(info(), '/music/周杰伦/晴天.flac', {'path_any': ['周杰伦']}))

    def test_genre_all_used_when_present(self):
        song = info(genre='', genre_all='民谣')
        self.assertTrue(rule_hit(song, '/p', {'genre_any': ['民谣']}))

    def test_genre_missing(self):
        self.assertTrue(rule_hit(info(genre=''), '/p', {'genre_missing': True}))
        self.assertFalse(rule_hit(info(genre='Pop'), '/p', {'genre_missing': True}))

    def test_exclude_fields(self):
        song = info(title='晴天 (Live)', artist='周杰伦', genre='摇滚')
        self.assertFalse(rule_hit(song, '/p', {'exclude_title_any': ['live']}))
        self.assertFalse(rule_hit(song, '/p', {'exclude_genre_any': ['摇滚']}))
        self.assertTrue(rule_hit(song, '/p', {'exclude_title_any': ['remix']}))


class YearRuleTest(unittest.TestCase):
    def test_range(self):
        song = info(year='1995')
        self.assertTrue(rule_hit(song, '/p', {'year_min': 1990, 'year_max': 1999}))
        self.assertFalse(rule_hit(song, '/p', {'year_min': 2000}))

    def test_missing_year_is_excluded_not_guessed(self):
        # 宁可漏，不猜：年份缺失时不纳入
        song = info(year='')
        self.assertFalse(rule_hit(song, '/p', {'year_min': 1980, 'year_max': 1999}))

    def test_bad_year_string(self):
        self.assertFalse(rule_hit(info(year='unknown'), '/p', {'year_max': 2000}))


class SortKeyTest(unittest.TestCase):
    def test_artist_sort_puts_unknown_last(self):
        rows = [{'info': info(artist='', title='b')}, {'info': info(artist='A', title='a')}]
        rows.sort(key=sort_key('artist'))
        self.assertEqual(rows[0]['info']['artist'], 'A')

    def test_year_sort(self):
        rows = [{'info': info(year='2001', title='x')}, {'info': info(year='1990', title='y')}]
        rows.sort(key=sort_key('year'))
        self.assertEqual(rows[0]['info']['year'], '1990')

    def test_unknown_field(self):
        self.assertIsNone(sort_key('nope'))


class ArtistGenreTableTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, 'artists.csv')
        with open(self.path, 'w', encoding='utf-8') as f:
            f.write('歌手,风格\n'
                    '周杰伦,流行;华语流行\n'
                    '赵雷,民谣\n'
                    'Bob Dylan,民谣/folk\n'
                    '空风格,\n'
                    '坏行\n')

    def test_load(self):
        table = load_artist_genres(self.path)
        self.assertEqual(table['周杰伦'], '流行 / 华语流行')
        self.assertEqual(table['bob dylan'], '民谣 / folk')
        self.assertNotIn('空风格', table)   # 风格为空的行丢掉

    def test_header_skipped(self):
        self.assertNotIn('歌手', load_artist_genres(self.path))

    def test_missing_file_is_empty(self):
        self.assertEqual(load_artist_genres('/nope/none.csv'), {})
        self.assertEqual(load_artist_genres(''), {})

    def test_two_level_lookup(self):
        table = load_artist_genres(self.path)
        self.assertEqual(artist_genres(table, '周杰伦'), '流行 / 华语流行')
        # 完整名不中，按 feat 拆出主唱名再试
        self.assertEqual(artist_genres(table, '周杰伦 feat. 某人'), '流行 / 华语流行')
        self.assertEqual(artist_genres(table, '路人'), '')

    def test_case_insensitive_lookup(self):
        table = load_artist_genres(self.path)
        self.assertEqual(artist_genres(table, 'bob dylan'), '民谣 / folk')


if __name__ == '__main__':
    unittest.main()
