# -*- coding: utf-8 -*-
"""命令行入口：参数解析 + 各子命令的编排。

编排层只做流程和数据搬运，具体读写在这里调用 audio / writer / providers。
"""

import argparse
import os
import sys
import time

from . import __version__
from .audio import read_tags, strip_ext, walk_audio
from .log import log, setup_console
from .netio import FetchError
from .playlist import collect_songs, load_artist_genres, rule_hit, sort_key
from .providers import APP_DIR, ConfigError, Provider, build_providers, load_config
from .text import first_artist, pluck, strip_track_no
from .writer import (export_csv, export_misses, fill_tags, write_cover,
                     write_genre, write_lyric, write_m3u8)


# ------------------------------------------------------------------ 歌词 / 封面
def _run_media(args, cfg, kind):
    """lyrics 与 covers 的公共流程：扫描 → 逐首找源 → 写回。

    两个命令的差别只在「有没有」的判据和写回函数，其余完全一致。
    """
    files = list(walk_audio(args.root))
    if args.limit:
        files = files[:args.limit]
    providers = build_providers(cfg, kind)
    if not providers:
        raise ConfigError('配置里没有启用的 %s 数据源' % kind)

    checks = {'lyric': 'has_lyric', 'cover': 'has_cover'}
    writers = {'lyric': write_lyric, 'cover': write_cover}
    flag = checks[kind]

    stats = {'ok': 0, 'skip': 0, 'miss': 0, 'err': 0}
    misses, t0 = [], time.time()

    for i, path in enumerate(files, 1):
        try:
            info = read_tags(path)
            if info[flag] and not args.force:
                stats['skip'] += 1
                continue
            title = strip_track_no(info['title'] or strip_ext(os.path.basename(path)))
            got = None
            for prov in providers:
                found, sc = prov.lookup(title, info['artist'])
                time.sleep(args.sleep)
                if found and sc >= (args.min_score or prov.threshold):
                    payload = prov.fetch(found, title, info['artist'])
                    time.sleep(0.6 * args.sleep if kind == 'cover' else args.sleep)
                    if payload:
                        got = payload
                        break
            if not got:
                stats['miss'] += 1
                misses.append([info['artist'], title, path])
                continue
            if not args.dry_run:
                writers[kind](path, got)
            stats['ok'] += 1
        except Exception as e:  # 单曲失败不中断整批
            stats['err'] += 1
            log('ERR %s %s' % (path, e))

        if i % 20 == 0 or i == len(files):
            log('进度 %d/%d  ok=%d skip=%d miss=%d err=%d  %.0fs'
                % (i, len(files), stats['ok'], stats['skip'], stats['miss'],
                   stats['err'], time.time() - t0))

    log('完成 %s' % stats)
    export_misses(args.report, misses)


def cmd_lyrics(args, cfg):
    _run_media(args, cfg, 'lyric')


def cmd_covers(args, cfg):
    _run_media(args, cfg, 'cover')


# ------------------------------------------------------------------ 基础标签
def cmd_tags(args, cfg):
    stats = {'filled': 0, 'skip': 0}
    for path in walk_audio(args.root):
        info = read_tags(path)
        changed = fill_tags(path, info, args.dry_run)
        if changed:
            stats['filled'] += 1
            log('%s %s -> %s' % ('DRY' if args.dry_run else 'FILL', path, changed))
        else:
            stats['skip'] += 1
    log('完成 %s' % stats)


# ------------------------------------------------------------------ 体检报告
def cmd_report(args, cfg):
    total = lyric = cover = 0
    by_fmt = {}
    for path in walk_audio(args.root):
        info = read_tags(path)
        total += 1
        lyric += 1 if info['has_lyric'] else 0
        cover += 1 if info['has_cover'] else 0
        ext = os.path.splitext(path)[1].lower()
        by_fmt[ext] = by_fmt.get(ext, 0) + 1
    log('音频总数 %d  %s' % (total, by_fmt))
    if total:
        log('歌词覆盖 %.1f%% (%d/%d)' % (lyric / total * 100, lyric, total))
        log('封面覆盖 %.1f%% (%d/%d)' % (cover / total * 100, cover, total))


