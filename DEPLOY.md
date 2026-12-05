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

六页共用同一顶栏与同一套视觉变量；「开始游戏」为街机式深色模式，属刻意设计。
All six pages share one top bar and one visual token set; the arcade-dark Play page is intentional.

## 3. 运行配置 / Runtime configuration

```
# 平台侧 / Platform settings
language  : python
startCmd  : python server.py
installCmd: (空 / empty)
directory : web/
port      : 由平台注入 PORT 环境变量 / injected by the platform as PORT
```

`server.py` 监听 `0.0.0.0` 并读取 `PORT` 环境变量，适配反向代理；静态页与接口都走同一端口。
`server.py` binds `0.0.0.0` and reads the `PORT` environment variable; pages and APIs share that single port.

公开链接默认只读：`JOC17_ALLOW_EDIT` 未设为 `1` 时，`/api/add_comp` 返回 403；静态白名单只放行六个页面，源码与数据库不经 HTTP 直取。
The public link is read-only by default: `/api/add_comp` returns 403 unless `JOC17_ALLOW_EDIT=1`, and only the six allowlisted pages are served — source files and JSON databases are never exposed over HTTP.

## 4. 本地验证 / Local verification

```bash
cd web
python server.py            # 默认 8002 / default port 8002
PORT=8013 python server.py  # 指定端口 / custom port
# 浏览器打开 / open in browser: http://127.0.0.1:8013/
```

接口自检 / API smoke checks:

```
GET  /api/config          -> 数据规模、自检结果、editable=false
GET  /api/hexes           -> 335 个海克斯 + 六类分类 / 335 hexes + six categories
GET  /api/comps           -> 28 套阵容 / 28 comps
GET  /api/trait_rewards   -> 羁绊层数奖励 / trait reward ladders
GET  /api/health          -> 0 errors / 0 warnings
GET  /api/season_diff     -> 官方差异清单 / official data diff
POST /api/recommend       -> {"owned_units":[], "hextechs":"", "target_pop":8}
POST /api/transition     -> {"owned_units":["金克丝"], "target_pop":6}
POST /api/add_comp        -> 403（只读边界 / read-only guard）
```

回归脚本 / Regression scripts: `_final_check.py`（交付前完整性）、`_verify_all.py`（六页 + 向导全链路）、`_verify_rewards.py`（奖励表双端渲染 + 六页结构 + 接口 + 截图）。

## 5. 访问说明 / Access notes

**分享链接 / Share link**：见第 7 节 / see section 7.

- 首次访问必须带 `?sharecode=...`：网关会种下会话 Cookie（`__wb_rsc`），之后同一浏览器可直接打开六个页面与接口。
  First visit must carry `?sharecode=...`; the gateway sets a session cookie (`__wb_rsc`) so the six pages and APIs then open directly in that browser.
- 不带 sharecode 直接访问 `/` 或子页面会返回 403，这是分享链接的正常保护，不是服务故障。
  Opening `/` or a sub-page without the sharecode returns 403 by design — share-link protection, not an outage.
- 六个页面共用同一套米白纸张 + 荧光绿视觉语言；选中态统一为 `--lime`，深浅主题均有对比度保障。
  All six pages share the cream-paper and lime language; selected states use one `--lime` token, with contrast checked in both themes.
- 弈子头像来自腾讯官方 CDN，需要联网加载；离线时文字信息仍可用。
  Champion avatars load from Tencent's official CDN; text data still works offline.
- 运营文案（阵容思路、阶段节奏、评分权重）为人工经验值，非官方数值；详见 `/api/season_diff`。
  Operational text and scoring weights are heuristic, not official values; see `/api/season_diff`.
- 网页版只读；新增或修改阵容请在本机桌面版操作。
  The web build is read-only; add or edit comps in the local desktop build.

## 6. 数据来源 / Data provenance

弈子费用、羁绊、头像对齐官方 19.19.1；阵容文案、海克斯分类与评分权重为人工整理，差异清单见 `season_diff.json`。
Champion cost, traits and avatars align with official 19.19.1; comp texts, hex categories and weights are curated, with differences listed in `season_diff.json`.

真实伤害 400 / 500 / 600 / 800 / 1000 层奖励于 2026-12-06 依公开奖励表交叉核对补齐；来源与源间分歧记录在 `trait_rewards.json` 的 `sources` / `conflicts`，未静默抹平。
The 400 / 500 / 600 / 800 / 1000 True Damage tiers were filled on 2026-12-06 from public loot tables; sources and conflicts are recorded in `trait_rewards.json` rather than silently reconciled.

## 7. 线上发布与验证 / Live release & verification

**分享链接 / Share link**

https://joc17-comp-advisor.app.workbuddy.host/?sharecode=NNJ4TIYBWG

**代码仓库 / Repository**

https://github.com/Yeeyech/joc17 （`master` · `80438aa`）

**本次上线验证 / Verification of this release (2026-12-06)**

| 检查 / Check | 结果 / Result |
| --- | --- |
| 交付前完整性检查 / Pre-flight check | 131 PASS / 0 FAIL |
| 桌面 8002 + 网页 8013 双端奖励回归 / Dual-end reward regression | 0 FAIL / PASS |
| 六页 HTTP + 六个接口（带会话）/ Six pages & six APIs | 全部 200 / all 200 |
| 线上浏览器渲染与交互 / Live browser render & interaction | 8 PASS / 0 FAIL |
| 移动端 390px 横向溢出 / Mobile horizontal overflow | 0 |
| 真实伤害奖励 / True Damage tiers | 12 档 / 12 tiers，`missing=[]`，5 条源间分歧留档 / 5 conflicts recorded |
| 只读边界 / Read-only guard | `POST /api/add_comp` -> 403 |

线上应用可在 **设置—数据管理—应用** 中管理（发布 / 下线 / 删除）。
Manage the live app under **Settings - Data Management - Published Apps** (publish / unpublish / delete).
