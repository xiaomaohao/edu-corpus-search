#!/usr/bin/env python3
"""Phase 5: production static-site builder (mockup v2 design).

Layout/tokens follow the user-approved docs/site_mockup_v2.html: faceted
search page (custom facet sidebar + record cards on the official Pagefind
Composable engine), reader pages with 字号/行距/夜间 controls and citation.
Text normalized to simplified at build (search + display); scans hold originals.
Stdlib + hanziconv only.
"""
import argparse
import json
import re
from html import escape
from pathlib import Path

from hanziconv import HanziConv

ROOT = Path(__file__).resolve().parents[1]
REC = ROOT / 'data' / 'records'

THEME_NAME = {
    'higher': '高等教育', 'primary': '初等教育', 'secondary': '中等教育', 'preschool': '幼儿教育',
    'teacher_edu': '师范教育', 'vocational': '职业教育与技术学校', 'adult': '工农业余教育与扫盲',
    'compulsory': '义务教育与普及', 'minority': '民族教育', 'abroad': '留学与对外交流',
    'ideology': '思想政治教育', 'youth': '团队组织与校外教育', 'admission': '招生与毕业分配',
    'teachers': '教师队伍', 'funding': '教育经费与条件', 'curriculum': '课程教材与教学',
    'sports_health': '体育卫生与军训', 'language': '语言文字', 'research': '科学研究',
    'admin': '教育行政与督导', 'special': '特殊教育', 'private': '民办与社会力量办学',
    'distance': '电化教育与远程教育', 'safety': '安全与综合治理', 'policy': '方针政策与综合工作',
    'system': '学制与教育体系',
}
UNIT_LABEL = {
    'vol1_1949-1975': '重要教育文献·第一卷 1949–1975',
    'vol2_1976-1997': '重要教育文献·第二卷 1976–1997',
    'vol3_1998-2002': '重要教育文献·第三卷 1998–2002',
    'vol4_2003-2008': '重要教育文献·第四卷 2003–2008',
    'hb_1949-1952': '教育文献法令汇编1949–1952',
    'hb_1953': '教育文献法令汇编1953',
    'hb_1954': '教育文献法令汇编1954',
    'hb_1955': '教育文献法令汇编1955',
    'hb_1956': '教育文献法令汇编1956',
    'hb_1957': '教育文献法令汇编1957',
    'hb_1958': '教育文献法令汇编1958',
    'hb_1959': '教育文献法令汇编1959',
    'hb_1960': '教育文献法令汇编1960',
    'hb_1961': '教育文献法令汇编1961',
    'hb_1962': '教育文献法令汇编1962',
    'hb_1963': '教育文献法令汇编1963',
}
FACET_LABELS = {
    'theme': '主题分类', 'decade': '发文年代', 'source': '所属卷册',
    'genre': '公文文种', 'issuer': '发文单位',
}
FACET_VALUE_LABELS = {
    'decade': {'unknown': '年代待核'},
}
TITLES = {}

