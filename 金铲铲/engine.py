# -*- coding: utf-8 -*-
"""推演引擎：桌面版（builder.py）与网页版（web/server.py）共用同一份实现。

只依赖标准库；数据目录由调用方传入，因此既能读本地工程目录，也能读部署沙箱目录。
"""

import itertools
import json
import os
import re

try:
    from scoring import ScoringConfig
except Exception:  # 缺少评分模块时回退到 traits_db 内联权重
    ScoringConfig = None


# 阵容库里沿用的社区简称 -> 官方正式名。只收「能确定是同一个」的；
# 拿不准的（如只写「珠光莲花」而官方有 I/II 两版）交给归一化规则统一处理。
HEX_ALIAS = {
    'DD街区': '嘀嘀街区',
    'D个痛快': '嘀个痛快！ I',
    '8级D干的传说': '8级嘀干的传说',
    '八级D干的传说': '8级嘀干的传说',
    '战时补给反曲之攻': '战时补给：反曲之弓',   # 阵容库里的错字（攻/弓）
}

# 尾部等级标记：I/II/III、ⅠⅡⅢ、阿拉伯数字、加号
_HEX_TAIL = re.compile(r'(I{1,3}|IV|V|[ⅠⅡⅢ]|[0-9]+|\++)$')
_HEX_PUNCT = re.compile(r'[\s：:，,！!、·\-—]+')


def _hex_norm(name):
    """别名 + 去标点，保留尾部的等级后缀（I/II/III）。"""
    if not isinstance(name, str):
        return ''
    n = HEX_ALIAS.get(name.strip(), name.strip())
    return _HEX_PUNCT.sub('', n)


def hex_key(name):
    """把海克斯名折成「去掉等级」的匹配 key。

    官方名常带等级后缀（「潘朵拉的装备 II」），阵容库则习惯写不带后缀的
    俗称（「珠光莲花」），两边折成同一个 key 才能比得上。
    注意：这是**宽松** key，只用于兜底和计数；精确匹配请用 hex_exact()。
    """
    n = _hex_norm(name)
    prev = None
    while prev != n:
        prev = n
        n = _HEX_TAIL.sub('', n)
    return n


def hex_exact(name):
    """保留等级后缀的**精确** key：I / II / III 视为不同海克斯。"""
    return _hex_norm(name)


_TIER_ROMAN = {'Ⅰ': 'I', 'Ⅱ': 'II', 'Ⅲ': 'III', 'Ⅳ': 'IV', 'Ⅴ': 'V'}
_TIER_DIGIT = {'1': 'I', '2': 'II', '3': 'III', '4': 'IV', '5': 'V'}


def hex_tier(name):
    """取出等级标记（I/II/III、1/2/3、+），无标记返回空串。"""
    n = _hex_norm(name)
    m = _HEX_TAIL.search(n)
    if not m:
        return ''
    t = m.group(1)
    t = _TIER_ROMAN.get(t, t)
    return _TIER_DIGIT.get(t, t.upper())


