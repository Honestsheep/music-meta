# -*- coding: utf-8 -*-
"""audio 层：目录遍历、标签读取的退化逻辑。"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from musicmeta.audio import read_tags, song_sidecar, strip_ext, walk_audio


def touch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(b'')


class WalkTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        touch(os.path.join(self.root, 'A', 'a.mp3'))
        touch(os.path.join(self.root, 'A', 'b.flac'))
        touch(os.path.join(self.root, 'A', 'note.txt'))
        touch(os.path.join(self.root, '.hidden', 'c.mp3'))
        touch(os.path.join(self.root, '@eaDir', 'd.mp3'))

    def test_only_audio_and_visible_dirs(self):
        found = [os.path.basename(p) for p in walk_audio(self.root)]
        self.assertEqual(found, ['a.mp3', 'b.flac'])

    def test_sorted_output(self):
        paths = list(walk_audio(self.root))
        self.assertEqual(paths, sorted(paths))


class ReadTagsFallbackTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        # 空文件：mutagen 读不出来，应该退化成文件名 + 上级目录
        self.path = os.path.join(self.root, '周杰伦', '[2003] 叶惠美', '03 - 晴天.mp3')
        touch(self.path)

    def test_title_from_filename(self):
        info = read_tags(self.path)
        self.assertEqual(info['title'], '晴天')

    def test_artist_from_grandparent_dir(self):
        self.assertEqual(read_tags(self.path)['artist'], '周杰伦')

    def test_no_lyric_no_cover(self):
        info = read_tags(self.path)
        self.assertFalse(info['has_lyric'])
        self.assertFalse(info['has_cover'])

    def test_duration_defaults_zero(self):
        self.assertEqual(read_tags(self.path)['duration'], 0)

    def test_sidecar_lrc_counts_as_lyric(self):
        with open(song_sidecar(self.path, '.lrc'), 'w', encoding='utf-8') as f:
            f.write('[00:01.00]x\n')
        self.assertTrue(read_tags(self.path)['has_lyric'])

    def test_folder_cover_counts_as_cover(self):
        with open(os.path.join(os.path.dirname(self.path), 'cover.jpg'), 'wb') as f:
            f.write(b'\xff\xd8')
        self.assertTrue(read_tags(self.path)['has_cover'])

    def test_missing_file_does_not_raise(self):
        info = read_tags(os.path.join(self.root, 'nope', 'x.mp3'))
        self.assertEqual(info['title'], 'x')


class HelperTest(unittest.TestCase):
    def test_song_sidecar(self):
        self.assertEqual(song_sidecar('/m/a/b.mp3', '.lrc'), '/m/a/b.lrc')

    def test_strip_ext(self):
        self.assertEqual(strip_ext('03 - 晴天.flac'), '晴天')
        self.assertEqual(strip_ext('Yesterday.mp3'), 'Yesterday')


if __name__ == '__main__':
    unittest.main()
