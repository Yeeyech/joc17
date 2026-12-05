# -*- coding: utf-8 -*-
"""阵容的「站位示意图」与「装备运用建议」。

两块能力都只做可解释的推导，不编造数据：

1. board_layout(comp, champions)
   棋盘 4 排 × 7 列（1 排 = 最前排）。先解析阵容自带的 positioning 文案里
   「前排 / 第二排 / 后排 / 沉底 / 侧翼 / 贴身 / 中央」等关键词，落到具体
   弈子；文案没提到的再按角色补位（主坦前排、主C后排、其余中排）。
   解析来源会在结果里标出来，前端据此显示「按文案」还是「按角色补位」。

2. item_plan(comp, owned_items, equips)
   给定「你手上有什么装备」，对主C / 主坦的三个装备位逐个判定：
   - have：你正好有这件，直接上；
   - swap：缺这件，但你有一件同类（属性重叠）的，可以先顶上，并给出理由；
   - open：这件位你还没有合适的东西；
   - need：手上没有任何可替代的，并给出合成配方让你去找。
   另外给出「散件合成」提示：手上的散件正好能合出哪件成品。
"""

import re

# ---------- 站位 ----------

ROWS, COLS = 4, 7

ROW_RULES = [
    (('前二排', '第二排', '2排'), 2),
    (('第一排', '前排', '顶前', '最前', '顶住', '扛'), 1),
    (('最后一排', '后排', '沉底', '最后', '后方'), 4),
    (('中排', '中间', '中央', '中场'), 3),
]

SIDE_LEFT = ('左侧', '左翼', '左边', '左角', '偏左')
SIDE_RIGHT = ('右侧', '右翼', '右边', '右角', '偏右')
EDGE = ('侧翼', '夹角', '角落', '偏侧', '两角', '底角', '角')

# 只按句读切分；「、」不能切，否则「蒙多、奎桑提、蕾欧娜、芮尔顶前排」会被拆散，
# 导致只有紧挨关键词的那个弈子被识别成前排。
_CLAUSE_SPLIT = re.compile(r'[；;。，,\n]+')


def _clauses(text):
    return [c.strip() for c in _CLAUSE_SPLIT.split(text or '') if c.strip()]


def _row_of(clause):
    for kws, row in ROW_RULES:
        if any(k in clause for k in kws):
            return row
    return None


def _side_of(clause):
    if any(k in clause for k in SIDE_LEFT):
        return 'L'
    if any(k in clause for k in SIDE_RIGHT):
        return 'R'
    if any(k in clause for k in EDGE):
        return 'E'  # 角/侧翼，具体左右按排布时再定
    if any(k in clause for k in ('中央', '中间', '正中')):
        return 'C'
    return None


