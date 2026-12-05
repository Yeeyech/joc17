# -*- coding: utf-8 -*-
"""给 hexes_db.json 补「拼音首字母 / 全拼」索引，供三色海克斯按 A-Z 分组检索。

优先级：
1. 装了 pypinyin → 用它算全拼（准确，能正确处理多音字与生僻字）；
2. 没装 → 退回 GB2312 码位边界法（GB2312 一级汉字按拼音排序，只给首字母，全拼留空）。

生成结果直接写回 hexes_db.json 的两个新字段，不动原有 silver/gold/prismatic 顺序。
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, 'hexes_db.json')

# GB2312 一级汉字各声母的起始字（用于无 pypinyin 时的兜底）
GBK_BOUNDS = [
    ('A', '阿'), ('B', '八'), ('C', '嚓'), ('D', '咑'), ('E', '妸'),
    ('F', '发'), ('G', '旮'), ('H', '铪'), ('J', '亐'), ('K', '咔'),
    ('L', '垃'), ('M', '呣'), ('N', '拏'), ('O', '噢'), ('P', '妑'),
    ('Q', '七'), ('R', '呥'), ('S', '仨'), ('T', '他'), ('W', '屲'),
    ('X', '夕'), ('Y', '丫'), ('Z', '帀'),
]


def load_pinyin():
    try:
        from pypinyin import lazy_pinyin
        return lazy_pinyin
    except ImportError:
        return None


def gbk_initial(ch):
    try:
        code = int.from_bytes(ch.encode('gb2312'), 'big')
    except (UnicodeEncodeError, ValueError):
        return ''
    out = 'A'
    for letter, boundary in GBK_BOUNDS:
        try:
            b = int.from_bytes(boundary.encode('gb2312'), 'big')
        except (UnicodeEncodeError, ValueError):
            continue
        if code >= b:
            out = letter
        else:
            break
    return out


def initial_of(name, lazy_pinyin):
    if not name:
        return '#'
    first = name[0]
    if first.isascii() and first.isalpha():
        return first.upper()
    if not ('\u4e00' <= first <= '\u9fff'):
        return '#'
    if lazy_pinyin:
        py = lazy_pinyin(first)
        return py[0][0].upper() if py and py[0] else '#'
    return gbk_initial(first) or '#'


def full_pinyin(name, lazy_pinyin):
    if not lazy_pinyin:
        return ''
    return ''.join(lazy_pinyin(name)).lower()


def main():
    with open(PATH, encoding='utf-8') as f:
        db = json.load(f)

    lazy = load_pinyin()
    names = []
    for key in ('silver', 'gold', 'prismatic'):
        names.extend(db.get(key) or [])
    names = list(dict.fromkeys(names))

    initials, pinyin = {}, {}
    for n in names:
        initials[n] = initial_of(n, lazy)
        pinyin[n] = full_pinyin(n, lazy)

    db['initials'] = initials
    db['pinyin'] = pinyin
    meta = db.setdefault('_meta', {})
    meta['index_note'] = ('initials = 拼音/拉丁首字母（A-Z，其余 #）；pinyin = 全拼，'
                          '用于按字母分组与首字母检索。由 build_hex_index.py 生成。')
    meta['index_engine'] = 'pypinyin' if lazy else 'gb2312-boundary'

    with open(PATH, 'w', encoding='utf-8') as f:
        json.dump(db, f, ensure_ascii=False, indent=2)

    counts = {}
    for v in initials.values():
        counts[v] = counts.get(v, 0) + 1
    print(f'写入 {PATH}')
    print(f'共 {len(names)} 个海克斯，索引引擎：{meta["index_engine"]}')
    print('分组：' + ' '.join(f'{k}={counts[k]}' for k in sorted(counts)))


if __name__ == '__main__':
    main()
