# 变更记录

## 3.1.0

- 源码重构为 `musicmeta/` 包：`cli` / `providers` / `scoring` / `netio` / `audio` / `writer` / `playlist` / `text`，入口 `music_meta.py` 保持原用法。
- 新增 98 条单元测试（stdlib `unittest`，本地 HTTP 打桩，不联网、不需要音频文件）。
- 新增 `pyproject.toml`，`pip install -e .` 后可用 `music-meta` 命令。
- `lyrics` / `covers` 合并为同一套流程，减少重复。
- 修复：`init` 在打包版里找不到模板时改用内置骨架，不再静默失败。

## 3.0.0

- 新增 `playlist`：按风格 / 语种 / 年代 / 关键词生成 `.m3u8`，支持相对路径、`--min` 最小首数、未归类清单导出。
- 新增 `genre`：用 `kind: genre` 的数据源补写流派标签。
- 新增歌手风格表 `artists.csv`（`歌手,风格`），补标签流派覆盖率不足；支持按 `feat` / `&` / `/` 拆主唱名二级匹配。
- 修正：年份区间判定改为「年份缺失不纳入」，此前会因缺失而误判为命中。

## 2.0.0

- 数据源改为纯配置驱动：`search → resolve → download`，仓库不含任何站点地址。
- 支持 `base64-lrc` / `text` / `binary` 三种 decoder，`carry` 支持正则改写。
- 新增 `report` 覆盖率统计、`selftest` 连通性自检、`init` 模板生成。
- 提供 macOS / Windows / Linux 三平台单文件绿色版。

## 1.0.0

- 首个可用版本：`lyrics` / `covers` / `tags` 三个命令。
