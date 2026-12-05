# -*- coding: utf-8 -*-
"""全量回归：外观、响应式、交互、功能完整性、新增模块。"""
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _cdp_shot import Session

BASE = 'http://127.0.0.1:8002/'
PAGES = ['index.html', 'play.html', 'recommend.html', 'transition.html', 'builder.html', 'lab.html']
ses = Session()
fails = []


def chk(cond, label, detail=''):
    print(('  PASS ' if cond else '  FAIL ') + label + ((' | ' + str(detail)) if detail else ''))
    if not cond:
        fails.append(label + ' | ' + str(detail))


def wait(expr, timeout=12):
    for _ in range(int(timeout * 2)):
        try:
            if ses.eval(expr):
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def goto(page, w=1440, h=900):
    ses.goto(BASE + page + '?v=' + str(int(time.time())), w, h, mobile=(w < 800))
    time.sleep(0.6)


METRICS = r'''(() => {
  const de = document.documentElement;
  const over = [...document.querySelectorAll('*')].filter(e => {
    const b = e.getBoundingClientRect();
    return b.width > 0 && b.right > innerWidth + 1;
  }).slice(0, 3).map(e => e.tagName + '.' + (e.className || '').toString().split(' ')[0] + '|' + (e.textContent || '').trim().slice(0, 12));
  const all = [...document.querySelectorAll('body *')].filter(e => {
    const b = e.getBoundingClientRect(); return b.width > 1 && b.height > 1;
  });
  const tiny = all.filter(e => parseFloat(getComputedStyle(e).fontSize) < 11.9).length;
  const targets = [...document.querySelectorAll('button, a, input, select, [tabindex]')].filter(e => {
    const b = e.getBoundingClientRect(); return b.width > 0 && b.height > 0;
  });
  const small = targets.filter(e => {
    const b = e.getBoundingClientRect(); return b.height < 31.5 || b.width < 31.5;
  }).length;
  const imgs = [...document.querySelectorAll('img')];
  const btnNoname = [...document.querySelectorAll('button')].filter(b =>
    !(b.textContent || '').trim() && !b.getAttribute('aria-label') && !b.getAttribute('title')).length;
  const inputNoLabel = [...document.querySelectorAll('input')].filter(i =>
    !i.getAttribute('aria-label') && !i.getAttribute('title') && !(i.labels && i.labels.length)).length;
  const focusRule = [...document.styleSheets].some(s => {
    try { return [...s.cssRules].some(r => r.selectorText && r.selectorText.includes(':focus-visible')); }
    catch (e) { return false; }
  });
  return JSON.stringify({iw: innerWidth, sw: de.scrollWidth, cw: de.clientWidth,
    over, tiny, targets: targets.length, small, imgs: imgs.length,
    imgsNoAlt: imgs.filter(i => !i.hasAttribute('alt')).length,
    btnNoname, inputNoLabel, focusRule, lang: de.lang});
})()'''

print('=== A 外观 / 可访问性：6 页 × 2 视口 ===')
goto('index.html', 1440, 900)
ses.eval('try{localStorage.clear();}catch(e){}')
for p in PAGES:
    for w, h in [(1440, 900), (390, 844)]:
        goto(p, w, h)
        m = json.loads(ses.eval(METRICS))
        ok = (not m['over'] and m['sw'] <= m['cw'] + 1 and m['tiny'] == 0 and
              m['imgsNoAlt'] == 0 and m['btnNoname'] == 0 and
              m['inputNoLabel'] == 0 and m['focusRule'] and m['lang'] == 'zh-CN')
        chk(ok, '%s @%d' % (p, w),
            'over=%s tiny=%s smallHit=%d/%d noAlt=%d noLabel=%d focus=%s' %
            (m['over'], m['tiny'], m['small'], m['targets'], m['imgsNoAlt'],
             m['inputNoLabel'], m['focusRule']))

