# -*- coding: utf-8 -*-
"""数据自检：阵容 / 弈子 / 羁绊 / 装备 的引用完整性与字段规范性。

用法：
    python validate.py            # 独立运行，打印问题清单，有 error 时退出码 1
    from validate import validate_all
    report = validate_all()       # builder.py 启动时的软自检

设计原则：只读、不修改数据，不阻断服务启动。
"""

import json
import os
import sys

try:
    from engine import hex_key
except Exception:  # engine 不可用时退化为原样比较
    def hex_key(x):
        return (x or '').strip()

try:
    from items_advice import board_layout as board_check
except Exception:  # 站位模块缺失时跳过站位自检
    board_check = None

# 海克斯库：{silver:[], gold:[], prismatic:[]}
HEX_TIERS = ('silver', 'gold', 'prismatic')
HEX_TIER_CN = {'silver': '白银', 'gold': '黄金', 'prismatic': '棱彩'}

REQUIRED_COMP_FIELDS = (
    'tier', 'core_units', 'main_carry', 'main_carry_items',
    'main_tank', 'main_tank_items', 'positioning', 'gameplay',
)

# 官方 19.19.1（S20）费用上限为 5，1~5 费共 93 个可购买弈子。
# 若后续赛季重新出现更高费用，把上限调大即可，前端费用分组会自适应。
COST_RANGE = range(1, 6)
MAX_ITEMS_PER_CARRY = 3
MAX_BOARD_UNITS = 10

# 阵容库沿用的旧赛季 / 社区俗称：官方 19.19.1 的海克斯名录里没有同名条目，
# 已核对 hex.js 原文（这些词只出现在别的海克斯描述文本里，不是独立海克斯名）。
# 按「不臆造映射」原则保留原文，仅提示，不改名、不猜对应。
LEGACY_HEX_NAMES = {
    '非主流纹章': '「非主流纹章」在官方文本里是道具名，对应海克斯为「非主流之冕 / 非主流之环」',
    '高端购物': 'S20 无此海克斯，语义接近的「大买特买」不确定等价，故不改名',
    '不是今天': 'S20 无此海克斯',
    '四费增援': 'S20 无此海克斯',
    '及时补给-攻速': 'S20 对应位是「战时补给：反曲之弓」等具体散件，不确定等价',
    '复制器': '「复制器」是道具名（次级英雄复制器），非海克斯名',
    '摇滚恶魔专属': 'S20 对应位为「摇滚恶魔之冕 / 之环」，不确定指代哪一个',
    '装备类符文': '疑似分类描述而非具体海克斯名',
    '前进之路': 'S20 无此海克斯',
}


def resolve_trait(entry, traits):
    """meta_comps 里的羁绊写成「名称+人数」（如「高能流行5」「K/DA12」），
    这里按已知羁绊名做最长前缀匹配，返回真实羁绊名或 None。"""
    if not isinstance(entry, str):
        return None
    if entry in traits:
        return entry
    for cut in range(len(entry) - 1, 0, -1):
        head = entry[:cut]
        if head in traits and entry[cut:].isdigit():
            return head
    return None


def _load(path, label, issues):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        issues.append({'level': 'error', 'scope': label, 'message': f'文件不存在：{os.path.basename(path)}'})
    except json.JSONDecodeError as e:
        issues.append({'level': 'error', 'scope': label,
                       'message': f'JSON 解析失败（第 {e.lineno} 行）：{os.path.basename(path)}'})
    except Exception as e:
        issues.append({'level': 'error', 'scope': label,
                       'message': f'读取失败（{type(e).__name__}）：{os.path.basename(path)}'})
    return None