CSS = ''':root{color-scheme:light;--bg:#f4f2eb;--paper:#fffefa;--ink:#202923;--muted:#526057;--line:#cdd3c8;--accent:#245443;--soft:#e6ede3;--mark:#f3e5a7;--reading:20px;--leading:2.0;font:16.5px/1.75 'PingFang SC','Microsoft YaHei','Noto Sans CJK SC',sans-serif}
body.dark{color-scheme:dark;--bg:#1d2520;--paper:#252f28;--ink:#f0f2e9;--muted:#b7c5b8;--line:#4c5c50;--accent:#a7d6bc;--soft:#32493c;--mark:#685820}
*{box-sizing:border-box;-webkit-tap-highlight-color:rgba(36,84,67,.12)}body{margin:0;color:var(--ink);background:var(--bg);text-size-adjust:100%;-webkit-text-size-adjust:100%}
a{color:var(--accent);text-underline-offset:.23em}button,input,select,textarea{font:inherit;color:inherit}
button,input,select,textarea{padding:.45rem .65rem;border:1px solid var(--line);border-radius:4px;background:var(--paper)}
button{cursor:pointer}button:hover{border-color:var(--accent)}:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.primary{background:var(--accent);color:#fff;border-color:var(--accent)}
h1,.entry-title,.brand,.doc-article{font-family:'Songti SC','Noto Serif CJK SC','SimSun',serif}
header{background:var(--paper);border-bottom:1px solid var(--line)}
.mast,.shell,footer{max-width:1220px;margin:auto;padding-inline:clamp(16px,4vw,48px)}
.mast{display:flex;justify-content:space-between;align-items:center;gap:12px;padding-block:19px}
.brand{font-weight:750;text-decoration:none;font-size:1.28rem}
.stamp,.kicker{color:var(--accent);font-size:.77rem;letter-spacing:.13em;font-weight:700}
.stamp{border:1px solid var(--line);padding:.15rem .48rem}
.shell{padding-block:26px 52px}
.intro{border-bottom:1px solid var(--line);padding-bottom:22px}
h1{margin:.22rem 0 .45rem;font-size:clamp(1.7rem,4vw,2.7rem);line-height:1.3}
.intro h1{font-size:clamp(1.45rem,2.6vw,1.875rem)}
.reading h1{font-size:clamp(1.3rem,2.2vw,1.5rem);line-height:1.45}
.muted{color:var(--muted)}p{margin:.45rem 0}
.query{display:grid;grid-template-columns:1fr auto;gap:8px;margin-top:16px}
#sortsel{appearance:none;-webkit-appearance:none;padding:.45rem 1.9rem .45rem .7rem;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23526057' stroke-width='1.6'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right .55rem center}.dark #sortsel{background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23b7c5b8' stroke-width='1.6'/%3E%3C/svg%3E")}
.query input{min-width:0}
.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
#filter-toggle{display:none}
.layout{display:grid;grid-template-columns:215px minmax(0,1fr);gap:clamp(18px,4vw,52px);padding-top:23px}
.facet details{border-top:1px solid var(--line);padding:.5rem 0}
.facet summary{cursor:pointer;font-weight:600}
.facet label{display:block;font-size:.92rem;padding:.14rem 0}
.facet input{margin-right:.45rem}
.toolbar{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
.tags{margin:.6rem 0}.tags button{font-size:.85rem;margin:0 .4rem .4rem 0}
.record{border-bottom:1px solid var(--line);padding:1rem 0}
.kicker{display:block;margin-bottom:.15rem}
.entry-title{font-size:1.18rem;line-height:1.45}
.snippet{font-size:.93rem;color:var(--muted)}
mark{background:var(--mark);color:inherit;padding:0 .1em}
.reader-top{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:1rem}
.controls button{margin-left:.4rem}
.read-grid{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:clamp(18px,4vw,52px)}
.doc-article p{font-size:var(--reading-user, var(--reading));line-height:var(--leading);margin:1.05rem 0;text-indent:2em;letter-spacing:.014em;text-align:justify;font-family:'Songti SC','Noto Serif CJK SC','SimSun',serif}
.folio{color:var(--muted);font-size:.85rem;text-align:center;text-indent:0!important}
.side section{border-top:1px solid var(--line);padding:.8rem 0}
.side h2{font-size:1rem;margin:.2rem 0 .5rem}
.side dl{display:grid;grid-template-columns:5.5rem 1fr;gap:.3rem .6rem;font-size:.92rem;margin:0}
.side dt{color:var(--muted)}
.side dd{margin:0}
.cite-inline{background:var(--soft);border:1px solid var(--line);border-radius:6px;padding:.8rem 1rem;font-size:.9rem;margin:1.4rem 0}
.empty{padding:2rem 0}
.tag{display:inline-block;border:1px solid var(--line);border-radius:4px;padding:0 .45rem;margin:0 .3rem .3rem 0;background:var(--paper);font-size:.85rem}
.topnav{margin-left:auto}.topnav a{margin-left:14px}
#copycite{margin-top:.5rem}
#pager{display:flex;flex-wrap:wrap;justify-content:center;align-items:center}#pager button,#pager input{min-height:44px;margin:.15rem .2rem}#pager[hidden]{display:none}
@media(max-width:720px){body{-webkit-text-size-adjust:100%}
.record,.doc-article p,.side dd{overflow-wrap:anywhere}
.doc-article{max-width:46em}
.doc-article strong.lead{color:var(--accent);font-weight:700;letter-spacing:.02em}
@media(max-width:900px){.doc-article{max-width:none}}
@media(max-width:640px){:root{--reading:17.5px;--leading:1.9;font-size:15.5px;line-height:1.7}.doc-article p{margin:.8rem 0;text-align:left}h1{font-size:1.4rem;line-height:1.35}.entry-title{font-size:1.06rem}}
.query{grid-template-columns:1fr auto}.query label{display:none}
#filter-toggle{display:inline-flex;align-items:center;gap:.4rem;min-height:44px;width:100%;justify-content:center;margin:0 0 .6rem}
.facet{display:none;border:1px solid var(--line);border-radius:6px;background:var(--paper);padding:.4rem .8rem .8rem;margin-bottom:14px}
.facet.open{display:block}
.facet details,.facet summary{min-height:44px}
.facet summary{display:flex;align-items:center}
.record{padding:1rem 0}
.read-grid{grid-template-columns:1fr!important}
.doc-article p{font-size:var(--reading);line-height:var(--leading)}
.toolbar button,.controls button,.query input,.query button,#more{min-height:44px}
.tags button{min-height:44px;display:inline-flex;align-items:center}
.side{font-size:.95rem}}
footer{color:var(--muted);text-align:center;font-size:.85rem;padding:1.5rem;border-top:1px solid var(--line);margin-top:2rem}
'''

SITE_URL = 'https://xiaomaohao.github.io/edu-corpus-search/'

