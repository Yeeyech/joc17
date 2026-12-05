# -*- coding: utf-8 -*-
"""交付前完整性与运行检查。逐项 PASS/FAIL，最后给出可否关机的结论。"""
import ast
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, '金铲铲')
WEB = os.path.join(ROOT, 'web')
PAGES = ['index.html', 'play.html', 'recommend.html', 'transition.html', 'builder.html', 'lab.html']
DBS = ['champions_db.json', 'traits_db.json', 'items_db.json', 'meta_comps.json',
       'hexes_db.json', 'equips_db.json', 'trait_rewards.json', 'season_diff.json', 'scoring.json',
       'hex_categories.json', 'ops_pacing.json', 'ops_metrics.json', 'ops_cadence.json']
PY_DESK = ['builder.py', 'engine.py', 'scoring.py', 'validate.py', 'items_advice.py',
           'transition_algo.py', 'update_season.py', 'build_equips.py',
           'build_hex_index.py', 'build_trait_rewards.py']
PY_WEB = ['server.py', 'engine.py', 'scoring.py', 'validate.py', 'items_advice.py']

fails = []
passes = 0


def chk(cond, label, detail=''):
    global passes
    if cond:
        passes += 1
        print('  PASS  ' + label + ((' | ' + str(detail)) if detail else ''))
    else:
        fails.append((label, detail))
        print('  FAIL  ' + label + ((' | ' + str(detail)) if detail else ''))


def load(fn, base=SRC):
    with open(os.path.join(base, fn), encoding='utf-8') as f:
        return json.load(f)


def http(url, data=None, timeout=25):
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', 'replace')
    except Exception as e:
        return 0, str(e)


print('=== 1 必需文件 ===')
missing = []
for fn in PAGES + DBS + PY_DESK + ['builder.spec']:
    if not os.path.isfile(os.path.join(SRC, fn)):
        missing.append('金铲铲/' + fn)
for fn in PAGES + DBS + PY_WEB:
    if not os.path.isfile(os.path.join(WEB, fn)):
        missing.append('web/' + fn)
for fn in ['build_web.py', 'README.md', 'README.en.md']:
    if not os.path.isfile(os.path.join(ROOT, fn)):
        missing.append(fn)
chk(not missing, '必需文件齐全', '缺失：' + str(missing) if missing else '%d 个' % (len(PAGES) + len(DBS) + len(PY_DESK) + 1 + len(PAGES) + len(DBS) + len(PY_WEB) + 3))

for p in ['brand/pivot.ico', 'brand/_preview.png', '_backup_20261205_allfix/play.html']:
    chk(os.path.isfile(os.path.join(ROOT, p)), '资源存在 ' + p)
shots = [f for f in os.listdir(os.path.join(ROOT, 'img')) if f.startswith('final-') and f.endswith('.png')]
chk(len(shots) >= 10, '交付截图齐全', len(shots))

print('=== 2 数据文件可解析且规模正确 ===')
try:
    hex_d = load('hexes_db.json')
    chk(len(hex_d['silver']) + len(hex_d['gold']) + len(hex_d['prismatic']) == 335, '海克斯 335 条',
        sum(len(hex_d[k]) for k in ('silver', 'gold', 'prismatic')))
    chk(len(hex_d['initials']) == 335 and len(hex_d['pinyin']) == 335, '拼音索引覆盖 335',
        (len(hex_d['initials']), len(hex_d['pinyin'])))
    chk(load('champions_db.json').__len__() == 93, '弈子 93')
    chk(load('meta_comps.json').__len__() == 28, '阵容 28 套')
    eq = load('equips_db.json')
    chk(len(eq['finished']) == 39 and len(eq['components']) == 10, '装备 39 成装 / 10 散件',
        (len(eq['finished']), len(eq['components'])))
    tr = load('trait_rewards.json')
    chk(set(tr['traits']) == {'高能流行', '真实伤害'}, '羁绊奖励 2 项', list(tr['traits']))
    chk(len(tr['traits']['高能流行']['rewards']['tiers']) == 16, '高能流行 16 档')
    rw = tr['traits']['真实伤害']['rewards']
    chk(rw['missing'] == [], '真实伤害 5 档已补齐', rw['missing'])
    chk([t['layer'] for t in rw['tiers']] == [0, 30, 60, 100, 150, 225, 300, 400, 500, 600, 800, 1000],
        '真实伤害 12 档层数完整')
    chk(all(abs(sum(r['pct'] or 0 for r in t['rows']) - 100) <= 0.5
            for t in rw['tiers'] if not t['truncated']), '非截断档概率合计 100%')
    chk(bool(rw.get('sources')) and bool(rw.get('conflicts')), '奖励来源与分歧已记录')
    chk(load('season_diff.json')['version'] == '19.19.1-S20', '赛季差异版本')
    chk(load('scoring.json')['version'] == '19.19.1', '评分配置版本')