# ------------------------------------------------------------------ 歌单
def cmd_playlist(args, cfg):
    conf = cfg.get('playlists') or {}
    rules = conf.get('lists') or []
    if not rules:
        raise ConfigError('配置里没有 playlists.lists。参考 providers.example.json 的 playlists 段。')

    out_dir = args.out or os.path.join(args.root, conf.get('out_dir') or 'Playlists')
    table = load_artist_genres(args.artist_genre or conf.get('artist_genre_file') or '')

    songs = collect_songs(args.root, read_tags, table)
    log('扫描 %d 首，规则 %d 条，歌手风格表 %d 条' % (len(songs), len(rules), len(table)))

    hit, summary = set(), []
    for rule in rules:
        name = rule.get('name') or '未命名'
        rows = [r for r in songs if rule_hit(r['info'], r['path'], rule)]
        key = sort_key(rule.get('sort') or 'artist')
        if key:
            rows.sort(key=key)

        limit = int(rule.get('limit') or 0)
        if limit:
            rows = rows[:limit]

        need = int(args.min or rule.get('min_count') or conf.get('min_count') or 0)
        if need and len(rows) < need:
            log('%-10s %5d 首  (少于 %d，跳过)' % (name, len(rows), need))
            continue
        log('%-10s %5d 首' % (name, len(rows)))
        if not rows:
            continue

        summary.append((name, len(rows)))
        hit.update(r['path'] for r in rows)
        if args.dry_run:
            continue

        os.makedirs(out_dir, exist_ok=True)
        target = os.path.join(out_dir, name.replace('/', '_') + '.m3u8')
        write_m3u8(target, rows, out_dir,
                   bool(conf.get('relative', True)),
                   conf.get('title_format') or '{artist} - {title}')
        log('           写出 %s' % target)

    rest = [r for r in songs if r['path'] not in hit]
    log('未进入任何歌单：%d 首' % len(rest))
    if args.report and rest:
        export_csv(args.report,
                   ['歌手', '标题', '流派', '年份', '路径'],
                   [[r['info']['artist'], r['info']['title'], r['info']['genre'],
                     r['info']['year'], r['path']] for r in rest])
        log('未分类清单：%s' % args.report)


# ------------------------------------------------------------------ 流派
def cmd_genre(args, cfg):
    providers = build_providers(cfg, 'genre')
    if not providers:
        raise ConfigError('没有启用 kind=genre 的数据源。风格标签也可以先靠已有标签，见 README。')

    stats = {'ok': 0, 'skip': 0, 'miss': 0, 'err': 0}
    done = 0
    for path in walk_audio(args.root):
        if args.limit and done >= args.limit:
            break
        info = read_tags(path)
        if info['genre'].strip() and not args.force:
            stats['skip'] += 1
            continue
        done += 1

        got = None
        for prov in providers:
            try:
                found, sc = prov.lookup(info['title'], first_artist(info['artist']))
            except FetchError as e:
                log('ERR %s  %s' % (prov.id, e))
                stats['err'] += 1
                continue
            if found and sc >= prov.threshold:
                got = (found, prov)
                break
            time.sleep(args.sleep)

        if not got:
            stats['miss'] += 1
            log('MISS %s - %s' % (info['artist'], info['title']))
            continue

        found, prov = got
        genre = str(found['vars'].get('genre')
                    or pluck(found['item'], prov.spec.get('genre_field'), '') or '').strip()
        if not genre:
            stats['miss'] += 1
            log('MISS(无流派字段) %s - %s' % (info['artist'], info['title']))
            continue

        log('%s %s - %s -> %s' % ('DRY' if args.dry_run else 'GENRE',
                                  info['artist'], info['title'], genre))
        if not args.dry_run:
            try:
                write_genre(path, genre)
            except Exception as e:
                log('ERR 写标签失败 %s  %s' % (path, e))
                stats['err'] += 1
                continue
        stats['ok'] += 1
        time.sleep(args.sleep)

    log('完成 %s' % stats)


# ------------------------------------------------------------------ 诊断
def cmd_providers(args, cfg):
    for prov in build_providers(cfg):
        log('%-16s kind=%-6s priority=%s  queries=%s'
            % (prov.id, prov.kind, prov.priority, prov.query_tpl))


