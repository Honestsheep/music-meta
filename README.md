# music-meta

一个**离线跑、零依赖**的本地音乐库元数据整理工具：给音频文件补歌词、补封面、补基础标签，并统计覆盖率。

只用标准库（`urllib` + `json`）+ `mutagen` 读写标签。源码按职责拆成几个小模块，入口 `music_meta.py` 保持单文件脚本的用法，也能一键打包成三平台绿色可执行程序。

> **本仓库不包含任何第三方音乐平台接口地址。** 所有联网数据源都由使用者在本地配置文件里自行填写（见「数据源配置」）。仓库里的 `providers.example.json` 只是占位模板。

---

## 功能

| 命令 | 作用 |
| --- | --- |
| `lyrics` | 按文件名/标签识别歌曲，下载歌词，写成同名 `.lrc` 并写入音频标签 |
| `covers` | 下载专辑封面，嵌入 MP3(APIC)/FLAC(Picture)，或落成 `cover.jpg` |
| `tags` | 从文件名解析 `歌手 / [年份] 专辑 / 曲目` 结构，补写缺失的基础标签 |
| `report` | 统计歌词覆盖率、封面覆盖率、扩展名分布，输出 CSV 清单 |
| `playlist` | 按规则在本地生成 `.m3u8` 歌单（语种 / 流派 / 年代 / 歌手 / 目录），不联网 |
| `genre` | 用 `kind: genre` 的数据源补写流派标签（可选，需自己配置源） |
| `providers` | 列出当前已启用的数据源（用于确认配置生效） |
| `selftest` | 用一首示例歌（默认「晴天 / 周杰伦」）逐个测试数据源连通性 |
| `init` | 生成一份 `providers.json` 配置骨架 |

通用参数：`--root` 目录、`--dry-run` 只匹配不写盘、`--limit N` 限量、`--workers` 并发数（默认很低）、`--sleep` 请求间隔（默认 1.2s）。

设计上刻意**限速低并发**：这类公开接口对高频请求很敏感，慢一点但数据不丢，比被限流更划算。

---

## 项目结构

```
music_meta.py            入口（约 20 行）：调用 musicmeta.cli.main，老命令用法不变
musicmeta/
  cli.py                 参数解析与子命令编排，不直接读文件、不直接发请求
  providers.py           配置文件驱动的数据源：search → resolve → download
  scoring.py             候选打分（纯函数）
  netio.py               HTTP、模板替换、LRC/二维码内容解码
  audio.py               目录遍历与标签读取（读不出就退化成文件名推断）
  writer.py              写歌词/封面/标签/m3u8/CSV，所有写操作集中在这里
  playlist.py            歌单规则判定与歌手风格表
  text.py                归一化、歌手拆分、取值、语种判定（纯函数）
  log.py                 控制台编码与输出
tests/                   单元测试（stdlib unittest，不依赖网络与真实音频）
providers.example.json   数据源配置模板（占位，无真实地址）
artists.example.csv       歌手风格表示例
```

分层原则很简单：**纯函数放 `text` / `scoring` / `playlist`，碰文件的放 `audio` / `writer`，碰网络的放 `netio` / `providers`，`cli` 只做编排。** 这样每一层都能单独测，改一处不会牵动别处。

---

## 快速开始

```bash
# 1. 装依赖
pip install mutagen

# 2. 生成配置骨架
python3 music_meta.py init            # 得到 providers.json

# 3. 按下面「数据源配置」填好自己的源，然后验证
python3 music_meta.py providers
python3 music_meta.py selftest

# 4. 统计现状 → 补歌词 → 补封面
python3 music_meta.py report  --root /path/to/Music
python3 music_meta.py lyrics  --root /path/to/Music --dry-run
python3 music_meta.py lyrics  --root /path/to/Music
python3 music_meta.py covers  --root /path/to/Music
```

配置查找顺序：`--config 指定` → 环境变量 `MUSIC_META_CONFIG` → 当前目录 `providers.local.json` → 当前目录 `providers.json` → `~/.config/music_meta/providers.json`。

---

## 数据源配置

一个 `provider` 描述一条完整链路：**search（拿候选列表）→ resolve（可选，用候选项换一次凭据）→ download（取内容）**。工具只负责按配置拼接请求、解析 JSON、给候选打分、把结果落盘，不内置任何站点知识。

```json
{
  "id": "my-lyric-source",
  "kind": "lyric",
  "enabled": true,
  "priority": 1,
  "query": "{title} {artist}",
  "search": {
    "url": "https://example.com/search?keyword={query}",
    "items": "data.list",
    "title": "name",
    "artist": "singer",
    "strip_artist_suffix": false,
    "carry": { "song_id": "id" }
  },
  "resolve": {
    "url": "https://example.com/detail?id={song_id}",
    "items": "candidates",
    "carry": { "token": "accesskey" }
  },
  "download": {
    "url": "https://example.com/lrc?id={song_id}&token={token}",
    "field": "content",
    "decoder": "base64-lrc"
  },
  "score": { "title_min": 0.62, "artist_bonus": 0.2, "threshold": 1.0 }
}
```