except Exception as e:
    chk(False, '数据文件读取', repr(e))

print('=== 3 版本号一致性 ===')
# 精确匹配：19.19.1 的后半段 19.1 不算裸版本号
BARE_VER = re.compile(r'(?<![0-9.])19\.1(?![0-9.])|S19')
bad_ver = []
for fn in PAGES + ['scoring.json', 'hexes_db.json', 'trait_rewards.json']:
    s = open(os.path.join(SRC, fn), encoding='utf-8').read()
    if BARE_VER.search(s):
        bad_ver.append(fn)
chk(not bad_ver, '页面与配置无 S19 / 裸 19.1', bad_ver)
rd = open(os.path.join(ROOT, 'README.md'), encoding='utf-8').read()
chk('S20 / 19.19.1' in rd, '中文 README 版本统一')
# README 中唯一允许出现的旧版本号，是 7.0.5 整改记录里的问题描述
rd_lines = [ln for ln in rd.splitlines() if BARE_VER.search(ln)]
chk(all('P0' in ln or '旧标' in ln for ln in rd_lines), 'README 旧版本号仅出现在整改记录行',
    len(rd_lines))

print('=== 4 配置一致性 ===')
b = open(os.path.join(SRC, 'builder.py'), encoding='utf-8').read()
w = open(os.path.join(WEB, 'server.py'), encoding='utf-8').read()
def allow(s):
    m = re.search(r'STATIC_ALLOWLIST\s*=\s*\{([^}]*)\}', s)
    return set(re.findall(r"'([^']+\.html)'", m.group(1))) if m else set()
chk(allow(b) == allow(w) == {'/' + p for p in PAGES}, '静态白名单双端一致 6 页',
    (sorted(allow(b)), sorted(allow(w))))
def post(s):
    m = re.search(r'POST_ALLOWLIST\s*=\s*\{([^}]*)\}', s)
    return set(re.findall(r"'(/api/[^']+)'", m.group(1))) if m else set()
chk(post(b) == post(w) == {'/api/add_comp', '/api/transition', '/api/recommend'}, 'POST 白名单双端一致')
for path in ['/api/health', '/api/trait_rewards', '/api/season_diff']:
    chk(path in b and path in w, '只读接口双端存在 ' + path)
chk('JOC17_ALLOW_EDIT' in w and 'ALLOW_EDIT' in w, '网页版只读开关保留')

bw = open(os.path.join(ROOT, 'build_web.py'), encoding='utf-8').read()
m = re.search(r'COPY_FILES\s*=\s*\[(.*?)\]', bw, re.S)
copy_files = re.findall(r"'([^']+)'", m.group(1))
expected_copy = PAGES + DBS + ['engine.py', 'scoring.py', 'validate.py', 'items_advice.py']
chk(sorted(copy_files) == sorted(expected_copy), 'COPY_FILES 清单完整',
    '缺：%s / 多：%s' % (sorted(set(expected_copy) - set(copy_files)), sorted(set(copy_files) - set(expected_copy))))
