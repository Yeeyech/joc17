# -*- coding: utf-8 -*-
"""赛季数据更新器：重拉官方 JS → 产出差异清单 →（可选）重建可自动生成的库并自检。

设计原则
--------
1. 只做可解释的自动化：能安全重建的只有 hexes_db.json / equips_db.json /
   scoring.json 的版本号；弈子、羁绊、阵容模板含人工撰写的运营文案，
   只输出差异报告，不覆盖，避免破坏原创内容。
2. 不新增任何 HTTP 写入接口。网页服务与桌面服务的权限边界保持原样。
3. 每次运行都写 season_diff.json，并在 --apply 后自动跑 validate.py。

用法
----
  python 金铲铲/update_season.py --version 19.19.1-S20
  python 金铲铲/update_season.py --version 19.19.1-S20 --apply
  python 金铲铲/update_season.py --offline            # 只用 _official/ 缓存
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
OFFICIAL = os.path.join(HERE, '_official')
BASE_URL = 'https://game.gtimg.cn/images/lol/act/jkzlk/js/19/{ver}/{name}.js'
NAMES = ('chess', 'race', 'job', 'hex', 'equip', 'item')


def current_version():
    try:
        with open(os.path.join(HERE, 'hexes_db.json'), encoding='utf-8') as f:
            meta = json.load(f).get('_meta') or {}
        src = meta.get('source') or ''
        return src.rsplit('/', 2)[-2]
    except Exception:
        return '19.19.1-S20'


def fetch(name, ver, offline):
    path = os.path.join(OFFICIAL, '%s-%s.js' % (name, ver))
    if offline or os.path.exists(path):
        if not os.path.exists(path):
            raise FileNotFoundError('离线模式下缺少缓存：' + path)
        with open(path, 'rb') as f:
            raw = f.read()
    else:
        url = BASE_URL.format(ver=ver, name=name)
        print('下载 %s' % url)
        req = urllib.request.Request(url, headers={
            'User-Agent': 'Mozilla/5.0', 'Referer': 'https://joc.qq.com/'})
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
        os.makedirs(OFFICIAL, exist_ok=True)
        with open(path, 'wb') as f:
            f.write(raw)
        print('  已缓存 → %s (%d KB)' % (os.path.basename(path), len(raw) // 1024))
    return json.loads(raw.decode('utf-8'))


def names_of(doc, kind):
    data = (doc or {}).get('data') or {}
    out = set()
    for v in data.values():
        if not isinstance(v, dict) or not v.get('name'):
            continue
        if kind == 'chess':
            price = str(v.get('price', '')).strip()
            if price not in ('1', '2', '3', '4', '5'):
                continue
        if kind == 'equip' and v.get('type') not in ('基础装备', '成型装备'):
            continue
        out.add(str(v['name']).strip())
    return out


def local_names():
    def load(fn):
        with open(os.path.join(HERE, fn), encoding='utf-8') as f:
            return json.load(f)
    champs = set(load('champions_db.json'))
    traits = set(load('traits_db.json'))
    hexdoc = load('hexes_db.json')
    hexes = set(hexdoc.get('silver') or []) | set(hexdoc.get('gold') or []) | set(hexdoc.get('prismatic') or [])
    eq = load('equips_db.json')
    equips = set((eq.get('components') or {})) | set((eq.get('finished') or {}))
    items = set(load('items_db.json'))
    return {'chess': champs, 'trait': traits, 'hex': hexes, 'equip': equips, 'item': items}


def diff_report(docs, ver):
    local = local_names()
    official = {
        'chess': names_of(docs.get('chess'), 'chess'),
        'trait': names_of(docs.get('race'), 'race') | names_of(docs.get('job'), 'job'),
        'hex': names_of(docs.get('hex'), 'hex'),
        'equip': names_of(docs.get('equip'), 'equip'),
        'item': names_of(docs.get('item'), 'item'),
    }
    label = {'chess': '弈子', 'trait': '羁绊', 'hex': '海克斯', 'equip': '装备', 'item': '散件/成装'}
    out = {}
    for k in official:
        if k == 'item':
            # item.js 是通用道具总表（点券、材料等），与「装备/散件」不是同一套名录，
            # 做名字差集只会产生噪声；只记录已读取，不报差异。
            out[k] = {'label': label[k], 'official': len(docs.get('item', {}).get('data') or {}),
                      'local': len(local[k]), 'match': 0, 'added': [], 'removed': [],
                      'note': '通用道具总表，与装备库不同源，跳过名称比对'}
            continue
        o, l = official[k], local[k]
        out[k] = {
            'label': label[k], 'official': len(o), 'local': len(l),
            'added': sorted(o - l), 'removed': sorted(l - o),
            'match': len(o & l),
        }
    return out


def apply_changes(docs, ver):
    """只重建能自动生成、且不含人工文案的库。"""
    version_short = ver.split('-')[0]
    # 1) 官方缓存换成新版本后，重建装备库与海克斯拼音索引
    for script in ('build_equips.py', 'build_hex_index.py'):
        p = os.path.join(HERE, script)
        if not os.path.exists(p):
            print('跳过（脚本不存在）:', script)
            continue
        print('运行', script)
        r = subprocess.run([sys.executable, p], cwd=HERE, capture_output=True, text=True)
        print((r.stdout or '').strip()[-600:])
        if r.returncode != 0:
            print('失败：', (r.stderr or '').strip()[-600:])
            return False
    # 2) 统一版本号
    sp = os.path.join(HERE, 'scoring.json')
    with open(sp, encoding='utf-8') as f:
        sc = json.load(f)
    sc['version'] = version_short
    with open(sp, 'w', encoding='utf-8') as f:
        json.dump(sc, f, ensure_ascii=False, indent=2)
    hp = os.path.join(HERE, 'hexes_db.json')
    with open(hp, encoding='utf-8') as f:
        hd = json.load(f)
    hd['version'] = version_short
    hd.setdefault('_meta', {})['version'] = version_short
    hd['_meta']['season'] = ver.split('-')[-1]
    hd['_meta']['time'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with open(hp, 'w', encoding='utf-8') as f:
        json.dump(hd, f, ensure_ascii=False, indent=2)
    print('版本号已统一为', version_short, '/', ver.split('-')[-1])
    # 3) 自检
    print('运行 validate.py')
    r = subprocess.run([sys.executable, os.path.join(HERE, 'validate.py')],
                       cwd=HERE, capture_output=True, text=True)
    for line in (r.stdout or '').splitlines():
        if ('错误' in line or '告警' in line or '说明' in line) and '条' in line:
            print(' ', line.strip())
    return r.returncode == 0


def main():
    ap = argparse.ArgumentParser(description='弈枢 PIVOT 赛季数据更新器')
    ap.add_argument('--version', default=current_version(), help='官方版本号，如 19.19.1-S20')
    ap.add_argument('--apply', action='store_true', help='重建可自动生成的库并跑自检')
    ap.add_argument('--offline', action='store_true', help='只用 _official/ 里的缓存，不联网')
    args = ap.parse_args()

    docs = {}
    for n in NAMES:
        try:
            docs[n] = fetch(n, args.version, args.offline)
        except Exception as e:
            print('读取 %s 失败：%s（该类别跳过）' % (n, e))
            docs[n] = {}

    diff = diff_report(docs, args.version)
    report = {
        'version': args.version,
        'season': args.version.split('-')[-1],
        'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'source': BASE_URL.format(ver=args.version, name='{name}'),
        'note': '弈子 / 羁绊 / 阵容模板含人工撰写的运营文案，只报差异，不自动覆盖。',
        'categories': diff,
    }
    out = os.path.join(HERE, 'season_diff.json')
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print('\n=== 差异清单 %s → %s ===' % (args.version, out))
    for k, v in diff.items():
        print('%-6s 官方 %-4d 本地 %-4d 命中 %-4d 新增 %-3d 移除 %-3d' %
              (v['label'], v['official'], v['local'], v['match'], len(v['added']), len(v['removed'])))
        if v['added']:
            print('   新增：' + '、'.join(v['added'][:12]) + ('…' if len(v['added']) > 12 else ''))
        if v['removed']:
            print('   本地多出：' + '、'.join(v['removed'][:12]) + ('…' if len(v['removed']) > 12 else ''))

    if args.apply:
        print('\n=== 应用可自动重建的部分 ===')
        ok = apply_changes(docs, args.version)
        print('结果：', '完成' if ok else '有步骤失败，请查看上方输出')
        return 0 if ok else 1
    print('\n只生成差异报告（未写入任何数据）。加 --apply 可重建海克斯/装备库并统一版本号。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
