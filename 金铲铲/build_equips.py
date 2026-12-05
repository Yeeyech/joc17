# -*- coding: utf-8 -*-
"""从官方 equip.js 生成 equips_db.json。

用途：给推荐页提供「我有什么装备 → 这套阵容怎么调」的判定依据。
数据全部来自官方，不手写装备属性；只做属性到类别的归类（规则见 STAT_MAP）。
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, '_official', 'equip.js')
OUT = os.path.join(HERE, 'equips_db.json')

# basicDesc 的属性片段 → (键, 中文, 单位, 归类)
STAT_MAP = [
    ('物理加成', 'ad', '物理加成', '', 'carry'),
    ('法术加成', 'ap', '法术加成', '', 'carry'),
    ('攻击速度', 'as', '攻击速度', '%', 'carry'),
    ('暴击率', 'crit', '暴击率', '%', 'carry'),
    ('全能吸血', 'vamp', '全能吸血', '%', 'carry'),
    ('生命上限', 'hp', '生命上限', '', 'tank'),
    ('护甲', 'armor', '护甲', '', 'tank'),
    ('魔法抗性', 'mr', '魔抗', '', 'tank'),
    ('法力回复', 'mana', '法力回复', '', 'mana'),
    ('伤害增幅', 'amp', '伤害增幅', '%', 'carry'),
    ('法术抗性', 'mr', '魔抗', '', 'tank'),
]

_STAT_RE = re.compile(r'([+\-])(\d+(?:\.\d+)?)(%?)\s*([^\s+]+)')


def parse_stats(basic_desc):
    """把 ' +35物理加成 +35%暴击率' 解析成 [{key,label,value,unit}]。"""
    out = []
    for m in _STAT_RE.finditer(basic_desc or ''):
        sign, num, pct, raw = m.groups()
        label = raw.strip()
        key = unit = cls = None
        for kw, k, cn, u, c in STAT_MAP:
            if kw in label:
                key, label_cn, unit, cls = k, cn, u, c
                break
        if not key:
            key, label_cn, unit, cls = 'other', label, pct, 'misc'
        val = float(num) * (-1 if sign == '-' else 1)
        if val == int(val):
            val = int(val)
        else:
            val = round(val, 2)
        unit = unit if unit is not None else pct
        out.append({'key': key, 'label': label_cn, 'value': val,
                    'unit': unit, 'cls': cls})
    return out


def main():
    if not os.path.exists(SRC):
        # 缓存不存在时按需下载（方程其它官方缓存文件一样放在 _official/）
        import urllib.request
        url = ('https://game.gtimg.cn/images/lol/act/jkzlk/js/19/'
               '19.19.1-S20/equip.js')
        os.makedirs(os.path.dirname(SRC), exist_ok=True)
        print(f'下载官方装备数据: {url}')
        req = urllib.request.Request(url, headers={
            'User-Agent': 'Mozilla/5.0', 'Referer': 'https://joc.qq.com/'})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
        with open(SRC, 'wb') as f:
            f.write(data)
        print(f'已缓存 → {SRC}（{len(data) // 1024} KB）')

    raw = json.load(open(SRC, encoding='utf-8'))
    data = raw['data']

    components, finished = {}, {}
    for v in data.values():
        if v['type'] not in ('基础装备', '成型装备'):
            continue
        stats = parse_stats(v.get('basicDesc'))
        tags = []
        for s in stats:
            if s['key'] not in tags:
                tags.append(s['key'])
        entry = {
            'id': v['id'],
            'name': v['name'],
            'icon': v.get('picture') or '',
            'stats': stats,
            'tags': tags,
            'desc': (v.get('desc') or '').strip(),
        }
        if v['type'] == '基础装备':
            entry['cls'] = 'component'
            components[v['name']] = entry
        else:
            syn = [data.get(v.get('synthesis1'), {}).get('name'),
                   data.get(v.get('synthesis2'), {}).get('name')]
            entry['recipe'] = [s for s in syn if s]
            # 用途归类：按属性归一化后比较「输出权重」与「坦度权重」。
            # 不能直接比原始数值——生命值动辄 300+，会把纳什之牙、莫雷洛这类输出装误判成坦克。
            NORM = {'ad': 60, 'ap': 60, 'as': 45, 'crit': 35, 'vamp': 20, 'amp': 15,
                    'hp': 550, 'armor': 50, 'mr': 60}
            carry_w = sum(s['value'] / NORM[s['key']]
                          for s in stats if s['cls'] == 'carry' and s['key'] in NORM)
            tank_w = sum(s['value'] / NORM[s['key']]
                         for s in stats if s['cls'] == 'tank' and s['key'] in NORM)
            if carry_w == 0 and tank_w == 0:
                entry['cls'] = 'mana' if any(s['key'] == 'mana' for s in stats) else 'misc'
            else:
                entry['cls'] = 'carry' if carry_w >= tank_w else 'tank'
            entry['weights'] = {'carry': round(carry_w, 3), 'tank': round(tank_w, 3)}
            finished[v['name']] = entry

    # 与本地 items_db 对账：39 件成型装必须一一对上
    local = json.load(open(os.path.join(HERE, 'items_db.json'), encoding='utf-8'))
    only_local = sorted(set(local) - set(finished))
    only_off = sorted(set(finished) - set(local))

    doc = {
        '_meta': {
            'source': 'https://game.gtimg.cn/images/lol/act/jkzlk/js/19/19.19.1-S20/equip.js',
            'version': raw.get('version', ''),
            'season': raw.get('season', ''),
            'counts': {'finished': len(finished), 'components': len(components)},
            'note': '属性取自官方 basicDesc；cls 为按属性做的用途归类（carry/tank/mana/misc）。',
        },
        'version': raw.get('version', ''),
        'components': components,
        'finished': finished,
    }
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, indent=2, sort_keys=False)

    print(f'写入 {OUT}')
    print(f'成型装备 {len(finished)} 件 | 基础装备 {len(components)} 件')
    print('items_db 有而装备库无:', only_local or '无')
    print('装备库有而 items_db 无:', only_off or '无')
    import collections
    print('用途分布:', dict(collections.Counter(v['cls'] for v in finished.values())))


if __name__ == '__main__':
    main()
