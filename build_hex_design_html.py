# -*- coding: utf-8 -*-
"""生成单文件 UI 设计稿 hex_category_design.html（可双击打开，无外部依赖）。

本轮只做「分类 + UI 设计」：不修改 play.html、不接入运行时、不跑系统调试。
数据来自 hex_categories.json / hexes_db.json / 官方 hex-19.19.1-S20.js。
"""
import collections
import io
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, '金铲铲')
OUT = os.path.join(HERE, 'hex_category_design.html')

cat = json.load(io.open(os.path.join(SRC, 'hex_categories.json'), encoding='utf-8'))
db = json.load(io.open(os.path.join(SRC, 'hexes_db.json'), encoding='utf-8'))
off = json.load(io.open(os.path.join(SRC, '_official', 'hex-19.19.1-S20.js'), encoding='utf-8'))['data']

tier_of = {}
for k in ('silver', 'gold', 'prismatic'):
    for n in db[k]:
        tier_of[n] = k
desc_of = {}
for v in off.values():
    desc_of.setdefault(v['name'], v.get('desc', ''))

items = [{'n': n, 'c': c, 't': tier_of.get(n, 'silver'),
          'i': db['initials'].get(n, '#'), 'd': desc_of.get(n, '')[:110]}
         for n, c in sorted(cat['map'].items())]

payload = {
    'order': cat['order'], 'counts': cat['counts'], 'low': cat['low_confidence'],
    'meta': cat['_meta'], 'items': items,
}

