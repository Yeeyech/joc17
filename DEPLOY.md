# 弈枢 PIVOT · 网页版部署与访问说明 / Web Deployment & Access Guide

## 1. 这是什么 / What this is

面向《金铲铲之战》S20 / 19.19.1 的阵容推演工具网页版。纯静态 HTML + Python 标准库 HTTP 服务，无数据库、无构建步骤。
A comp-planning tool for TFT S20 / 19.19.1. Static HTML plus a Python standard-library HTTP server — no database, no build step.

## 2. 页面结构 / Page structure

| 页面 / Page | 文件 / File | 作用 / Purpose |
| --- | --- | --- |
| 首页 / Home | `index.html` | 导航入口、数据概览 / Navigation hub and data overview |
| 开始游戏 / Play | `play.html` | 四步向导，生成候选方案 / Four-step wizard producing comp suggestions |
| 定阵推荐 / Recommend | `recommend.html` | 按海克斯、装备、弈子筛选阵容 / Filter comps by hexes, items and champions |
| 过渡推演 / Transition | `transition.html` | 补牌组合与阶段时间轴 / Transition combinations and stage timeline |
| 阵容录入 / Builder | `builder.html` | 网页端只读提示 / Read-only notice on the web build |
| 实验室 / Lab | `lab.html` | 自检、赛季差异、指标 / Health check, season diff, metrics |

## 3. 运行配置 / Runtime configuration

```
# 平台侧 / Platform settings
language  : python
startCmd  : python3 server.py
port      : 8002
directory : 本目录 / this directory
```

`server.py` 监听 `0.0.0.0` 并读取 `PORT` 环境变量，适配反向代理。
`server.py` binds `0.0.0.0` and reads the `PORT` environment variable for reverse-proxy deployment.

公开链接默认只读：`JOC17_ALLOW_EDIT` 未设为 `1` 时，`/api/add_comp` 返回 403。
The public link is read-only by default: `/api/add_comp` returns 403 unless `JOC17_ALLOW_EDIT=1`.

## 4. 本地验证 / Local verification

```bash
python3 server.py
# 浏览器打开 / open in browser: http://127.0.0.1:8002/
```

接口自检 / API smoke checks:

```
GET  /api/config        -> 数据规模、自检结果、editable=false
GET  /api/champions     -> 93 个弈子 / 93 champions
GET  /api/hexes         -> 335 个海克斯 / 335 hexes
GET  /api/comps         -> 28 套阵容 / 28 comps
GET  /api/health        -> 0 errors / 0 warnings
POST /api/recommend     -> {"owned_units":[], "hextechs":"", "target_pop":8}
POST /api/transition    -> {"owned_units":["金克丝"], "target_pop":6}
POST /api/add_comp      -> 403（只读边界 / read-only guard）
```

## 5. 访问说明 / Access notes

- 六个页面共用同一套米白纸张 + 荧光绿视觉语言；「开始游戏」是街机式深色模式，属刻意设计。
  All six pages share the cream-paper and lime visual language; the arcade-dark Play page is intentional.
- 弈子头像来自腾讯官方 CDN，需要联网加载；离线时文字信息仍可用。
  Champion avatars load from Tencent's official CDN; text data still works offline.
- 运营文案（阵容思路、阶段节奏、评分权重）为人工经验值，非官方数值；详见 `/api/season_diff`。
  Operational text and scoring weights are heuristic, not official values; see `/api/season_diff`.

## 6. 数据来源 / Data provenance

弈子费用、羁绊、头像对齐官方 19.19.1；阵容文案、海克斯分类与评分权重为人工整理，差异清单见 `season_diff.json`。
Champion cost, traits and avatars align with official 19.19.1; comp texts, hex categories and weights are curated, with differences listed in `season_diff.json`.