HEAD = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<script async src="https://www.googletagmanager.com/gtag/js?id=G-YHDF5W0N5T"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments)}}gtag('js',new Date());gtag('config','G-YHDF5W0N5T');</script>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{ogurl}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{ogurl}">
<meta property="og:type" content="website">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Ctext y='0.9em' font-size='88'%3E📜%3C/text%3E%3C/svg%3E">
<link rel="stylesheet" href="{root}assets/style.css"></head>
<body><header data-pagefind-ignore><div class="mast"><a class="brand" href="{root}index.html">中国教育政策文献库</a>
<span class="stamp">OCR 检索版</span><nav class="topnav"><a href="{root}about.html">关于本站</a></nav></div></header><main class="shell">'''

FOOT = ('<footer data-pagefind-ignore>本站为 OCR 文本，繁体原件以简体呈现，引用请以纸质版或扫描件核对 · '
        '供学术研究使用 · <a href="{{root}}about.html">关于本站</a> · <button class="fb-open" type="button">意见反馈</button></footer></body></html>')

FB_MAIL = 'mouse107.5@gmail.com'
FB_FORMSPREE = ''  # 若注册 formspree.io,填入 https://formspree.io/f/XXXX 即站内直发

FB = (
    '<style data-pagefind-ignore>'
    '.fb-open{background:none;border:none;padding:0;color:inherit;'
    'font:inherit;cursor:pointer;text-decoration:underline}'
    '#fb-dialog{border:1px solid #ccc;border-radius:8px;max-width:480px;'
    'width:92%;padding:18px;font:inherit}'
    '#fb-dialog::backdrop{background:rgba(0,0,0,.35)}'
    '#fb-dialog h2{margin:0 0 10px;font-size:1.05rem}'
    '#fb-dialog label{display:block;margin:10px 0 4px;font-size:.9rem}'
    '#fb-dialog textarea,#fb-dialog input,#fb-dialog select{width:100%;'
    'box-sizing:border-box;font:inherit;padding:6px;border:1px solid #bbb;'
    'border-radius:4px}'
    '#fb-dialog .fb-row{display:flex;gap:8px;justify-content:flex-end;margin-top:14px}'
    '#fb-dialog .muted{color:#777;font-size:.82rem;margin-top:8px}'
    '</style>'
    '<dialog id="fb-dialog" data-pagefind-ignore>'
    '<h2>意见反馈</h2>'
    '<label for="fb-type">问题类型</label>'
    '<select id="fb-type">'
    '<option>检索结果（找不到/排序/筛选）</option>'
    '<option>正文文字（OCR 误识/缺文）</option>'
    '<option>著录信息（标题/日期/单位/文号）</option>'
    '<option>页面显示</option>'
    '<option>其他建议</option>'
    '</select>'
    '<label for="fb-msg">问题描述</label>'
    '<textarea id="fb-msg" rows="5" placeholder="请描述遇到的问题，可附检索词或文件标题"></textarea>'
    '<label for="fb-contact">联系方式（选填，方便回复）</label>'
    '<input id="fb-contact" placeholder="邮箱或其他">'
    '<div class="fb-row">'
    '<button id="fb-cancel" type="button">取消</button>'
    '<button id="fb-send" type="button" class="primary">发送反馈</button>'
    '</div>'
    '<p class="muted">发送将打开你的邮件客户端并预填页面信息；'
    '也可直接发邮件到 ' + FB_MAIL + '。</p>'
    '</dialog>'
    '<script data-pagefind-ignore>'
    '(function(){'
    "var d=document.getElementById('fb-dialog');if(!d)return;"
    "document.querySelectorAll('.fb-open').forEach(function(b){"
    "b.addEventListener('click',function(){try{d.showModal()}catch(e){}});});"
    "document.getElementById('fb-cancel').addEventListener('click',function(){d.close()});"
    "document.getElementById('fb-send').addEventListener('click',function(){"
    "var type=document.getElementById('fb-type').value;"
    "var msg=document.getElementById('fb-msg').value.trim();"
    "if(!msg){document.getElementById('fb-msg').focus();return;}"
    "var contact=document.getElementById('fb-contact').value.trim();"
    "var m=location.pathname.match(/doc\\/([a-z0-9-]+)\\.html/);"
    "var rid=m?m[1]:'(首页/关于页)';"
    "var body=msg+'\\n\\n——\\n页面：'+location.href+'\\n记录：'+rid"
    "+(contact?'\\n联系方式：'+contact:'');"
    "var href='mailto:' + FB_MAIL + '?subject='+encodeURIComponent('[教育文献库反馈] '+type)"
    "+'&body='+encodeURIComponent(body);"
    "location.href=href;d.close();});"
    '})();'
    '</script>'
)


def foot_html(root):
    return FOOT.format(root=root).replace(
        '</footer></body></html>',
        '</footer>' + FB + '</body></html>')


INDEX_JS = '''
<script src="./pagefind/pagefind-modular-ui.js"></script>
<div class="intro">
<h1>检索教育文献</h1>
<form class="query" id="qform">
  <label class="sr-only" for="q">关键词</label>
  <input id="q" type="search" placeholder="输入关键词检索" autocomplete="off">
  <button class="primary">检索</button>
</form>
<button id="filter-toggle" type="button">☰ 筛选条件</button>
</div>
<div class="layout">
<aside class="facet" aria-label="筛选条件"><div class="kicker">筛选</div><div id="facets"></div></aside>
<section aria-label="检索结果">
  <div class="toolbar"><strong id="count">输入关键词或使用筛选开始浏览</strong><select id="sortsel" aria-label="排序方式"><option value="rel">按相关度</option><option value="new">日期 新→旧</option><option value="old">日期 旧→新</option></select></div>
  <div class="tags" id="tags"></div>
  <div id="results"><p class="empty muted">开始检索后此处显示结果。</p></div>
  <div id="pager" style="text-align:center;margin-top:1rem" hidden>
    <button id="p-prev" type="button">‹ 上一页</button>
    <span id="p-info" class="muted" style="margin:0 .6rem"></span>
    <button id="p-next" type="button">下一页 ›</button>
    <span class="muted" style="margin-left:1rem">跳至</span>
    <input id="p-jump" type="number" min="1" style="width:4.5rem">
    <button id="p-go" type="button">跳转</button>
  </div>
</section></div>
<script>
'use strict';
const THEME=%THEME%, FACETS=%FACETS%, VLAB=%VLAB%, ULABEL=%ULABEL%;
const inst=new PagefindModularUI.Instance({bundlePath:new URL('./pagefind/',document.baseURI).href});
const PAGE_SIZE=20;let page=1,lastResults=null;
const fstate={};
const e=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const vlab=(k,v)=>(VLAB[k]&&VLAB[k][v])||(k==='theme'?(THEME[v]||v):(k==='decade'?v+'年代':(k==='source'?(ULABEL[v]||v):v)));
const activeList=()=>Object.keys(fstate).flatMap(k=>Object.keys(fstate[k]).filter(v=>fstate[k][v]).map(v=>[k,v]));
const activeFilters=()=>{const o={};for(const[k,vs]of Object.entries(fstate)){const ks=Object.keys(vs);if(ks.length)o[k]=ks;}return o;};
function rerun(){inst.searchFilters=activeFilters();inst.triggerSearch(document.getElementById('q').value.trim());}
inst.on('filters',f=>{browseMode=false;renderFacetBox(f.available);});
const keys=['theme','issuer','source','decade','genre'];
const SRC_ORDER=['vol1_1949-1975','vol2_1976-1997','vol3_1998-2002','vol4_2003-2008','hb_1963','hb_1962','hb_1961','hb_1960','hb_1959','hb_1958','hb_1957','hb_1956','hb_1955','hb_1954','hb_1953','hb_1949-1952'];
const TIER1=['中共中央','国务院','政务院','全国人大常委会','全国人民代表大会常务委员会','中央军委','最高人民法院','最高人民检察院','中共中央办公厅','中央人民政府','中央书记处'];
const tier=v=>{const n=v;if(TIER1.includes(n)||n.startsWith('中共中央')||n.startsWith('中央人民政府'))return 0;
  if(/(部|委员会|总署|总局|署|局|办公室|办公厅|行)$/.test(n)&&!/省|市|自治区|县/.test(n)&&!/^全国|^中华|^中国|^共青团/.test(n))return 1;return 2;};