TPL = u'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>海克斯分类 · UI 设计稿 | Hex Categories · UI Design Spec</title>
<style>
  :root{
    --bg:#07090a; --bg2:#0f1518; --bg3:#16201f; --line:#26332f; --line2:#35474a;
    --fg:#e6f0e4; --fg2:#9fb3ac; --fg3:#667b76; --lime:#d9ff43; --on:#111315;
    --mono:'IBM Plex Mono',ui-monospace,Menlo,monospace; --sans:'Noto Sans SC',system-ui,sans-serif;
  }
  html[data-t="light"]{ --bg:#f1ecdf; --bg2:#fffdf6; --bg3:#e8e1d1; --line:#c9c1ae;
    --line2:#a29a85; --fg:#111315; --fg2:#4c4a42; --fg3:#6a675c; --lime:#b8d400; }
  *{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--sans);
    line-height:1.6;-webkit-font-smoothing:antialiased}
  button{font:inherit;color:inherit;cursor:pointer;background:none;border:none}
  .wrap{max-width:1180px;margin:0 auto;padding:28px 20px 60px}
  .top{display:flex;align-items:flex-start;gap:16px;flex-wrap:wrap;border-bottom:1px solid var(--line);padding-bottom:18px}
  h1{font-size:22px;margin:0 0 4px;letter-spacing:.04em}
  .sub{font-family:var(--mono);font-size:12px;color:var(--fg3);letter-spacing:.06em}
  .badge{margin-left:auto;font-family:var(--mono);font-size:12px;border:1px solid var(--lime);
    color:var(--lime);padding:5px 10px;white-space:nowrap}
  .tools{margin-left:auto;display:flex;gap:8px}
  .tools button{border:1px solid var(--line2);padding:6px 12px;font-size:12px;font-family:var(--mono)}
  h2{font-size:15px;margin:34px 0 12px;font-family:var(--mono);letter-spacing:.1em;color:var(--fg2)}
  h2::before{content:'';display:inline-block;width:6px;height:6px;background:var(--lime);margin-right:9px;vertical-align:2px}
  .note{font-size:12px;color:var(--fg3);margin:-4px 0 14px}

  /* === 分类统计卡 === */
  .stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px}
  .stat{border:1px solid var(--line);background:var(--bg2);padding:12px 14px}
  .stat .n{font-family:var(--mono);font-size:22px;color:var(--lime);line-height:1.1}
  .stat .t{font-size:13px;font-weight:700;margin-top:2px}
  .stat .r{height:3px;background:var(--line);margin-top:9px}
  .stat .r i{display:block;height:100%;background:var(--lime)}
  .stat .d{font-size:12px;color:var(--fg3);margin-top:7px;min-height:34px}

  /* === 设计稿 mockup === */
  .spec{border:1px solid var(--line2);background:var(--bg2);padding:0;overflow:hidden}
  .spec-bar{display:flex;align-items:center;gap:10px;padding:8px 14px;border-bottom:1px solid var(--line);
    font-family:var(--mono);font-size:12px;color:var(--fg3)}
  .spec-bar b{color:var(--fg)}
  .stage{padding:18px}
  .stepbar{display:grid;grid-template-columns:auto 1fr auto;gap:12px;align-items:center;
    padding-bottom:12px;border-bottom:1px solid var(--line)}
  .stepno{background:var(--lime);color:var(--on);font-family:var(--mono);font-size:12px;font-weight:700;padding:4px 8px}
  .stepbar b{display:block;font-size:15px}
  .stepbar i{font-style:normal;font-size:12px;color:var(--fg3)}
  .ghost{border:1px solid var(--line2);padding:5px 12px;font-size:12px}
  /* 控件区 */
  .band{padding:14px 0 16px;border-bottom:1px solid var(--line)}
  .row{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
  .row .lbl{font-family:var(--mono);font-size:12px;color:var(--fg3);margin-right:4px;letter-spacing:.08em}
  .tier,.catrow{margin-bottom:10px}
  .pill{border:1px solid var(--line2);padding:7px 12px;font-size:12px;display:inline-flex;
    align-items:center;gap:6px;white-space:nowrap;min-height:32px}
  .pill b{font-family:var(--mono);font-size:12px;opacity:.6;font-weight:400}
  .pill:hover{border-color:var(--fg3)}
  .pill.on{background:var(--lime);border-color:var(--lime);color:var(--on);font-weight:700}
  .pill.on b{opacity:.6}
  .dot{width:7px;height:7px;border-radius:50%;flex:0 0 auto}
  .search{width:100%;padding:9px 12px;background:var(--bg);border:1px solid var(--line2);
    color:var(--fg);font-size:12px;font-family:var(--mono);outline:none;margin-bottom:10px}
  .alpha{display:flex;gap:3px;overflow-x:auto;flex-wrap:nowrap;padding-bottom:2px;scrollbar-width:thin}
  .alpha button{min-width:32px;height:32px;border:1px solid var(--line);font-family:var(--mono);
    font-size:12px;flex:0 0 auto}
  .alpha button.on{background:var(--lime);border-color:var(--lime);color:var(--on);font-weight:700}
  /* 内容区 */
  .content{padding:12px 0 0}
  .hex-count{font-family:var(--mono);font-size:12px;color:var(--fg3);padding:0 0 10px}
  .hgroup{margin-bottom:22px}
  .hgroup-h{display:flex;align-items:center;gap:8px;margin:0 0 8px;font-family:var(--mono);
    font-size:12px;letter-spacing:.1em;color:var(--lime);position:sticky;top:0;background:var(--bg);padding:6px 0}
  .hgroup-h b{font-size:13px} .hgroup-h i{font-style:normal;color:var(--fg3)}
  .hgroup-h::after{content:'';flex:1;height:1px;background:var(--line)}
  .chips{display:grid;grid-template-columns:repeat(auto-fill,minmax(148px,1fr));gap:8px}
  .chip{border:1px solid var(--line2);padding:9px 12px;font-size:12px;text-align:left;
    background:var(--bg2);color:var(--fg2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-height:34px}
  .chip:hover{border-color:var(--fg3);color:var(--fg)}
  .chip.on{background:var(--lime);border-color:var(--lime);color:var(--on);font-weight:700}
  /* 状态区 */
  .selbar{border-top:1px solid var(--line);margin-top:6px;padding:12px 0 0;display:flex;
    align-items:center;gap:8px;flex-wrap:wrap;font-family:var(--mono);font-size:12px;color:var(--fg3)}
  .chain{border:1px solid var(--line2);padding:4px 9px;color:var(--fg)}

  /* === 说明 === */
  .grid2{display:grid;grid-template-columns:1fr 1fr;gap:14px}
  .card{border:1px solid var(--line);background:var(--bg2);padding:14px 16px}
  .card h3{margin:0 0 8px;font-size:13px;font-family:var(--mono);letter-spacing:.06em;color:var(--lime)}
  .card ul{margin:0;padding-left:18px;font-size:12px;color:var(--fg2)} .card li{margin:5px 0}
  code{font-family:var(--mono);font-size:12px;color:var(--fg);background:var(--bg3);padding:1px 4px}
  table{width:100%;border-collapse:collapse;font-size:12px}
  th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line)}
  th{font-family:var(--mono);color:var(--fg3);font-weight:400;letter-spacing:.06em}
  .flow{display:flex;gap:8px;flex-wrap:wrap;align-items:center;font-family:var(--mono);font-size:12px;margin:6px 0 14px}
  .flow span{border:1px solid var(--line2);padding:6px 10px}
  .flow i{font-style:normal;color:var(--lime)}
  /* 清单 */
  details{border:1px solid var(--line);background:var(--bg2);margin-bottom:8px}
  summary{padding:10px 14px;cursor:pointer;font-size:13px;font-family:var(--mono)}
  .list{padding:0 14px 12px;display:grid;grid-template-columns:repeat(auto-fill,minmax(215px,1fr));gap:5px}
  .list span{font-size:12px;color:var(--fg2);border-bottom:1px solid var(--line);padding:4px 2px;
    overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .list span.low{color:#ffc24a}
  .foot{margin-top:30px;border-top:1px solid var(--line);padding-top:14px;font-size:12px;color:var(--fg3)}
  @media(max-width:720px){.grid2{grid-template-columns:1fr}.stage{padding:12px}
    .chips{grid-template-columns:repeat(auto-fill,minmax(124px,1fr))}.wrap{padding:18px 12px 40px}}
</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <div>
      <h1>海克斯分类 · UI 设计稿</h1>
      <div class="sub">Hex Categories / UI Design Spec　·　S20 · 19.19.1　·　335 hexes</div>
    </div>
    <div class="tools">
      <button type="button" id="btnTheme">◐ 主题</button>
      <span class="badge">设计稿 · 未接入系统 / DESIGN ONLY</span>
    </div>
  </div>

  <h2>01 分类结果 / Classification</h2>
  <div class="note">口径：依据官方 <code>hex.js</code> 的 <code>desc</code> 效果文本 + 名称关键词加权，单类归属；同系列（I / II / +）强制同类；37 条低置信条目已标注，供系统调试阶段复核。</div>
  <div class="stats" id="stats"></div>

  <h2>02 UI 设计稿 / Interactive mockup</h2>
  <div class="note">沿用「三段分层带」：控件区新增一条分类筛选，内容区与状态区保持不变。点稀有度或类别，计数与列表会实时重算——这是设计意图，不是已上线的功能。</div>
  <div class="spec">
    <div class="spec-bar"><b>play.html / hex</b><span>screen[data-screen="hex"]</span>
      <span style="margin-left:auto">A–Z · 三段分层带</span></div>
    <div class="stage">
      <div class="stepbar">
        <span class="stepno">01</span>
        <div><b>你这一局拿到了哪些海克斯？</b><i>每档各选 1 个 · 已按拼音 A→Z 排序</i></div>
        <button class="ghost" type="button">返回</button>
      </div>
      <div class="band">
        <div class="row tier" id="tiers"><span class="lbl">稀有度</span></div>
        <div class="row catrow" id="cats"><span class="lbl">分类</span></div>
        <input class="search" id="q" placeholder="输入名称 / 拼音；只打一个字母可筛首字母" autocomplete="off">
        <div class="alpha" id="alpha"></div>
      </div>
      <div class="content">
        <div class="hex-count" id="count"></div>
        <div id="groups"></div>
      </div>
      <div class="selbar" id="sel"></div>
    </div>
  </div>

  <h2>03 设计约定 / Design rules</h2>
  <div class="flow"><span>① 稀有度（必选其一）</span><i>→</i><span>② 分类（可全选）</span><i>→</i>
    <span>③ A–Z（可选）</span><i>→</i><span>④ 搜索（叠加）</span></div>
  <div class="grid2">
    <div class="card"><h3>组件与样式 / Components</h3><ul>
      <li>新增 <code>#hexCats</code> 分类条，复用 <code>.pill / .pill.on</code>；与 <code>.alpha</code> 共用 <code>overflow-x:auto + scroll-snap-type:x proximity</code>。</li>
      <li>分类计数随 <code>S.hexTab</code> 动态重算（如白银档经济类 22 个），由新增 <code>hex_categories.json</code> 的 <code>by_tier</code> 提供。</li>
      <li>类别色点仅用于「识别」，<strong>选中态仍统一为 <code>var(--lime)</code> + 深字</strong>，不破坏上一轮的颜色统一。</li>
      <li>分组头沿用 <code>.hgroup-h</code> sticky；<code>.chips / .chip</code> 网格不变；状态区 <code>.selbar</code> 增加筛选链回显。</li>
      <li>可选第二视图「按类别分组」：<code>renderHex()</code> 增加 <code>S.groupBy</code>，默认仍为 A–Z，不改变排序键。</li>
    </ul></div>
    <div class="card"><h3>响应式与交互 / Responsive & feedback</h3><ul>
      <li>≤640px：分类条与 A–Z 条都单行横向滚动，「全部」按钮 <code>position:sticky; left:0</code>；控件区不折成三行。</li>
      <li>三档仍等宽 <code>repeat(3,1fr)</code>；分类 pill 最小 32×32，保留 <code>:focus-visible</code>。</li>
      <li>筛选结果变化由 <code>.hex-count</code> 的 <code>aria-live="polite"</code> 播报；类别按钮带 <code>aria-pressed</code>。</li>
      <li>状态区回显 <code>白银 · 经济类 · B</code>，可一键清除；空结果给明确提示而非空白。</li>
      <li>不改 <code>cmpHex()</code>、<code>initials/pinyin</code>、<code>S.alpha / S.hexQ</code>、每档选 1 个规则。</li>
    </ul></div>
  </div>

  <h2>04 下一阶段：系统调试清单 / Next: integration checklist</h2>
  <table><thead><tr><th>步骤</th><th>动作</th><th>验证标准</th></tr></thead><tbody>
    <tr><td>1</td><td>把 <code>hex_categories.json</code> 放进静态白名单读取范围（或由 <code>/api/hexes</code> 附带返回）</td><td>桌面版 8002 与网页版 8013 都能取到，且不暴露源码</td></tr>
    <tr><td>2</td><td><code>renderHex()</code> 增加 <code>S.cat</code> 过滤，<code>renderHexTabs()</code> 后插入 <code>renderHexCats()</code></td><td>三类筛选叠加结果 = 手算交集，84/133/118 不变</td></tr>
    <tr><td>3</td><td><code>_final_check.py</code> 增加分类覆盖率断言</td><td>map 335 条、无遗漏、无重复、合计 = 335</td></tr>
    <tr><td>4</td><td>CDP 回归：6 页 × 16 宽度 + 向导 6 路径 + 深浅主题</td><td>0 失败，320/390/1440 无横向溢出</td></tr>
    <tr><td>5</td><td>复核 <code>low_confidence</code> 的 37 条</td><td>人工确认后写入 <code>EXCEPTIONS</code> 并重跑分类器</td></tr>
  </tbody></table>

  <h2>05 全量分类清单 / Full mapping</h2>
  <div class="note">黄色 = 低置信条目（建议调试阶段优先复核）。悬停可看官方效果文本节选。</div>
  <div id="lists"></div>

  <div class="foot">本轮仅完成分类与 UI 设计；未修改 <code>play.html</code>、未接入运行时、未执行系统调试。
    数据源：<code>hex_categories.json</code> / <code>hexes_db.json</code> / 官方 <code>hex-19.19.1-S20.js</code>。</div>
</div>
<script>
const DATA = __DATA__;
const TIERS=[['silver','白银',84],['gold','黄金',133],['prismatic','棱彩',118]];
const COLORS={'经济类':'#ffc24a','装备类':'#6f8bff','战力类':'#ff5b3d','强化类':'#c78bff','羁绊类':'#43e0d8','其他类':'#9fb3ac'};
const LOW=new Set(DATA.low);
const S={tier:'silver',cat:'全部',alpha:'全部',q:'',picked:null};
const $=id=>document.getElementById(id);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

function stats(){
  $('stats').innerHTML=DATA.order.map(c=>{
    const n=DATA.counts[c],pct=Math.round(n/335*100);
    const desc={'经济类':'金币 / 利息 / 刷新 / 经验人口','装备类':'成装 / 散件 / 锻造 / 重铸',
      '战力类':'全员属性与战斗数值','强化类':'特定弈子 / 复制 / 升星 / 专属',
      '羁绊类':'纹章 / 之冕 / 之环 / 羁绊人数','其他类':'骰子等特殊机制兜底'}[c];
    return '<div class="stat"><div class="n">'+n+'</div><div class="t">'+c+'</div>'+
      '<div class="r"><i style="width:'+pct+'%"></i></div><div class="d">'+desc+'</div></div>';
  }).join('');
}
function tiers(){
  $('tiers').innerHTML='<span class="lbl">稀有度</span>'+TIERS.map(t=>
    '<button class="pill'+(S.tier===t[0]?' on':'')+'" data-tier="'+t[0]+'">'+t[1]+'<b>'+t[2]+'</b></button>').join('');
}
function cats(){
  const pool=DATA.items.filter(x=>x.t===S.tier);
  const cnt={}; pool.forEach(x=>cnt[x.c]=(cnt[x.c]||0)+1);
  $('cats').innerHTML='<span class="lbl">分类</span>'+
    '<button class="pill'+(S.cat==='全部'?' on':'')+'" data-cat="全部">全部<b>'+pool.length+'</b></button>'+
    DATA.order.map(c=>'<button class="pill'+(S.cat===c?' on':'')+'" data-cat="'+c+'"'+
      (cnt[c]?'':' disabled style="opacity:.35"')+'><i class="dot" style="background:'+COLORS[c]+'"></i>'+
      c+'<b>'+(cnt[c]||0)+'</b></button>').join('');
}
function alpha(){
  const pool=filtered();
  const cnt={}; pool.forEach(x=>cnt[x.i]=(cnt[x.i]||0)+1);
  const keys=['#'].concat('ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split(''));
  $('alpha').innerHTML='<button data-alpha="全部" class="'+(S.alpha==='全部'?'on':'')+'">全部</button>'+
    keys.map(k=>'<button data-alpha="'+k+'" class="'+(S.alpha===k?'on':'')+'"'+
      (cnt[k]?'':' disabled style="opacity:.3"')+'>'+k+'</button>').join('');
}
function filtered(){
  let a=DATA.items.filter(x=>x.t===S.tier);
  if(S.cat!=='全部') a=a.filter(x=>x.c===S.cat);
  const q=S.q.trim().toLowerCase();
  if(q) a=a.filter(x=>x.n.toLowerCase().indexOf(q)>=0||x.d.toLowerCase().indexOf(q)>=0);
  if(S.alpha!=='全部') a=a.filter(x=>x.i===S.alpha);
  return a;
}
function groups(){
  const a=filtered();
  $('count').textContent='按拼音首字母分组 · 共 '+a.length+' 个'+
    (S.cat!=='全部'?'（'+S.cat+'）':'');
  if(!a.length){ $('groups').innerHTML='<div class="hex-count">这一档没有匹配的海克斯</div>'; return; }
  const g={}; a.forEach(x=>(g[x.i]=g[x.i]||[]).push(x));
  const keys=Object.keys(g).sort((x,y)=>x==='#'?1:y==='#'?-1:x.localeCompare(y,'en'));
  $('groups').innerHTML=keys.map(k=>'<div class="hgroup"><div class="hgroup-h"><b>'+k+'</b><i>'+
    g[k].length+' 个</i></div><div class="chips">'+g[k].map(x=>
      '<button class="chip'+(S.picked===x.n?' on':'')+'" data-pick="'+esc(x.n)+'" title="'+esc(x.d)+'">'+
      esc(x.n)+'</button>').join('')+'</div></div>').join('');
}
function sel(){
  const chain=[TIERS.find(t=>t[0]===S.tier)[1],S.cat==='全部'?'全部分类':S.cat,S.alpha==='全部'?'A–Z':S.alpha];
  $('sel').innerHTML='<span class="chain">'+chain.join(' · ')+'</span>'+
    (S.picked?'<span>已选：'+esc(S.picked)+'</span>':'<span>还没有选海克斯 · 点卡片可预览选中态</span>');
}
function render(){tiers();cats();alpha();groups();sel();}
function lists(){
  $('lists').innerHTML=DATA.order.map(c=>{
    const arr=DATA.items.filter(x=>x.c===c);
    return '<details><summary>'+c+' · '+arr.length+' 个</summary><div class="list">'+
      arr.map(x=>'<span class="'+(LOW.has(x.n)?'low':'')+'" title="'+esc(x.d)+'">'+esc(x.n)+'</span>').join('')+
      '</div></details>';
  }).join('');
}
document.addEventListener('click',e=>{
  const b=e.target.closest('button'); if(!b) return;
  if(b.dataset.tier){S.tier=b.dataset.tier;S.cat='全部';S.alpha='全部';S.picked=null;render();}
  else if(b.dataset.cat){S.cat=b.dataset.cat;S.alpha='全部';S.picked=null;render();}
  else if(b.dataset.alpha){S.alpha=b.dataset.alpha;render();}
  else if(b.dataset.pick){S.picked=S.picked===b.dataset.pick?null:b.dataset.pick;groups();sel();}
});
$('q').addEventListener('input',e=>{S.q=e.target.value;S.alpha='全部';render();});
$('btnTheme').addEventListener('click',()=>{
  document.documentElement.dataset.t=document.documentElement.dataset.t==='light'?'dark':'light';
});
stats();render();lists();
</script>
</body>
</html>
'''

html = TPL.replace('__DATA__', json.dumps(payload, ensure_ascii=False, separators=(',', ':')))
with io.open(OUT, 'w', encoding='utf-8') as f:
    f.write(html)
print('design written:', OUT, os.path.getsize(OUT), 'bytes')
print('items:', len(items), 'low:', len(payload['low']))
