# -*- coding: utf-8 -*-
"""writer 层：m3u8 格式、CSV 编码。不测写音频标签（那会真的改文件）。"""

import csv
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from musicmeta.writer import export_csv, export_misses, write_m3u8

BOM = b'\xef\xbb\xbf'


def row(path, artist='周杰伦', title='晴天', duration=269):
    return {'path': path,
            'info': {'artist': artist, 'title': title, 'duration': duration}}


class M3u8Test(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.out = os.path.join(self.dir, 'Playlists')
        os.makedirs(self.out)

    def _read(self, name):
        with open(name, 'rb') as f:
            return f.read()

    def test_header_and_bom(self):
        target = os.path.join(self.out, 'a.m3u8')
        write_m3u8(target, [row('/m/周杰伦/晴天.flac')], self.out)
        data = self._read(target)
        self.assertTrue(data.startswith(BOM + b'#EXTM3U\n'))

    def test_extinf_line(self):
        target = os.path.join(self.out, 'a.m3u8')
        write_m3u8(target, [row('/m/x.flac', title='晴天', duration=269)], self.out)
        text = self._read(target).decode('utf-8-sig')
        self.assertIn('#EXTINF:269,周杰伦 - 晴天', text)

    def test_relative_path_uses_forward_slash(self):
        target = os.path.join(self.out, 'a.m3u8')
        library = os.path.join(self.dir, 'lib')
        write_m3u8(target, [row(os.path.join(library, '周杰伦', '晴天.flac'))], self.out)
        text = self._read(target).decode('utf-8-sig').splitlines()
        self.assertEqual(text[-1], '../lib/周杰伦/晴天.flac')

    def test_absolute_when_relative_false(self):
        target = os.path.join(self.out, 'a.m3u8')
        write_m3u8(target, [row('/m/x.flac')], self.out, relative=False)
        text = self._read(target).decode('utf-8-sig').splitlines()
        self.assertEqual(text[-1], '/m/x.flac')

    def test_missing_title_placeholder(self):
        target = os.path.join(self.out, 'a.m3u8')
        write_m3u8(target, [row('/m/x.flac', artist='', title='')], self.out)
        text = self._read(target).decode('utf-8-sig')
        self.assertIn('未知艺术家 - 未知曲目', text)

    def test_custom_title_format(self):
        target = os.path.join(self.out, 'a.m3u8')
        write_m3u8(target, [row('/m/x.flac')], self.out, title_format='{title}')
        self.assertIn('#EXTINF:269,晴天', self._read(target).decode('utf-8-sig'))

    def test_zero_duration_is_allowed(self):
        target = os.path.join(self.out, 'a.m3u8')
        write_m3u8(target, [row('/m/x.flac', duration=0)], self.out)
        self.assertIn('#EXTINF:0,', self._read(target).decode('utf-8-sig'))


class CsvTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def test_export_csv_has_bom_and_header(self):
        target = os.path.join(self.dir, 'r.csv')
        export_csv(target, ['歌手', '标题'], [['周杰伦', '晴天']])
        with open(target, 'rb') as f:
            self.assertTrue(f.read(3) == BOM)
        with open(target, encoding='utf-8-sig') as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows, [['歌手', '标题'], ['周杰伦', '晴天']])

    def test_export_misses_skips_when_empty(self):
        target = os.path.join(self.dir, 'm.csv')
        self.assertEqual(export_misses(target, []), 0)
        self.assertFalse(os.path.exists(target))

    def test_export_misses_writes_rows(self):
        target = os.path.join(self.dir, 'm.csv')
        self.assertEqual(export_misses(target, [['A', 'B', '/p']]), 1)
        with open(target, encoding='utf-8-sig') as f:
            self.assertEqual(list(csv.reader(f))[1], ['A', 'B', '/p'])


if __name__ == '__main__':
    unittest.main()
