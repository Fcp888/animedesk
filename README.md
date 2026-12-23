# AnimeDesk · 零服务器追番总控台

[![CI](https://github.com/Fcp888/animedesk/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Fcp888/animedesk/actions/workflows/ci.yml)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-0f766e)](#quick-start)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**零服务器 · 正版导航 · Bangumi / AniList 同步 · 本地片库整理 · mpv / 弹弹play 唤起 · 安全回收站**

纯本地运行的跨平台桌面追番总控台（Python 3.10+ 零运行时依赖后端 + React/Vite 本地界面）。**不内置任何盗版视频源、BT/磁链站或成人内容**，所有数据保存在用户本机 SQLite，无需自己买服务器。

[English](#english) · [快速开始](#quick-start) · [安全与合规边界](#boundary)

| 新番时间表与正版直达 · Schedule | 安全删除三选一确认页 · Safe Removal |
| --- | --- |
| ![AnimeDesk schedule](docs/schedule.png) | ![AnimeDesk safe delete dialog](docs/delete-modal.png) |

## 功能亮点

1. **新番时间表与正版直达**：直接拉取公开 [`bangumi-data`](https://github.com/bangumi-data/bangumi-data) JSON 并缓存至本机；**解析时显式剔除所有 `type: "resource"`（BT/下载站）**，仅保留 `onair` 正版播出链接与 Bangumi/AniList/MAL 资料 ID。首次离线时提供内置示例数据。
2. **Bangumi ↔ AniList 双向同步**：支持 **先预览差异、后写入云端**（`max_progress` / `local_wins` 策略），直接调用官方 Bangumi API v0 与 AniList GraphQL API。Token 存入系统钥匙串（Windows 凭据管理器 / macOS Keychain / Linux `secret-tool`），也可通过环境变量注入。
3. **本地片库只读扫描**：自动识别 `[字幕组] 番名 - 03v2 [1080p HEVC][CRC].mkv`、`S01E05`、`第04话`、`OVA/SP` 等常见命名，跳过 `._*` / `__MACOSX` / `.DS_Store` / `Thumbs.db` 及符号链接/重解析点，检测缺集与重复集数。
4. **安全唤起外部播放器**：一键 `shell=False` 唤起本机 `mpv`（支持自定义 **Anime4K GLSL** 着色器参数）或 `弹弹play`；外部链接严格限制 `http/https`。
5. **三选一安全删除确认页**：区分「仅移除本地 SQLite 索引（默认）」/「同步取消云端收藏（默认不勾，Bangumi 标为抛弃，AniList 删除条目）」/「将关联本地视频移入系统回收站（默认不勾，绝不静默永久删除）」。
6. **无密钥备份导入导出**：导出 JSON 备份永不包含 Token，导入支持先预览差异（`dry_run`）再确认写入。
7. **开箱引导状态条**：首屏直观展示新番表缓存、Bangumi/AniList 连接、本地片库与 `mpv`/`弹弹play` 探测状态，缺失项附带中文/英文配置指引并可一键跳转或刷新；错误提示给出下一步操作建议。

## 目录结构

```text
src/animedesk/
  cli.py              # 命令行入口（serve / scan / refresh-schedule / export / import）
  server.py           # 仅绑本机的 HTTP 服务、Host/CSRF 校验、CSP 安全头与静态包托管
  routes.py           # /api/* 路由处理函数
  storage.py          # SQLite WAL 存储与无密钥备份导入导出
  sources.py          # bangumi-data 拉取解析（显式剔除 resource/BT 站）
  sync.py             # Bangumi API v0 / AniList GraphQL 客户端与差异规划器
  secrets.py          # 跨平台系统钥匙串（Windows/macOS/Linux）
  filename_parser.py  # 只读字幕组文件名解析器
  scanner.py          # 只读片库扫描与缺集/重复检测
  player.py           # shell=False 安全唤起 mpv+Anime4K / 弹弹play 与 http(s) 外链
  trash.py            # 系统回收站（Windows/macOS/Linux）
  static/             # 前端构建产物（由 web/ npm run build 生成）
web/src/
  App.tsx             # 顶层页面壳与弹窗挂载
  useAnimeDesk.ts     # 状态与 API 动作 hook（刷新、同步、安全删除、备份预览）
  api.ts              # CSRF 请求封装与友好错误提示
  types.ts            # TypeScript 类型定义
  style.css           # 响应式样式（桌面 + 移动端无横向溢出）
  components/         # StatusStrip / ScheduleTab / TrackingTab / LibraryTab / SettingsTab / 三个弹窗
```

<a id="quick-start"></a>
## 快速开始

### 1. 安装并启动（Windows / macOS / Linux）

```bash
git clone https://github.com/Fcp888/animedesk.git
cd animedesk
pip install --no-deps .
animedesk serve
```

浏览器将自动打开 `http://127.0.0.1:<随机端口>/`（仅监听本机回环地址，带一次性 CSRF Token 与 `Host` 校验）。

> 如需重新构建前端静态包（仓库已包含构建后的 `src/animedesk/static/`）：
> ```bash
> cd web
> npm ci
> npm run build
> ```

### 2. CLI 常用命令

```bash
animedesk serve --port 8765 --no-browser   # 启动本地服务（不自动弹浏览器）
animedesk scan "D:\Anime" --json           # 只读扫描本地番剧目录并输出缺集/重复报告
animedesk refresh-schedule                 # 拉取并缓存最新 bangumi-data 正版新番表
animedesk export backup.json               # 导出不含 Token 的备份 JSON
animedesk import backup.json               # 预览导入差异（加 --apply 才会写入）
```

### 3. 环境变量（可选）

- `ANIMEDESK_HOME`：自定义本地数据目录（默认 `~/.animedesk`）
- `BANGUMI_ACCESS_TOKEN` / `ANILIST_ACCESS_TOKEN`：无头环境免钥匙串注入 API Token

<a id="boundary"></a>
## 安全与合规边界

- **零内置盗版/成人源**：只做官方 `onair` 链接跳转、公开元数据聚合与用户自有本地视频管理。
- **零服务器与隐私**：不上传本地文件列表、不收集遥测、不经任何中转服务器；备份文件绝不写入密钥。
- **本地安全**：HTTP 服务仅绑 `127.0.0.1`，所有写接口校验 `X-AnimeDesk-Token` 与 `Host`；播放器启动与回收站移动均校验目标文件位于已挂载片库根目录内且非符号链接/非重解析点。
- **回收站实现**：Windows 调 `SHFileOperationW(FOF_ALLOWUNDO)`，macOS 调 Finder `osascript`（`argv` 传参防注入），Linux 按 FreeDesktop Trash 规范写入 `files/` 与 `.trashinfo`。
- **Bangumi API 说明**：Bangumi v0 公开接口不支持硬删除收藏，勾选「同步取消云端收藏」时会将其标为 `dropped`（抛弃），AniList 会删除对应列表条目。

---

<a id="english"></a>
## English

**AnimeDesk** is a zero-server, cross-OS (Windows | macOS | Linux) local anime command center built with zero-dependency Python 3.10+ (`sqlite3`, stdlib HTTP server, OS keychain & Trash helpers) and a bundled React/Vite TypeScript UI.

- **Official schedule only**: fetches live [`bangumi-data`](https://github.com/bangumi-data/bangumi-data) JSON and explicitly **drops all `type: "resource"` (BT/magnet/download) entries**, keeping only official `onair` links and Bangumi/AniList/MAL metadata IDs.
- **Preview-first sync**: bidirectional Bangumi API v0 ↔ AniList GraphQL diff planner (`max_progress` or `local_wins`). Tokens stay in Windows Credential Manager, macOS Keychain, Linux `secret-tool`, or env vars — never in exported JSON backups.
- **Read-only local library scanner**: parses fansub filenames (`[Group] Title - 03v2 [1080p][CRC].mkv`, `S01E05`, `第04话`, `OVA/SP`), skips OS junk/symlinks/reparse points, and detects missing or duplicate episodes.
- **Safe external launcher**: spawns `mpv` (with optional Anime4K GLSL shaders) or `dandanplay` with `shell=False` and root-containment validation.
- **3-way safe removal dialog**: local list removal only (default), optional cloud removal (unchecked by default), and optional OS Trash move (unchecked by default; never silently deletes permanently).

```bash
pip install --no-deps .
animedesk serve
```

### Tests

```bash
# Backend (Windows PowerShell)
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v

# Frontend
cd web && npm ci && npm run typecheck && npm run build
```

[MIT](LICENSE) · Fcp888
