# 参与贡献 / Contributing

欢迎提交问题、建议与代码。保持简洁、可复算、不改动 frozen scope。
Issues, suggestions and pull requests are welcome. Keep changes small, verifiable and within the frozen scope.

| 步骤 / Step | 中文 | English |
| --- | --- | --- |
| 1 | 先开 Issue 说明问题或方案；数据类改动请附来源链接。 | Open an issue describing the problem or proposal; include sources for data changes. |
| 2 | Fork 后基于 `master` 建分支；提交信息用一句话说清改动。 | Fork, branch from `master`, and write a one-line commit message. |
| 3 | 改完跑 `python _final_check.py`，需保持 0 失败。 | Run `python _final_check.py`; it must report 0 failures. |
| 4 | 若改了 `金铲铲/` 源文件，执行 `python build_web.py` 同步 `web/`。 | If you edit files under `金铲铲/`, run `python build_web.py` to sync `web/`. |
| 5 | 提交 PR，说明验证命令与结果。 | Open a PR and list the verification commands and their results. |

范围边界 / Scope boundaries: 28 套 `gameplay` 原文、推荐与过渡算法口径、静态 6 页白名单、POST 白名单、缺口 > 4 拒绝、网页版 `add_comp` 403 均保持不变；
The 28 original gameplay texts, recommendation and transition algorithms, the 6-page allowlist, POST allowlist, gap > 4 rejection and the web `add_comp` 403 guard are frozen.
如需改动，先在 Issue 中讨论。Discuss first in an issue before changing any of them.

提交即表示你同意：你的贡献以 MIT 许可证发布，且不包含无授权的游戏素材。
By contributing, you agree that your contribution is released under the MIT License and contains no unlicensed game assets.
