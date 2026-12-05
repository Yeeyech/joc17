# -*- coding: utf-8 -*-
"""把桌面版工程装配成可部署的网页版目录（web/）。

桌面版不动：仍然只绑定 127.0.0.1，权限边界与写接口保持原样。
网页版是独立拷贝，只读展示 + 推演，写入接口默认关闭。

用法：
    python build_web.py
"""

import io
import os
import shutil

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '金铲铲')
DST = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'web')

COPY_FILES = [
    'index.html', 'play.html', 'recommend.html', 'transition.html', 'builder.html', 'lab.html',
    'engine.py', 'scoring.py', 'validate.py', 'items_advice.py',
    'champions_db.json', 'traits_db.json', 'items_db.json', 'meta_comps.json',
    'hexes_db.json', 'equips_db.json', 'trait_rewards.json', 'season_diff.json',
    'scoring.json', 'hex_categories.json',
    'ops_pacing.json', 'ops_metrics.json', 'ops_cadence.json',
]

ANALYTICS_TAG = ('    <script async '
                 'src="https://cdn.jsdelivr.net/npm/@tencent-ai/workbuddy-analytics@latest/lib/analytics.global.js">'
                 '</script>\n')

# 网页版标识：桌面版保持 LOCAL / 8002，网页版统一显示为只读在线版
WEB_LABEL_REPLACEMENTS = [
    ('LOCAL / 8002', 'WEB / READ ONLY'),
    ('PIVOT ARCADE · S20 · LOCAL', 'PIVOT ARCADE · S20 · WEB'),
]


def main():
    os.makedirs(DST, exist_ok=True)
    copied = []
    for name in COPY_FILES:
        src = os.path.join(SRC, name)
        if not os.path.exists(src):
            print(f'跳过（不存在）: {name}')
            continue
        shutil.copy2(src, os.path.join(DST, name))
        copied.append(name)

    # 网页版 6 页统一注入访问统计（桌面版保持干净，不联网上报）
    injected = []
    for page in [f for f in COPY_FILES if f.endswith('.html')]:
        page_path = os.path.join(DST, page)
        if not os.path.exists(page_path):
            continue
        with io.open(page_path, encoding='utf-8') as f:
            html = f.read()
        for old, new in WEB_LABEL_REPLACEMENTS:
            html = html.replace(old, new)
        with io.open(page_path, 'w', encoding='utf-8') as f:
            f.write(html)
        if 'workbuddy-analytics' not in html:
            html = html.replace('</head>', ANALYTICS_TAG + '</head>', 1)
            with io.open(page_path, 'w', encoding='utf-8') as f:
                f.write(html)
            injected.append(page)
    print('已注入访问统计标签（仅网页版）：' + (', '.join(injected) or '无需注入'))

    print(f'装配完成 → {DST}')
    print(f'共 {len(copied)} 个文件：{", ".join(copied)}')


if __name__ == '__main__':
    main()
