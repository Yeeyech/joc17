# -*- coding: utf-8 -*-
"""评分权重加载器（单一数据源）。

所有权重都放在 scoring.json：
  - default_weights  缺失羁绊时的兜底档位分值
  - trait_weights    按羁绊名配置的分值（覆盖兜底）
  - tier_base_score  推荐打分里的梯队基础分
  - fit_weights      海克斯 / 弈子命中权重

旧版数据（traits_db.json 里仍带 power_weights）仍可读取，优先级：
scoring.json -> traits_db 内联值 -> default_weights
"""

import json

SCORING_FILE = 'scoring.json'

FALLBACK_DEFAULT_WEIGHTS = {"1": 10, "2": 15, "3": 30, "4": 50, "5": 80, "6": 65}
FALLBACK_TIER_BASE = {"T0": 30, "T0.5": 20, "T1": 10, "T1.5": 5, "T2": 0}
FALLBACK_FIT = {"hex": 50, "unit": 20}


class ScoringConfig:
    def __init__(self, path_resolver=None):
        self.path_resolver = path_resolver or (lambda name: name)
        self.version = 'unknown'
        self.note = ''
        self.default_weights = dict(FALLBACK_DEFAULT_WEIGHTS)
        self.trait_weights = {}
        self.tier_base = dict(FALLBACK_TIER_BASE)
        self.fit_hex = FALLBACK_FIT['hex']
        self.fit_unit = FALLBACK_FIT['unit']
        self.load_warnings = []
        self.reload()

    def reload(self):
        self.load_warnings = []
        path = self.path_resolver(SCORING_FILE)
        try:
            with open(path, 'r', encoding='utf-8') as f:
                raw = json.load(f)
        except FileNotFoundError:
            self.load_warnings.append(f'{SCORING_FILE} 不存在，使用内置兜底权重')
            return
        except Exception as e:
            self.load_warnings.append(f'{SCORING_FILE} 解析失败（{e}），使用内置兜底权重')
            return

        if not isinstance(raw, dict):
            self.load_warnings.append(f'{SCORING_FILE} 不是对象，使用内置兜底权重')
            return

        self.version = raw.get('version', 'unknown')
        self.note = raw.get('note', '')

        dw = raw.get('default_weights')
        if isinstance(dw, dict) and dw:
            self.default_weights = {str(k): v for k, v in dw.items()}

        tbs = raw.get('tier_base_score')
        if isinstance(tbs, dict) and tbs:
            self.tier_base = dict(tbs)

        fw = raw.get('fit_weights')
        if isinstance(fw, dict):
            self.fit_hex = fw.get('hex', self.fit_hex)
            self.fit_unit = fw.get('unit', self.fit_unit)

        tw = raw.get('trait_weights')
        if isinstance(tw, dict):
            clean = {}
            for name, weights in tw.items():
                if isinstance(weights, dict) and weights:
                    clean[name] = {str(k): v for k, v in weights.items()}
            self.trait_weights = clean

    def weights_for(self, trait_name, trait_entry=None):
        """按羁绊取名分表：scoring.json -> traits_db 内联 -> default_weights"""
        if trait_name in self.trait_weights:
            return self.trait_weights[trait_name]
        if isinstance(trait_entry, dict):
            inline = trait_entry.get('power_weights')
            if isinstance(inline, dict) and inline:
                return {str(k): v for k, v in inline.items()}
        return self.default_weights

    def tier_base_of(self, tier):
        return self.tier_base.get(tier, 0)

    def as_public_dict(self):
        """给前端的可读快照（不含任何内部路径）"""
        return {
            'version': self.version,
            'note': self.note,
            'default_weights': self.default_weights,
            'tier_base_score': self.tier_base,
            'fit_weights': {'hex': self.fit_hex, 'unit': self.fit_unit},
            'trait_count': len(self.trait_weights),
            'warnings': self.load_warnings,
        }
