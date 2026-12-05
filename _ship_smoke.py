# -*- coding: utf-8 -*-
"""ship it · 全量回归补充冒烟：三批新增能力的真实浏览器验证 + 截图。

覆盖：6 页埋点、入口/标签事件、字段白名单、赛季 7 天 SLA 双分支、
过渡时间轴锚点、推荐页运营口径与导出尾巴、网页版统计脚本、双端分类接口。
season_diff.json 的临时改时间在 finally 里按字节还原，绝不留下脏数据。
"""
import datetime
import io
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, '金铲铲')
IMG = os.path.join(ROOT, 'img')
sys.path.insert(0, ROOT)
from _cdp_shot import Session

D = 'http://127.0.0.1:8002/'
W = 'http://127.0.0.1:8013/'
PAGES = ['index.html', 'play.html', 'recommend.html', 'transition.html', 'builder.html', 'lab.html']
ses = Session()
fails = []


def chk(cond, label, detail=''):
    print(('  PASS ' if cond else '  FAIL ') + label + ((' | ' + str(detail)) if detail else ''))
    if not cond:
        fails.append(label + ' | ' + str(detail))


def goto(base, page, w=1440, h=900):
    ses.goto(base + page + '?ship=' + str(int(time.time() * 1000)), w, h, mobile=(w < 800))
    time.sleep(0.5)


def js(expr):
    return ses.eval('JSON.stringify(' + expr + ')')


def wait(expr, timeout=10):
    for _ in range(int(timeout * 2)):
        try:
            if ses.eval(expr):
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


print('=== A 六页统一埋点 ===')
for p in PAGES:
    goto(D, p)
    d = json.loads(js("({fn: typeof window.pivotTrack, arr: Array.isArray(window.__pivotEvents)})"))
    chk(d['fn'] == 'function' and d['arr'], '埋点就绪 ' + p, d)

print('=== B 入口事件与字段白名单 ===')
goto(D, 'index.html')
ses.eval("localStorage.clear(); window.__pivotEvents.length = 0;")
# 合成点击在 <a> 上会触发默认跳转，页面一走事件数组就被重置；
# 加一次性捕获守卫 preventDefault，并在同一表达式内把事件取回。
ev = json.loads(js(
    "(function(){var a=document.querySelector('a[href$=\"play.html\"]');"
    "var guard=function(e){e.preventDefault();};"
    "document.addEventListener('click',guard,true);"
    "if(a) a.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true}));"
    "document.removeEventListener('click',guard,true);"
    "return window.__pivotEvents;})()"))
chk(any(e.get('event') == 'entry_click_share' for e in ev), '入口点击产生 entry_click_share', ev[:2])
ALLOWED = {'event', 'page', 'seq', 'slot', 'result', 'tab', 'reason'}
chk(bool(ev) and all(set(e.keys()) <= ALLOWED for e in ev),
    '埋点字段只含白名单，无选择内容 / 用户输入', sorted({k for e in ev for k in e}))
chk(all(isinstance(e.get('seq'), int) for e in ev), '匿名序号为整数')

goto(D, 'lab.html')
ses.eval("window.__pivotEvents.length = 0; "
         "document.querySelector('.tab[data-tab=\"season\"]')"
         ".dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true})); true")
ev = json.loads(js('(window.__pivotEvents)'))
chk(any(e.get('event') == 'lab_use_rate' and e.get('tab') == 'season' for e in ev),
    '实验室标签产生 lab_use_rate', ev[:2])

print('=== C 赛季 7 天 SLA 双分支 ===')
wait("(function(){var e=document.getElementById('seasonAge'); return e && !e.hidden;})()")
st = json.loads(js("(function(){var e=document.getElementById('seasonAge');return{"
                   "hidden:e.hidden,text:e.textContent,"
                   "due:document.querySelector('.tab[data-tab=\"season\"]').classList.contains('is-due')};})()"))
chk(not st['hidden'] and '待确认差异条目' in st['text'], '差异清单天数与待确认条目可见', st['text'])
chk('SLA' in st['text'], 'SLA 口径展示')
chk(not st['due'], '未超期时不高亮（当前清单在 7 天内）')

diff_path = os.path.join(SRC, 'season_diff.json')
with open(diff_path, 'rb') as f:
    original = f.read()