not_copied = [f for f in copy_files if not os.path.isfile(os.path.join(WEB, f))]
chk(not not_copied, '网页版文件均已装配', not_copied)
diff_html = []
for p in PAGES:
    a = open(os.path.join(SRC, p), encoding='utf-8').read()
    c = open(os.path.join(WEB, p), encoding='utf-8').read()
    # 网页版 6 页统一注入统计标签；比对时统一剔除，桌面版保持干净
    c = re.sub(r'    <script async src="https://cdn\.jsdelivr\.net/npm/@tencent-ai/workbuddy-analytics[^"]*"></script>\n', '', c)
    # 网页版装配时把 LOCAL / 8002 标识换成 WEB / READ ONLY（build_web.py），比对前还原
    c = c.replace('WEB / READ ONLY', 'LOCAL / 8002')
    c = c.replace('PIVOT ARCADE · S20 · WEB', 'PIVOT ARCADE · S20 · LOCAL')
    if a != c:
        diff_html.append(p)
chk(not diff_html, '网页版与桌面版 HTML 内容一致（统计标签除外）', diff_html)

spec = ast.parse(open(os.path.join(SRC, 'builder.spec'), encoding='utf-8').read())
datas = None
for n in ast.walk(spec):
    if isinstance(n, ast.keyword) and n.arg == 'datas':
        datas = ast.literal_eval(n.value)
chk(datas is not None and all(len(x) == 2 for x in datas), 'spec datas 均为 2 元组',
    len(datas) if datas else None)
spec_missing = [x[0] for x in datas if not os.path.isfile(os.path.join(SRC, x[0]))]
chk(not spec_missing, 'spec datas 源文件存在', spec_missing)
chk(all(p in [x[0] for x in datas] for p in PAGES), 'spec 覆盖 6 个页面')

print('=== 5 依赖 ===')
chk(sys.version_info >= (3, 9), 'Python 版本', sys.version.split()[0])
for mod in ['json', 'urllib.request', 'http.server', 'threading', 'traceback']:
    try:
        __import__(mod)
        ok = True
    except Exception:
        ok = False
    chk(ok, '标准库 ' + mod)
try:
    import webview  # noqa
    chk(True, 'pywebview 已安装', getattr(webview, '__version__', 'ok'))
except Exception as e:
    chk(False, 'pywebview 已安装', repr(e))
try:
    import pypinyin  # noqa
    chk(True, 'pypinyin（拼音索引用）')
except Exception:
    print('  INFO  pypinyin 未安装 → build_hex_index.py 会退回 GB2312 兜底（可运行）')
try:
    r = subprocess.run(['node', '--version'], capture_output=True, text=True, timeout=10)
    chk(r.returncode == 0, 'Node（仅用于 JS 语法检查）', r.stdout.strip())
except Exception:
    print('  INFO  Node 不可用，跳过 JS 语法检查（不影响运行）')

print('=== 6 语法 ===')
py_bad = []
for base, files in [(SRC, PY_DESK), (WEB, ['server.py']), (ROOT, ['build_web.py'])]:
    for fn in files:
        p = os.path.join(base, fn)
        try:
            ast.parse(open(p, encoding='utf-8').read())
        except Exception as e:
            py_bad.append((fn, repr(e)))