字段说明：

- `kind`：`lyric` 或 `cover`。
- `query`：搜索词模板，`{title}` `{artist}` 原样填入。
- `items` / `title` / `artist`：候选列表的 JSON 路径与字段名，点号分隔，`0` 表示取数组首项。
- `strip_artist_suffix`：候选标题形如「歌名 - 歌手」时，先切掉后半段再比对。
- `carry`：把候选里的字段带到下一步。值可以是字段路径，也可以是 `{"path": "...", "regex": "...", "repl": "..."}` 做一次正则改写。
- `decoder`：`base64-lrc`（base64 里装 lrc）、`text`（纯文本）、`binary`（图片）。
- 占位符自动 URL 编码；键名加 `_raw` 后缀（如 `{cover_raw}`）表示原样填入，用于整段 URL 已是完整链接的情况。
- `score`：标题相似度阈值 + 歌手命中加分；低于 `threshold` 视为不匹配，宁缺勿滥。

`priority` 小的先试，失败或未达阈值自动降级到下一个源。

### 为什么这么设计

把「站点接口」抽成配置而不是代码，带来三个结果：

1. 仓库干净——不含任何第三方地址，也不随上游接口变动而失效；
2. 换源不用改代码，改 JSON 即可；多个源可分级兜底；
3. 责任边界清楚——工具本身只是「按配置发 HTTP 请求 + 写标签」，接口的可用性、合法性由使用者自行判断。

这与 GitHub 上几个同类项目的做法一致，见下节。

---

## 生成歌单

`playlist` 完全离线，只读标签与文件名，不联网、不需要任何数据源。规则写在配置的 `playlists` 段：

```json
"playlists": {
  "out_dir": "Playlists",
  "artist_genre_file": "artists.csv",
  "min_count": 5,
  "relative": true,
  "lists": [
    { "name": "华语", "match": { "lang": "zh" }, "sort": "artist" },
    { "name": "欧美", "match": { "lang": "non-zh" }, "sort": "artist" },
    { "name": "民谣", "match": { "genre_any": ["folk", "民谣", "乡村"] }, "sort": "artist" },
    { "name": "流行", "match": { "genre_any": ["pop", "流行"] }, "sort": "artist" },
    { "name": "欧美流行", "match": { "lang": "non-zh", "genre_any": ["pop"] }, "sort": "artist" },
    { "name": "经典老歌", "match": { "lang": "zh", "year_max": 1999 }, "sort": "year" }
  ]
}
```

```bash
./music_meta playlist --root "/你的/音乐" --report 未分类.csv
./music_meta playlist --root "/你的/音乐" --dry-run        # 只看数量
./music_meta playlist --root "/你的/音乐" --min 10         # 少于 10 首的规则跳过
```

**判定方式**：字段内是 OR，字段之间是 AND，空列表表示不限制。

| 字段 | 含义 |
| --- | --- |
| `lang` | `zh` / `non-zh` / `any`，按标题与歌手里有没有汉字判断 |
| `genre_any` | 流派包含任一关键词即命中（不区分大小写，子串匹配） |
| `artist_any` / `album_any` / `title_any` / `path_any` | 对应字段包含任一关键词 |
| `year_min` / `year_max` | 年份区间；**年份标签缺失的曲目不会被纳入**，宁可漏不猜 |
| `genre_missing` | `true` 表示只要流派为空的，用作兜底规则的补充 |
| `exclude_*_any` | 命中任一关键词即排除 |
| `sort` | `artist` / `album` / `title` / `year`；`limit` 截断条数 |

输出是标准 `.m3u8`：带 `#EXTINF` 时长与「歌手 - 歌名」，路径默认相对歌单所在目录，编码为 UTF-8 带 BOM（Windows 播放器才不会把中文读成乱码）。

### 流派从哪来

这是这套功能能不能用起来的关键。实测一个 5919 首的库：**有流派标签的只有 211 首（3.6%）**，有年份的 528 首（8.9%）。也就是说只靠 `genre` 标签，风格类歌单基本是空的。

两条补充路径：

1. **`genre` 命令**：配置一个 `kind: genre` 的数据源，把流派写回标签，之后所有工具（包括播放器）都能用。
2. **歌手风格表**：`artist_genre_file` 指向一个 CSV，两列 `歌手,风格`（多条用 `;` 分隔），例如：

```csv
歌手,风格
周杰伦,流行;华语流行
赵雷,民谣
Bob Dylan,民谣;folk
```

