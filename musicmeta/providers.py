# -*- coding: utf-8 -*-
"""配置读取与配置文件驱动的数据源。

配置文件是唯一知道「去哪儿搜」的地方；本模块只按配置执行：
query（拼查询词） -> search（拿候选） -> [resolve（换凭据）] -> download（取内容）。
"""

import os
import re
import sys

from . import scoring
from .netio import FetchError, decode_payload, fill_url, http_get, http_json, looks_like_image
from .text import pluck

DEFAULTS = {'sleep': 1.2, 'timeout': 15}

# 程序自身所在目录：绿色版把配置放在程序旁边
APP_DIR = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, 'frozen', False) else __file__))

CONFIG_CANDIDATES = [
    os.environ.get('MUSIC_META_CONFIG') or '',
    os.path.join(APP_DIR, 'providers.local.json'),
    os.path.join(APP_DIR, 'providers.json'),
    os.path.join(os.getcwd(), 'providers.local.json'),
    os.path.join(os.getcwd(), 'providers.json'),
    os.path.expanduser('~/.config/music_meta/providers.json'),
]


class ConfigError(Exception):
    """配置相关错误，cli 层统一转成退出码。"""


def load_config(path=None):
    """返回 (配置字典, 实际读到的路径)。"""
    if path:
        if not os.path.exists(path):
            raise ConfigError('配置文件不存在：%s' % path)
        return _read_json(path), path
    for p in CONFIG_CANDIDATES:
        if p and os.path.exists(p):
            return _read_json(p), p
    raise ConfigError('找不到数据源配置。先执行 `music_meta init` 生成模板，或指定 --config。')


def _read_json(path):
    import json
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except ValueError as e:
        raise ConfigError('配置文件不是合法 JSON：%s（%s）' % (path, e))


class Provider(object):
    """一个由配置描述的数据源。"""

    def __init__(self, spec, defaults=None):
        self.spec = spec
        self.id = spec.get('id') or spec.get('name') or 'provider'
        self.kind = spec.get('kind', 'lyric')
        self.enabled = spec.get('enabled', True)
        self.priority = spec.get('priority', 1)
        self.timeout = spec.get('timeout') or (defaults or {}).get('timeout', DEFAULTS['timeout'])
        self.headers = spec.get('headers') or {}
        self.query_tpl = spec.get('query') or '{title} {artist}'

        search = spec.get('search') or {}
        if 'url' not in search:
            raise ConfigError('数据源 %s 缺少 search.url' % self.id)
        self.search_url = search['url']
        self.search_items = search.get('items')
        self.f_title = search.get('title')
        self.f_artist = search.get('artist')
        self.strip_artist_suffix = search.get('strip_artist_suffix', False)
        self.carry = search.get('carry') or {}

        self.resolve = spec.get('resolve')
        self.download = spec.get('download') or {}

        sc = spec.get('score') or {}
        self.title_min = sc.get('title_min', 0.6)
        self.artist_bonus = sc.get('artist_bonus', 0.2)
        self.threshold = spec.get('threshold', sc.get('threshold', 1.0))

    # ---- 候选打分
    def score(self, item_title, item_artist, title, artist):
        return scoring.score(item_title, item_artist, title, artist,
                             self.title_min, self.artist_bonus)

    def pick(self, items, title, artist):
        def get_title(it):
            v = pluck(it, self.f_title, '') or ''
            v = str(v)
            if self.strip_artist_suffix and self.f_artist:
                v = re.sub(r'\s*[-–]\s*[^-–]*$', '', v)
            return v

        def get_artist(it):
            return str(pluck(it, self.f_artist, '') or '')

        return scoring.pick_best(items, title, artist, get_title, get_artist,
                                 self.title_min, self.artist_bonus)

    # ---- carry 字段
    @staticmethod
    def _carry_value(item, spec):
        """carry 支持两种写法：字段路径字符串，或 {path, regex, repl}。"""
        if isinstance(spec, dict):
            v = pluck(item, spec.get('path'), '')
            if v and spec.get('regex'):
                v = re.sub(spec['regex'], spec.get('repl', ''), str(v))
            return v
        return pluck(item, spec, '')

    # ---- 搜索
    def search(self, title, artist):
        """返回 (found, score)。found 里带 match 与 vars（后续步骤的凭据）。"""
        query = fill_url(self.query_tpl, {'title': title, 'artist': artist}, encode=False)
        url = fill_url(self.search_url, {'query': query, 'title': title, 'artist': artist})
        js = http_json(url, headers=self.headers, timeout=self.timeout)
        items = pluck(js, self.search_items, []) or []
        best, sc = self.pick(items, title, artist)
        if not best:
            return None, sc
        found = {'item': best, 'score': sc, 'vars': {}}
        for key, spec in self.carry.items():
            found['vars'][key] = self._carry_value(best, spec)
        return found, sc

    # 旧名保留，避免调用方改名时的兼容成本
    find = search

    # ---- 解析（可选）
    def resolve_hit(self, found, title, artist):
        if not self.resolve:
            return found
        r = self.resolve
        url = fill_url(r['url'], {**found['vars'], 'title': title, 'artist': artist})
        js = http_json(url, headers=self.headers, timeout=self.timeout)
        items = pluck(js, r.get('items'), []) or []
        if not items:
            return None
        first = items[0]
        for key, spec in (r.get('carry') or {}).items():
            found['vars'][key] = self._carry_value(first, spec)
        return found

    def lookup(self, title, artist):
        """搜索 + 可选的二次解析，返回 (found, score)。"""
        found, sc = self.search(title, artist)
        if not found:
            return None, sc
        found = self.resolve_hit(found, title, artist)
        if not found:
            return None, 0.0
        return found, sc

    # ---- 下载
    def fetch(self, found, title='', artist=''):
        d = self.download
        if not d or 'url' not in d:
            return None
        url = fill_url(d['url'], {**found['vars'], 'title': title, 'artist': artist})
        decoder = d.get('decoder', 'binary' if self.kind == 'cover' else 'text')

        if decoder == 'binary':
            data = http_get(url, headers=self.headers, timeout=self.timeout, binary=True)
            if self.kind == 'cover' and not looks_like_image(data):
                return None
            return data

        text = http_get(url, headers=self.headers, timeout=self.timeout)
        if d.get('field'):
            import json
            try:
                text = pluck(json.loads(text), d['field'], '') or ''
            except ValueError:
                return None
        return decode_payload(text, decoder)


def build_providers(cfg, kind=None):
    """按优先级排好序的启用数据源列表。"""
    defaults = cfg.get('defaults') or {}
    out = []
    for spec in cfg.get('providers') or []:
        try:
            p = Provider(spec, defaults)
        except ConfigError:
            raise
        if not p.enabled:
            continue
        if kind and p.kind != kind:
            continue
        out.append(p)
    out.sort(key=lambda x: (x.priority, x.id))
    return out
