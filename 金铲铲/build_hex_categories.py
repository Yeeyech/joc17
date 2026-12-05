# -*- coding: utf-8 -*-
"""海克斯六类分类器（2026-12-05）。

依据官方 _official/hex-19.19.1-S20.js 的 desc 效果文本 + 名称做规则归类，
产出 hex_categories.json。只新增分类元数据，不改动 hexes_db.json 的名称、稀有度、拼音索引。

口径（单类归属，冲突时按 PRIORITY）：
  羁绊类 - 提供羁绊人数 / 纹章 / 之冕 / 之环 / 之心，或主效果为激活羁绊
  装备类 - 产出、改造、拆卸成装或基础装备
  经济类 - 金币、利息、刷新、经验/人口、连胜连败收益
  强化类 - 针对特定弈子的强化、复制、升星、召唤、专属机制
  战力类 - 全员/团队的属性与战斗数值加成（攻击、法强、攻速、暴击、生命、护盾…）
  其他类 - 特殊机制 / 趣味效果 / 上述均不命中

用法：python build_hex_categories.py [--dry]
"""
import collections
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OFFICIAL = os.path.join(HERE, '_official', 'hex-19.19.1-S20.js')
LOCAL = os.path.join(HERE, 'hexes_db.json')
OUT = os.path.join(HERE, 'hex_categories.json')

CATS = ['经济类', '装备类', '战力类', '强化类', '羁绊类', '其他类']
PRIORITY = ['羁绊类', '装备类', '经济类', '强化类', '战力类', '其他类']

# 名称强命中：直接定类（权重 10）
NAME_RULES = [
    ('羁绊类', r'之冕|之环|之心|之徽|之魂|纹章|羁绊|徽章'),
    ('装备类', r'装备|百宝袋|潘朵拉|锻造|重铸|拆卸|打捞|神器|光明|散件|成装|窃贼|拳套|腰带|装备箱'),
    ('经济类', r'金币|利息|刷新|消费|存款|理财|投资|经验|人口|连胜|连败|DD街区|打折|收益|财富|生意|买卖|收购|小费|储蓄'),
    ('强化类', r'专属|强化|复制|升星|三星|分身|召唤|克隆|巨大|小小英雄|英雄强化'),
    ('战力类', r'攻击|法术|攻速|暴击|生命|护甲|魔抗|伤害|治疗|护盾|吸血|羽量|珠光|律动|战斗力|增幅'),
]

# 效果文本命中：(类别, 正则, 权重)
DESC_RULES = [
    ('羁绊类', r'羁绊', 4), ('羁绊类', r'纹章', 4), ('羁绊类', r'之冕|之环|之心|之徽', 3),
    ('羁绊类', r'羁绊人数|激活.{0,6}羁绊|视为.{0,8}羁绊', 4),
    ('装备类', r'成装', 4), ('装备类', r'基础装备', 4), ('装备类', r'散件', 3),
    ('装备类', r'装备', 2), ('装备类', r'锻造器', 4), ('装备类', r'重铸|拆卸|拆分', 3),
    ('装备类', r'光明装备|神器', 3),
    ('装备类', r'巨人腰带|反曲之弓|暴风大剑|锁子甲|负极斗篷|女神之泪|无用大棒|金铲铲|拳套', 3),
    ('经济类', r'金币', 4), ('经济类', r'利息', 4), ('经济类', r'商店刷新|免费刷新|刷新商店', 4),
    ('经济类', r'经验', 4), ('经济类', r'人口|等级上限', 2), ('经济类', r'连败|连胜', 2),
    ('经济类', r'刷新', 1), ('经济类', r'出售|购买|售价', 1), ('经济类', r'存款|储存', 2),
    ('强化类', r'英雄强化', 6), ('强化类', r'升星|三星|二星', 4), ('强化类', r'复制|分身|克隆', 3),
    ('强化类', r'召唤', 3), ('强化类', r'专属', 3), ('强化类', r'该弈子|这个弈子|特定弈子', 3),
    ('强化类', r'获得1个|获得2个|提供1个', 2), ('强化类', r'弈子', 1),
    ('战力类', r'攻击力|法术强度|攻击速度|暴击几率|暴击伤害', 4),
    ('战力类', r'生命值|最大生命|护甲|魔法抗性|魔抗', 4),
    ('战力类', r'全能吸血|吸血|治疗|回复', 3), ('战力类', r'护盾', 3),
    ('战力类', r'伤害', 2), ('战力类', r'你的弈子们|所有弈子|全体|全员', 3),
    ('战力类', r'加成|提升|增加.{0,6}(?:%|％|点)', 1),
]

