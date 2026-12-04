# -*- coding: utf-8 -*-
"""netio 层：模板替换、歌词清洗、响应解码、图片校验。"""

import base64
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from musicmeta.netio import (clean_lrc, decode_payload, fill_url,
                            looks_like_image)

LRC = '[00:01.00]第一行\n[00:03.50]第二行\n'


class FillUrlTest(unittest.TestCase):
    def test_encodes_by_default(self):
        url = fill_url('https://x/s?q={query}', {'query': '晴天 周杰伦'})
        self.assertNotIn('晴天', url)
        self.assertIn('%E6%99%B4%E5%A4%A9', url)

    def test_raw_suffix_never_encoded(self):
        url = fill_url('https://x/{title_raw}', {'title': '晴天'})
        self.assertEqual(url, 'https://x/晴天')

    def test_encode_false_keeps_plain(self):
        url = fill_url('https://x/{query}', {'query': 'a b'}, encode=False)
        self.assertEqual(url, 'https://x/a b')

    def test_missing_value_becomes_empty(self):
        self.assertEqual(fill_url('https://x/{nope}', {}), 'https://x/')


class CleanLrcTest(unittest.TestCase):
    def test_keeps_timed_lines(self):
        self.assertEqual(clean_lrc(LRC), LRC)

    def test_strips_meta_headers(self):
        text = '[ti:晴天]\n[ar:周杰伦]\n[00:01.00]一\n'
        self.assertEqual(clean_lrc(text), '[00:01.00]一\n')

    def test_strips_bom(self):
        self.assertTrue(clean_lrc('\ufeff' + LRC).startswith('[00:01'))

    def test_rejects_untimed_text(self):
        self.assertIsNone(clean_lrc('这只是一段普通文本'))
        self.assertIsNone(clean_lrc(''))
        self.assertIsNone(clean_lrc(None))


class DecodePayloadTest(unittest.TestCase):
    def test_base64_lrc(self):
        payload = base64.b64encode(LRC.encode('utf-8')).decode()
        self.assertEqual(decode_payload(payload, 'base64-lrc'), LRC)

    def test_base64_gbk(self):
        payload = base64.b64encode(LRC.encode('gbk')).decode()
        self.assertEqual(decode_payload(payload, 'base64-lrc'), LRC)

    def test_bad_base64_returns_none(self):
        self.assertIsNone(decode_payload('!!!not-base64!!!', 'base64-lrc'))

    def test_text_decoder(self):
        self.assertEqual(decode_payload(LRC, 'text'), LRC)

    def test_unknown_decoder_passthrough(self):
        self.assertEqual(decode_payload('abc', 'raw'), 'abc')


class ImageTest(unittest.TestCase):
    def test_jpeg_and_png(self):
        self.assertTrue(looks_like_image(b'\xff\xd8\xff\xe0' + b'0' * 10))
        self.assertTrue(looks_like_image(b'\x89PNG\r\n\x1a\n' + b'0' * 10))

    def test_html_is_not_image(self):
        self.assertFalse(looks_like_image(b'<html>404</html>'))
        self.assertFalse(looks_like_image(b''))


if __name__ == '__main__':
    unittest.main()