def board_layout(comp, champions=None):
    """返回 {rows:[[cell,...]], units:[...], source, note}。"""
    all_units = list(comp.get('core_units') or [])
    carry = comp.get('main_carry') or ''
    tank = comp.get('main_tank') or ''
    text = comp.get('positioning') or ''
    clauses = _clauses(text)

    # 棋盘最多上 10 子（人口上限）；多出来的明确标成替补，绝不静默丢子
    MAX_ON_BOARD = 10
    units, bench = all_units[:], []
    if len(units) > MAX_ON_BOARD:
        keep = [u for u in units if u in (carry, tank)][:MAX_ON_BOARD]
        for u in units:
            if len(keep) >= MAX_ON_BOARD:
                break
            if u not in keep:
                keep.append(u)
        bench = [u for u in units if u not in keep]
        units = keep

    placed = {}
    from_text = 0
    for u in units:
        role = 'carry' if u == carry else ('tank' if u == tank else 'other')
        row = side = None
        for c in clauses:
            if u in c:
                row = _row_of(c)
                side = _side_of(c)
                if row or side:
                    break
        src = 'text'
        if row is None:
            if role == 'tank':
                row = 1
            elif role == 'carry':
                row = 4
            else:
                row = 3
            src = 'role'
        else:
            from_text += 1
        # 主坦/主C 的角色位置兜底：文案说到前排却把主C放前排这类冲突，尊重文案
        placed[u] = {'name': u, 'role': role, 'row': row, 'side': side, 'src': src}

    # 贴身保护：同一个分句里出现「贴身」「保护 X」，把保护者挪到被保护者同排相邻列
    for c in clauses:
        if '贴身' not in c and '保护' not in c:
            continue
        names = [u for u in units if u in c]
        if len(names) < 2:
            continue
        ward = next((u for u in names if u == carry), names[-1])
        for u in names:
            if u == ward:
                continue
            placed[u]['row'] = placed[ward]['row']
            placed[u]['side'] = placed[ward]['side']
            placed[u]['attach'] = ward

    # 分排分列
    by_row = {}
    for u, info in placed.items():
        by_row.setdefault(info['row'], []).append(info)

    grid = [[None] * COLS for _ in range(ROWS)]
    order_c = [4, 3, 5, 2, 6, 1, 7]
    for row, infos in by_row.items():
        # 角/侧翼按左右交替分配，避免全挤在左边
        edge_l, edge_r = [], []
        for i in infos:
            if i['side'] == 'E':
                (edge_l if len(edge_l) <= len(edge_r) else edge_r).append(i)
        left = [i for i in infos if i['side'] == 'L'] + edge_l
        right = [i for i in infos if i['side'] == 'R'] + edge_r
        center = [i for i in infos if i not in left and i not in right]
        # 角位/侧翼先按左右两端铺开
        cols_taken = set()
        for i in left:
            for c in (1, 2, 3, 5, 6, 7):
                if c not in cols_taken:
                    i['col'] = c
                    cols_taken.add(c)
                    break
        for i in right:
            for c in (7, 6, 5, 3, 2, 1):
                if c not in cols_taken:
                    i['col'] = c
                    cols_taken.add(c)
                    break
        # 主坦、主C 优先占中间列
        center.sort(key=lambda i: (0 if i['role'] == 'tank' else 1 if i['role'] == 'carry' else 2, units.index(i['name'])))
        for i in center:
            for c in order_c:
                if c not in cols_taken:
                    i['col'] = c
                    cols_taken.add(c)
                    break
        for i in infos:
            r = i['row'] - 1
            c = i.get('col', 4) - 1
            if grid[r][c] is None:
                grid[r][c] = i
            else:
                for cc in order_c:
                    if grid[r][cc - 1] is None:
                        i['col'] = cc
                        grid[r][cc - 1] = i
                        break

    # 兜底：万一某排满了（7 格），把没落位的弈子挪到最近的空位，
    # 绝不静默丢子——棋盘实际 4 排 × 7 列共 28 格，阵容上限 10 子。
    for u in units:
        i = placed[u]
        if grid[i['row'] - 1][i.get('col', 4) - 1] is i:
            continue
        done = False
        for dr in (0, -1, 1, -2, 2):
            r = i['row'] - 1 + dr
            if not (0 <= r < ROWS):
                continue
            for c in order_c:
                if grid[r][c - 1] is None:
                    i['row'], i['col'] = r + 1, c
                    grid[r][c - 1] = i
                    done = True
                    break
            if done:
                break

    out_units = []
    for u in units:
        i = placed[u]
        info = {
            'name': u,
            'role': i['role'],
            'row': i['row'],
            'col': i.get('col', 4),
            'src': i['src'],
        }
        if champions and u in champions:
            info['avatar'] = champions[u].get('avatar', '')
            info['cost'] = champions[u].get('cost')
        if i.get('attach'):
            info['attach'] = i['attach']
        out_units.append(info)

    cells = [[None] * COLS for _ in range(ROWS)]
    for info in out_units:
        cells[info['row'] - 1][info['col'] - 1] = info['name']

    note = f'文案解析 {from_text} 子，其余 {len(units) - from_text} 子按角色补位'
    if bench:
        note += f'；原表 {len(all_units)} 子超编，{len(bench)} 子转替补：' + '、'.join(bench)
    return {
        'rows': ROWS, 'cols': COLS,
        'cells': cells,
        'units': out_units,
        'bench': bench,
        'source': 'text' if from_text == len(units) else 'mixed',
        'note': note,
    }


# ---------- 装备 ----------

TAG_CN = {
    'ad': '物理加成', 'ap': '法术加成', 'as': '攻速', 'crit': '暴击',
    'vamp': '全能吸血', 'amp': '伤害增幅', 'hp': '生命', 'armor': '护甲',
    'mr': '魔抗', 'mana': '回蓝',
}
ROLE_CN = {'carry': '主C', 'tank': '主坦', 'other': '其它'}


def _tags(entry):
    return set(entry.get('tags') or [])


def _overlap(a, b):
    """返回 (覆盖率, 共同属性标签)。覆盖率 = 共同标签 / 目标件标签数。"""
    ta, tb = _tags(a), _tags(b)
    if not ta or not tb:
        return 0.0, []
    shared = sorted(ta & tb, key=lambda k: list(TAG_CN).index(k) if k in TAG_CN else 99)
    return len(shared) / len(tb), shared


def _rec(equips, name):
    fin = (equips or {}).get('finished') or {}
    return fin.get(name)


def _recipe_hint(equips, name):
    e = _rec(equips, name)
    if not e:
        return ''
    r = e.get('recipe') or []
    return ' + '.join(r) if r else ''