class TFTSearchEngine:
    def __init__(self, static_dir, user_dir=None):
        self.static_dir = os.path.abspath(static_dir)
        self.user_dir = os.path.abspath(user_dir or static_dir)

        def resource_path(name):
            return os.path.join(self.static_dir, name)

        def user_data_path(name):
            return os.path.join(self.user_dir, name)

        try:
            with open(resource_path('champions_db.json'), 'r', encoding='utf-8') as f:
                self.champions = json.load(f)
        except Exception as e:
            print(f"champions_db加载警告: {e}")
            self.champions = {}

        try:
            with open(resource_path('traits_db.json'), 'r', encoding='utf-8') as f:
                self.traits = json.load(f)
        except Exception as e:
            print(f"traits_db加载警告: {e}")
            self.traits = {}

        # 读写分离逻辑：优先读取用户自定义的存档，若无则读取打包自带的默认存档
        try:
            with open(user_data_path('meta_comps.json'), 'r', encoding='utf-8') as f:
                self.meta_comps = json.load(f)
        except Exception:
            try:
                with open(resource_path('meta_comps.json'), 'r', encoding='utf-8') as f:
                    self.meta_comps = json.load(f)
            except Exception as e:
                print(f"meta_comps加载警告: {e}")
                self.meta_comps = {}

        # 评分权重外置：scoring.json 为唯一数据源，缺失时回退到 traits_db 内联权重
        self.scoring = ScoringConfig(resource_path) if ScoringConfig else None
        if self.scoring:
            for w in self.scoring.load_warnings:
                print(f"评分配置警告: {w}")

        # 装备库：站位图与「我用有的装备怎么调」都靠它，缺失时降级为空
        self.equips = {}
        try:
            with open(resource_path('equips_db.json'), 'r', encoding='utf-8') as f:
                self.equips = json.load(f)
        except Exception as e:
            print(f"equips_db加载警告（装备建议降级）: {e}")

        # 羁绊层数奖励（真实伤害 / 高能流行）：官方 race.js 解析结果
        self.trait_rewards = {}
        try:
            with open(resource_path('trait_rewards.json'), 'r', encoding='utf-8') as f:
                self.trait_rewards = (json.load(f) or {}).get('traits') or {}
        except Exception as e:
            print(f"trait_rewards加载警告（层数奖励降级）: {e}")

    # 阵容里的羁绊写作「高能流行5」，末尾数字是本局层数
    _TRAIT_LAYER = re.compile(r'^(.*?)(\d+)$')

    def _trait_layer(self, entry):
        m = self._TRAIT_LAYER.match(str(entry or '').strip())
        if not m:
            return str(entry or '').strip(), None
        return m.group(1), int(m.group(2))

    def comp_trait_rewards(self, comp_data):
        """只返回这套阵容里涉及「有层数机制」的羁绊，附带当前层数。"""
        out = []
        for entry in comp_data.get('traits') or []:
            base, layer = self._trait_layer(entry)
            info = self.trait_rewards.get(base)
            if not info:
                continue
            bps = info.get('breakpoints') or []
            out.append({
                'name': base,
                'entry': entry,
                'layer': layer,
                'mode': info.get('mode'),
                'unit': info.get('unit'),
                'breakpoints': bps,
                'active': bool(layer and bps and layer >= min(bps)),
                'tiers': info.get('tiers'),
                'gain': info.get('gain'),
                'cashout_every': info.get('cashout_every'),
                'sides': info.get('sides'),
                'prefix': info.get('prefix'),
                'rewards': info.get('rewards'),
                'note': '层数效果 / 累积公式取自官方文案；每档奖励清单取自用户提供的热力值阈值文本与《真实伤害奖励总览》图。',
            })
        return out

    def decorate_comp(self, name, data, owned_items=None):
        """把一套阵容补齐成前端可直接渲染的完整载荷（站位图 + 装备运用）。"""
        import items_advice
        try:
            board = items_advice.board_layout(data, self.champions)
        except Exception as e:
            board = {'rows': 4, 'cols': 7, 'cells': [], 'units': [], 'note': f'站位解析失败: {e}'}
        try:
            plan = items_advice.item_plan(data, owned_items, self.equips)
        except Exception as e:
            plan = {'owned': owned_items or [], 'lanes': [], 'combine': [],
                    'summary': {'have': 0, 'swap': 0, 'need': 0}, 'note': f'装备建议失败: {e}'}
        return {
            "comp_name": name,
            "tier": data.get('tier', ''),
            "core_units": data.get('core_units', []),
            "traits": data.get('traits', []),
            "re-hks": data.get('re-hks', []),
            "positioning": data.get('positioning', ''),
            "gameplay": data.get('gameplay', ''),
            "main_carry": data.get('main_carry', ''),
            "main_carry_items": data.get('main_carry_items', []),
            "main_tank": data.get('main_tank', ''),
            "main_tank_items": data.get('main_tank_items', []),
            "hard_requirements": data.get('hard_requirements', {}),
            "board_layout": board,
            "item_plan": plan,
            "trait_rewards": self.comp_trait_rewards(data),
        }

    def _weights_for(self, trait, entry):
        if self.scoring:
            return self.scoring.weights_for(trait, entry)
        return entry.get('power_weights', {})

    def dataset_stats(self):
        """当前内存数据的规模与梯队分布，供 /api/config 使用"""
        tiers = {}
        for data in self.meta_comps.values():
            tier = data.get('tier', '未标注')
            tiers[tier] = tiers.get(tier, 0) + 1
        order = ['T0', 'T0.5', 'T1', 'T1.5', 'T2']
        ordered = {k: tiers[k] for k in order if k in tiers}
        for k in sorted(tiers):
            if k not in ordered:
                ordered[k] = tiers[k]
        return {
            'comps': len(self.meta_comps),
            'champions': len(self.champions),
            'traits': len(self.traits),
            'items': self._items_count(),
            'tiers': ordered,
        }

    def _items_count(self):
        try:
            with open(os.path.join(self.static_dir, 'items_db.json'), 'r', encoding='utf-8') as f:
                return len(json.load(f))
        except Exception:
            return 0

    def _hex_keys(self, raw_input):
        """返回 {宽松 key: 原始写法}，便于回显点选的名字。"""
        out = {}
        for name in self._parse_features(raw_input):
            k = hex_key(name)
            if k and k not in out:
                out[k] = name
        return out

    def _hex_index(self, raw_input):
        """两级索引：exact 是精确 key（带等级），loose 是宽松 key → [(等级, 原名)]。"""
        exact, loose = {}, {}
        for name in self._parse_features(raw_input):
            ek, lk = hex_exact(name), hex_key(name)
            if ek and ek not in exact:
                exact[ek] = name
            if lk:
                bucket = loose.setdefault(lk, [])
                if all(n != name for _, n in bucket):
                    bucket.append((hex_tier(name), name))
        return exact, loose

    def _parse_features(self, raw_input):
        if not raw_input: return set()
        if isinstance(raw_input, str): raw_input = [raw_input]
        token_set = set()
        for item in raw_input:
            normalized = item.replace('，', ',').replace('、', ',')
            tokens = [t.strip() for t in normalized.split(',') if t.strip()]
            token_set.update(tokens)
        return token_set

    def calculate_score(self, board):
        trait_counts = {}
        unique_board = list(set(board))

        for unit in unique_board:
            if unit not in self.champions: continue
            for t in self.champions[unit].get('traits', []):
                trait_counts[t] = trait_counts.get(t, 0) + 1

        total_score = 0
        active_details = {}
        active_count = 0
        has_core_trait = 0

        for trait, count in trait_counts.items():
            if trait in self.traits:
                if count >= 3:
                    has_core_trait = 1
                breakpoints = sorted(self.traits[trait]['breakpoints'], reverse=True)
                weights = self._weights_for(trait, self.traits[trait])
                for bp in breakpoints:
                    if count >= bp:
                        score = weights.get(str(bp), 0)
                        total_score += score
                        active_details[f"{trait}({count}/{bp})"] = score
                        active_count += 1
                        break
        return total_score, active_details, active_count, has_core_trait

    def find_best_transitions(self, owned_units, target_pop=6, max_cost=3, top_n=2):
        try:
            target_pop = int(target_pop)
        except (ValueError, TypeError):
            target_pop = 6

        clean_owned = []
        for u in owned_units:
            if u in self.champions and u not in clean_owned:
                clean_owned.append(u)

        missing_slots = target_pop - len(clean_owned)

        if missing_slots > 4:
            raise ValueError(f"系统限制：目标 {target_pop} 人口推演需至少锁定 {target_pop - 4} 张底牌变量")

        if missing_slots <= 0:
            score, details, count, has_core = self.calculate_score(clean_owned)
            return [{"board": clean_owned, "score": score, "details": details, "active_count": count}]

        candidates = [
            name for name, data in self.champions.items()
            if data.get('cost', 1) <= max_cost and name not in clean_owned
        ]

        best_by_sig = {}
        for combo in itertools.combinations(candidates, missing_slots):
            test_board = clean_owned + list(combo)
            score, details, active_count, has_core_trait = self.calculate_score(test_board)

            signature = tuple(sorted([k.split('(')[0] for k in details.keys()]))
            current_metrics = (has_core_trait, active_count, score)

            if signature not in best_by_sig:
                best_by_sig[signature] = {
                    "board": test_board, "score": score, "details": details,
                    "active_count": active_count, "has_core_trait": has_core_trait,
                    "_metrics": current_metrics
                }
            else:
                if current_metrics > best_by_sig[signature]["_metrics"]:
                    best_by_sig[signature].update({
                        "board": test_board, "score": score, "details": details,
                        "active_count": active_count, "has_core_trait": has_core_trait,
                        "_metrics": current_metrics
                    })

        unique_transitions = list(best_by_sig.values())
        unique_transitions.sort(key=lambda x: x['_metrics'], reverse=True)

        for r in unique_transitions:
            r.pop('_metrics', None)

        return unique_transitions[:top_n]

    def generate_flex_comps(self, owned_units, target_pop=8, top_n=2):
        if len(owned_units) >= target_pop:
            return []

        beams = [owned_units]
        while len(beams[0]) < target_pop:
            new_beams = []
            for board in beams:
                candidates = [c for c in self.champions if c not in board]
                for cand in candidates:
                    test_board = board + [cand]
                    score, details, active_count, has_core_trait = self.calculate_score(test_board)
                    cost_bias = sum(self.champions[u].get('cost', 1) for u in test_board)

                    new_beams.append({
                        "board": test_board,
                        "score": score,
                        "details": details,
                        "active_count": active_count,
                        "has_core_trait": has_core_trait,
                        "cost_bias": cost_bias
                    })

            new_beams.sort(key=lambda x: (x['has_core_trait'], x['active_count'], x['score'], x['cost_bias']),
                           reverse=True)

            unique_beams = []
            seen_boards = set()
            for b in new_beams:
                b_set = frozenset(b['board'])
                if b_set not in seen_boards:
                    seen_boards.add(b_set)
                    unique_beams.append(b)
                if len(unique_beams) >= 5:
                    break
            beams = [b['board'] for b in unique_beams]

        final_results = []
        for b in unique_beams[:top_n]:
            is_95 = b['cost_bias'] >= (target_pop * 3.5)
            final_results.append({
                "comp_name": "自创拼多多九五" if is_95 else "自创高收益过渡",
                "core_units": b['board'],
                "score": b['score'],
                "active_count": b['active_count'],
                "details": b['details']
            })
        return final_results

    def recommend_comps(self, user_hextechs, owned_units, top_n=3, owned_items=None):
        user_exact, user_loose = self._hex_index(user_hextechs)
        user_unit_set = set(owned_units)

        results = []
        tier_weights = self.scoring.tier_base if self.scoring else {"T0": 30, "T0.5": 20, "T1": 10, "T1.5": 5, "T2": 0}

        for comp_name, comp_data in self.meta_comps.items():
            target_exact, target_loose = self._hex_index(comp_data.get('re-hks', []))
            target_unit_set = set(comp_data.get('core_units', []))

            # 精确匹配（含 I/II/III）优先；只有阵容库没写等级时才放宽到同名任意等级。
            # 命中一律回显用户点选时的原始写法。
            hex_matches = {}
            for ek, target_name in target_exact.items():
                if ek in user_exact:
                    hex_matches[target_name] = user_exact[ek]
                    continue
                cands = user_loose.get(hex_key(target_name), [])
                if not cands:
                    continue
                target_tier = hex_tier(target_name)
                if target_tier:
                    # 阵容库写了等级：只接受用户未写等级的输入，避免 I 冒充 II
                    free = [n for t, n in cands if not t]
                    if free:
                        hex_matches[target_name] = free[0]
                else:
                    hex_matches[target_name] = cands[0][1]
            unit_matches = user_unit_set.intersection(target_unit_set)

            w_hex = self.scoring.fit_hex if self.scoring else 50
            w_unit = self.scoring.fit_unit if self.scoring else 20
            base_score = tier_weights.get(comp_data.get('tier', 'T2'), 0)
            fit_score = (len(hex_matches) * w_hex) + (len(unit_matches) * w_unit) + base_score

            if fit_score > base_score:
                item = self.decorate_comp(comp_name, comp_data, owned_items)
                item.update({
                    "fit_score": fit_score,
                    "fit_breakdown": {
                        "hex_hits": len(hex_matches) * w_hex,
                        "unit_hits": len(unit_matches) * w_unit,
                        "tier_base": base_score
                    },
                    "hex_hits": list(hex_matches.values()),
                    "unit_hits": list(unit_matches),
                })
                results.append(item)

        results.sort(key=lambda x: x['fit_score'], reverse=True)
        return results[:top_n]