规则里的 `genre_any` 会同时匹配「标签流派」和「歌手风格表」，两者取并集。仓库附了一份 `artists.example.csv`（63 位常见歌手）作为起点，**它不是权威分类，请按自己的判断增删**——同一个库加进去之后，民谣从 9 首变成 180 首、流行从 114 首变成 790 首，就是这个文件的效果。

语种维度不依赖任何标签，开箱可用；它按「有没有汉字」判断，所以日文、韩文会被归到「欧美」那一侧，需要时自己加一条 `path_any` 规则细分。

## 与 GitHub 同类项目的对比

调研过的项目与它们的关键取舍：

| 项目 | 形态 | 数据源怎么处理 | 可借鉴的点 |
| --- | --- | --- | --- |
| [Lyrico](https://github.com/Replica0110/Lyrico) | Android 应用，Kotlin，Apache-2.0 | 联网部分**全部是外部 JS 插件**（quickjs-ng 运行时），插件声明 4 类能力：搜歌信息 / 取歌词 / 取封面 / 声明配置项；README 明确「插件集不是应用的责任」 | 宿主只做流程与落盘，插件只产数据；配置项由插件自己声明 |
| [music-tag-web](https://github.com/xhongc/music-tag-web) | 自托管 Web，Python | 内置多在线源，批量自动打标 + 封面嵌入 + Subsonic | 批量任务与进度可见性 |
| [music-tagger](https://github.com/fanszoro/music-tagger) | 自托管，Docker | 多源刮削，**多源冲突并排对比逐字段选择**，日志/缓存可追溯 | 冲突可视化比自动猜更可靠 |
| [One Tagger](https://github.com/OneTagger/onetagger) | Rust + Vue 跨平台 | 多源（Beatport/Discogs/MusicBrainz 等） | 跨平台单文件分发 |
| [MusicBrainz Picard](https://picard.musicbrainz.org/) | 桌面，GPL-2.0 | 基于**开放数据库** + AcoustID 声纹识别，插件可扩展 | 开放数据源比私有接口更可持续 |

本项目的位置：比 Lyrico 更轻（JSON 配置而非 JS 插件运行时，换来单文件零依赖、三平台打包容易），比 music-tag-web 更专注于「补齐 + 覆盖率核算」而不是曲库平台。**多源冲突对比**与**声纹兜底**是后续可以借鉴的方向。

---

## 免责声明与合规

使用前请明确：

1. **接口合规**：本项目不含任何接口地址，也不提供获取途径。你填入的数据源是否允许被程序化访问，取决于该站点的服务条款与你所在地区的法律，请自行判断并承担后果。若站点条款禁止自动化访问，请不要配置它。
2. **内容版权**：歌词与封面通常受著作权保护。下载仅建议用于**你已合法拥有的本地曲库**的元数据补全与个人整理，不要用于再分发、公开传播或商业用途。
3. **不提供音源**：本工具不搜索、不下载任何音频文件，只处理你已有的文件。
4. **风险提示**：此类工具在 GitHub 上有过因上游投诉被下架的案例（如 youtube-dl）。本项目通过「不含地址 + 配置外置 + 明确免责」降低这一风险，但不构成任何保证。请自行备份曲库后再批量写标签——写标签会修改原文件。

若你是版权方或平台方并认为本项目不当，请开 issue 联系。

---

## 许可证

MIT，见 [LICENSE](LICENSE)。

---

## 开发

```bash
pip install mutagen
python3 -m unittest discover -s tests        # 98 条测试，约 0.6 秒，不联网
python3 music_meta.py --help
```

测试用本地 `http.server` 打桩模拟数据源，覆盖 search → resolve → download 全链路、打分、规则判定、m3u8 编码、标签读取退化等；不需要真实音频文件，也不需要任何外部站点。

装成命令（可选）：

```bash
pip install -e .
music-meta playlist --root /path/to/Music --dry-run
```

打三平台单文件：

```bash
pyinstaller --onefile --name music_meta \
  --add-data "providers.example.json:." \
  --add-data "artists.example.csv:." music_meta.py
```

Windows 上 `--add-data` 的分隔符是 `;` 而不是 `:`。

---

## 贡献

欢迎提交：

- 新的 **decoder**（如 gzip/加密容器等通用解码方式）；
- 更稳的**打分函数**（当前是中文字符级相似度 + 歌手命中加分）；
- 通用能力：多源冲突对比、失败重试与断点续跑、CSV 导出格式。

**请不要**在 PR / issue 里贴真实第三方接口地址或抓取到的歌词、封面文件。需要讨论具体源，请描述「结构」而非「地址」。

## 已知限制

- 只处理文件名/标签能识别的歌；改名混乱的库先跑 `tags`。
- MP3 保持原格式，不转码。
- 中文标题匹配为主，其他语言效果取决于源。
- 封面命中依赖源有专辑图；没有就留 `cover.jpg` 缺失，工具会输出未命中清单。
