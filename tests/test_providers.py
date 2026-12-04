# -*- coding: utf-8 -*-
"""providers 层：配置校验、按优先级排序、search/resolve/download 全链路。

网络部分用本地 HTTP 服务打桩，测试不依赖任何外部站点。
"""

import base64
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from musicmeta.netio import FetchError
from musicmeta.providers import ConfigError, Provider, build_providers

LRC = '[00:01.00]第一行\n[00:02.00]第二行\n'

SEARCH_ROUTES = {
    '/search': {
        'data': {'list': [
            {'song': '晴天', 'singer': '周杰伦', 'id': '111'},
            {'song': '晴天 (Live)', 'singer': '周杰伦', 'id': '222'},
            {'song': '晴天', 'singer': '别的歌手', 'id': '333'},
        ]}
    },
    '/resolve': {'items': [{'lyric_id': '999'}]},
}

CALLS = []


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        CALLS.append(self.path)
        if self.path.startswith('/search'):
            body = json.dumps(SEARCH_ROUTES['/search']).encode()
            self.send_response(200)
        elif self.path.startswith('/resolve'):
            body = json.dumps(SEARCH_ROUTES['/resolve']).encode()
            self.send_response(200)
        elif self.path.startswith('/lyric'):
            body = json.dumps({'content': base64.b64encode(LRC.encode()).decode()}).encode()
            self.send_response(200)
        elif self.path.startswith('/cover'):
            body = b'\xff\xd8\xff\xe0' + b'0' * 32
            self.send_response(200)
        elif self.path.startswith('/broken'):
            body = b'<html>500</html>'
            self.send_response(200)
        else:
            body = b'{}'
            self.send_response(404)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def start_server():
    srv = HTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, 'http://127.0.0.1:%d' % srv.server_port


LYRIC_SPEC = {
    'id': 'stub-lyric', 'kind': 'lyric', 'priority': 2,
    'query': '{title} {artist}',
    'search': {'url': '{base}/search?kw={query}', 'items': 'data.list',
               'title': 'song', 'artist': 'singer', 'carry': {'song_id': 'id'}},
    'resolve': {'url': '{base}/resolve?id={song_id}', 'items': 'items',
                'carry': {'lyric_id': 'lyric_id'}},
    'download': {'url': '{base}/lyric?id={lyric_id}', 'field': 'content',
                 'decoder': 'base64-lrc'},
    'score': {'title_min': 0.6, 'artist_bonus': 0.2, 'threshold': 1.0},
}

COVER_SPEC = {
    'id': 'stub-cover', 'kind': 'cover', 'priority': 1,
    'search': {'url': '{base}/search?kw={query}', 'items': 'data.list',
               'title': 'song', 'artist': 'singer'},
    'download': {'url': '{base}/cover', 'decoder': 'binary'},
}


class ProviderChainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.base = start_server()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def spec(self, **over):
        spec = json.loads(json.dumps(LYRIC_SPEC))
        spec['search']['url'] = spec['search']['url'].replace('{base}', self.base)
        spec['resolve']['url'] = spec['resolve']['url'].replace('{base}', self.base)
        spec['download']['url'] = spec['download']['url'].replace('{base}', self.base)
        spec.update(over)
        return spec

    def test_search_picks_artist_match(self):
        p = Provider(self.spec())
        found, sc = p.search('晴天', '周杰伦')
        self.assertIsNotNone(found)
        self.assertEqual(found['item']['id'], '111')
        self.assertGreaterEqual(sc, 1.0)

    def test_carry_fills_vars(self):
        p = Provider(self.spec())
        found, _ = p.search('晴天', '周杰伦')
        self.assertEqual(found['vars']['song_id'], '111')

    def test_resolve_adds_second_stage_var(self):
        p = Provider(self.spec())
        found, _ = p.lookup('晴天', '周杰伦')
        self.assertEqual(found['vars']['lyric_id'], '999')

    def test_fetch_decodes_lyric(self):
        p = Provider(self.spec())
        found, _ = p.lookup('晴天', '周杰伦')
        self.assertEqual(p.fetch(found, '晴天', '周杰伦'), LRC)

    def test_no_match(self):
        p = Provider(self.spec())
        found, sc = p.search('完全无关', '没人')
        self.assertIsNone(found)
        self.assertEqual(sc, 0.0)

    def test_cover_binary_and_image_check(self):
        spec = json.loads(json.dumps(COVER_SPEC))
        spec['search']['url'] = spec['search']['url'].replace('{base}', self.base)
        spec['download']['url'] = spec['download']['url'].replace('{base}', self.base)
        p = Provider(spec)
        found, _ = p.search('晴天', '周杰伦')
        data = p.fetch(found, '晴天', '周杰伦')
        self.assertTrue(data.startswith(b'\xff\xd8'))

    def test_non_image_payload_rejected(self):
        spec = json.loads(json.dumps(COVER_SPEC))
        spec['search']['url'] = spec['search']['url'].replace('{base}', self.base)
        spec['download']['url'] = self.base + '/broken'
        p = Provider(spec)
        found, _ = p.search('晴天', '周杰伦')
        self.assertIsNone(p.fetch(found, '晴天', '周杰伦'))

    def test_http_error_raises_fetch_error(self):
        spec = self.spec()
        spec['search']['url'] = self.base + '/nope'
        p = Provider(spec)
        with self.assertRaises(FetchError):
            p.search('晴天', '周杰伦')


class SpecValidationTest(unittest.TestCase):
    def test_missing_search_url(self):
        with self.assertRaises(ConfigError):
            Provider({'id': 'bad', 'search': {}})

    def test_defaults(self):
        p = Provider(LYRIC_SPEC, {'timeout': 7})
        self.assertEqual(p.timeout, 7)
        self.assertEqual(p.kind, 'lyric')
        self.assertEqual(p.threshold, 1.0)

    def test_carry_regex(self):
        item = {'url': 'http://x/120/abc.jpg'}
        out = Provider._carry_value(item, {'path': 'url', 'regex': r'/120/', 'repl': '/500/'})
        self.assertEqual(out, 'http://x/500/abc.jpg')


class BuildProvidersTest(unittest.TestCase):
    def cfg(self):
        return {'providers': [
            {'id': 'b', 'kind': 'lyric', 'priority': 2,
             'search': {'url': 'http://x'}},
            {'id': 'a', 'kind': 'lyric', 'priority': 1,
             'search': {'url': 'http://x'}},
            {'id': 'c', 'kind': 'cover', 'priority': 0,
             'search': {'url': 'http://x'}},
            {'id': 'd', 'kind': 'lyric', 'priority': 0, 'enabled': False,
             'search': {'url': 'http://x'}},
        ]}

    def test_sorted_by_priority(self):
        ids = [p.id for p in build_providers(self.cfg(), 'lyric')]
        self.assertEqual(ids, ['a', 'b'])

    def test_kind_filter(self):
        self.assertEqual([p.id for p in build_providers(self.cfg(), 'cover')], ['c'])

    def test_disabled_skipped(self):
        self.assertNotIn('d', [p.id for p in build_providers(self.cfg())])


if __name__ == '__main__':
    unittest.main()
