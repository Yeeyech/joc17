import json
import re
import os

# 锁定工作目录至当前脚本所在位置
os.chdir(os.path.dirname(os.path.abspath(__file__)))


def execute_item_extraction():
    html_file = '装备.html'
    json_file = '../items_db.json'

    try:
        with open(html_file, 'r', encoding='utf-8') as f:
            content = f.read()
    except FileNotFoundError:
        print(f"错误：未找到 {html_file}，请确保其与本脚本在同一目录下。")
        return

    # 以装备卡片的触发器为界，切分独立的 HTML 块
    blocks = content.split('data-slot="hover-card-trigger">')

    items_db = {}

    # blocks[0] 为头部无用代码，从 blocks[1] 开始遍历
    for block in blocks[1:]:
        # 提取当前块内的所有 img 标签特征
        imgs = re.findall(r'<img\s+alt="([^"]+)"[^>]*src="([^"]+)"', block)

        # 确保当前块至少包含1个成装+2个散件
        if len(imgs) >= 3:
            main_name = imgs[0][0]
            main_src = imgs[0][1]
            syn1_src = imgs[1][1]
            syn2_src = imgs[2][1]

            items_db[main_name] = {
                "icon": main_src,
                "recipe": [syn1_src, syn2_src]
            }

    # 写入 JSON 数据源
    with open(json_file, 'w', encoding='utf-8') as f:
        json.dump(items_db, f, ensure_ascii=False, indent=2)

    print(f"解析完成！成功提取并重组了 {len(items_db)} 件成装的图文与合成配方。")
    print(f"数据已落盘至: {json_file}")


if __name__ == "__main__":
    execute_item_extraction()