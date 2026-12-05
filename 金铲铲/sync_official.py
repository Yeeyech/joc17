#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
官方数据同步 / 一致性校验工具。

数据源（腾讯金铲铲之战官方静态资源，与游戏内一致）：
    https://game.gtimg.cn/images/lol/act/jkzlk/js/19/<VERSION>/chess.js   弈子
    https://game.gtimg.cn/images/lol/act/jkzlk/js/19/<VERSION>/race.js    种族/羁绊
    https://game.gtimg.cn/images/lol/act/jkzlk/js/19/<VERSION>/job.js     职业/羁绊

用法：
    python sync_official.py                 只检查，打印差异（默认，不写文件）
    python sync_official.py --apply         把官方值写回本地库
    python sync_official.py --refresh       强制重新下载官方数据
    python sync_official.py --json          以 JSON 输出检查结果（供其他脚本消费）

设计原则：
    1. 官方数据只作为「校验/同步源」，本地的人工描述（站位、运营思路、装备）
       一律不动，只同步官方确实持有的字段：费用、羁绊、头像。
    2. 默认只读。任何写操作必须显式 --apply。
    3. 写回时保留 JSON 的键顺序与中文不转义，便于人工 diff。
"""

import argparse
import json
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(HERE, '_official')
CHAMPS = os.path.join(HERE, 'champions_db.json')
TRAITS = os.path.join(HERE, 'traits_db.json')
SCORING = os.path.join(HERE, 'scoring.json')
META = os.path.join(HERE, 'meta_comps.json')

# 官方资源版本目录。换赛季时改这里（或用 --version）。
DEFAULT_VERSION = '19.19.1-S20'
BASE = 'https://game.gtimg.cn/images/lol/act/jkzlk/js/19/{ver}/{name}.js'
FILES = ('chess', 'race', 'job')

# 本地名称与官方名称不一致的人工别名：本地名 -> 官方名
NAME_ALIAS = {
    '烈娜塔': '烈娜塔·戈拉斯克',
}
OFFICIAL_TO_LOCAL = {v: k for k, v in NAME_ALIAS.items()}

# 官方羁绊名与本地羁绊名不一致的映射：本地名 -> 官方名
TRAIT_ALIAS = {
    '8比特音乐': '8比特',
}

# 官方存在、但不属于商店可购买弈子的单位（0 费 / 召唤物 / 特殊实体），不入库。
NON_SHOP_UNITS = {
    '地狱偶像': '0 费特殊单位（heroType=1、无羁绊、buyPrice=0），非商店弈子',
}

# 已确认的「不算差异」项，避免每次检查都误报。
# 明日新星 / 超级巨星 是萨勒芬妮独特羁绊的升级态，不是独立羁绊，暂不入表。
EXPECTED_MISSING_TRAITS = {
    '明日新星': '萨勒芬妮独特羁绊的升级态（官方 trait.js 有定义、无独立弈子）',
    '超级巨星': '萨勒芬妮独特羁绊的升级态（官方 trait.js 有定义、无独立弈子）',
}
# 神秘乐器：官方 19.19.1 羁绊表无此名，仅出现在阵容说明的彩蛋文案里，保留以支持文案解析。
EXPECTED_EXTRA_TRAITS = {
    '神秘乐器': '仅彩蛋文案引用，保留不参与评分',
}


# ---------------------------------------------------------------- 下载 / 缓存

def _fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
        'Referer': 'https://joc.qq.com/',
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode('utf-8')


def load_official(version=DEFAULT_VERSION, refresh=False):
    """读取官方数据，优先用本地缓存。返回 (chess, race, job) 三个 dict。"""
    os.makedirs(CACHE_DIR, exist_ok=True)
    out = {}
    for name in FILES:
        path = os.path.join(CACHE_DIR, f'{name}-{version}.js')
        raw = None
        if not refresh and os.path.exists(path):
            with open(path, encoding='utf-8') as f:
                raw = f.read()
        if raw is None:
            raw = _fetch(BASE.format(ver=version, name=name))
            with open(path, 'w', encoding='utf-8') as f:
                f.write(raw)
        out[name] = json.loads(raw)
    return out['chess'], out['race'], out['job']


# ---------------------------------------------------------------- 解析官方

def _tsv(value):
    """官方字段可能是 '354|362' 这种多值串，'-1' / '0' 表示空。"""
    if value is None:
        return []
    return [p.strip() for p in str(value).split('|') if p.strip() not in ('', '-1', '0')]


def trait_id_map(race, job):
    """羁绊 id -> 名称，只取当前 setid=19。"""
    ids = {}
    for entry in race['data'].values():
        if str(entry.get('setid')) == '19':
            ids[str(entry['id'])] = entry['name']
    for entry in job['data'].values():
        if str(entry.get('setID')) == '19':
            ids[str(entry['id'])] = entry['name']
    return ids


def official_champs(chess, ids):
    """返回 {name: {cost, traits, avatar, shop}}，按 name 去重（同名不同星级归并）。"""
    rows = [
        r for r in chess['data'].values()
        if str(r.get('setid')) == '19' and str(r.get('showHeroTag')) == '1'
    ]
    out = {}
    for r in rows:
        name = r['name']
        item = out.setdefault(name, {
            'cost': int(r.get('price') or 0),
            'traits': [],
            'avatar': r.get('picture', ''),
            'buy': r.get('buyPrice'),
            'hero_type': r.get('heroType'),
        })
        for key in ('class', 'species'):
            for tid in _tsv(r.get(key)):
                tname = ids.get(tid)
                if tname and tname not in item['traits']:
                    item['traits'].append(tname)
    return out


# ---------------------------------------------------------------- 比对

def check(local, official):
    """返回差异字典：cost / traits / avatar / missing / extra。"""
    alias = {v: k for k, v in NAME_ALIAS.items()}  # 官方名 -> 本地名
    cost_diff, trait_diff, avatar_diff = [], [], []
    matched = set()

    for lname, info in local.items():
        oname = NAME_ALIAS.get(lname, lname)
        off = official.get(oname)
        if not off:
            continue
        matched.add(oname)

        if int(info.get('cost', 0)) != off['cost']:
            cost_diff.append({
                'name': lname, 'local': int(info.get('cost', 0)),
                'official': off['cost'],
            })

        # 本地羁绊名先按别名归一到官方写法再比
        ltraits = sorted(TRAIT_ALIAS.get(t, t) for t in info.get('traits', []))
        otraits = sorted(off['traits'])
        if ltraits != otraits:
            trait_diff.append({
                'name': lname, 'local': ltraits, 'official': otraits,
                'local_raw': sorted(info.get('traits', [])),
            })

        if info.get('avatar') and info['avatar'] != off['avatar']:
            avatar_diff.append({'name': lname, 'local': info['avatar'], 'official': off['avatar']})

    missing = sorted(n for n in official if n not in matched)
    extra = sorted(n for n in local if NAME_ALIAS.get(n, n) not in official)

    return {
        'cost': cost_diff,
        'traits': trait_diff,
        'avatar': avatar_diff,
        'missing': missing,
        'extra': extra,
        'official_total': len(official),
        'local_total': len(local),
    }


def check_traits_db(traits_db, official, ids):
    """本地羁绊表 vs 官方羁绊名 + 成员。"""
    off_names = set(official_trait_names(ids))
    local_names = set(traits_db)
    # 官方弈子名统一折算成本地名（烈娜塔·戈拉斯克 -> 烈娜塔），否则成员永远对不上
    members = {}
    for name, info in official.items():
        lname = OFFICIAL_TO_LOCAL.get(name, name)
        for t in info['traits']:
            members.setdefault(t, set()).add(lname)

    missing_name = sorted(off_names - local_names - set(TRAIT_ALIAS.values()))
    extra_name = sorted(local_names - off_names - set(TRAIT_ALIAS.keys()))
    unknown_missing = [n for n in missing_name if n not in EXPECTED_MISSING_TRAITS]
    unknown_extra = [n for n in extra_name if n not in EXPECTED_EXTRA_TRAITS]
    member_diff = []
    for tname, entry in traits_db.items():
        off_mem = members.get(tname)
        if off_mem is None:
            continue
        local_mem = set(entry.get('members') or [])
        if local_mem != off_mem:
            member_diff.append({
                'trait': tname,
                'local': sorted(local_mem),
                'official': sorted(off_mem),
            })
    return {
        'missing_name': missing_name,
        'extra_name': extra_name,
        'unknown_missing': unknown_missing,
        'unknown_extra': unknown_extra,
        'member_diff': member_diff,
        'no_member_traits': sorted(n for n in off_names if not members.get(n)),
    }


def official_trait_names(ids):
    return sorted({name for name in ids.values()})


# ---------------------------------------------------------------- 写回

def _dump(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')


def _rename_trait_string(entry):
    """把 '8比特音乐1' 这类「名称+人数」串按别名改名。"""
    if not isinstance(entry, str):
        return entry
    for old, new in TRAIT_ALIAS.items():
        if entry.startswith(old):
            return new + entry[len(old):]
    return entry


def apply_fixes(diffs, official, traits_db, ids):
    """只改动官方确实持有的字段：cost / traits / avatar；不动任何人工描述。"""
    changed = {'cost': 0, 'traits': 0, 'avatar': 0, 'traits_db': 0, 'scoring': 0, 'meta_comps': 0}

    for item in diffs['cost']:
        if item['name'] in diffs['_local']:
            diffs['_local'][item['name']]['cost'] = item['official']
            changed['cost'] += 1

    for item in diffs['traits']:
        if item['name'] in diffs['_local']:
            diffs['_local'][item['name']]['traits'] = item['official']
            changed['traits'] += 1

    # 本地羁绊名归一（如「8比特音乐」->「8比特」），即使两边内容等价也要改写
    for info in diffs['_local'].values():
        traits = info.get('traits')
        if not isinstance(traits, list):
            continue
        fixed = [TRAIT_ALIAS.get(t, t) for t in traits]
        if fixed != traits:
            info['traits'] = fixed
            changed['traits'] += 1

    for item in diffs['avatar']:
        if item['name'] in diffs['_local']:
            diffs['_local'][item['name']]['avatar'] = item['official']
            changed['avatar'] += 1

    # 羁绊表：改名 + 成员校正（只处理官方确实有弈子的羁绊）
    for old, new in TRAIT_ALIAS.items():
        if old in traits_db and new not in traits_db:
            entry = traits_db.pop(old)
            entry['members'] = sorted(OFFICIAL_TO_LOCAL.get(m, m) for m in entry.get('members') or [])
            traits_db[new] = entry
            changed['traits_db'] += 1

    members = {}
    for name, info in official.items():
        lname = OFFICIAL_TO_LOCAL.get(name, name)
        for t in info['traits']:
            members.setdefault(t, set()).add(lname)
    for tname, entry in traits_db.items():
        if tname in members and set(entry.get('members') or []) != members[tname]:
            entry['members'] = sorted(members[tname])
            changed['traits_db'] += 1

    # 权重表里的旧羁绊名同步改名
    if os.path.exists(SCORING):
        with open(SCORING, encoding='utf-8') as f:
            scoring = json.load(f)
        weights = scoring.get('trait_weights') or {}
        renamed = {}
        for k, v in weights.items():
            nk = TRAIT_ALIAS.get(k, k)
            if nk != k:
                changed['scoring'] += 1
            renamed[nk] = v
        if changed['scoring']:
            scoring['trait_weights'] = renamed
            _dump(SCORING, scoring)

    # 阵容库里的羁绊串同步改名（如「8比特音乐1」->「8比特1」）
    if os.path.exists(META) and TRAIT_ALIAS:
        with open(META, encoding='utf-8') as f:
            meta = json.load(f)
        hit = 0
        for comp in meta.values():
            if not isinstance(comp, dict):
                continue
            traits = comp.get('traits')
            if not isinstance(traits, list):
                continue
            for i, t in enumerate(traits):
                nt = _rename_trait_string(t)
                if nt != t:
                    traits[i] = nt
                    hit += 1
        if hit:
            changed['meta_comps'] = hit
            _dump(META, meta)

    _dump(CHAMPS, diffs['_local'])
    _dump(TRAITS, traits_db)
    return changed


# ---------------------------------------------------------------- 主流程

def main(argv=None):
    ap = argparse.ArgumentParser(description='金铲铲官方数据一致性校验 / 同步')
    ap.add_argument('--apply', action='store_true', help='把官方值写回本地库')
    ap.add_argument('--refresh', action='store_true', help='强制重新下载官方数据')
    ap.add_argument('--version', default=DEFAULT_VERSION, help='官方资源版本目录')
    ap.add_argument('--json', action='store_true', help='以 JSON 输出结果')
    args = ap.parse_args(argv)

    chess, race, job = load_official(args.version, args.refresh)
    ids = trait_id_map(race, job)
    official = official_champs(chess, ids)

    with open(CHAMPS, encoding='utf-8') as f:
        local = json.load(f)
    with open(TRAITS, encoding='utf-8') as f:
        traits_db = json.load(f)

    # 0 费特殊单位不算差异
    official_shop = {k: v for k, v in official.items() if k not in NON_SHOP_UNITS}
    diffs = check(local, official_shop)
    tdiff = check_traits_db(traits_db, official_shop, ids)
    diffs['_local'] = local
    diffs['_traits_db'] = tdiff

    if args.json:
        print(json.dumps({
            k: v for k, v in diffs.items() if not k.startswith('_')
        } | {'traits_db': tdiff}, ensure_ascii=False, indent=2))
        return 0

    print(f"官方版本 {chess.get('version')} / {chess.get('season')} / {chess.get('time')}")
    print(f"官方可购买弈子 {len(official_shop)} 个 · 本地 {len(local)} 个")
    print()

    print(f"[费用] 不一致 {len(diffs['cost'])} 条")
    for d in sorted(diffs['cost'], key=lambda x: -abs(x['local'] - x['official'])):
        print(f"    {d['name']:<8} {d['local']} -> {d['official']}")

    print(f"[羁绊] 不一致 {len(diffs['traits'])} 条")
    for d in diffs['traits']:
        print(f"    {d['name']:<8} 本地 {d['local']}  官方 {d['official']}")

    print(f"[头像] 不一致 {len(diffs['avatar'])} 条")
    for d in diffs['avatar']:
        print(f"    {d['name']}")

    print(f"[缺失] 官方有、本地无：{diffs['missing'] or '无'}")
    print(f"[多余] 本地有、官方无：{diffs['extra'] or '无'}")
    print(f"[特殊] 已排除的非商店单位：{ {k: NON_SHOP_UNITS[k] for k in NON_SHOP_UNITS if k in official} or '无'}")

    print()
    print(f"[羁绊表] 待处理缺失：{tdiff['unknown_missing'] or '无'}")
    print(f"[羁绊表] 待处理多余：{tdiff['unknown_extra'] or '无'}")
    print(f"[羁绊表] 已知例外（不计差异）：缺 {sorted(EXPECTED_MISSING_TRAITS)} / 多 {sorted(EXPECTED_EXTRA_TRAITS)}")
    print(f"[羁绊表] 成员不符 {len(tdiff['member_diff'])} 条")
    for d in tdiff['member_diff']:
        print(f"    {d['trait']:<10} 本地 {d['local']}  官方 {d['official']}")

    blocking = (len(diffs['cost']) + len(diffs['traits']) + len(diffs['avatar'])
                + len(diffs['missing']) + len(diffs['extra'])
                + len(tdiff['member_diff']) + len(tdiff['unknown_missing']) + len(tdiff['unknown_extra']))
    print()
    if blocking:
        print(f'结论：{blocking} 处不一致，需要修正。')
    else:
        print('结论：本地库与官方一致。')

    if args.apply:
        total = len(diffs['cost']) + len(diffs['traits']) + len(diffs['avatar'])
        # 还有些「内容等价但写法不一致」的项也要改：羁绊改名、成员名归一
        stale_names = [k for k in traits_db if k in TRAIT_ALIAS]
        stale_champs = [
            n for n, info in local.items()
            if any(t in TRAIT_ALIAS for t in (info.get('traits') or []))
        ]
        if not total and not tdiff['member_diff'] and not stale_names and not stale_champs:
            print('\n无需改动。')
            return 0
        changed = apply_fixes(diffs, official_shop, traits_db, ids)
        print(f"\n已写回：{changed}")
    else:
        print('\n（只检查模式，未写文件。加 --apply 写回官方值。）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