try:
    obj = json.loads(original.decode('utf-8'))
    obj['time'] = (datetime.datetime.now() - datetime.timedelta(days=12)).strftime('%Y-%m-%d %H:%M:%S')
    with open(diff_path, 'wb') as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=2).encode('utf-8'))
    goto(D, 'lab.html')
    wait("(function(){var e=document.getElementById('seasonAge'); return e && !e.hidden && e.textContent.indexOf('超过')>=0;})()")
    st2 = json.loads(js("(function(){var e=document.getElementById('seasonAge');return{"
                        "text:e.textContent,"
                        "due:document.querySelector('.tab[data-tab=\"season\"]').classList.contains('is-due')};})()"))
    chk('超过 7 天 SLA' in st2['text'], '超期分支文案', st2['text'])
    chk(st2['due'], '超期时「赛季更新」标签高亮 is-due')
    ses.shot(os.path.join(IMG, 'ship-02-lab-season-overdue.png'))
finally:
    with open(diff_path, 'wb') as f:
        f.write(original)
    print('  INFO  season_diff.json 已按字节还原')

print('=== D 阶段口径与运营文案 ===')
goto(D, 'transition.html')
tl = json.loads(js("({n:document.querySelectorAll('.tl-stage[data-stage]').length,"
                   "note:(document.querySelector('.tl-note')||{}).textContent||'',"
                   "codes:[...document.querySelectorAll('.tl-stage')].map(x=>x.getAttribute('data-stage'))})"))
chk(tl['n'] == 5 and tl['codes'] == ['2-1', '3-2', '4-1', '4-5', '5-1'],
    '时间轴 5 阶段锚点', tl['codes'])
chk('ops_pacing.json' in tl['note'] and '非官方数值' in tl['note'], '阶段口径提示', tl['note'][:60])

goto(D, 'recommend.html')
wait('document.querySelectorAll(".note-src").length > 0')
cnt = ses.eval("document.querySelectorAll('.note-src').length")
chk(bool(cnt) and cnt > 0, '推荐卡运营口径标注', cnt)
try:
    comp = json.load(urllib.request.urlopen(D + 'api/comps', timeout=20))['data'][0]
    txt = ses.eval('compToText(' + json.dumps(comp, ensure_ascii=False) + ')')
    chk(isinstance(txt, str) and '运营口径：人工经验值' in txt and '数据版本：19.19.1 / S20' in txt,
        '导出 txt 含口径与版本尾巴', (txt or '')[-90:])
except Exception as e:
    chk(False, '导出文本验证', repr(e))

print('=== E 网页版双端 ===')
for base, label in [(D, '桌面 8002'), (W, '网页 8013')]:
    for fn in ['api/hexes']:
        d = json.load(urllib.request.urlopen(base + fn, timeout=20))
        c = d.get('categories') or {}
        chk(len(c.get('map', {})) == 335 and sum(c.get('counts', {}).values()) == 335,
            label + ' /api/hexes 分类', c.get('counts'))
goto(W, 'index.html')
wv = json.loads(js("({fn:typeof window.pivotTrack,"
                   "tag:!!document.querySelector('script[src*=\"workbuddy-analytics\"]'),"
                   "sdk:!!window.WorkBuddyAnalytics})"))
chk(wv['fn'] == 'function' and wv['tag'], '网页版埋点 + 统计脚本', wv)
print('  INFO  analytics SDK 加载状态：%s（本地 / 离线时 SDK 不发请求，事件留本地）' % wv['sdk'])

print('=== F 截图 ===')
goto(D, 'index.html', 1440, 900)
ses.shot(os.path.join(IMG, 'ship-01-home-1440.png'))
goto(D, 'recommend.html', 1440, 900)
wait('document.querySelectorAll(".note-src").length > 0')
ses.shot(os.path.join(IMG, 'ship-03-recommend-note.png'))
goto(D, 'index.html', 390, 844)
ses.shot(os.path.join(IMG, 'ship-04-home-390.png'))
print('  4 张截图写入 img/ship-*.png')

print('\n=== 汇总 ===')
print('失败项：', len(fails))
for f in fails:
    print(' -', f)
print('PASS' if not fails else 'HAS FAILURES')
sys.exit(0 if not fails else 1)
