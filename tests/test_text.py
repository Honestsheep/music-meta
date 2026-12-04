# -*- coding: utf-8 -*-
"""text 层：归一化、歌手拆分、取值、语种判定。"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from musicmeta.text import (any_contains, first_artist, norm, pluck,
                            song_lang, split_artists, strip_track_no)


class NormTest(unittest.TestCase):
    def test_lowercase_and_strip_punctuation(self):
        self.assertEqual(norm('Hello, World!'), 'helloworld')

    def test_remove_bracket_notes(self):
        self.assertEqual(norm('晴天 (Live)'), '晴天')
        self.assertEqual(norm('晴天（伴奏）'), '晴天')
        self.assertEqual(norm('Yesterday [Remix]'), 'yesterday')
        self.assertEqual(norm('后来【现场版】'), '后来')

    def test_remove_version_and_feat(self):
        self.assertEqual(norm('Song - Acoustic Version'), 'song')
        self.assertEqual(norm('Song feat. Someone'), 'song')
        self.assertEqual(norm('Song ft. Someone'), 'song')

    def test_keep_cjk(self):
        self.assertEqual(norm('周杰伦 - 晴天'), '周杰伦晴天')

    def test_empty(self):
        self.assertEqual(norm(''), '')
        self.assertEqual(norm(None), '')


class ArtistTest(unittest.TestCase):
    def test_first_artist(self):
        self.assertEqual(first_artist('A / B'), 'A')
        self.assertEqual(first_artist('A & B'), 'A')
        self.assertEqual(first_artist('A feat. B'), 'A')
        self.assertEqual(first_artist('周杰伦、费玉清'), '周杰伦')
        self.assertEqual(first_artist(''), '')

    def test_split_artists(self):
        self.assertEqual(split_artists('A / B & C'), ['A', 'B', 'C'])
        self.assertEqual(split_artists(None), [])


class StripTrackNoTest(unittest.TestCase):
    def test_common_prefixes(self):
        self.assertEqual(strip_track_no('03 - 晴天'), '晴天')
        self.assertEqual(strip_track_no('03. 晴天'), '晴天')
        self.assertEqual(strip_track_no('03、晴天'), '晴天')
        self.assertEqual(strip_track_no('03_晴天'), '晴天')

    def test_keep_year_like_prefix(self):
        # 年份不该被当成音轨号吃掉
        self.assertEqual(strip_track_no('1965 Highway'), '1965 Highway')


class PluckTest(unittest.TestCase):
    def test_nested(self):
        obj = {'data': {'list': [{'name': 'x'}]}}
        self.assertEqual(pluck(obj, 'data.list.0.name'), 'x')
        self.assertEqual(pluck(obj, 'data.none.0.name', 'd'), 'd')

    def test_empty_path_returns_object(self):
        self.assertEqual(pluck({'a': 1}, ''), {'a': 1})


class LangTest(unittest.TestCase):
    def test_chinese_is_zh(self):
        self.assertEqual(song_lang('晴天', '周杰伦'), 'zh')

    def test_latin_is_non_zh(self):
        self.assertEqual(song_lang('Yesterday', 'The Beatles'), 'non-zh')

    def test_artist_counts_too(self):
        self.assertEqual(song_lang('Yesterday', '周杰伦'), 'zh')


class AnyContainsTest(unittest.TestCase):
    def test_empty_means_unrestricted(self):
        self.assertTrue(any_contains('anything', []))

    def test_case_insensitive(self):
        self.assertTrue(any_contains('Pop / Rock', ['rock']))
        self.assertFalse(any_contains('Pop', ['jazz']))


if __name__ == '__main__':
    unittest.main()
