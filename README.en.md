# PIVOT (弈枢)

> A local-first team-composition planner for *金铲铲之战* (TFT), built on the open-source
> `wubenmao9-oss/joc17` project. Data version: **S20 / 19.19.1**.

#### What it does

- **定阵推荐 / Comp recommendations** — 28 tier-ranked meta comps, filtered by owned hexes,
  items and core units. Every result includes a 4×7 board layout, item-usage advice
  (`have / swap / alt / need`) and trait reward ladders.
- **开始游戏 / Arcade wizard** — a four-step flow: hexes → items → core units → final board.
  Hexes are grouped A–Z by pinyin initial and searchable by a single letter, full pinyin or name.
- **过渡推演 / Transition planning** — heuristic mid-game boards plus a five-stage pacing timeline.
- **推演实验室 / Lab** — compare saved plans, read the data health report, calculate the next
  trait reward threshold and inspect the official-data diff.
- **阵容录入 / Comp editor** — write new comps locally (read-only on the public web build).

#### Architecture

Two Python entry points share the same engine and permission boundary:

| Entry | Bind | Notes |
| --- | --- | --- |
| `金铲铲/builder.py` | `127.0.0.1:8002` | Desktop build (`pywebview`); user comps are written to `USER_DIR/meta_comps.json` |
| `web/server.py` | `0.0.0.0:$PORT` | Web build; `/api/add_comp` returns 403 unless `JOC17_ALLOW_EDIT=1` |

Both use a strict static whitelist (six HTML pages), a POST whitelist, a 1 MB body limit and
a "gap > 4" guard for transition inference. New read-only GET endpoints (`/api/health`,
`/api/trait_rewards`, `/api/season_diff`) do not add any write capability.

#### Run locally

```bash
# Desktop
python 金铲铲/builder.py --headless

# Web
python build_web.py
cd web && PORT=8012 python server.py

# Data checks
python 金铲铲/validate.py
python 金铲铲/update_season.py --version 19.19.1-S20          # diff only
python 金铲铲/update_season.py --version 19.19.1-S20 --apply  # rebuild + self-check
```

#### Accessibility and responsive design

All six pages share keyboard `:focus-visible` rings, a 12px minimum font size, 32×32 minimum
tap targets, AA-checked contrast in both light and dark themes, labels on every input,
`aria-live` result regions and `prefers-reduced-motion` support. Verified across 16 viewport
widths (320–2560px) with zero horizontal overflow.

#### Data caveats

- Five True Damage reward tiers (400 / 500 / 600 / 800 / 1000) are absent from the source image
  and explicitly marked as missing; nothing is invented.
- Nine legacy hex names from older sets are kept verbatim and excluded from matching.
- Three naming differences against the official dataset are reported in `season_diff.json`.
- `meta_comps.json` gameplay notes are human-written and never auto-overwritten.

For the full Chinese documentation, see [README.md](./README.md).

## License

This project is open source under the **MIT License**. The project's own code, curated JSON data, documentation and design files may be used, copied, modified, merged, published, distributed, sublicensed and sold, provided the copyright and permission notices are retained. See [`LICENSE`](./LICENSE).

Game assets (champion avatars and item icons from Tencent's official CDN) and Google Fonts are referenced by URL only, are not redistributed in this repository, and remain the property of their respective owners. See [`NOTICE.md`](./NOTICE.md).

Issues and pull requests are welcome. Read [`CONTRIBUTING.md`](./CONTRIBUTING.md) first and keep `_final_check.py` at 0 failures.