print('=== B 响应式：6 页 × 16 宽度 ===')
WIDTHS = [320, 360, 375, 390, 414, 480, 600, 768, 820, 900, 1024, 1180, 1280, 1440, 1920, 2560]
for p in PAGES:
    bad = []
    for w in WIDTHS:
        goto(p, w, 900)
        m = json.loads(ses.eval('''(() => {const de=document.documentElement;const o=[...document.querySelectorAll('*')].filter(e=>{const b=e.getBoundingClientRect();return b.width>0&&b.right>innerWidth+1}).slice(0,2).map(e=>e.tagName+'.'+(e.className||'').toString().split(' ')[0]);return JSON.stringify({sw:de.scrollWidth,cw:de.clientWidth,over:o});})()'''))
        if m['sw'] > m['cw'] + 1 or m['over']:
            bad.append((w, m['over']))
    chk(not bad, p + ' 16 widths', bad[:3])

def fresh_play(w=1440, h=900):
    goto('play.html', w, h)
    ses.eval('try{localStorage.clear();}catch(e){}; history.replaceState(null,"",location.pathname)')
    goto('play.html', w, h)
    return wait('document.querySelectorAll(".menu-row").length >= 3')


print('=== C 交互：向导 6 条路径 ===')
def click(sel, wait_s=0.5):
    r = ses.eval('(() => { const e=document.querySelector(%s); if(!e) return "missing"; e.click(); return "ok"; })()' % json.dumps(sel))
    time.sleep(wait_s)
    return r

chk(fresh_play(), '向导加载')
click('#btnStart', 0.8)
chk(ses.eval('document.querySelectorAll(".arc-nav a").length >= 5') == True, '全局导航存在')
chk(ses.eval('document.getElementById("wizProgress").style.display') == 'flex', '进度条可见')
click('#btnForm', 0.6)
chk(ses.eval('document.getElementById("toast").textContent') == '至少选一项再开算', '空选择拦截')

# 只选装备
fresh_play()
click('#btnStart', 0.8); click('.menu-row[data-go="item"]', 0.7)
click('.icard', 0.3); click('.icard:nth-child(2)', 0.3); click('#btnGo', 2.6)
sub = ses.eval('(document.getElementById("resSub")||{}).textContent') or ''
chk('装备' in sub and '梯队强度' in sub, '只选装备时文案输入感知', sub)
chk(ses.eval('document.querySelectorAll(".pick-row").length') > 0, '只选装备仍有结果')

# 只选海克斯
fresh_play()
click('#btnStart', 0.8); click('.menu-row[data-go="hex"]', 0.7)
chk(ses.eval('document.querySelectorAll(".three-legend i").length') == 3, '三色图例')
click('.chip', 0.3); click('#btnGo', 2.6)
sub2 = ses.eval('(document.getElementById("resSub")||{}).textContent') or ''
chk('海克斯 1' in sub2 and '核心牌' not in sub2, '只选海克斯时文案输入感知', sub2)

# 选核心牌 → 奖励层数
fresh_play()
click('#btnStart', 0.8); click('.menu-row[data-go="unit"]', 0.7)
click('[data-unit="吉格斯"]', 0.3); click('#btnGo', 2.8)
rw = ses.eval('document.querySelectorAll(".rw-box").length')
chk(rw > 0, '羁绊奖励渲染', 'boxes=%s' % rw)
chk(ses.eval('document.querySelectorAll(".rw-t tbody tr").length') >= 16, '高能流行 16 档',
    ses.eval('document.querySelectorAll(".rw-t tbody tr").length'))
chk(ses.eval('document.querySelectorAll(".res-tools .tool").length') >= 6, '结果工具齐全')

# 主题 / 扫描线 / 进度
b_theme = ses.eval('document.documentElement.dataset.arcadeTheme')
click('#btnTheme', 0.4)
a_theme = ses.eval('document.documentElement.dataset.arcadeTheme')
chk(b_theme != a_theme, '主题切换生效', b_theme + ' → ' + a_theme)
click('#btnTheme', 0.3)
click('#btnScan', 0.3)
chk(ses.eval('document.documentElement.dataset.scan') == 'off', '扫描线可关闭')
click('#btnScan', 0.3)

# 棋盘拖拽编辑
click('[data-act="editboard"]', 0.6)
chk(ses.eval('document.querySelectorAll(".cell.has[draggable=true]").length') > 0, '棋盘编辑模式')
cells = ses.eval('document.querySelectorAll(".cell.has[draggable=true]").length')
chk(ses.eval('document.querySelector(".board-tip") !== null'), '编辑提示可见')
click('[data-act="editboard"]', 0.4)