def item_plan(comp, owned_items, equips):
    """把「我有的装备」映射到这套阵容的主C / 主坦装备位。"""
    owned = [x for x in (owned_items or []) if isinstance(x, str) and x.strip()]
    owned = [x.strip() for x in owned]
    fin = (equips or {}).get('finished') or {}
    comps = (equips or {}).get('components') or {}

    owned_finished = [x for x in owned if x in fin]
    owned_comp = [x for x in owned if x in comps]

    used = set()
    slots_by_lane = []
    lanes_meta = []
    for role, unit, targets in (
        ('carry', comp.get('main_carry') or '', comp.get('main_carry_items') or []),
        ('tank', comp.get('main_tank') or '', comp.get('main_tank_items') or []),
    ):
        lanes_meta.append((role, unit, targets))
        slots = []
        # 第一遍：先占「正好有」，再占「正式替代」，让最贴合的提升先拿到装备
        for target in targets:
            tgt = fin.get(target)
            if target in owned_finished and target not in used:
                slots.append({'target': target, 'status': 'have', 'use': target,
                              'why': '手上正好有这件'})
                used.add(target)
                continue
            best, best_sim, best_shared = None, 0.0, []
            if tgt:
                for cand in owned_finished:
                    if cand in used or cand in targets:
                        continue
                    entry = fin.get(cand)
                    if not entry or entry.get('cls') != tgt.get('cls'):
                        continue
                    sim, shared = _overlap(entry, tgt)
                    if shared and sim > best_sim:
                        best, best_sim, best_shared = cand, sim, shared
            if best and best_sim >= 0.5:
                slots.append({
                    'target': target, 'status': 'swap', 'use': best,
                    'sim': round(best_sim, 2),
                    'why': '同为' + '、'.join(TAG_CN.get(t, t) for t in best_shared[:3]) + '取向',
                })
                used.add(best)
            else:
                slots.append({'target': target, 'status': None, 'use': '',
                              'hint': _recipe_hint(equips, target)})
        slots_by_lane.append(slots)

    # 第二遍：剩余的装备位用「临时代用」补，已占用的装备不再重复出现
    for slots in slots_by_lane:
        for slot in slots:
            if slot['status'] is not None:
                continue
            tgt = fin.get(slot['target'])
            best, best_sim, best_shared = None, 0.0, []
            if tgt:
                for cand in owned_finished:
                    if cand in used:
                        continue
                    entry = fin.get(cand)
                    if not entry or entry.get('cls') != tgt.get('cls'):
                        continue
                    sim, shared = _overlap(entry, tgt)
                    if shared and sim > best_sim:
                        best, best_sim, best_shared = cand, sim, shared
            if best:
                slot.update({'status': 'alt', 'use': best, 'sim': round(best_sim, 2),
                             'why': '同为' + '、'.join(TAG_CN.get(t, t) for t in best_shared[:2]) + '取向，应急可顶，收益不如原装'})
            else:
                slot['status'] = 'need'

    lanes = [{'role': r, 'unit': u, 'slots': s}
             for (r, u, _), s in zip(lanes_meta, slots_by_lane)]

    # 散件合成：手上的散件（按件数计）正好能合出哪件成品
    combine = []
    for name, entry in fin.items():
        recipe = entry.get('recipe') or []
        if len(recipe) != 2:
            continue
        pool = list(owned_comp)
        ok = True
        for r in recipe:
            if r in pool:
                pool.remove(r)
            else:
                ok = False
                break
        if ok:
            is_target = (name in (comp.get('main_carry_items') or [])
                         or name in (comp.get('main_tank_items') or []))
            if is_target:
                verdict = 'target'
            elif name in used:
                verdict = 'used'
            else:
                verdict = 'extra'
            combine.append({'result': name, 'from': recipe,
                            'verdict': verdict,
                            'cls': entry.get('cls')})
    combine.sort(key=lambda x: {'target': 0, 'used': 1, 'extra': 2}[x['verdict']])

    have = sum(1 for l in lanes for s in l['slots'] if s['status'] == 'have')
    swap = sum(1 for l in lanes for s in l['slots'] if s['status'] == 'swap')
    alt = sum(1 for l in lanes for s in l['slots'] if s['status'] == 'alt')
    need = sum(1 for l in lanes for s in l['slots'] if s['status'] == 'need')

    return {
        'owned': owned,
        'owned_finished': owned_finished,
        'owned_components': owned_comp,
        'lanes': lanes,
        'combine': combine,
        'summary': {'have': have, 'swap': swap, 'alt': alt, 'need': need},
        'note': '替换建议按官方属性重合度给出，仅供取舍参考，不改变阵容推荐本身。' if owned else '左侧点选「已有装备」后，这里会给出这件阵容下的调整方案。',
    }
