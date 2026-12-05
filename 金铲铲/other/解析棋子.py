import json
import re
import os

# 锁定工作目录
os.chdir(os.path.dirname(os.path.abspath(__file__)))


def execute_merge():
    html_file = '棋子.html'
    json_file = '../champions_db.json'

    # 1. 提取 HTML 数据
    with open(html_file, 'r', encoding='utf-8') as f:
        html_content = f.read()

    # 利用正则提取 alt="名称" 和 src="链接"
    pattern = r'<img\s+alt="([^"]+)"[^>]*src="([^"]+)"'
    matches = re.findall(pattern, html_content)

    # 构建 图像映射 字典
    image_map = {name: src for name, src in matches}
    print(f"从 HTML 共提取到 {len(image_map)} 个独立弈子图像数据。")

    # 2. 读取当前 JSON
    with open(json_file, 'r', encoding='utf-8') as f:
        db = json.load(f)

    # 3. 执行融合操作
    success_count = 0
    missed_names = []

    for name, attributes in db.items():
        if name in image_map:
            attributes['avatar'] = image_map[name]
            success_count += 1
        else:
            missed_names.append(name)

    # 4. 持久化写回
    with open(json_file, 'w', encoding='utf-8') as f:
        json.dump(db, f, ensure_ascii=False, indent=2)

    # 输出执行反馈
    print(f"融合完成！成功注入图片属性: {success_count} 个。")
    if missed_names:
        print("以下 JSON 弈子未能从 HTML 找到对应图片（存在命名差异或数据缺失）：")
        print(", ".join(missed_names))


if __name__ == "__main__":
    execute_merge()