const sortVals=(k,vals)=>{if(k==='decade')return vals.sort((a,b)=>(parseInt(b[0])||-1)-(parseInt(a[0])||-1));
  if(k==='source'){const i=v=>{const x=SRC_ORDER.indexOf(v[0]);return x===-1?99:x;};return vals.sort((a,b)=>i(a)-i(b)||b[1]-a[1]);}
  if(k==='issuer')return vals.sort((a,b)=>tier(a[0])-tier(b[0])||b[1]-a[1]);
  return vals.sort((a,b)=>b[1]-a[1]);};
function renderFacetBox(available){const box=document.getElementById('facets');
  box.innerHTML=keys.map(k=>{const vals=Object.entries(available[k]||{});if(!vals.length)return '';
    return `<details ${k==='theme'||activeList().some(([kk])=>kk===k)?'open':''}><summary>${e(FACETS[k]||k)}</summary>`+
      sortVals(k,vals).map(([v,c])=>`<label><input type="checkbox" data-k="${k}" data-v="${e(v)}" ${fstate[k]&&fstate[k][v]?'checked':''}> ${e(vlab(k,v))} <small>(${c})</small></label>`).join('')+`</details>`;}).join('');}
document.getElementById('facets').addEventListener('change',ev=>{const x=ev.target;if(!x.dataset.k)return;
  fstate[x.dataset.k]=fstate[x.dataset.k]||{};if(x.checked)fstate[x.dataset.k][x.dataset.v]=true;else delete fstate[x.dataset.k][x.dataset.v];page=1;dispatch();});
function renderTags(){const box=document.getElementById('tags');
  box.innerHTML=activeList().map(([k,v])=>`<button data-remove="${k}" data-value="${e(v)}">${e(vlab(k,v))} ×</button>`).join('')
   +(activeList().length?'<button data-remove="__all">清除筛选</button>':'');
  box.querySelectorAll('[data-remove]').forEach(b=>b.onclick=()=>{const k=b.dataset.remove;
    if(k==='__all'){Object.keys(fstate).forEach(x=>delete fstate[x]);}
    else{delete fstate[k][b.dataset.value];}
    page=1;dispatch();});}
let sortMode='rel';const dateCache=new Map();
document.getElementById('sortsel').addEventListener('change',async ev=>{
  sortMode=ev.target.value;
  if(sortMode!=='rel'&&lastResults&&lastResults.results.length<=2000){
    document.getElementById('count').textContent='按日期整理中…';
    await Promise.all(lastResults.results.map((r,i)=>{if(dateCache.has(i))return 0;
      return r.data().then(d=>{dateCache.set(i,d.meta.date||'')})
        .catch(()=>{dateCache.set(i,'')});}));}
  renderCurrent();});
let lastSig='';
inst.on('results',res=>{lastResults=res;
  const sig=(document.getElementById('q').value.trim())+'|'+JSON.stringify(activeFilters());
  if(sig!==lastSig){page=1;lastSig=sig;}
  renderTags();renderResults();});
function renderPager(pages){const pg=document.getElementById('pager');pg.hidden=pages<=1;
  document.getElementById('p-info').textContent=`第 ${page.toLocaleString('zh-CN')} / ${pages.toLocaleString('zh-CN')} 页`;
  document.getElementById('p-prev').disabled=page<=1;
  document.getElementById('p-next').disabled=page>=pages;
  const j=document.getElementById('p-jump');j.value=page;j.max=pages;}
function renderCurrent(){browseMode?renderBrowseResults():renderResults();}
function gotoPage(p){page=Math.min(Math.max(1,p),99999);renderCurrent();
  const r=document.getElementById('results');if(r)r.scrollIntoView({block:'start'});}
function renderResults(){if(!lastResults)return;const box=document.getElementById('results');box.innerHTML='';
  const total=lastResults.results.length;
  if(!total){document.getElementById('count').textContent='0 条结果';
    box.innerHTML='<p class="empty muted">没有符合条件的结果。试试减少筛选项或换一个关键词。</p>';
    document.getElementById('pager').hidden=true;return;}
  const pages=Math.max(1,Math.ceil(total/PAGE_SIZE));
  page=Math.min(Math.max(1,page),pages);
  let view=lastResults.results.map((r,i)=>[i,r]);
  let countText=`共 ${total.toLocaleString('zh-CN')} 条结果`;
  if(sortMode!=='rel'){
    if(total<=2000){view.sort((a,b)=>{const x=dateCache.get(a[0])||'',y=dateCache.get(b[0])||'';
      if(x===y)return a[0]-b[0];const c=x<y?-1:1;return sortMode==='new'?-c:c;});}
    else countText+='（结果过多，仅按相关度排序）';}
  document.getElementById('count').textContent=countText;
  view.slice((page-1)*PAGE_SIZE,page*PAGE_SIZE).forEach(([,r])=>r.data().then(d=>{if(!box.isConnected)return;
    const sec=document.createElement('section');sec.className='record';
    const kicker=`${e(d.meta.date||'')} · ${e(d.meta.genre||'')}`;
    const rid=d.meta.record_id||'';
    const qv=document.getElementById('q').value.trim();
    let url=rid?('doc/'+rid+'.html'):d.url;
    if(qv)url+=(url.includes('?')?'&':'?')+'hl='+encodeURIComponent(qv);
    sec.innerHTML=`<span class="kicker muted">${kicker}</span>
      <a class="entry-title" href="${e(url)}">${d.meta.title||''}</a>
      <div class="meta muted">${e(d.meta.unit_label||'')}${d.meta.catalog_title?' · 目录题：'+e(d.meta.catalog_title):''}</div>
      <p class="snippet">${d.excerpt||''}</p>`;
    box.appendChild(sec);}));
  renderPager(pages);}