# 收藏 → 实验室对比（存两套不同方案）
click('[data-act="save"]', 0.5)
click('.pick-row[data-pick="1"]', 0.5)
click('[data-act="save"]', 0.5)
plans = ses.eval('JSON.parse(localStorage.getItem("pivot-plans-v1")||"[]").length')
chk(plans >= 2, '方案已收藏两套', plans)

# 分享链接
click('[data-act="share"]', 0.4)
chk('#s=' in (ses.eval('location.hash') or ''), '分享链接写入 URL')

# 状态持久化 + 跨页
st = ses.eval('localStorage.getItem("pivot-state-v1")')
chk(bool(st) and '吉格斯' in st, '统一状态已保存')
chk(bool(ses.eval('localStorage.getItem("joc17-rec-owned")')), '跨页 key 已同步')

print('=== D 新增模块：实验室 ===')
goto('lab.html', 1440, 900)
chk(wait('document.querySelectorAll(".plan").length >= 1'), '方案卡渲染',
    ses.eval('document.querySelectorAll(".plan").length'))
click('[data-sel="0"]', 0.3)
click('[data-sel="1"]', 0.3)
click('#btnCompare', 0.4)
chk(ses.eval('document.querySelectorAll("#cmpTable tbody tr").length') >= 8, '对比表生成',
    ses.eval('document.querySelectorAll("#cmpTable tbody tr").length'))
click('[data-tab="health"]', 0.5)
chk(ses.eval('document.querySelectorAll(".issue").length') >= 10, '数据健康列表',
    ses.eval('document.querySelectorAll(".issue").length'))
chk('0' in ses.eval('document.querySelectorAll(".stat b")[0].textContent'), '错误计数为 0')
click('[data-tab="calc"]', 0.4)
ses.eval('document.getElementById("calcValue").value=120; document.getElementById("calcValue").dispatchEvent(new Event("input"))')
time.sleep(0.4)
out = ses.eval('document.getElementById("calcOut").textContent') or ''
chk('下一档' in out, '阈值计算输出', out[:60])
chk(ses.eval('document.querySelectorAll(".tl-row").length') == 16, '阈值时间轴 16 档',
    ses.eval('document.querySelectorAll(".tl-row").length'))
click('[data-tab="season"]', 0.5)
chk(ses.eval('document.querySelectorAll("#seasonDiff .issue").length') >= 3, '赛季差异展示',
    ses.eval('document.querySelectorAll("#seasonDiff .issue").length'))

print('=== E 新增模块：过渡时间轴 ===')
goto('transition.html', 1440, 900)
chk(wait('document.querySelectorAll(".tl-stage").length == 5'), '时间轴 5 阶段',
    ses.eval('document.querySelectorAll(".tl-stage").length'))
chk(ses.eval('document.querySelectorAll(".tl-stage.is-target").length') == 1, '目标阶段高亮')
chk(ses.eval('document.querySelector(".tl-dynamic") !== null'), '缺口/费用摘要')

print('=== F 静态与只读边界 ===')
for path in ['/engine.py', '/meta_comps.json', '/nope.html']:
    code = urllib.request.urlopen(BASE.rstrip('/') + path, timeout=8).status if False else None
    try:
        urllib.request.urlopen(BASE.rstrip('/') + path, timeout=8)
        got = 200
    except urllib.error.HTTPError as e:
        got = e.code
    except Exception:
        got = 0
    chk(got == 404, '静态白名单拦截 ' + path, got)
cfg = json.load(urllib.request.urlopen(BASE + 'api/config', timeout=8))
chk(cfg['data']['editable'] is True, '桌面版可写标记')
hd = json.load(urllib.request.urlopen(BASE + 'api/health', timeout=8))['data']
chk(len(hd['errors']) == 0 and len(hd['warnings']) == 0, '健康接口 0 错误 0 告警',
    '%d/%d' % (len(hd['errors']), len(hd['warnings'])))
comps = json.load(urllib.request.urlopen(BASE + 'api/comps', timeout=20))['data']
over = [c['comp_name'] for c in comps if sum(1 for r in c['board_layout']['cells'] for x in r if x) > 10]
chk(not over, '棋盘 ≤10 子', over)
chk(any(c['board_layout'].get('bench') for c in comps), '超编替补字段存在')

print('\n=== 汇总 ===')
print('失败项：', len(fails))
for f in fails:
    print(' -', f)
print('PASS' if not fails else 'HAS FAILURES')