def cmd_selftest(args, cfg):
    sample = cfg.get('selftest') or {'title': '晴天', 'artist': '周杰伦'}
    for prov in build_providers(cfg):
        log('[%s] kind=%s' % (prov.id, prov.kind))
        try:
            found, sc = prov.lookup(sample['title'], sample['artist'])
            if not found:
                log('  搜索无匹配')
                continue
            log('  匹配分数 %.2f' % sc)
            payload = prov.fetch(found, sample['title'], sample['artist'])
            if payload is None:
                log('  取内容失败')
            elif prov.kind == 'cover':
                log('  封面 %d KB' % (len(payload) // 1024))
            else:
                log('  歌词 %d 字' % len(payload))
        except FetchError as e:
            log('  网络失败：%s' % e)
        except Exception as e:
            log('  出错：%s' % e)
        time.sleep(args.sleep)


def cmd_init(args, cfg):
    target = args.out or os.path.join(
        APP_DIR if getattr(sys, 'frozen', False) else os.getcwd(), 'providers.local.json')
    if os.path.exists(target):
        log('已存在，未覆盖：%s' % target)
        return

    tpl = os.path.join(resource_dir(), 'providers.example.json')
    try:
        with open(tpl, encoding='utf-8') as f:
            content = f.read()
    except OSError:
        # 打包成单文件却没带模板时的兜底骨架
        import json
        content = json.dumps({
            '_readme': ['每个 provider 描述 search → resolve(可选) → download 一条链路。',
                        'kind 取 lyric / cover / genre；decoder 取 base64-lrc / text / binary。'],
            'version': 1,
            'defaults': {'sleep': 1.2, 'timeout': 15},
            'selftest': {'title': '晴天', 'artist': '周杰伦'},
            'providers': [],
        }, ensure_ascii=False, indent=2)

    with open(target, 'w', encoding='utf-8') as f:
        f.write(content)
    log('已生成配置模板：%s（把 URL 换成你自己的数据源）' % target)


def resource_dir():
    """随包资源所在目录：单文件打包后是临时解包目录，源码运行时是包目录。"""
    if getattr(sys, 'frozen', False):
        return getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


# ------------------------------------------------------------------ 参数
COMMANDS = {
    'lyrics': cmd_lyrics,
    'covers': cmd_covers,
    'tags': cmd_tags,
    'report': cmd_report,
    'playlist': cmd_playlist,
    'genre': cmd_genre,
    'providers': cmd_providers,
    'selftest': cmd_selftest,
    'init': cmd_init,
}


def build_parser():
    ap = argparse.ArgumentParser(
        prog='music_meta',
        description='曲库元数据补全引擎 v%s（数据源由配置提供）' % __version__)
    ap.add_argument('--config', help='数据源配置文件；缺省依次找 providers.local.json、'
                                     'providers.json、~/.config/music_meta/providers.json')
    ap.add_argument('--version', action='version', version=__version__)
    sub = ap.add_subparsers(dest='cmd', required=True)

    for name, help_text in (('lyrics', '补歌词'), ('covers', '补封面')):
        p = sub.add_parser(name, help=help_text)
        p.add_argument('--root', required=True, help='曲库根目录')
        p.add_argument('--sleep', type=float, default=None, help='请求间隔秒，缺省用配置里的 defaults.sleep')
        p.add_argument('--limit', type=int, default=0, help='只处理前 N 首')
        p.add_argument('--dry-run', action='store_true', help='只匹配不写文件')
        p.add_argument('--report', default='', help='未命中清单 CSV')
        p.add_argument('--force', action='store_true', help='已有内容也覆盖')
        p.add_argument('--min-score', type=float, default=None, help='覆盖配置里的分数阈值')

    p = sub.add_parser('tags', help='补标题/歌手/专辑')
    p.add_argument('--root', required=True)
    p.add_argument('--dry-run', action='store_true')

    p = sub.add_parser('report', help='曲库体检：歌词/封面覆盖率')
    p.add_argument('--root', required=True)

    p = sub.add_parser('playlist', help='按风格/语种/年代生成 m3u8 歌单')
    p.add_argument('--root', required=True)
    p.add_argument('--out', default='', help='歌单输出目录，缺省为 <root>/Playlists')
    p.add_argument('--min', type=int, default=0, help='少于 N 首的规则跳过')
    p.add_argument('--report', default='', help='未进入任何歌单的清单 CSV')
    p.add_argument('--artist-genre', default='', help='歌手风格表 CSV（歌手,风格）')
    p.add_argument('--dry-run', action='store_true')

    p = sub.add_parser('genre', help='补流派标签')
    p.add_argument('--root', required=True)
    p.add_argument('--sleep', type=float, default=None)
    p.add_argument('--limit', type=int, default=0)
    p.add_argument('--dry-run', action='store_true')
    p.add_argument('--force', action='store_true')

    sub.add_parser('providers', help='列出启用的数据源')

    p = sub.add_parser('selftest', help='用示例歌测各数据源是否可用')
    p.add_argument('--sleep', type=float, default=1.0)

    p = sub.add_parser('init', help='生成配置模板')
    p.add_argument('--out', default='')

    return ap


def main(argv=None):
    setup_console()
    args = build_parser().parse_args(argv)

    if args.cmd == 'init':
        return cmd_init(args, None)

    try:
        cfg, cfg_path = load_config(args.config)
        defaults = cfg.get('defaults') or {}
        if getattr(args, 'sleep', None) is None:
            args.sleep = defaults.get('sleep', 1.2)
        if os.environ.get('MUSIC_META_VERBOSE'):
            log('配置：%s' % cfg_path)
        COMMANDS[args.cmd](args, cfg)
    except ConfigError as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit('\n已中断')
    return 0


if __name__ == '__main__':
    main()