const input=document.getElementById('q');
let browseMode=false;let BROWSE=null;let browseItems=[];
const getVals=(r,k)=>k==='theme'?r.th:(k==='issuer'?r.is:[r[k==='source'?'src':(k==='decade'?'dc':'gn')]]);
function loadBrowse(){return BROWSE?Promise.resolve(BROWSE):fetch('data/browse.json').then(r=>r.json()).then(j=>{BROWSE=j;return BROWSE;});}
async function dispatch(){syncURL();let q=input.value.trim();q=q.replace(/[“”]/g,'"');q=q.replace(/"([^"]*)"/g,(m,p2)=>'"'+p2.replace(/[，。、；：？！（）《》—…·,.;:?!()]/g,'')+'"');if(q){browseMode=false;inst.searchFilters=activeFilters();inst.triggerSearch(q);return;}
  browseMode=true;await loadBrowse();
  browseItems=BROWSE.filter(r=>{for(const[k,vs]of Object.entries(fstate)){if(!vs||!Object.keys(vs).length)continue;if(!getVals(r,k).some(x=>vs[x]))return false;}return true;});
  const counts={};keys.forEach(k=>{const c={};browseItems.forEach(r=>getVals(r,k).forEach(v=>c[v]=(c[v]||0)+1));counts[k]=c;});
  renderFacetBox(counts);renderTags();renderBrowseResults();}
function renderBrowseResults(){const box=document.getElementById('results');box.innerHTML='';
  const total=browseItems.length;const pages=Math.max(1,Math.ceil(total/PAGE_SIZE));
  page=Math.min(Math.max(1,page),pages);
  document.getElementById('count').textContent=`共 ${total.toLocaleString('zh-CN')} 条结果`;
  if(!total){document.getElementById('count').textContent='0 条结果';
    box.innerHTML='<p class="empty muted">没有符合条件的结果。试试减少筛选项。</p>';document.getElementById('pager').hidden=true;return;}
  browseItems.slice((page-1)*PAGE_SIZE,page*PAGE_SIZE).forEach(r=>{const sec=document.createElement('section');sec.className='record';
    sec.innerHTML=`<span class="kicker muted">${e(r.d)} · ${e(r.gn)}</span>
      <a class="entry-title" href="doc/${e(r.i)}.html">${e(r.t)}</a>
      <div class="meta muted">${e(r.u)}${r.is&&r.is.length?' · 发文单位：'+e(r.is.join('、')):''}</div>`;
    box.appendChild(sec);});
  renderPager(pages);}
document.getElementById('qform').onsubmit=ev=>{ev.preventDefault();page=1;dispatch();};
function syncURL(){const u=new URLSearchParams();const qv=input.value.trim();if(qv)u.set('q',qv);
  activeList().forEach(([k,v])=>u.append(k,v));
  if(page>1)u.set('page',String(page));
  history.replaceState(null,'',u.toString()?'?'+u.toString():location.pathname);}
(function(){const UP=new URLSearchParams(location.search);const q0=UP.get('q');
  if(q0)input.value=q0;
  const p0=parseInt(UP.get('page')||'1',10);if(!isNaN(p0)&&p0>1)page=Math.min(p0,9999);
  keys.forEach(k=>UP.getAll(k).forEach(v=>{fstate[k]=fstate[k]||{};fstate[k][v]=true;}));})();
document.getElementById('results').addEventListener('click',ev=>{
  const a=ev.target.closest('a.entry-title');if(!a)return;
  sessionStorage.setItem('hb-scroll',String(scrollY));
  sessionStorage.setItem('hb-idx-url',location.href);});
window.addEventListener('pageshow',()=>{const y=sessionStorage.getItem('hb-scroll');
  if(y&&document.querySelector('#results .record')){window.scrollTo(0,Number(y));sessionStorage.removeItem('hb-scroll');}});
input.addEventListener('input',()=>{clearTimeout(window.__t);window.__t=setTimeout(()=>{page=1;dispatch();},350);});
document.getElementById('p-prev').onclick=()=>{if(page>1)gotoPage(page-1);};
document.getElementById('p-next').onclick=()=>{gotoPage(page+1);};
document.getElementById('p-go').onclick=()=>{const v=parseInt(document.getElementById('p-jump').value,10);if(v>=1)gotoPage(v);};
document.getElementById('p-jump').onkeydown=ev=>{if(ev.key==='Enter'){ev.preventDefault();document.getElementById('p-go').click();}};
const ft=document.getElementById('filter-toggle');
ft.onclick=()=>{const f=document.querySelector('.facet');f.classList.toggle('open');ft.textContent=f.classList.contains('open')?'✕ 收起筛选':'☰ 筛选条件';};
dispatch();
</script>
'''

READER_JS = '''
<div class="reader-top"><a href="../index.html">← 返回检索</a>
<div class="controls"><button id="size" type="button">字号</button>
<button id="leading" type="button">行距</button>
<button id="theme" type="button" aria-pressed="false">夜间</button></div></div>
<script>
'use strict';
const pref=(k,v)=>localStorage.setItem('r-'+k,v),get=(k,v)=>localStorage.getItem('r-'+k)||v;
function setting(id,key,values,css,label){const btn=document.getElementById(id);let i=Math.max(0,values.indexOf(get(key,values[0])));
  const apply=()=>{document.documentElement.style.setProperty(css,values[i]);btn.textContent=label+' '+values[i];};
  apply();btn.onclick=()=>{i=(i+1)%values.length;pref(key,values[i]);apply()};}
