# -*- coding: utf-8 -*-
"""HTTP 取数、模板替换、内容解码。

所有联网行为都从这里出去，调用方只给 URL 和字段路径。
"""

import base64
import json
import re
import urllib.parse
import urllib.request

UA = {'User-Agent': 'Mozilla/5.0 (compatible; music-meta/1.0)'}
_PLACEHOLDER_RE = re.compile(r'\{([a-zA-Z0-9_]+)\}')
# 这些 LRC 头信息对播放没用，落盘前删掉
_LRC_META_RE = re.compile(
    r'\[(id|hash|total|ar|al|ti|by|re|ve|sign|qq|language|kana|offset):', re.I)
_TIME_TAG_RE = re.compile(r'\[\d{2}:\d{2}')


class FetchError(Exception):
    """网络层失败。调用方按单曲失败处理，不中断整批。"""


def http_get(url, headers=None, timeout=15, binary=False):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    try:
        data = urllib.request.urlopen(req, timeout=timeout).read()
    except Exception as e:
        raise FetchError(str(e))
    return data if binary else data.decode('utf-8', 'ignore')


def http_json(url, headers=None, timeout=15):
    try:
        return json.loads(http_get(url, headers=headers, timeout=timeout))
    except ValueError as e:
        raise FetchError('返回内容不是 JSON：%s' % e)


def fill_url(tpl, values, encode=True):
    """替换模板里的 {key}。

    默认对值做 URL 编码；`encode=False` 用于拼查询词这类已经被外层编码过的场景；
    `{key_raw}` 永远原样填入。
    """
    def sub(m):
        key = m.group(1)
        raw = key.endswith('_raw')
        k = key[:-4] if raw else key
        v = values.get(k, '')
        return str(v) if (raw or not encode) else urllib.parse.quote(str(v))

    return _PLACEHOLDER_RE.sub(sub, tpl)


def decode_payload(text, decoder):
    """按配置声明的 decoder 把响应体变成可用内容。"""
    if decoder == 'base64-lrc':
        try:
            raw = base64.b64decode(text)
        except Exception:
            return None
        try:
            content = raw.decode('utf-8')
        except UnicodeDecodeError:
            content = raw.decode('gbk', 'ignore')
        return clean_lrc(content)
    if decoder == 'text':
        return clean_lrc(text)
    return text


def clean_lrc(text):
    """整理歌词文本：去 BOM、去元信息头，没有时间轴就丢弃。"""
    text = (text or '').lstrip('\ufeff')
    lines = [ln for ln in text.splitlines() if not _LRC_META_RE.match(ln)]
    text = '\n'.join(lines).strip()
    if not text or not _TIME_TAG_RE.search(text):
        return None
    return text + '\n'


def looks_like_image(data):
    """JPEG / PNG 魔数判断，挡掉接口返回的错误页。"""
    if not data:
        return False
    return data[:2] == b'\xff\xd8' or data[:8] == b'\x89PNG\r\n\x1a\n'
