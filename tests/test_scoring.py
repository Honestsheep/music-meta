# -*- coding: utf-8 -*-
"""scoring 层：标题相似度、歌手命中、总分与阈值。"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from musicmeta.scoring import artist_match, pick_best, score, title_similarity


class SimilarityTest(unittest.TestCase):
    def test_identical(self):
        self.assertEqual(title_similarity('晴天', '晴天'), 1.0)

    def test_ignores_version_words(self):
        self.assertGreater(title_similarity('晴天 (Live)', '晴天'), 0.99)

    def test_unrelated_low(self):
        self.assertLess(title_similarity('晴天', '七里香'), 0.5)


class ArtistMatchTest(unittest.TestCase):
    def test_exact(self):
        self.assertTrue(artist_match('周杰伦', '周杰伦'))

    def test_contains(self):
        self.assertTrue(artist_match('周杰伦 / 费玉清', '周杰伦'))
        self.assertTrue(artist_match('Various Artists', 'Various'))

    def test_empty_not_match(self):
        self.assertFalse(artist_match('', '周杰伦'))
        self.assertFalse(artist_match('周杰伦', ''))


class ScoreTest(unittest.TestCase):
    def test_artist_bonus(self):
        with_artist = score('晴天', '周杰伦', '晴天', '周杰伦')
        without = score('晴天', 'Someone Else', '晴天', '周杰伦')
        self.assertGreater(with_artist, without)
        self.assertAlmostEqual(with_artist, 1.2, places=3)

    def test_below_title_min_returns_zero(self):
        self.assertEqual(score('完全不同的名字', 'X', '晴天', '周杰伦', title_min=0.9), 0.0)

    def test_empty_candidate(self):
        self.assertEqual(score('', '', '晴天', '周杰伦'), 0.0)


class PickBestTest(unittest.TestCase):
    def setUp(self):
        self.items = [
            {'t': '晴天', 'a': '周杰伦'},
            {'t': '晴天 (Live)', 'a': '周杰伦'},
            {'t': '晴天', 'a': '其他歌手'},
        ]

    def _pick(self, title, artist):
        return pick_best(self.items, title, artist,
                         lambda i: i['t'], lambda i: i['a'])

    def test_picks_artist_match(self):
        best, sc = self._pick('晴天', '周杰伦')
        self.assertEqual(best['a'], '周杰伦')
        self.assertGreaterEqual(sc, 1.0)

    def test_no_match_returns_none(self):
        best, sc = self._pick('完全无关的歌', '没这个人')
        self.assertIsNone(best)
        self.assertEqual(sc, 0.0)

    def test_empty_items(self):
        self.assertEqual(pick_best([], 'a', 'b', lambda i: i, lambda i: i), (None, 0.0))


if __name__ == '__main__':
    unittest.main()