chk(not py_bad, 'Python 语法', py_bad)
js_bad = []
for fn in PAGES:
    s = open(os.path.join(SRC, fn), encoding='utf-8').read()
    blocks = re.findall(r'<script>(.*?)</script>', s, re.S)
    tmp = os.path.join(ROOT, '_syntax_tmp.js')
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write('\n;\n'.join(blocks))
    try:
        r = subprocess.run(['node', '--check', tmp], capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            js_bad.append((fn, r.stderr[:160]))
    except Exception as e:
        js_bad.append((fn, repr(e)))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
chk(not js_bad, '页面内联 JS 语法', js_bad)

print('=== 7 数据自检 ===')
r = subprocess.run([sys.executable, os.path.join(SRC, 'validate.py')],
                   cwd=SRC, capture_output=True, text=True, timeout=90)
out = r.stdout + r.stderr
me = re.search(r'错误：(\d+) 条', out)
mw = re.search(r'告警：(\d+) 条', out)
mi = re.search(r'说明：(\d+) 条', out)
chk(r.returncode == 0 and me and int(me.group(1)) == 0, 'validate.py 错误 0', me.group(0) if me else out[-200:])
chk(bool(mw) and int(mw.group(1)) == 0, 'validate.py 告警 0', mw.group(0) if mw else '未解析')
print('  INFO  ' + (mi.group(0) if mi else '说明未解析'))

print('=== 8 桌面版 8002 启动检查 ===')
base = 'http://127.0.0.1:8002/'
for p in PAGES:
    code, _ = http(base + p, timeout=15)
    chk(code == 200, 'GET ' + p, code)
for api in ['api/config', 'api/champions', 'api/items', 'api/comps', 'api/hexes',
            'api/equips', 'api/health', 'api/trait_rewards', 'api/season_diff']:
    code, body = http(base + api, timeout=30)
    ok = code == 200
    try:
        ok = ok and isinstance(json.loads(body), dict)
    except Exception:
        ok = False
    chk(ok, 'GET /' + api, code)
code, body = http(base + 'api/hexes', timeout=30)
try:
    _c = (json.loads(body).get('categories') or {})
    _ok = len(_c.get('map', {})) == 335 and sum(_c.get('counts', {}).values()) == 335
except Exception:
    _ok = False
chk(_ok, '桌面 /api/hexes 附带六类分类', code)
for path in ['/engine.py', '/meta_comps.json', '/nope.html',
             '/hex_categories.json', '/ops_pacing.json', '/ops_metrics.json', '/ops_cadence.json']:
    code, _ = http(base.rstrip('/') + path, timeout=10)
    chk(code == 404, '静态白名单拦截 ' + path, code)
code, body = http(base + 'api/recommend',
                  json.dumps({'hextechs': '', 'owned_units': ['吉格斯'], 'owned_items': [], 'target_pop': 6}).encode(),
                  timeout=40)
try:
    rec = json.loads(body)
    ok = code == 200 and rec.get('status') == 'success' and len(rec['data']['templates']) > 0
except Exception:
    ok = False
chk(ok, 'POST /api/recommend 返回方案', code)
code, body = http(base + 'api/transition',
                  json.dumps({'owned_units': ['吉格斯', '提莫', '亚索'], 'target_pop': 6}).encode(), timeout=40)
chk(code == 200 and json.loads(body).get('status') == 'success', 'POST /api/transition', code)
code, body = http(base + 'api/transition',
                  json.dumps({'owned_units': [], 'target_pop': 6}).encode(), timeout=20)
chk(code == 400, '过渡缺口 > 4 拒绝', code)
# 不向 add_comp 发任何 payload（会重写用户存档）；改验白名单外的 POST 被 405 拒绝
code, body = http(base + 'api/not_allowed', json.dumps({}).encode(), timeout=20)
chk(code == 405, 'POST 白名单外返回 405', code)
chk(json.loads(open(os.path.join(SRC, 'meta_comps.json'), encoding='utf-8').read()) ==
    json.loads(open(os.path.join(ROOT, '_backup_20261205_allfix', 'meta_comps.json'), encoding='utf-8').read()),
    '检查过程未改动阵容数据')
cfg = json.loads(http(base + 'api/config', timeout=20)[1])
chk(cfg['data']['editable'] is True, '桌面版 editable=true')
comps = json.loads(http(base + 'api/comps', timeout=40)[1])['data']
chk(len(comps) == 28, '/api/comps 28 套')
chk(all(sum(1 for r in c['board_layout']['cells'] for x in r if x) <= 10 for c in comps), '棋盘 ≤10 子')
chk(all('item_plan' in c and 'trait_rewards' in c for c in comps), '每套含装备运用与奖励字段')

print('=== 9 网页版独立启动检查（PORT=8013）===')
env = dict(os.environ, PORT='8013')
proc = subprocess.Popen([sys.executable, 'server.py'], cwd=WEB, env=env,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
try:
    up = False
    for _ in range(30):
        code, _ = http('http://127.0.0.1:8013/index.html', timeout=3)
        if code == 200:
            up = True
            break
        time.sleep(0.5)
    chk(up, '网页版进程启动')
    if up:
        for p in PAGES:
            code, _ = http('http://127.0.0.1:8013/' + p, timeout=10)
            chk(code == 200, 'web GET ' + p, code)
        code, body = http('http://127.0.0.1:8013/api/config', timeout=15)
        chk(code == 200 and json.loads(body)['data']['editable'] is False, 'web editable=false')
        code, body = http('http://127.0.0.1:8013/api/add_comp', json.dumps({'comp_name': 'x'}).encode(), timeout=15)
        chk(code == 403, 'web add_comp 403 只读守卫', code)
        for api in ['api/health', 'api/trait_rewards', 'api/season_diff', 'api/hexes']:
            code, _ = http('http://127.0.0.1:8013/' + api, timeout=15)
            chk(code == 200, 'web GET /' + api, code)
        code, body = http('http://127.0.0.1:8013/api/hexes', timeout=20)
        try:
            _c2 = (json.loads(body).get('categories') or {})
            _ok2 = len(_c2.get('map', {})) == 335 and sum(_c2.get('counts', {}).values()) == 335
        except Exception:
            _ok2 = False
        chk(_ok2, 'web /api/hexes 附带六类分类', code)
finally:
    proc.terminate()
    try:
        proc.wait(timeout=8)
    except Exception:
        proc.kill()

print('=== 10 运营口径与分类数据 ===')
OPS_FILES = ['ops_pacing.json', 'ops_metrics.json', 'ops_cadence.json']
for fn in OPS_FILES:
    chk(os.path.isfile(os.path.join(SRC, fn)), '运营配置存在 ' + fn)
for fn in ['hex_categories.json'] + OPS_FILES:
    chk(os.path.isfile(os.path.join(WEB, fn)), 'web 已装配 ' + fn)
for p in PAGES:
    s = open(os.path.join(SRC, p), encoding='utf-8').read()
    w = open(os.path.join(WEB, p), encoding='utf-8').read()
    chk('window.pivotTrack' in s and 'ops_metrics.json' in s, '页面统一埋点 ' + p)
    chk('workbuddy-analytics' in w, 'web 页统计脚本 ' + p)
try:
    pacing_d = load('ops_pacing.json')
    metrics_d = load('ops_metrics.json')
    cadence_d = load('ops_cadence.json')
    chk(len(pacing_d.get('stages', [])) == 5, 'pacing 5 个标准阶段', len(pacing_d.get('stages', [])))
    chk(len(metrics_d.get('metrics', {})) == 8, 'metrics 8 个指标', len(metrics_d.get('metrics', {})))
    chk(len(cadence_d.get('cadence', [])) == 5, 'cadence 5 个触发点', len(cadence_d.get('cadence', [])))
    chk(bool(metrics_d['_meta'].get('privacy')), 'metrics 含隐私约束')
except Exception as e:
    chk(False, '运营配置可解析', repr(e))

# 阶段字典：页面常量必须与 JSON 完全一致（防止两套口径各自漂移）
try:
    tsrc = open(os.path.join(SRC, 'transition.html'), encoding='utf-8').read()
    mj = re.search(r'const PACING = (\[.*?\]);\s*\n\s*const STAGE_ALIASES = (\{.*?\});', tsrc, re.S)
    chk(bool(mj), 'transition 阶段常量可解析')
    if mj:
        js_stages = json.loads(mj.group(1))
        js_alias = json.loads(mj.group(2))
        want_stages = [{'code': s['code'], 'pop': s['pop'], 'act': s['act']}
                       for s in pacing_d['stages']]
        chk(js_stages == want_stages, 'transition PACING 与 ops_pacing.json 一致')
        want_alias = {}
        for s in pacing_d['stages']:
            want_alias[s['code']] = s['code']
            for a in s['aliases']:
                want_alias[a] = s['code']
        chk(js_alias == want_alias, 'transition STAGE_ALIASES 与 JSON 一致', len(want_alias))
        keys = sorted(want_alias, key=len, reverse=True)
        comps_d = load('meta_comps.json')
        miss = [n for n, v in comps_d.items()
                if not any(k in (v.get('gameplay') or '') for k in keys)]
        chk(len(comps_d) == 28 and not miss, '28 套 gameplay 阶段映射未命中 0', miss)
        pops = [s['pop'] for s in pacing_d['stages']]
        chk(len(pops) == len(set(pops)), '同一人口值只对应一个阶段码', pops)
except Exception as e:
    chk(False, '阶段口径断言', repr(e))

# 分类数据完整性
try:
    cat_d = load('hex_categories.json')
    counts = cat_d.get('counts', {})
    chk(sum(counts.values()) == 335, '六类分类合计 335', counts)
    chk(len(cat_d.get('map', {})) == 335, '分类 map 覆盖 335')
    cov = cat_d.get('coverage', {})
    chk(not cov.get('missing_in_official') and not cov.get('extra_in_official'),
        '分类覆盖率 100%')
    hexd = load('hexes_db.json')
    names = set(hexd['silver'] + hexd['gold'] + hexd['prismatic'])
    chk(names == set(cat_d['map'].keys()), '分类名与海克斯库完全一致')
except Exception as e:
    chk(False, '分类数据断言', repr(e))

# validate.py 必须把官方差异记成 info，且不制造错误 / 告警
try:
    rr = subprocess.run(
        [sys.executable, '-c',
         "import json, validate; print('@@JSON@@' + json.dumps(validate.validate_all(), ensure_ascii=False))"],
        cwd=SRC, capture_output=True, text=True, timeout=90)
    line = [x for x in rr.stdout.splitlines() if x.startswith('@@JSON@@')]
    rep2 = json.loads(line[-1][len('@@JSON@@'):]) if line else {}
    chk(bool(rep2), 'validate_all 可直接调用')
    chk(any(i.get('scope') == 'official_diff' for i in rep2.get('infos', [])),
        '官方羁绊差异已进入自检 info')
    chk(not rep2.get('errors') and not rep2.get('warnings'),
        '差异对账不制造错误 / 告警')
except Exception as e:
    chk(False, '自检差异对账', repr(e))

print('=== 11 变更与备份 ===')
chk(os.path.isdir(os.path.join(ROOT, '_backup_20261205_allfix')), '改动前备份存在')
chk(os.path.isfile(os.path.join(ROOT, '金铲铲/season_diff.json')), '赛季差异清单存在')
chk(os.path.isfile(os.path.join(ROOT, '金铲铲/update_season.py')), '更新器脚本存在')
r = subprocess.run(['git', 'status', '--short'], cwd=ROOT, capture_output=True, text=True, timeout=30)
chk(r.returncode == 0 and len(r.stdout.strip().splitlines()) > 10, 'git 工作区变更可追踪',
    len(r.stdout.strip().splitlines()))

print('\n=== 汇总 ===')
print('通过 %d 项，失败 %d 项' % (passes, len(fails)))
for label, detail in fails:
    print('  FAIL -', label, '|', detail)
print('RESULT=' + ('ALL_PASS' if not fails else 'HAS_FAILURE'))
sys.exit(0 if not fails else 1)
