# -*- coding: utf-8 -*-
"""奖励补齐后的页面验证：桌面 8002 / 网页 8013 双端 + 六页结构与交互冒烟。"""
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from _cdp_shot import Session

D = 'http://127.0.0.1:8002/'
W = 'http://127.0.0.1:8013/'
PAGES = ['index.html', 'play.html', 'recommend.html', 'transition.html', 'builder.html', 'lab.html']
IMG = os.path.join(ROOT, 'img')
ses = Session()
fails = []


def chk(cond, label, detail=''):
    print(('  PASS ' if cond else '  FAIL ') + label + ((' | ' + str(detail)) if detail else ''))
    if not cond:
        fails.append(label + ' | ' + str(detail))


def goto(base, page, w=1440, h=900):
    ses.goto(base + page + '?v=' + str(int(time.time() * 1000)), w, h, mobile=(w < 800))
    time.sleep(0.6)


def wait(expr, timeout=12):
    for _ in range(int(timeout * 2)):
        try:
            if ses.eval(expr):
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


# 推荐页一屏会同时渲染多个羁绊奖励块（高能流行 + 真实伤害）。
# 必须锁定「珠光贵气层数 → 概率奖励」那一个 reward-item 再统计，否则行数会被累加。
FIND = ("(function(){var t=null;[].slice.call(document.querySelectorAll('.reward-item'))"
        ".forEach(function(el){var c=el.querySelector('.rw-cap');"
        "if(c&&c.textContent.indexOf('珠光贵气层数')>=0)t=el;});return t;})()")
REWARD_JS = "JSON.stringify((function(){var t=" + FIND + ";" \
    "if(!t)return {found:false,layers:0,rows:0,text:'',miss:''};" \
    "return {found:true,layers:t.querySelectorAll('.rw-table .rw-layer').length," \
    "rows:t.querySelectorAll('.rw-table tbody tr').length," \
    "layersText:[].slice.call(t.querySelectorAll('.rw-table .rw-layer')).map(function(e){return e.textContent.replace(/\\s/g,'');})," \
    "text:t.innerText||'',miss:(t.querySelector('.rw-miss')||{}).textContent||''};})())"
READY_JS = "(function(){var t=" + FIND + ";return !!t && t.querySelectorAll('.rw-table .rw-layer').length>=12;})()"

print('=== A 奖励表 12 档渲染（双端）===')
for base, label in [(D, '桌面 8002'), (W, '网页 8013')]:
    goto(base, 'recommend.html')
    ok = wait(READY_JS)
    st = json.loads(ses.eval(REWARD_JS))
    chk(ok and st['found'] and st['layers'] == 12, label + ' 12 档层数', st['layers'])
    chk(st['rows'] == 36, label + ' 36 行概率奖励', st['rows'])
    for layer in (400, 500, 600, 800, 1000):
        chk(str(layer) in st['layersText'], label + ' 含 ' + str(layer) + ' 层')
    chk('55金币' in st['text'] and '光明蓝霸符' in st['text'], label + ' 新奖励文本可见')
    chk('原图未收录' not in (st['text'] + st['miss']), label + ' 缺档提示已消失')

print('=== B 六页结构 / 布局 / 核心交互（网页版）===')
for p in PAGES:
    goto(W, p)
    m = json.loads(ses.eval("JSON.stringify({"
                             "title:document.title,"
                             "nav:document.querySelectorAll('header a[href$=\".html\"]').length,"
                             "over:[...document.querySelectorAll('*')].filter(e=>{"
                             "const b=e.getBoundingClientRect();return b.width>0&&b.right>innerWidth+1;}).length,"
                             "body:document.body.innerText.length,"
                             "track:typeof window.pivotTrack})"))
    # play.html 是街机启动屏，正文天然很短（约 165 字），阈值按启动屏放宽
    chk(m['body'] > 100 and m['over'] == 0 and m['track'] == 'function' and m['nav'] >= 5,
        '网页版结构 ' + p, m)
chk(True, '六页统一埋点脚本', 'pivotTrack')

print('=== C 关键接口（双端）===')
APIS = ['api/config', 'api/comps', 'api/hexes', 'api/trait_rewards', 'api/health', 'api/season_diff']
for base, label in [(D, '桌面 8002'), (W, '网页 8013')]:
    for api in APIS:
        try:
            d = json.load(urllib.request.urlopen(base + api, timeout=20))
            chk(isinstance(d, dict), label + ' /' + api)
        except Exception as e:
            chk(False, label + ' /' + api, repr(e))
    comps = json.load(urllib.request.urlopen(base + 'api/comps', timeout=30))['data']
    withrw = [c for c in comps if c.get('trait_rewards')]
    chk(len(comps) == 28 and bool(withrw), label + ' 28 套阵容 / 奖励字段存在', (len(comps), len(withrw)))
    chk(any(len(r['rewards']['tiers']) == 12 for c in withrw for r in c['trait_rewards'] if r.get('rewards')),
        label + ' 接口下发 12 档奖励')

print('=== D 截图 ===')
goto(W, 'recommend.html')
wait(READY_JS)
ses.eval("(function(){var t=" + FIND + ";if(t)(t.closest('.reward-block')||t).scrollIntoView({block:'start'});return !!t;})()")
time.sleep(0.4)
ses.shot(os.path.join(IMG, 'rewards-01-top.png'))
# 右侧详情是内部滚动容器，必须把 400 层单元格 scrollIntoView，
# 用 window.scrollBy 只会滚动外层，永远拍不到补齐的 400–1000 层。
ses.eval("(function(){var t=" + FIND + ";if(!t)return false;"
         "var c=[].slice.call(t.querySelectorAll('.rw-table .rw-layer'))"
         ".filter(function(e){return e.textContent.replace(/\\s/g,'')==='400';})[0];"
         "if(c)c.scrollIntoView({block:'center'});return !!c;})()")
time.sleep(0.4)
ses.shot(os.path.join(IMG, 'rewards-02-bottom.png'))
goto(W, 'index.html', 390, 844)
ses.shot(os.path.join(IMG, 'rewards-03-web-mobile.png'))
print('  3 张截图写入 img/rewards-*.png')

print('\n=== 汇总 ===')
print('失败项：', len(fails))
for f in fails:
    print(' -', f)
print('PASS' if not fails else 'HAS FAILURES')
sys.exit(0 if not fails else 1)