def _load_hexes(static_dir, issues):
    path = os.path.join(static_dir, 'hexes_db.json')
    try:
        with open(path, 'r', encoding='utf-8') as f:
            raw = json.load(f)
    except FileNotFoundError:
        issues.append({'level': 'warning', 'scope': 'hexes',
                       'message': '缺少 hexes_db.json：推荐页的海克斯三色选择器将不可用'})
        return {}
    except Exception as e:
        issues.append({'level': 'error', 'scope': 'hexes',
                       'message': f'hexes_db.json 解析失败：{e}'})
        return {}
    out = {}
    total = 0
    names = []
    for t in HEX_TIERS:
        for n in (raw.get(t) or []):
            out[hex_key(n)] = t
            names.append(n)
            total += 1
    out['__total__'] = total

    # 拼音索引：首字母必须是 A-Z 或 #，且覆盖全部条目；缺失时前端会退化到浏览器中文排序
    initials = raw.get('initials') or {}
    pinyin = raw.get('pinyin') or {}
    if not initials:
        issues.append({'level': 'warning', 'scope': 'hexes',
                       'message': '缺少 initials 拼音首字母索引：海克斯无法按 A-Z 分组，可跑 python build_hex_index.py 生成'})
    else:
        missing = [n for n in names if n not in initials]
        bad = [n for n, v in initials.items() if v not in ('#', *list('ABCDEFGHIJKLMNOPQRSTUVWXYZ'))]
        if missing:
            issues.append({'level': 'warning', 'scope': 'hexes',
                           'message': f'{len(missing)} 个海克斯缺首字母索引，例如：{missing[:3]}'})
        if bad:
            issues.append({'level': 'warning', 'scope': 'hexes',
                           'message': f'{len(bad)} 个首字母取值异常（应 A-Z 或 #），例如：{bad[:3]}'})
        if pinyin and len(pinyin) < len(names):
            issues.append({'level': 'info', 'scope': 'hexes',
                           'message': f'全拼索引覆盖 {len(pinyin)}/{len(names)} 条，其余按名称排序'})
    return out


def _load_equips(static_dir, issues):
    """装备库：成装 + 散件。缺失时只降级「装备运用」，不影响其他功能。"""
    path = os.path.join(static_dir, 'equips_db.json')
    try:
        with open(path, 'r', encoding='utf-8') as f:
            raw = json.load(f)
    except FileNotFoundError:
        issues.append({'level': 'warning', 'scope': 'equips',
                       'message': '缺少 equips_db.json：推荐页的「已有装备」与装备调整建议将不可用'})
        return {}
    except Exception as e:
        issues.append({'level': 'error', 'scope': 'equips',
                       'message': f'equips_db.json 解析失败：{e}'})
        return {}
    fin = raw.get('finished') or {}
    comp = raw.get('components') or {}
    for name, entry in fin.items():
        if entry.get('cls') not in ('carry', 'tank', 'mana', 'misc'):
            issues.append({'level': 'warning', 'scope': 'equips',
                           'message': f'装备「{name}」缺少用途归类（cls）'})
        if len(entry.get('recipe') or []) != 2:
            issues.append({'level': 'warning', 'scope': 'equips',
                           'message': f'装备「{name}」的合成配方不是 2 件'})
    return {'finished': fin, 'components': comp, '__counts__': (len(fin), len(comp))}


def _load_trait_rewards(static_dir, issues):
    """羁绊层数机制（真实伤害 / 高能流行）：缺失只影响卡片上的层数区块。"""
    path = os.path.join(static_dir, 'trait_rewards.json')
    try:
        with open(path, 'r', encoding='utf-8') as f:
            raw = json.load(f)
    except FileNotFoundError:
        issues.append({'level': 'warning', 'scope': 'trait_rewards',
                       'message': '缺少 trait_rewards.json：真实伤害 / 高能流行的层数奖励区块将不可用'})
        return {}
    except Exception as e:
        issues.append({'level': 'error', 'scope': 'trait_rewards',
                       'message': f'trait_rewards.json 解析失败：{e}'})
        return {}
    traits = raw.get('traits') or {}
    for name, info in traits.items():
        if not info.get('tiers'):
            issues.append({'level': 'error', 'scope': 'trait_rewards',
                           'message': f'羁绊「{name}」的层数分档为空'})
        if not info.get('prefix'):
            issues.append({'level': 'warning', 'scope': 'trait_rewards',
                           'message': f'羁绊「{name}」缺少官方机制说明（prefix）'})
        rw = info.get('rewards')
        if not rw:
            issues.append({'level': 'warning', 'scope': 'trait_rewards',
                           'message': f'羁绊「{name}」缺少每档奖励清单（rewards）'})
            continue
        if rw.get('kind') not in ('threshold', 'probability'):
            issues.append({'level': 'error', 'scope': 'trait_rewards',
                           'message': f'羁绊「{name}」的奖励类型 {rw.get("kind")} 不合法'})
        rtiers = rw.get('tiers') or []
        if not rtiers:
            issues.append({'level': 'error', 'scope': 'trait_rewards',
                           'message': f'羁绊「{name}」的奖励档位为空'})
        layers = [t.get('layer') for t in rtiers]
        if layers != sorted(set(layers)):
            issues.append({'level': 'error', 'scope': 'trait_rewards',
                           'message': f'羁绊「{name}」的奖励层数未严格递增：{layers}'})
        for t in rtiers:
            rows = t.get('rows') or []
            if not rows or any(not r.get('items') for r in rows):
                issues.append({'level': 'error', 'scope': 'trait_rewards',
                               'message': f'羁绊「{name}」{t.get("layer")} 层：奖励行为空'})
                continue
            if rw.get('kind') == 'probability' and not t.get('truncated'):
                total = sum(r.get('pct') or 0 for r in rows)
                if abs(total - 100) > 0.5:
                    issues.append({'level': 'error', 'scope': 'trait_rewards',
                                   'message': f'羁绊「{name}」{t.get("layer")} 层：概率合计 {total}% ≠ 100%'})
        for layer in rw.get('missing') or []:
            issues.append({'level': 'info', 'scope': 'trait_rewards',
                           'message': f'羁绊「{name}」{layer} 层奖励原图未收录（图在此处截断，未补写）'})
    return traits