setting('size','size',['20px','23px','26px','18px'],'--reading-user','字号');
setting('leading','leading',['1.95','2.3','1.65'],'--leading','行距');
const themeBtn=document.getElementById('theme');
const applyTheme=on=>{document.body.classList.toggle('dark',on);themeBtn.textContent=on?'日间':'夜间';themeBtn.setAttribute('aria-pressed',String(on))};
applyTheme(get('dark','0')==='1');themeBtn.onclick=()=>{const on=!document.body.classList.contains('dark');pref('dark',on?'1':'0');applyTheme(on)};
const cb=document.getElementById('copycite');
if(cb)cb.onclick=async()=>{const st=document.getElementById('copied');
  try{await navigator.clipboard.writeText(cb.dataset.cite);st.textContent='已复制';}
  catch(e){st.textContent='复制失败，请手动选中文字';}
  setTimeout(()=>{st.textContent='';},2500);};
const back=document.querySelector('.reader-top a');
if(back){const u=sessionStorage.getItem('hb-idx-url');
  if(u){back.addEventListener('click',ev=>{ev.preventDefault();location.href=u;});}}

function hlRun(){
  var m=location.search.match(/[?&]hl=([^&]+)/);if(!m)return;
  var raw='';try{raw=decodeURIComponent(m[1])}catch(e){return}
  var terms=[];raw.split(/\\s+/).forEach(function(t){t=t.trim();
    if(t.length>=2&&!/^[，。、；：""''（）()\s]+$/.test(t))terms.push(t);});
  if(!terms.length)return;
  var art=document.querySelector('.doc-article');if(!art)return;
  var w=document.createTreeWalker(art,NodeFilter.SHOW_TEXT,null),nodes=[],n;
  while((n=w.nextNode()))nodes.push(n);
  var first=null;
  nodes.forEach(function(node){
    var txt=node.nodeValue;if(!txt.trim())return;
    var idxs=[];
    terms.forEach(function(t){var i=txt.indexOf(t);
      while(i>=0){idxs.push([i,t.length]);i=txt.indexOf(t,i+t.length);}});
    if(!idxs.length)return;
    idxs.sort(function(a,b){return a[0]-b[0]});
    var frag=document.createDocumentFragment(),pos=0;
    idxs.forEach(function(pr){if(pr[0]<pos)return;
      frag.appendChild(document.createTextNode(txt.slice(pos,pr[0])));
      var mk=document.createElement('mark');mk.textContent=txt.substr(pr[0],pr[1]);
      frag.appendChild(mk);if(!first)first=mk;pos=pr[0]+pr[1];});
    frag.appendChild(document.createTextNode(txt.slice(pos)));
    node.parentNode.replaceChild(frag,node);});
  if(first){var st=document.createElement('style');
    st.textContent='mark{background:#ffe58a;color:inherit}';
    document.head.appendChild(st);
    try{first.scrollIntoView({block:'center'})}catch(e){}}
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',hlRun);
else hlRun();
</script>'''


def simp(s):
    return HanziConv.toSimplified(s)


def unit_group(u):
    return 'hb' if u.startswith('hb_') else 'vol'


def unit_label(u):
    return UNIT_LABEL.get(u, ('教育文献法令汇编' + u.split('_')[1]) if '_' in u else u)


def fmt_date(iso):
    if not iso:
        return '日期待核'
    m = re.fullmatch(r'(\d{4})-(\d{4})', iso)
    if m:
        return f'{m.group(1)}–{m.group(2)}年'
    if len(iso) >= 10:
        return f'{iso[:4]}年{int(iso[5:7])}月{int(iso[8:10])}日'
    if len(iso) >= 7:
        return f'{iso[:4]}年{int(iso[5:7])}月'
    if re.fullmatch(r'\d{4}', iso):
        return f'{iso}年'
    return '日期待核'


def filter_divs(r, iso):
    _year = int(iso[:4]) if iso[:4].isdigit() else None
    decade = (iso[:3] + '0') if _year and 1949 <= _year <= 2008 else 'unknown'
    items = [('decade', decade), ('source', r['unit']),
             ('genre', simp(r.get('genre') or '未分类'))]
    iss = [simp(x) for x in (r.get('issuers') or [])[:2]] or ['其他']
    items += [('issuer', x) for x in iss]
    items += [('theme', t['id']) for t in (r.get('themes') or {}).get('tags', [])]
    return ''.join(f'<div data-pagefind-filter="{k}:{escape(v)}"></div>' for k, v in items)


def doc_page(r, prev_id, next_id):
    iso = (r.get('dates') or [{}])[0].get('value', '')
    title = r['title']['text']
    tags = (r.get('themes') or {}).get('tags', [])
    tag_html = ' '.join(f'<span class="tag">{escape(THEME_NAME.get(t["id"], t["id"]))}</span>'
                        for t in tags)
    meta_bits = [escape(unit_label(r['unit'])), escape(fmt_date(iso)),
                 escape(simp(r.get('genre') or '文种待核'))]
    issuers = [simp(x) for x in (r.get('issuers') or [])]
    if issuers:
        meta_bits.append('发文单位 ' + escape('、'.join(issuers[:3])))
    if r.get('wenhao'):
        meta_bits.append('文号 ' + escape(simp(r['wenhao'][0]['raw'])))
    if r.get('speaker'):
        meta_bits.append('署名 ' + escape(simp(r['speaker'])))
    if r['unit'].startswith('hb_') and r.get('printed_pages'):
        pp2 = r['printed_pages']
        ppv = str(pp2[0]) if len(pp2) == 1 else f'{pp2[0]}–{pp2[-1]}'
        meta_bits.append('印本页码 ' + ppv)
    meta = ' · '.join(meta_bits)

    paras = []
    for i, p in enumerate(r['body']['paras']):
        folio = re.search(r'（原文第(\d+)页）', p)
        txt = simp(p)
        if folio and len(p) <= 12:
            paras.append(f'<p class="folio" id="p{i + 1}">— 原文第 {folio.group(1)} 页 —</p>')
        else:
            paras.append(f'<p id="p{i + 1}">{escape(txt)}</p>')

    cite = (f'《{escape(simp(title))}》（{escape(fmt_date(iso))}），载{escape(unit_label(r["unit"]))}。'
            f'中国教育政策文献库（OCR 版）：'
            f'https://xiaomaohao.github.io/edu-corpus-search/doc/{r["id"]}.html')

    nav_l = f'<a href="{prev_id}.html">← 上一件</a>' if prev_id else '<span></span>'
    nav_r = f'<a href="{next_id}.html">下一件 →</a>' if next_id else '<span></span>'

    filters = filter_divs(r, iso)
    meta_items = [('record_id', r['id']),
                  ('unit_label', unit_label(r['unit'])),
                  ('genre', simp(r.get('genre') or '')),
                  ('date', iso or 'unknown'),
                  ('catalog_title', simp((r.get('catalog') or {}).get('title') or ''))]
    meta_attr = ''.join(
        f'<div data-pagefind-meta="{k}:{escape(v)}"></div>'
        for k, v in meta_items)
    first_txt = re.sub(r'<[^>]+>', '', paras[0]).strip() if paras else ''
    desc = (simp(title) + ('。' + first_txt if first_txt else ''))[:150]
    return (HEAD.format(title=escape(simp(title)[:60]) + ' · 中国教育政策文献库', root='../',
                        desc=escape(desc), ogurl=SITE_URL + 'doc/' + r['id'] + '.html')
            + READER_JS
            + f'{filters}{meta_attr}<div>'
            + '<div class="reading"><span class="kicker">文献阅读 / OCR 文本</span>'
            + f'<h1>{escape(simp(title))}</h1>'
            + f'<p class="muted">{meta}</p>'
            + (f'<p class="muted">主题：{tag_html}</p>' if tag_html else '')
            + (f'<article class="doc-article" data-pagefind-body>{"".join(paras)}</article>'
               if any(re.sub(r'<[^>]+>', '', p).strip() for p in paras) else
               ('<div class="empty muted" style="border:1px solid var(--line);padding:14px;border-radius:6px" data-pagefind-body>'
                + ('本条目为目录著录条目，正文已收录于：<b>'
                   + '；'.join(f'<a href="{fid}.html">{escape(TITLES.get(fid, fid))}</a>' for fid in r.get('full_text_in') or [])
                   + '</b>。请点击链接阅读全文。'
                   if r.get('full_text_in') else
                   '本条目暂无全文：原件正文在转录中缺失，已列入待补清单（源扫描件可回补）。')
                + '</div>'))
            + f'<div class="cite-inline"><b>引用草稿</b><br>{cite}<br>'
              f'<button id="copycite" type="button" data-cite="{escape(cite)}">复制引用</button>'
              f'<span id="copied" role="status" class="muted"></span></div>'
            + f'<div style="display:flex;justify-content:space-between">{nav_l}{nav_r}</div></div>'
+ foot_html('../'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(ROOT / 'site_public'))
    args = ap.parse_args()
    out = Path(args.out)
    (out / 'doc').mkdir(parents=True, exist_ok=True)
    (out / 'assets').mkdir(exist_ok=True)
    (out / 'assets' / 'style.css').write_text(CSS, encoding='utf-8')

    recs = []
    for f in sorted(REC.glob('*.jsonl')):
        for line in open(f, encoding='utf-8'):
            recs.append(json.loads(line))
    recs.sort(key=lambda r: (r['unit'], r['anchor'].get('title_idx', r['anchor'].get('page', 0)),
                             r['id']))
    stubs = sum(1 for r in recs if r.get('stub'))
    chars = sum(r['body']['n_chars'] for r in recs)
    n_issuers = len({x for r in recs for x in (r.get('issuers') or [])})
    n_genres = len({(r.get('genre') or '未分类') for r in recs})

    ids_by_unit = {}
    for r in recs:
        ids_by_unit.setdefault(r['unit'], []).append(r['id'])

    TITLES.clear()
    TITLES.update({r['id']: simp(r['title']['text'])[:40] for r in recs})
    for r in recs:
        unit_ids = ids_by_unit[r['unit']]
        pos = unit_ids.index(r['id'])
        prev_id = unit_ids[pos - 1] if pos > 0 else None
        next_id = unit_ids[pos + 1] if pos + 1 < len(unit_ids) else None
        (out / 'doc' / f'{r["id"]}.html').write_text(doc_page(r, prev_id, next_id),
                                                     encoding='utf-8')

    stats = (f'收录 {len(recs) - stubs:,} 件文献（另有 {stubs} 件残条待核），'
             f'正文约 {chars // 10000:,} 万字，时间跨度 1949–2008。')

    js_theme = json.dumps(THEME_NAME, ensure_ascii=False)
    js_facets = json.dumps(FACET_LABELS, ensure_ascii=False)
    js_vlab = json.dumps(FACET_VALUE_LABELS, ensure_ascii=False)
    js_ulabel = json.dumps(UNIT_LABEL, ensure_ascii=False)
    index_js = (INDEX_JS.replace('%THEME%', js_theme).replace('%FACETS%', js_facets)
                .replace('%VLAB%', js_vlab).replace('%ULABEL%', js_ulabel))
    ix_desc = (f'检索《中华人民共和国重要教育文献》（1949–2008）与《教育文献法令汇编》（1949–1963）全文，共 {len(recs):,} 件，'
                           '支持主题、发文单位、年代、文种筛选与全文阅读。')
    index_html = (HEAD.format(title='中国教育政策文献库 · 检索', root='./',
                              desc=ix_desc, ogurl=SITE_URL)
                  + index_js + foot_html('./'))
    (out / 'index.html').write_text(index_html, encoding='utf-8')

    n_all = len(recs)
    themed = sum(1 for r in recs if (r.get('themes') or {}).get('tags'))
    dated = sum(1 for r in recs if (r.get('dates') or [{}])[0].get('value'))
    issued = sum(1 for r in recs if r.get('issuers'))
    wh = sum(1 for r in recs if r.get('wenhao'))
    about = (HEAD.format(title='关于本站 · 中国教育政策文献库', root='./',
                         desc='本站数据库描述、使用方法、数据来源与使用注意事项。',
                         ogurl=SITE_URL + 'about.html')
             + '<h1>关于本站</h1><div class="doc-article">'
             + '<p>本库为中华人民共和国教育政策文献的全文检索数据库，'
               '收录两套文献的 OCR 文本，均按“件”切分：'
               '《中华人民共和国重要教育文献》（1949–2008，四卷）与'
               '《教育文献法令汇编》（1949–1963，十二分册），'
               f'合计 <strong>{n_all:,} 件</strong>。'
               '每件著录标题（与目录题对齐校核）、日期、发文单位、文种、文号、'
               '原书分类、印本页码与 26 类主题标签，'
               '主题覆盖全部条目，日期、发文单位、文号等字段'
               '的覆盖比例在检索栏随筛选实算呈现。</p>'
             + '<p><strong class="lead">使用方法</strong>：在顶部搜索框输入关键词即可全文检索——'
               '文字已归一化为简体，简体查询可命中繁体原文，'
               '并支持引号短语精确匹配；不输入关键词时，'
               '可按五栏筛选浏览：主题分类、发文单位、所属卷册、'
               '发文年代、公文文种。结果每页 20 条，可翻页或跳页，'
               '地址栏链接可分享并恢复检索状态。进入某件后，'
               '可调节字号与行距、切换夜间模式、复制含链接的引用，'
               '并按上一件/下一件连续阅读。使用中遇到问题，'
               '欢迎通过页脚“意见反馈”告知。</p>'
             + '<p><strong class="lead">数据来源</strong>：两套文献纸本扫描件的全卷 OCR 识别与人工校核。'
               '汇编 12 分册以目录底账逐条核对正文，缺文经溯源补齐；'
               '发文年份缺失者按目录与分册信息回填，OCR 误读年份'
               '按分册年份订正；发文单位经同义归并为 '
               f'{n_issuers:,} 个规范值，文种归并为 {n_genres} 个标准公文文种；'
               '跨件边界残留（页眉复现、邻件残行、页码行、表格残行）'
               '已作全量清理；无法逐格转录的表格在交付的 DOCX 中'
               '嵌原页扫描图并加注记。</p>'
             + '<p><strong class="lead">注意事项</strong>：OCR 文本可能存在误识，'
               '引用时请务必以印本页码核对纸质原件；'
               '少数日期无法确证的条目标注“日期待核”；'
               '另有少量重复著录条目，其正文收录于同一文本的另一条目，'
               '条目页提供跳转链接。本站内容为政府公文与公开出版物之'
               ' OCR 副本，仅供学术研究使用。</p></div>'
             + foot_html('./'))
    (out / 'about.html').write_text(about, encoding='utf-8')
    # prune stale doc pages (records removed since last build)
    expected = {f'{r["id"]}.html' for r in recs}
    for old in (out / 'doc').glob('*.html'):
        if old.name not in expected:
            old.unlink()
    # SEO: sitemap + robots + 404
    ids = sorted(p2.stem for p2 in (out / 'doc').glob('*.html'))
    urls = [SITE_URL, SITE_URL + 'about.html'] + \
        [SITE_URL + 'doc/' + i + '.html' for i in ids]
    (out / 'sitemap.xml').write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + '\n'.join(f'<url><loc>{u}</loc></url>' for u in urls)
        + '\n</urlset>\n', encoding='utf-8')
    (out / 'robots.txt').write_text(
        'User-agent: *\nAllow: /\nSitemap: ' + SITE_URL + 'sitemap.xml\n',
        encoding='utf-8')
    (out / '404.html').write_text(
        HEAD.format(title='页面未找到 · 中国教育政策文献库', root='./',
                    desc='页面不存在或已移动。',
                    ogurl=SITE_URL + '404.html')
        + '<div class="doc-article"><h1>页面未找到</h1>'
          '<p>您访问的地址不存在或已移动。</p>'
          '<p><a href="index.html">← 返回检索首页</a></p>'
          '<p class="muted">若地址末尾误带了括号或标点，将自动跳转到正确页面。</p>'
          '<script data-pagefind-ignore>(function(){var p=location.pathname;try{p=decodeURIComponent(p)}catch(e){}while(p.length&&p.charCodeAt(p.length-1)>126){p=p.slice(0,-1)}if(p!==location.pathname){location.replace(p+location.search);}})();</script></div>'

        + foot_html('./'), encoding='utf-8')
    # browse index for empty-query browsing (date desc)
    def _dec(r):
        ds = (r.get('dates') or [{}])[0].get('value', '')
        y = int(ds[:4]) if ds[:4].isdigit() else None
        return (ds[:3] + '0') if y and 1949 <= y <= 2008 else 'unknown'
    bitems = []
    for r in sorted(recs, key=lambda r: ((r.get('dates') or [{}])[0].get('value', '') or ''),
                    reverse=True):
        ds = (r.get('dates') or [{}])[0].get('value', '')
        bitems.append({'i': r['id'], 't': simp(r['title']['text'])[:80],
                       'd': fmt_date(ds), 'u': unit_label(r['unit']),
                       'gn': simp(r.get('genre') or ''),
                       'is': [simp(x) for x in (r.get('issuers') or [])[:2]],
                       'src': r['unit'], 'dc': _dec(r),
                       'th': [t['id'] for t in (r.get('themes') or {}).get('tags', [])]})
    (out / 'data').mkdir(exist_ok=True)
    (out / 'data' / 'browse.json').write_text(
        json.dumps(bitems, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    n_pages = len(list((out / 'doc').glob('*.html')))
    print(f'site built: {n_pages} doc pages + index + about -> {out}')


if __name__ == '__main__':
    main()
