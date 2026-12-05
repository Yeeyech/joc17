# -*- coding: utf-8 -*-
"""从官方 race.js 抽取「真实伤害 / 高能流行」的层数机制，并合入每档奖励清单，生成 trait_rewards.json。

口径说明（重要）：
- 层级效果、累积公式、兑换节奏来自官方 desc2 / prefix 原文，逐条解析，解析结果与原句一起存下来便于核对。
- 每档奖励清单**不在**官方数据里，来自用户提供的两份材料：
  ① 「高能流行 16 档热力值阈值」文本（50 → 4100 层）；
  ② 《真实伤害奖励总览》图（0-1000 层 / 12 档，按「概率 → 奖励」记录）。
  该图在 100 层与 300 层处被裁断，400/500/600/800/1000 层不在图内 —— 缺失项显式写入 missing，
  截断的档位置 truncated=true，不做任何推测性补写。
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, '_official', 'race-19.19.1-S20.js')
OUT = os.path.join(HERE, 'trait_rewards.json')

WANTED = ('高能流行', '真实伤害')


def load_races():
    raw = open(SRC, encoding='utf-8', errors='replace').read()
    # race.js 是 {..., "data": {"505": {...}, ...}} 形式的 JSON
    doc = json.loads(raw)
    data = doc['data'] if isinstance(doc, dict) and 'data' in doc else doc
    return {v['name']: v for v in data.values() if isinstance(v, dict) and v.get('name')}


def split_tiers(desc2):
    """'(2)xxx |(3)yyy' -> [(2,'xxx'), (3,'yyy')]"""
    out = []
    for seg in re.split(r'\s*\|\s*', (desc2 or '').strip()):
        m = re.match(r'\((\d+)\)\s*(.*)', seg, re.S)
        if m:
            out.append((int(m.group(1)), m.group(2).strip()))
    return out


def parse_hyperpop(race):
    """高能流行：每档给 生命 / 攻速 / 热度倍率。"""
    tiers = []
    for count, text in split_tiers(race.get('desc2')):
        hp = re.search(r'\+(\d+)【生命上限】', text)
        aspd = re.search(r'\+(\d+)%【攻击速度】', text)
        mult = re.search(r'([\d.]+)×【热度】', text)
        tiers.append({
            'count': count,
            'hp': int(hp.group(1)) if hp else None,
            'attack_speed': int(aspd.group(1)) if aspd else None,
            'heat_mult': float(mult.group(1)) if mult else 1.0,
            'text': text,
        })
    prefix = race.get('prefix') or ''
    # 每个弈子按星级给的热度：3/6/12/40
    star = re.search(r'基于其星级生成([\d/]+)【热度】', prefix)
    per_kill = re.search(r'每次参与击杀\+(\d+)【热度】', prefix)
    stars = [int(x) for x in star.group(1).split('/')] if star else []
    return {
        'mode': 'heat',
        'unit': '热度',
        'breakpoints': [t['count'] for t in tiers],
        'tiers': tiers,
        'gain': {
            'by_star': {'1': stars[0], '2': stars[1], '3': stars[2]} if len(stars) >= 3 else {},
            'special_star': stars[3] if len(stars) > 3 else None,
            'per_kill': int(per_kill.group(1)) if per_kill else 0,
        },
        'prefix': prefix.strip(),
        'desc2': race.get('desc2'),
        'picture': race.get('picture'),
    }


def _gain_parts(text):
    """'2×战斗期间击杀数+15' -> {'mult':2,'flat':15}
       '20+4×处于B面时的连败数' -> {'mult':4,'flat':20}
    做法：先把乘数（紧挨 × 的那个数）摘掉，剩下唯一的数就是常数项。
    """
    if not text:
        return None
    m = re.search(r'(\d+)\s*×', text)
    stripped = re.sub(r'\d+\s*×', '×', text)
    nums = re.findall(r'\d+', stripped)
    return {'mult': int(m.group(1)) if m else 0,
            'flat': int(nums[0]) if nums else 0}


def parse_true_damage(race):
    """真实伤害：每档 真伤% + 珠光贵气（A/B 面）收益；5 层另有治疗与经验。"""
    tiers = []
    for count, text in split_tiers(race.get('desc2')):
        dmg = re.search(r'造成\s*(\d+)%\s*额外真实伤害', text) or re.search(r'^(\d+)%真实伤害', text)
        win = re.search(r'获得\s*([^。；;]+?)的【珠光贵气】', text)
        lose = re.search(r'失败后[，,]?\s*获得\s*([^。；;]+?)的【珠光贵气】', text)
        penalty = re.search(r'失去(?:你的)?\s*(\d+)%【珠光贵气】', text)
        heal = re.search(r'治疗\s*(\d+)\s*玩家生命值', text)
        xp = re.search(r'获得\s*(\d+)\s*经验值', text)
        tiers.append({
            'count': count,
            'true_damage_pct': int(dmg.group(1)) if dmg else None,
            'win_gain': win.group(1).strip() if win else '',
            'lose_gain': lose.group(1).strip() if lose else '',
            'win_penalty_pct': int(penalty.group(1)) if penalty else None,
            'per_round_heal': int(heal.group(1)) if heal else None,
            'per_round_xp': int(xp.group(1)) if xp else None,
            'win_parts': _gain_parts(win.group(1).strip() if win else ''),
            'lose_parts': _gain_parts(lose.group(1).strip() if lose else ''),
            'text': text,
        })
    prefix = race.get('prefix') or ''
    cadence = re.search(r'每过\s*(\d+)\s*个回合', prefix)
    return {
        'mode': 'clout',
        'unit': '珠光贵气',
        'breakpoints': [t['count'] for t in tiers],
        'tiers': tiers,
        'cashout_every': int(cadence.group(1)) if cadence else None,
        'sides': {
            'A': '胜利可赚取【珠光贵气】',
            'B': '失败可赚取更多【珠光贵气】',
        },
        'prefix': prefix.strip(),
        'desc2': race.get('desc2'),
        'picture': race.get('picture'),
    }


PARSERS = {'高能流行': parse_hyperpop, '真实伤害': parse_true_damage}


# ---------------------------------------------------------------------------
# 奖励清单（人工整理，非官方字段）
# 高能流行：来自用户提供的 16 档「热力值阈值」文本，逐条照抄，不做换算与合并。
# 真实伤害：0-300 层来自用户提供的《真实伤害奖励总览》图（100 / 300 层被裁断，保持原样）；
#           400-1000 层于 2026-12-06 依公开奖励表交叉核对补齐，源间分歧写入 CLOUT_CONFLICTS，不臆造数值。
# ---------------------------------------------------------------------------

HYPERPOP_REWARDS = [
    (50, ['1金币', '微型复制器']),
    (100, ['2金币', '次级复制器']),
    (200, ['3金币', '2星2费棋子']),
    (350, ['随机2费/3费弈子', '拆卸器']),
    (450, ['基础装备锻造器']),
    (600, ['9金币', '随机4费卡']),
    (750, ['散件×2', '窃贼手套']),
    (900, ['打捞术+重铸器', '小妮蔻']),
    (1050, ['成装锻造器', '4费卡']),
    (1300, ['4费+5费卡', '光明散件']),
    (1600, ['神器锻造器', '20金币']),
    (2050, ['随机5费×2', '光明装备']),
    (2500, ['羁绊纹章（法师/编舞师等）']),
    (2900, ['冠冕×1', '光明装备']),
    (3350, ['全员光装', '50金币']),
    (4100, ['三星5费卡或9个大妮蔻']),
]

TRUE_DAMAGE_REWARDS = [
    (0, False, [
        (50.0, ['装备拆卸器']),
        (50.0, ['装备重铸器']),
    ]),
    (30, False, [
        (33.3, ['2金币']),
        (33.3, ['2费卡']),
        (33.3, ['琪亚娜']),
    ]),
    (60, False, [
        (33.3, ['2费卡', '3费卡']),
        (33.3, ['5金币']),
        (33.3, ['次级英雄复制器']),
    ]),
    # 100 层：原图只到第一条（散件），其后被裁断
    (100, True, [
        (25.0, ['散件']),
    ]),
    (150, False, [
        (25.0, ['6金币', '3费卡']),
        (25.0, ['5金币', '次级英雄复制器']),
        (25.0, ['散件', '4金币']),
        (25.0, ['琪亚娜', '艾克', '散件']),
    ]),
    (225, False, [
        (25.0, ['2金币', '随机纹章']),
        (25.0, ['散件', '4费卡', '4金币']),
        (25.0, ['散件×2']),
        (25.0, ['散件', '12金币']),
    ]),
    # 300 层：原图只到第一条（散件+10金币），其后被裁断
    (300, True, [
        (25.0, ['散件', '10金币']),
    ]),
    # 400 层：公开奖励表补齐（tftips × metatft 中文表 × blitz.gg 核对）
    (400, False, [
        (20.0, ["散件×4", "8金币"]),
        (20.0, ["4费卡×2", "幸运装备宝箱", "随机成装"]),
        (20.0, ["金铲铲", "金锅锅", "15金币"]),
        (20.0, ["真实伤害纹章", "散件×2", "5费卡×2"]),
        (20.0, ["神器锻造器", "随机成装", "4金币"]),
    ]),
    # 500 层：公开奖励表补齐（tftips × metatft 中文表 × blitz.gg 核对）
    (500, False, [
        (25.0, ["55金币", "光明幸运装备宝箱"]),
        (25.0, ["金铲铲冠冕", "10金币", "光明幸运装备宝箱"]),
        (25.0, ["5费卡×2", "光明幸运装备宝箱", "随机光明装备", "装备重铸器"]),
        (25.0, ["成装锻造器×2", "8金币", "光明幸运装备宝箱"]),
    ]),
    # 600 层：公开奖励表补齐（tftips × metatft 中文表 × blitz.gg 核对）
    (600, False, [
        (25.0, ["金铲铲冠冕", "25金币", "幸运装备宝箱", "光明幸运装备宝箱", "装备拆卸器"]),
        (25.0, ["2星5费卡", "10金币", "光明幸运装备宝箱", "随机成装×3", "装备拆卸器"]),
        (25.0, ["正义之手", "光明斯特拉克的挑战护手", "20金币", "亚索", "永恩", "水银", "装备拆卸器×2"]),
        (25.0, ["30金币", "成装锻造器×2", "真实伤害阿卡丽", "光明无尽之刃", "装备拆卸器"]),
    ]),
    # 800 层：公开奖励表补齐（tftips × metatft 中文表 × blitz.gg 核对）
    (800, False, [
        (33.3, ["努努和威朗普", "连指手套", "飞升护符", "金铲铲冠冕×2", "光明幸运装备宝箱×2", "50金币"]),
        (33.3, ["随机光明装备×5", "金色装备拆卸器", "装备拆卸器×5", "30金币", "2星5费卡"]),
        (33.3, ["蔚", "光明无尽之刃", "光明正义之手", "光明夜之锋刃", "真实伤害阿卡丽", "45金币", "金铲铲冠冕"]),
    ]),
    # 1000 层：公开奖励表补齐（tftips × metatft 中文表 × blitz.gg 核对）
    (1000, False, [
        (50.0, ["100金币", "英雄复制器×8", "随机光明装备×3", "随机战术家装备"]),
        (50.0, ["三星5费卡", "随机战术家装备", "光明蓝霸符"]),
    ]),
]

TRUE_DAMAGE_MISSING = []

HEAT_SOURCE = '用户提供的「高能流行 16 档热力值阈值」清单'
CLOUT_SOURCE = ('0-300 层：用户提供的《真实伤害奖励总览》图（100 / 300 层截断）；'
                 '400 / 500 / 600 / 800 / 1000 层：tftips / blitz.gg / metatft 中文表 / tft-boost 交叉核对补齐')
CLOUT_SOURCES = [
    "https://tftips.app/set19/tables/true-damage-cashouts",
    "https://tftips.app/en/tables/true-damage-cashouts",
    "https://blitz.gg/tft/articles/tft-set-19-true-damage-guide",
    "https://mp.weixin.qq.com/s?__biz=MzYyNDkzNjg3Mg==&mid=2247488356&idx=1&sn=62baffab57ec654ae3f043c90552d0bf",
    "https://tft-boost.net/tierlist/set-19/true-damage-bling"
]
CLOUT_CONFLICTS = [
    "500 层首行金币：tftips 记 55 金币 + 光明幸运装备宝箱；metatft 中文表与 tft-boost 记 45 金币（tft-boost 为普通幸运装备宝箱）。采用 tftips 的 55 金币，差异保留。",
    "600 层：tft-boost 旧快照写「金铲铲盾 / 英雄复制器 / 2 星琪亚娜+艾克」等组合；tftips 与 metatft 中文表一致写「金铲铲冠冕 / 正义之手+亚索+永恩 / 真实伤害阿卡丽」。采用后两者一致版本。",
    "800 / 1000 层：tft-boost 记金铲铲+金锅锅+棱彩法球；tftips 与 metatft 中文表记英雄复制器 / 战术家装备 / 光明蓝霸符。采用后两者一致版本。",
    "英文数据站把该赛季标为 Set 19，本项目官方 race.js 标 S20 / 19.19.1；奖励表 0–300 段与本地原有数据逐行吻合，故按同一张表续接。",
    "7724.com 等二手站点另列 700 / 900 / 1100 / 1200 层，与 4 个一手数据表冲突，未采用；600–799 / 800–999 / 1000+ 是区间档，本项目沿用 600 / 800 / 1000 标签。"
]
CLOUT_FILLED_AT = '2026-12-06'


def build_heat_rewards():
    tiers = [{'layer': layer, 'truncated': False,
              'rows': [{'pct': None, 'items': items}]}
             for layer, items in HYPERPOP_REWARDS]
    return {
        'kind': 'threshold',
        'unit': '热度',
        'note': '达到该热力值阈值即可领取，每档只领一次；阈值按原文照抄。',
        'source': HEAT_SOURCE,
        'tiers': tiers,
        'missing': [],
    }


def build_clout_rewards():
    tiers = []
    for layer, truncated, rows in TRUE_DAMAGE_REWARDS:
        tiers.append({
            'layer': layer,
            'truncated': truncated,
            'rows': [{'pct': pct, 'items': items} for pct, items in rows],
        })
    return {
        'kind': 'probability',
        'unit': '珠光贵气',
        'note': '每档按概率抽 1 行，同一行内的多个物品会一起给。',
        'source': CLOUT_SOURCE,
        'sources': CLOUT_SOURCES,
        'conflicts': CLOUT_CONFLICTS,
        'filled_at': CLOUT_FILLED_AT,
        'tiers': tiers,
        'missing': TRUE_DAMAGE_MISSING,
    }


REWARD_BUILDERS = {'高能流行': build_heat_rewards, '真实伤害': build_clout_rewards}


def check_rewards(name, rewards):
    """档位必须严格递增；未标记截断的档位，概率之和要凑够 100%（±0.5）。"""
    problems = []
    layers = [t['layer'] for t in rewards['tiers']]
    if layers != sorted(set(layers)):
        problems.append(f'{name} 奖励：层数未严格递增 {layers}')
    for t in rewards['tiers']:
        if not t['rows'] or not all(r['items'] for r in t['rows']):
            problems.append(f'{name} {t["layer"]} 层：奖励行为空')
            continue
        if rewards['kind'] == 'probability' and not t['truncated']:
            total = sum(r['pct'] or 0 for r in t['rows'])
            if abs(total - 100) > 0.5:
                problems.append(f'{name} {t["layer"]} 层：概率合计 {total}% ≠ 100%')
    return problems


def main():
    races = load_races()
    out = {'_meta': {
        'source': 'https://game.gtimg.cn/images/lol/act/jkzlk/js/19/19.19.1-S20/race.js',
        'version': '19.19.1',
        'season': 'S20',
        'note': ('层数效果 / 累积公式取自官方 desc2·prefix；高能流行每档奖励来自用户提供的 16 档阈值文本；'
                 '真实伤害 0-300 层来自用户提供的奖励总览图，400-1000 层于 2026-12-06 依公开奖励表交叉核对补齐，'
                 '源间分歧已在 rewards.conflicts 逐条标注。'),
    }, 'traits': {}}

    problems = []
    for name in WANTED:
        race = races.get(name)
        if not race:
            problems.append(f'{name}: race.js 里找不到该羁绊')
            continue
        info = PARSERS[name](race)
        if not info['tiers']:
            problems.append(f'{name}: 分档解析为空')
        for t in info['tiers']:
            key_nums = {k: v for k, v in t.items() if isinstance(v, (int, float)) and k != 'count'}
            if not any(v is not None for v in key_nums.values()):
                problems.append(f'{name} {t["count"]} 层：数值解析全空，需人工核对')

        # 示例换算：只做算术，参数写在 examples 里，前端照原样展示
        if info['mode'] == 'heat':
            by_star = info['gain'].get('by_star') or {}
            for t in info['tiers']:
                per_unit = {k: round(v * t['heat_mult'], 1) for k, v in by_star.items()}
                t['example'] = {
                    'desc': '按本层倍率，单个弈子每回合提供的热度',
                    'per_unit': per_unit,
                    'note': f'每次参与击杀另 +{info["gain"].get("per_kill", 0)}',
                }
        else:
            for t in info['tiers']:
                wp, lp = t.get('win_parts'), t.get('lose_parts')
                ex = {}
                if wp:
                    ex['win'] = {'kills': 5, 'value': wp['mult'] * 5 + wp['flat'],
                                 'formula': f"{wp['mult']}×5+{wp['flat']}"}
                if lp:
                    ex['lose'] = {'losses': 2, 'value': lp['flat'] + lp['mult'] * 2,
                                  'formula': f"{lp['flat']}+{lp['mult']}×2"}
                if ex:
                    t['example'] = ex
        # 奖励清单：独立的一层数据，与官方「层数效果」并列存放
        info['rewards'] = REWARD_BUILDERS[name]()
        problems.extend(check_rewards(name, info['rewards']))
        out['traits'][name] = info

    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print(f'写入 {OUT}')
    for name, info in out['traits'].items():
        print(f'  {name}（{info["mode"]}）档位 {info["breakpoints"]}')
    if problems:
        print('⚠ 解析问题：')
        for p in problems:
            print('   -', p)
    else:
        print('解析校验：通过')


if __name__ == '__main__':
    main()