def validate_all(static_dir=None, user_dir=None):
    """返回 {'errors': [...], 'warnings': [...], 'stats': {...}}"""
    static_dir = static_dir or os.path.dirname(os.path.abspath(__file__))
    user_dir = user_dir or static_dir

    def res(name):
        return os.path.join(static_dir, name)

    def usr(name):
        return os.path.join(user_dir, name)

    issues = []
    stat_dir = static_dir

    champions = _load(os.path.join(stat_dir, 'champions_db.json'), 'champions', issues) or {}
    traits = _load(os.path.join(stat_dir, 'traits_db.json'), 'traits', issues) or {}
    items = _load(os.path.join(stat_dir, 'items_db.json'), 'items', issues) or {}
    hexes = _load_hexes(stat_dir, issues)
    equips = _load_equips(stat_dir, issues)
    trait_rewards = _load_trait_rewards(stat_dir, issues)

    # 用户存档优先，与引擎的读写分离一致
    comps_path = usr('meta_comps.json')
    if not os.path.exists(comps_path):
        comps_path = res('meta_comps.json')
    comps = _load(comps_path, 'meta_comps', issues) or {}

    scoring = _load(os.path.join(stat_dir, 'scoring.json'), 'scoring', issues) or {}
    scoring_weights = scoring.get('trait_weights') or {}
    default_weights = scoring.get('default_weights') or {}

    # ---------- 弈子 ----------
    for name, data in champions.items():
        if not isinstance(data, dict):
            issues.append({'level': 'error', 'scope': 'champions', 'message': f'弈子「{name}」结构异常'})
            continue
        cost = data.get('cost')
        if cost not in COST_RANGE:
            issues.append({'level': 'error', 'scope': 'champions',
                           'message': f'弈子「{name}」费用 {cost} 超出 1~7'})
        if not data.get('avatar'):
            issues.append({'level': 'warning', 'scope': 'champions', 'message': f'弈子「{name}」缺少头像'})
        for t in data.get('traits', []):
            if t not in traits:
                issues.append({'level': 'error', 'scope': 'champions',
                               'message': f'弈子「{name}」引用了不存在的羁绊「{t}」'})

    # ---------- 羁绊 ----------
    for name, data in traits.items():
        if not isinstance(data, dict):
            issues.append({'level': 'error', 'scope': 'traits', 'message': f'羁绊「{name}」结构异常'})
            continue
        bps = data.get('breakpoints')
        if not isinstance(bps, list) or not bps:
            issues.append({'level': 'error', 'scope': 'traits', 'message': f'羁绊「{name}」缺少 breakpoints'})
            continue
        weights = scoring_weights.get(name) or data.get('power_weights') or default_weights
        for bp in bps:
            if str(bp) not in {str(k) for k in weights}:
                issues.append({'level': 'error', 'scope': 'traits',
                               'message': f'羁绊「{name}」的 {bp} 人档位缺少算力权重'})
        for m in data.get('members', []):
            if m not in champions:
                issues.append({'level': 'warning', 'scope': 'traits',
                               'message': f'羁绊「{name}」成员「{m}」不在弈子库中'})

    # ---------- 装备 ----------
    for name, data in items.items():
        if not isinstance(data, dict):
            issues.append({'level': 'error', 'scope': 'items', 'message': f'装备「{name}」结构异常'})
            continue
        if not data.get('icon'):
            issues.append({'level': 'warning', 'scope': 'items', 'message': f'装备「{name}」缺少图标'})
        # recipe 存的是合成散件图标 URL，逐件核对数量与可用性（不做名称反查）
        recipe = data.get('recipe')
        if recipe is not None:
            if not isinstance(recipe, list) or len(recipe) != 2:
                issues.append({'level': 'error', 'scope': 'items',
                               'message': f'装备「{name}」的合成散件应为 2 件'})
            elif any((not isinstance(p, str)) or not p.strip() for p in recipe):
                issues.append({'level': 'error', 'scope': 'items',
                               'message': f'装备「{name}」的合成散件存在空值'})

    # ---------- 阵容 ----------
    tier_counter = {}
    for comp_name, comp in comps.items():
        if not isinstance(comp, dict):
            issues.append({'level': 'error', 'scope': 'meta_comps', 'message': f'阵容「{comp_name}」结构异常'})
            continue

        tier_counter[comp.get('tier', '未标注')] = tier_counter.get(comp.get('tier', '未标注'), 0) + 1

        for field in REQUIRED_COMP_FIELDS:
            if field not in comp or comp[field] in ('', [], None):
                issues.append({'level': 'error', 'scope': 'meta_comps',
                               'message': f'阵容「{comp_name}」缺字段「{field}」'})

        core = comp.get('core_units') or []
        if not isinstance(core, list) or not core:
            issues.append({'level': 'error', 'scope': 'meta_comps',
                           'message': f'阵容「{comp_name}」core_units 为空'})
            core = []
        if len(core) > MAX_BOARD_UNITS:
            # board_layout 会自动把超出的子转成替补并在 UI 标注，故降为说明而非告警
            issues.append({'level': 'info', 'scope': 'meta_comps',
                           'message': f'阵容「{comp_name}」核心棋子 {len(core)} 个，超过棋盘上限 {MAX_BOARD_UNITS}；'
                                      f'已自动把 {len(core) - MAX_BOARD_UNITS} 子标为替补并在页面提示'})
        if len(set(core)) != len(core):
            issues.append({'level': 'warning', 'scope': 'meta_comps',
                           'message': f'阵容「{comp_name}」core_units 存在重复项'})
        for u in core:
            if u not in champions:
                issues.append({'level': 'error', 'scope': 'meta_comps',
                               'message': f'阵容「{comp_name}」的核心棋子「{u}」不存在'})

        for role in ('main_carry', 'main_tank'):
            unit = comp.get(role)
            if unit and core and unit not in core:
                issues.append({'level': 'error', 'scope': 'meta_comps',
                               'message': f'阵容「{comp_name}」的 {role}「{unit}」不在 core_units 中'})
            if unit and unit not in champions:
                issues.append({'level': 'error', 'scope': 'meta_comps',
                               'message': f'阵容「{comp_name}」的 {role}「{unit}」不存在'})

        for item_field in ('main_carry_items', 'main_tank_items'):
            item_list = comp.get(item_field) or []
            if not isinstance(item_list, list):
                issues.append({'level': 'error', 'scope': 'meta_comps',
                               'message': f'阵容「{comp_name}」的 {item_field} 不是列表'})
                continue
            if len(item_list) > MAX_ITEMS_PER_CARRY:
                issues.append({'level': 'warning', 'scope': 'meta_comps',
                               'message': f'阵容「{comp_name}」的 {item_field} 有 {len(item_list)} 件，超过 {MAX_ITEMS_PER_CARRY} 件上限'})
            for it in item_list:
                if it not in items:
                    issues.append({'level': 'error', 'scope': 'meta_comps',
                                   'message': f'阵容「{comp_name}」的装备「{it}」不存在'})

        for h in comp.get('re-hks') or []:
            if hexes and hex_key(h) not in hexes:
                if h in LEGACY_HEX_NAMES:
                    issues.append({'level': 'info', 'scope': 'meta_comps',
                                   'message': f'阵容「{comp_name}」的海克斯「{h}」为旧赛季名录，本季官方表无同名条目（{LEGACY_HEX_NAMES[h]}），保留原文不参与匹配'})
                else:
                    issues.append({'level': 'warning', 'scope': 'meta_comps',
                                   'message': f'阵容「{comp_name}」的海克斯「{h}」在海克斯库中找不到（推荐页无法点选，匹配时会漏）'})

        for t in comp.get('traits') or []:
            if resolve_trait(t, traits) is None:
                issues.append({'level': 'error', 'scope': 'meta_comps',
                               'message': f'阵容「{comp_name}」的羁绊「{t}」在羁绊库中找不到对应名称'})

        hr = comp.get('hard_requirements')
        if not isinstance(hr, dict):
            issues.append({'level': 'warning', 'scope': 'meta_comps',
                           'message': f'阵容「{comp_name}」缺少 hard_requirements'})

        # 装备库对账：推荐装必须能在 equips_db 里查到，否则「装备运用」会拿不到属性
        fin_equips = (equips or {}).get('finished') or {}
        if fin_equips:
            for it in list(comp.get('main_carry_items') or []) + list(comp.get('main_tank_items') or []):
                if it not in fin_equips:
                    issues.append({'level': 'warning', 'scope': 'equips',
                                   'message': f'阵容「{comp_name}」的推荐装「{it}」不在装备库中，无法给出属性建议'})

        # 站位图自检：核心棋子要全部落格，且同一格不能塞两个人
        if board_check and (comp.get('core_units') or []):
            try:
                board = board_check(comp, champions)
                placed = [u['name'] for u in board.get('units') or []]
                bench = board.get('bench') or []
                # 超编棋子已明确转为替补，不算「漏摆」
                missing = [u for u in (comp.get('core_units') or []) if u not in placed and u not in bench]
                if missing:
                    issues.append({'level': 'error', 'scope': 'board',
                                   'message': f'阵容「{comp_name}」的站位图漏了 {len(missing)} 个棋子：{"、".join(missing[:4])}'})
                names = [n for row in board.get('cells') or [] for n in row if n]
                if len(names) != len(set(names)):
                    issues.append({'level': 'error', 'scope': 'board',
                                   'message': f'阵容「{comp_name}」的站位图有棋子叠在同一格'})
                # 与 units 数量对不对得上是关键：少了就说明有棋子被挤掉
                if len(names) != len(placed):
                    issues.append({'level': 'error', 'scope': 'board',
                                   'message': f'阵容「{comp_name}」的站位图落了 {len(names)} 格，但有 {len(placed)} 个棋子'})
            except Exception as e:
                issues.append({'level': 'warning', 'scope': 'board',
                               'message': f'阵容「{comp_name}」站位图生成失败：{e}'})

    # ---------- 官方数据差异对账 ----------
    # 「0 错 0 警」不等于「与官方完全一致」。把 season_diff.json 里的羁绊差异
    # 显式记成 info，让实验室与 /api/health 都能看见，而不是被自检全绿掩盖。
    try:
        diff_path = os.path.join(stat_dir, 'season_diff.json')
        if os.path.exists(diff_path):
            with open(diff_path, encoding='utf-8') as f:
                diff = json.load(f)
            td = (diff.get('categories') or {}).get('trait') or {}
            added = td.get('added') or []
            removed = td.get('removed') or []
            if added or removed:
                issues.append({
                    'level': 'info', 'scope': 'official_diff',
                    'message': '羁绊与官方 %s 对账：官方 %s / 本地 %s；官方新增「%s」，本地多出「%s」。'
                               '人工撰写内容，未自动覆盖，详见 season_diff.json。'
                               % (diff.get('version', '?'), td.get('official', '?'),
                                  td.get('local', len(traits)),
                                  '、'.join(added) or '无', '、'.join(removed) or '无')
                })
    except Exception as e:
        issues.append({'level': 'info', 'scope': 'official_diff',
                       'message': '赛季差异清单读取跳过：%s' % e})

    stats = {
        'comps': len(comps),
        'champions': len(champions),
        'traits': len(traits),
        'items': len(items),
        'hexes': hexes.get('__total__', 0),
        'trait_rewards': len(trait_rewards or {}),
        'tiers': dict(sorted(tier_counter.items())),
        'scoring_version': scoring.get('version', 'unknown'),
    }

    errors = [i for i in issues if i['level'] == 'error']
    warnings = [i for i in issues if i['level'] == 'warning']
    infos = [i for i in issues if i['level'] == 'info']
    return {'errors': errors, 'warnings': warnings, 'infos': infos, 'stats': stats}


def print_report(report, limit=40):
    stats = report['stats']
    print('=' * 56)
    print('数据自检 · 弈枢 PIVOT / S19')
    print('=' * 56)
    print(f"阵容 {stats['comps']} 套 | 弈子 {stats['champions']} 名 | "
          f"羁绊 {stats['traits']} 个 | 装备 {stats['items']} 件 | "
          f"海克斯 {stats['hexes']} 个 | 评分配置 {stats['scoring_version']}")
    if stats['tiers']:
        print('梯队分布：' + ' / '.join(f'{k} {v}' for k, v in stats['tiers'].items()))
    print('-' * 56)

    for label, key in (('错误', 'errors'), ('告警', 'warnings'), ('说明', 'infos')):
        rows = report.get(key) or []
        print(f'{label}：{len(rows)} 条')
        for row in rows[:limit]:
            print(f"  [{row['scope']}] {row['message']}")
        if len(rows) > limit:
            print(f'  ... 另有 {len(rows) - limit} 条未显示')
    print('=' * 56)
    return len(report['errors'])


if __name__ == '__main__':
    result = validate_all()
    exit_code = print_report(result)
    sys.exit(1 if exit_code else 0)