# 人工复核后的强制修正（名称 -> 类别），优先级最高，在系列一致性之后应用
EXCEPTIONS = {
    # 产出具体装备/道具，名称里没有「装备」二字
    '秘法帮派': '装备类', '秘法帮派 II': '装备类',
    '秘法帮派 II+': '装备类', '秘法帮派 II++': '装备类',
    '更要命的战刃': '装备类',
    # 战斗控制 / 队伍属性加成，主效果不是「给弈子」
    '双城赢家': '战力类', '坚守防线': '战力类',
    # 人口规模与延迟战利品属于资源收益
    '诅咒冠冕': '经济类', '金蛋': '经济类',
}


def base_name(n):
    """去掉尾部的 I/II/III/+ 变体后缀，用于同系列归类一致性。"""
    b = n
    while True:
        nb = re.sub(r'\s*(?:I{1,3}|IV|V|\d+|\++)\s*$', '', b)
        if nb == b:
            return b
        b = nb


def classify(name, desc):
    score = collections.Counter()
    why = collections.defaultdict(list)
    for cat, pat in NAME_RULES:
        if re.search(pat, name):
            score[cat] += 10
            why[cat].append('名称:' + pat)
    for cat, pat, w in DESC_RULES:
        hits = re.findall(pat, desc)
        if hits:
            score[cat] += w * min(len(hits), 2)
            why[cat].append('%s x%d' % (pat, len(hits)))
    best = max(PRIORITY, key=lambda c: (score[c], -PRIORITY.index(c)))
    if score[best] == 0:
        return '其他类', ['无规则命中'], {}
    return best, why[best], dict(score)


def main():
    off = json.load(io.open(OFFICIAL, encoding='utf-8'))['data']
    local = json.load(io.open(LOCAL, encoding='utf-8'))
    tiers = {}
    for k in ('silver', 'gold', 'prismatic'):
        for n in local[k]:
            tiers[n] = k

    merged = collections.defaultdict(list)
    for v in off.values():
        merged[v['name']].append(v)
    names = set(local['silver'] + local['gold'] + local['prismatic'])
    missing = sorted(names - set(merged))
    extra = sorted(set(merged) - names)

    cat_map, evidence, low_conf = {}, {}, []
    for n in sorted(names):
        descs = [v.get('desc', '') for v in merged.get(n, [])]
        desc = ' | '.join(dict.fromkeys(descs))
        cat, why, score = classify(n, desc)
        cat_map[n] = cat
        evidence[n] = {'why': why, 'score': score, 'desc': desc}
        if cat == '其他类' or (score and max(score.values()) <= 2):
            low_conf.append(n)

    # 同系列（I / II / + / ++）必须归同一类，避免变体被拆开
    series = collections.defaultdict(list)
    for n in names:
        series[base_name(n)].append(n)
    for b, members in series.items():
        if len(members) < 2:
            continue
        vote = collections.Counter()
        for m in members:
            sc = evidence[m]['score']
            vote[cat_map[m]] += 1 + (max(sc.values()) / 10.0 if sc else 0)
        target = vote.most_common(1)[0][0]
        for m in members:
            if cat_map[m] != target:
                cat_map[m] = target
                evidence[m]['why'].append('系列一致性:' + b)

    # 人工复核表最后应用（优先级最高）
    for n, c in EXCEPTIONS.items():
        if n in cat_map and cat_map[n] != c:
            cat_map[n] = c
            evidence[n]['why'].append('人工复核')

    low_conf = [n for n in sorted(names)
                if cat_map[n] == '其他类' or
                (evidence[n]['score'] and max(evidence[n]['score'].values()) <= 2)]

    counts = collections.Counter(cat_map.values())
    by_tier = {k: collections.Counter(cat_map[n] for n in local[k]) for k in ('silver', 'gold', 'prismatic')}
    result = {
        '_meta': {
            'version': local['_meta']['version'], 'season': local['_meta']['season'],
            'source': local['_meta']['source'],
            'method': '官方 desc 效果文本 + 名称关键词加权，单类归属；冲突按 PRIORITY',
            'priority': PRIORITY,
            'note': '仅新增分类元数据；不改动 hexes_db.json 的名称、稀有度、initials/pinyin 索引。'
                    '低置信度条目见 low_confidence，供下一阶段系统调试时人工校准。',
        },
        'order': CATS,
        'counts': {c: counts[c] for c in CATS},
        'by_tier': {k: {c: by_tier[k][c] for c in CATS} for k in by_tier},
        'map': cat_map,
        'evidence': evidence,
        'low_confidence': sorted(low_conf),
        'coverage': {'local': len(names), 'official_unique': len(merged),
                     'missing_in_official': missing, 'extra_in_official': extra},
    }

    dry = '--dry' in sys.argv
    print('分类总数：%d / 覆盖率：%d' % (len(cat_map), result['coverage']['local']))
    for c in CATS:
        print('  %-5s %3d  例：%s' % (c, counts[c], '、'.join(
            [n for n in sorted(names) if cat_map[n] == c][:6])))
    print('低置信 / 其他类：%d' % len(low_conf))
    if not dry:
        with io.open(OUT, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print('已写出', OUT)
    return result


if __name__ == '__main__':
    main()
