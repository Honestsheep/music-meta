# -*- coding: utf-8 -*-
"""音频文件发现与标签读取。

读写分离：读标签在这里，写标签在 writer.py。
"""

import os

AUDIO_EXT = ('.flac', '.mp3', '.m4a', '.wav', '.wma', '.ogg')

try:
    from mutagen.flac import FLAC
    from mutagen.id3 import ID3
    from mutagen import File as MFile
except ImportError:  # pragma: no cover - 由 cli 层给出更友好的提示
    FLAC = ID3 = MFile = None


def walk_audio(root, skip_dirs=('.', '@eaDir')):
    """按目录顺序产出音频文件路径，跳过隐藏目录与群晖缩略图目录。"""
    for cur, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in skip_dirs and not d.startswith('.'))
        if '/.@#local' in cur:
            continue
        for f in sorted(files):
            if f.lower().endswith(AUDIO_EXT):
                yield os.path.join(cur, f)


def empty_info():
    return {'title': '', 'artist': '', 'album': '', 'year': '', 'genre': '',
            'duration': 0, 'has_lyric': False, 'has_cover': False}


def read_tags(path):
    """读一首歌的标签。读不出来不抛异常，退化成文件名推断。"""
    info = empty_info()

    audio = None
    try:
        audio = MFile(path, easy=True)
    except Exception:
        audio = None

    if audio is not None and audio.tags is not None:
        try:
            info['title'] = (audio.get('title') or [''])[0]
            info['artist'] = ' / '.join(audio.get('artist') or [])
            info['album'] = (audio.get('album') or [''])[0]
            info['year'] = str((audio.get('date') or [''])[0])[:4]
            info['genre'] = ' / '.join(audio.get('genre') or [])
        except Exception:
            pass

    try:
        if audio is not None and getattr(audio, 'info', None) is not None:
            info['duration'] = int(getattr(audio.info, 'length', 0) or 0)
    except Exception:
        pass

    _probe_embedded(path, info)

    if not info['has_lyric'] and os.path.exists(song_sidecar(path, '.lrc')):
        info['has_lyric'] = True
    if not info['has_cover'] and os.path.exists(os.path.join(os.path.dirname(path), 'cover.jpg')):
        info['has_cover'] = True

    if not info['title']:
        info['title'] = strip_ext(os.path.basename(path))
    if not info['artist']:
        info['artist'] = os.path.basename(os.path.dirname(os.path.dirname(path)))
    return info


def _probe_embedded(path, info):
    """看内嵌封面和内嵌歌词在不在。格式不支持或文件损坏都当没有。"""
    lower = path.lower()
    try:
        if lower.endswith('.flac'):
            f = FLAC(path)
            info['has_cover'] = bool(f.pictures)
            info['has_lyric'] = any(
                k.lower() in ('lyrics', 'unsyncedlyrics', 'lyric') for k in f.keys())
        elif lower.endswith('.mp3'):
            t = ID3(path)
            info['has_cover'] = any(k.startswith('APIC') for k in t.keys())
            info['has_lyric'] = any(k.startswith('USLT') for k in t.keys())
    except Exception:
        pass


def song_sidecar(path, ext):
    """与音频同名的伴随文件路径，`a/b.mp3` + `.lrc` -> `a/b.lrc`。"""
    return os.path.splitext(path)[0] + ext


def strip_ext(name):
    """去扩展名，并去掉开头的音轨号。"""
    from .text import strip_track_no
    return strip_track_no(os.path.splitext(name)[0])


def audio_siblings(folder):
    """同目录下的音频文件列表，用于判断要不要额外写 cover.jpg。"""
    try:
        return [f for f in os.listdir(folder) if f.lower().endswith(AUDIO_EXT)]
    except OSError:
        return []
