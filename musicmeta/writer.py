# -*- coding: utf-8 -*-
"""把结果写回文件：歌词、封面、标签、歌单、CSV 清单。

写操作集中在这里，方便测试，也方便以后加「写前备份」之类的策略。
"""

import csv
import os

from mutagen.flac import FLAC, Picture
from mutagen.id3 import ID3, APIC, TIT2, TPE1, TALB, USLT, error as ID3Error

from .audio import audio_siblings, song_sidecar
from .log import log


# ------------------------------------------------------------------ 歌词
def write_lyric(path, text):
    """写同名 .lrc，同时写进内嵌标签。返回 .lrc 路径。"""
    lrc_path = song_sidecar(path, '.lrc')
    with open(lrc_path, 'w', encoding='utf-8') as f:
        f.write(text)

    lower = path.lower()
    if lower.endswith('.flac'):
        f = FLAC(path)
        f['LYRICS'] = text
        f.save()
    elif lower.endswith('.mp3'):
        tag = _id3(path)
        tag.delall('USLT')
        tag.add(USLT(encoding=3, lang='chi', desc='', text=text))
        tag.save(path)
    return lrc_path


# ------------------------------------------------------------------ 封面
def write_cover(path, data):
    """内嵌封面；单曲目录额外落一份 cover.jpg 给播放器兜底。"""
    lower = path.lower()
    if lower.endswith('.flac'):
        f = FLAC(path)
        if not f.pictures:
            pic = Picture()
            pic.type = 3
            pic.mime = 'image/jpeg'
            pic.desc = 'Cover'
            pic.data = data
            f.add_picture(pic)
            f.save()
    elif lower.endswith('.mp3'):
        tag = _id3(path)
        tag.delall('APIC')
        tag.add(APIC(encoding=0, mime='image/jpeg', type=3, desc='Cover', data=data))
        tag.save(path)

    folder = os.path.dirname(path)
    if len(audio_siblings(folder)) == 1:
        with open(os.path.join(folder, 'cover.jpg'), 'wb') as f:
            f.write(data)


# ------------------------------------------------------------------ 基础标签
def fill_tags(path, info, dry_run=False):
    """只补空缺的标题/歌手/专辑，已有值不动。返回被补的字段名列表。"""
    changed = []
    lower = path.lower()

    if lower.endswith('.flac'):
        f = FLAC(path)
        for key, val in (('TITLE', info['title']), ('ARTIST', info['artist']), ('ALBUM', info['album'])):
            if val and not f.get(key):
                f[key] = [val]
                changed.append(key)
        if changed and not dry_run:
            f.save()

    elif lower.endswith('.mp3'):
        tag = _id3(path)
        for key, val, cls in (('TIT2', info['title'], TIT2),
                              ('TPE1', info['artist'], TPE1),
                              ('TALB', info['album'], TALB)):
            if val and key not in tag:
                tag[key] = cls(encoding=3, text=val)
                changed.append(key)
        if changed and not dry_run:
            tag.save(path)

    return changed


def write_genre(path, genre):
    """写流派标签（easy 接口，FLAC/MP3 都认）。"""
    from mutagen import File as MFile
    audio = MFile(path, easy=True)
    if audio is None:
        return False
    audio['genre'] = [genre]
    audio.save()
    return True


def _id3(path):
    try:
        return ID3(path)
    except ID3Error:
        return ID3()


# ------------------------------------------------------------------ 歌单
def write_m3u8(path, rows, base_dir, relative=True, title_format='{artist} - {title}'):
    """写 m3u8。

    utf-8-sig：带 BOM，Windows 上的中文路径与标题才不会乱码。
    路径默认相对歌单所在目录，整个曲库换盘符不失效。
    """
    lines = ['#EXTM3U']
    for row in rows:
        info = row['info']
        name = title_format.format(artist=info['artist'] or '未知艺术家',
                                   title=info['title'] or '未知曲目')
        lines.append('#EXTINF:%d,%s' % (int(info['duration']), name))
        p = os.path.relpath(row['path'], base_dir) if relative else row['path']
        lines.append(p.replace(os.sep, '/'))
    with open(path, 'w', encoding='utf-8-sig', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


# ------------------------------------------------------------------ 清单
def export_misses(path, misses):
    """未命中清单：歌手, 标题, 路径。"""
    if not path or not misses:
        return 0
    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['歌手', '标题', '路径'])
        w.writerows(misses)
    log('未命中清单：%s（%d 条）' % (path, len(misses)))
    return len(misses)


def export_csv(path, header, rows):
    """通用 CSV 导出，utf-8-sig 便于 Excel 直接打开。"""
    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
