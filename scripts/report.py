"""Build the local side-by-side frame viewer from recipe.json and source/diff.json."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path.cwd()
PAGE = ROOT / "逐帧对照.html"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def compile_data(recipe, diff):
    count = recipe["total_frames"]
    fps = float(recipe["fps"])
    if count != 502 or len(diff) != count or len(recipe["shots"]) != 38 or fps != 25:
        raise ValueError("请核对 38 镜、502 帧和 25 fps")
    shots, cursor = [], 0
    for number, item in enumerate(recipe["shots"], 1):
        fields = ("id", "start", "end", "name", "reference", "contour", "effect")
        row = {key:item[key] for key in fields}
        if not (number == row["id"] and cursor == row["start"] < row["end"] <= count):
            raise ValueError(f"第 {number} 镜时间或序号有误")
        if any(type(row[k]) is not int for k in ("id","start","end")):
            raise ValueError("镜号和帧号应为整数")
        cursor = row["end"]
        shots.append(row)
    if cursor != count or not shots[-1]["start"] <= 416 < 425 < cursor:
        raise ValueError("末镜未覆盖片尾字幕")
    for n, (frame, sec, delta, luma, changed) in enumerate(diff):
        if (frame != n or abs(sec-n/fps) > .001 or not 0 <= changed <= 1 or
                not 0 <= delta <= 255 or not 0 <= luma <= 255 or not math.isfinite(sec)):
            raise ValueError(f"原片帧差数据异常 {n}")
    first = recipe["shots"][-1].get("overlay_start",416)
    full = first + recipe["shots"][-1].get("overlay_fade_frames",9)
    if (first,full)!=(416,425):
        raise ValueError("请核对片尾字幕淡入范围")
    return dict(local_guide=recipe.get("guide_kind")=="自备参考",shots=shots, fps=fps, diff=[row[2:] for row in diff], first=first, full=full)


def render(data):
    value = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",",":"))
    # Keep even text containing closing script tags inert in the JSON element.
    for ch in "<>&\u2028\u2029":
        value = value.replace(ch, f"\\u{ord(ch):04x}")
    kind = "自备参考" if data.get("local_guide") else "构图示意"
    return TEMPLATE.replace("参考构图",kind).replace("@@DATA@@", value)


TEMPLATE = r'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; media-src 'self' file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>城市宣传片 · 逐帧对照</title>
<style>
:root{color-scheme:dark;--bg:#101415;--mut:#a1aeae;--ink:#eff3f0;--line:#303939;--mint:#98e4ce;--warm:#efc28a}
*{box-sizing:border-box}
body{margin:0;color:var(--ink);background:var(--bg);font:14px/1.55 "Microsoft YaHei UI","PingFang SC",sans-serif;font-variant-numeric:tabular-nums}
main{margin:auto;width:min(96%,1660px,calc(116vh + 480px));padding:18px 0 24px}
header,.bar,.stats,.tools,.group,figcaption,.meta,footer,.logo,.time{display:flex;align-items:center;gap:12px}
header,.bar,.meta,footer{justify-content:space-between;flex-wrap:wrap}
header{padding-bottom:14px;border-bottom:1px solid var(--line)}
h1,h2,p,figure{margin:0}
h1{font:600 24px/1.4 "Songti SC","SimSun",serif;letter-spacing:.08em}
.logo svg{width:40px;color:var(--mint)}
.stats,.meta,.note,footer,.time{font-size:12px;color:var(--mut)}
.stats,.time{font-family:Consolas,monospace}
.stats{gap:16px}.stats b{color:var(--ink);font-weight:500;font-size:14px}
button,input{font:inherit;color:inherit;accent-color:var(--mint)}
button{display:inline-flex;align-items:center;justify-content:center;gap:6px;border:1px solid var(--line);background:#192021;border-radius:7px;padding:7px 12px;cursor:pointer;white-space:nowrap;min-height:36px}
button:hover{background:#26302f;border-color:#596c68}
button:disabled{opacity:.38;cursor:default}
button:focus-visible,input:focus-visible,.timeline:focus-within{outline:2px solid var(--mint);outline-offset:3px}
button[aria-pressed="true"]{border-color:var(--mint);color:var(--mint);background:#19312c}
button svg{width:17px;height:17px}
.views,.detail{display:grid;grid-template-columns:1fr 1fr;gap:14px}
figure{min-width:0}figcaption{padding:12px 0 9px;gap:10px}
figcaption small{color:var(--mint);font-size:12px}figure:first-child small{color:var(--warm)}
figcaption strong{font-weight:500;font-size:16px;white-space:nowrap;text-overflow:ellipsis;overflow:hidden}
.screen{position:relative;overflow:hidden;border-radius:8px;aspect-ratio:16/9;background:#06090a}
.screen div,.screen img,.screen svg{height:100%;width:100%;position:absolute;inset:0}
.screen div{display:grid;place-items:center;color:var(--mut)}
.screen svg{pointer-events:none;display:none;filter:drop-shadow(0 1px 1px #000)}
.guides .screen svg{display:block}
.bar{padding:15px 0 12px;gap:10px}
.group{gap:6px}.bar .tools{flex-wrap:wrap;gap:13px}
#play{min-width:88px;background:var(--mint);color:#0b2922;border-color:transparent;font-weight:600}
#play:hover{background:#b6fbe6}#play[data-state="on"] .tri,#play:not([data-state="on"]) .pause{display:none}
#clock{font-size:20px;color:var(--ink);font-weight:500}.time{gap:8px}
#frame{font-size:15px;width:68px;background:#151d1d;padding:4px 6px;border:1px solid var(--line);border-radius:5px}
.meta{margin:2px 0 8px;gap:4px 14px}
.meta b{font-weight:500;font-family:Consolas,monospace;color:var(--ink)}
.timeline{height:64px;position:relative;background:#171e1f;border-radius:5px;overflow:hidden}
canvas,.timeline input{display:block;position:absolute;inset:0;width:100%;height:100%;margin:0}
.timeline input{opacity:0;cursor:ew-resize;touch-action:none;-webkit-appearance:none;appearance:none}
.timeline input::-webkit-slider-thumb{appearance:none;width:1px;height:64px}
.timeline input::-moz-range-thumb{border:0;width:1px;height:64px}
#seekLine{width:2px;position:absolute;top:0;bottom:0;pointer-events:none;background:#fff9d7;box-shadow:0 0 5px #0c1310}
#seekLine:before{content:"";display:block;position:absolute;left:-4px;border:5px solid transparent;border-top:7px solid #fff9d7}
.strip{display:flex;gap:6px;overflow:auto;padding:8px 1px 9px;scrollbar-color:#3c5250 transparent;scrollbar-width:thin}
.strip button{font-family:Consolas,monospace;font-size:13px;min-width:44px;min-height:30px;padding:3px 6px}
.strip button[aria-current]{background:var(--mint);color:#112825;font-weight:700}
.detail{margin:8px 0 0;padding:14px 0;border-block:1px solid var(--line);grid-template-columns:minmax(220px,.78fr) 1.12fr 1.12fr .98fr;gap:18px}
.detail h2{color:var(--mut);font-size:12px;font-weight:400;margin-bottom:5px;letter-spacing:.06em}
.detail p{font-size:14px;overflow-wrap:anywhere}
.detail .note{display:block;margin-top:3px;color:var(--mut)}
footer{padding:13px 0 0;gap:8px}a{color:inherit;text-underline-offset:3px}a:hover{color:var(--mint)}
#alert{color:var(--warm);font-size:13px}
@media(max-width:990px){.detail{grid-template-columns:1fr 1fr}.stats{display:none}.bar .tools{gap:6px}.time{flex-wrap:wrap}}
@media(max-width:700px){main{width:94%;padding-top:14px}.views{grid-template-columns:1fr;gap:0}h1{font-size:21px}.logo svg{width:30px}button{font-size:13px;padding:6px 9px}.bar .tools{justify-content:space-between;width:100%}.bar .tools button{padding:6px 8px}#play{min-width:70px}.time{width:100%;justify-content:space-between}.detail{gap:15px}.detail p,figcaption strong{font-size:14px}.meta{font-size:11px}.screen{border-radius:5px}#clock{font-size:17px}.bar{padding-top:10px}figcaption{padding:9px 0 6px}}
@media(max-width:400px){.bar .tools .group{gap:3px}.bar .tools button{padding:5px}#play{min-width:60px}.detail{grid-template-columns:1fr}}
</style>
</head>
<body>
<main>
<header>
 <div class="logo"><svg viewBox="0 0 48 32" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M2 19Q24 4 46 19M2 24Q24 9 46 24M2 29Q24 14 46 29"/><circle cx="24" cy="5" r="3.5" fill="currentColor" stroke="none"/></svg><h1>城市宣传片 · 逐帧对照</h1></div>
 <div class="stats"><span><b>38</b> 镜</span><span><b>502</b> 帧</span><span><b>25</b> fps</span><span><b>20.08</b> 秒</span></div>
 <button id="arc" aria-pressed="false" title="两侧叠加同一条构图参考线，按 G 切换"><svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M1 14Q10 3 19 14"/></svg>参考弧线</button>
</header>
<section class="views" id="views" aria-label="同一帧的两幅画面">
 <figure><figcaption><small>参考构图</small><strong id="origin"></strong></figcaption><div class="screen"><div id="left"></div></div></figure>
 <figure><figcaption><small>城市成片</small><strong id="target"></strong></figcaption><div class="screen"><div id="right"></div></div></figure>
</section>
<template id="curve"><svg viewBox="0 0 1000 1000" preserveAspectRatio="none" fill="none" aria-hidden="true"><path d="M0 587 Q500 383 1000 587" stroke="#fcffbe" stroke-width="1.6" stroke-dasharray="7 5" vector-effect="non-scaling-stroke"/></svg></template>
<div class="bar">
 <div class="tools">
 <button id="play" title="空格键播放或暂停"><svg viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><path class="tri" d="M5 2L18 10L5 18Z"/><path class="pause" d="M4 3H8V17H4ZM12 3H16V17H12Z"/></svg><span id="playText">播放</span></button>
 <div class="group"><button id="prevShot">上一镜</button><button id="nextShot">下一镜</button></div>
 <div class="group"><button id="prev">前一帧</button><button id="next">后一帧</button></div>
 </div>
 <div class="time"><b id="clock"></b><span>/ 00:20.08</span><label for="frame">帧号</label><input id="frame" type="number" min="0" max="501" step="1" value="0"><span>/ 501</span></div>
</div>
<p id="alert" role="status"></p>
<div class="meta">
 <span>原片相邻帧差值 <b id="delta"></b></span><span>平均亮度 <b id="luma"></b></span><span title="通道差值大于 28 的分量占比">显著变化占比 <b id="change"></b></span><span>青色区间为当前镜头</span>
</div>
<div class="timeline"><canvas id="chart" aria-hidden="true"></canvas><i id="seekLine"></i><input type="range" id="slider" min="0" max="501" value="0" aria-label="按帧定位"></div>
<nav class="strip" id="shots" aria-label="跳转至指定镜头"></nav>
<section class="detail">
 <div><h2 id="shotTitle">当前镜头</h2><p id="range"></p><span id="within" class="note"></span></div>
 <div><h2>轮廓衔接</h2><p id="contour"></p></div>
 <div><h2>运动与光影</h2><p id="effect"></p></div>
 <div><h2>当前字幕</h2><p id="caption"></p><span id="alpha" class="note"></span></div>
</section>
<footer>
 <span>左右键逐帧　上下键切镜　空格播放或暂停　G 切换弧线</span>
 <span>帧号从 0 起算，区间含首尾帧。帧差数据与剪辑节奏参考 <a href="https://x.com/xin_pai88825/status/2131961768876691662" target="_blank" rel="noopener noreferrer">Paidax 的原帖</a>。</span>
</footer>
</main>
<audio id="sound" src="sound/music.m4a" preload="auto"></audio>
<script type="application/json" id="data">@@DATA@@</script>
<script>
(()=>{
'use strict';
const $=id=>document.getElementById(id), put=(id,value)=>{$(id).textContent=value};
const {shots,fps,diff,first,full}=JSON.parse($('data').textContent);
const count=diff.length,last=count-1, peak=Math.max(...diff.map(r=>r[0]));
const pad=(x,n=2)=>String(x).padStart(n,'0'), fn=i=>pad(i,3);
const audio=$('sound'),strip=$('shots'),chart=$('chart');
const byFrame=[],buttons=[],cache=new Map(),sources=['video_clips','review'];
let current=-1, shot=-1, running=false, job=0;
document.querySelectorAll('.screen').forEach(el=>el.append($('curve').content.cloneNode(true)));
shots.forEach((s,k)=>{
 for(let i=s.start;i<s.end;i++)byFrame[i]=k;
 const b=document.createElement('button');
 b.textContent=pad(s.id);b.title='第 '+s.id+' 镜 · '+s.name;b.setAttribute('aria-label',b.title);
 b.onclick=()=>seek(s.start);buttons.push(b);strip.append(b);
});
function draw(){
 const dpr=Math.min(3,window.devicePixelRatio||1),w=chart.clientWidth,h=chart.clientHeight;
 chart.width=Math.round(w*dpr);chart.height=Math.round(h*dpr);
 const ctx=chart.getContext('2d');ctx.scale(dpr,dpr);
 const step=w/count,s=shots[shot];ctx.fillStyle='#21433c';ctx.fillRect(s.start*step,0,(s.end-s.start)*step,h);
 for(const x of shots){ctx.fillStyle='#38514e';ctx.fillRect(x.start*step,0,.85,h)}
 for(let i=0;i<count;i++){
  const y=Math.max(2,diff[i][0]/peak*(h-5));ctx.fillStyle=byFrame[i]===shot?'#99ebd3':'#809898';
  ctx.fillRect(i*step,h-y,Math.max(.8,step*.74),y);
 }
}
function pair(i){
 if(cache.has(i))return cache.get(i);
 const batch=Promise.all(sources.map((dir,side)=>new Promise(resolve=>{
  const img=new Image();img.alt=(side?'成片':'参考构图')+'第 '+i+' 帧';img.decoding='async';
  img.onload=()=>resolve(img);img.onerror=()=>resolve(document.createTextNode('缺少第 '+i+' 帧'));
  img.src=dir+'/'+fn(i)+'.jpg';
 })));
 cache.set(i,batch);return batch;
}
function picture(i){
 pair(i).then(([a,b])=>{if(i===current){$('left').replaceChildren(a);$('right').replaceChildren(b)}});
 for(const k of cache.keys())if(k<i-4||k>i+12)cache.delete(k);
 for(let k=Math.max(0,i-1);k<=Math.min(last,i+(running?10:3));k++)pair(k);
}
function show(i){
 if(i===current)return;
 current=i;const k=byFrame[i],s=shots[k],len=s.end-s.start;
 if(k!==shot){
  if(shot>=0)buttons[shot].removeAttribute('aria-current');
  shot=k;const b=buttons[k];b.setAttribute('aria-current','step');
  const a=b.getBoundingClientRect(),r=strip.getBoundingClientRect();
  if(a.left<r.left||a.right>r.right)strip.scrollLeft+=a.left-r.left-r.width/2+a.width/2;
  put('origin',s.reference);put('target',s.name);put('contour',s.contour);put('effect',s.effect);
  put('shotTitle','第 '+pad(s.id)+' 镜 / '+shots.length+' 镜');
  put('range',fn(s.start)+' 至 '+fn(s.end-1)+' 帧　'+(len/fps).toFixed(2)+' 秒');
  $('prevShot').disabled=!k;$('nextShot').disabled=k===shots.length-1;draw();
 }
 picture(i);put('within','镜内第 '+(i-s.start+1)+' 帧，共 '+len+' 帧');
 put('clock','00:'+(i/fps).toFixed(2).padStart(5,'0'));
 $('frame').value=i;$('slider').value=i;$('seekLine').style.left='calc('+((i+.5)*100/count)+'% - 1px)';
 $('prev').disabled=!i;$('next').disabled=i===last;
 put('delta',diff[i][0].toFixed(2));put('luma',diff[i][1].toFixed(2));put('change',(diff[i][2]*100).toFixed(1)+'%');
 const final=k===shots.length-1;
 const alpha=final?Math.min(1,Math.max(0,(i-first)/(full-first))):1;
 put('caption',alpha?s.reference+'　/　'+s.name:'无字幕');
 put('alpha',!final?'成片字幕 '+Array.from(s.name).length+' 字　显示 '+len+' 帧':
   alpha?'成片字层 '+(alpha*100).toFixed(1)+'%　可见 '+(i-first)+' / '+(last-first)+' 帧':'第 417 帧出现，第 425 帧全显');
}
function stop(){
 running=false;cancelAnimationFrame(job);audio.pause();$('play').dataset.state='off';put('playText','播放');
}
function seek(n){stop();show(Math.max(0,Math.min(last,Math.round(n))))}
function tick(){
 if(!running)return;
 const n=Math.floor(audio.currentTime*fps+1e-6);
 if(n>=count){stop();show(last);return}
 show(n);job=requestAnimationFrame(tick);
}
async function toggle(){
 if(running){stop();return}
 if(current===last)show(0);
 running=true;put('alert','');$('play').dataset.state='on';put('playText','暂停');picture(current);
 try{audio.currentTime=current/fps;await audio.play();if(running){cancelAnimationFrame(job);tick()}}
 catch(err){if(err.name!=='AbortError'){stop();put('alert','无法播放项目配乐，请确认 sound/music.m4a 位于本页同级目录的 sound 文件夹。仍可逐帧查看。')}}
}
audio.onended=()=>{stop();show(last)};
$('arc').onclick=()=>{$('arc').setAttribute('aria-pressed',String($('views').classList.toggle('guides')))};
$('play').onclick=toggle;$('prev').onclick=()=>seek(current-1);$('next').onclick=()=>seek(current+1);
$('prevShot').onclick=()=>seek(shots[Math.max(shot-1,0)].start);
$('nextShot').onclick=()=>seek(shots[Math.min(shot+1,shots.length-1)].start);
$('slider').oninput=e=>seek(Number(e.target.value));
$('frame').onfocus=stop;
$('frame').onchange=e=>{const n=e.target.valueAsNumber;seek(Number.isFinite(n)?n:current);e.target.value=current};
$('frame').onkeydown=e=>{if(e.key==='Enter')e.target.blur()};
window.addEventListener('keydown',e=>{
 if(e.ctrlKey||e.metaKey||e.altKey||e.target===$('frame'))return;
 const cmd={ArrowLeft:'prev',ArrowRight:'next',ArrowUp:'prevShot',ArrowDown:'nextShot',Space:'play',KeyG:'arc'}[e.code];
 if(cmd){e.preventDefault();if(!e.repeat||e.code.startsWith('Arrow'))$(cmd).click()}
});
window.addEventListener('resize',draw);show(0);
})();
</script>
</body>
</html>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify the page and all 1004 local images without writing.")
    args = parser.parse_args()
    recipe = ROOT / "recipe.json"
    diff = ROOT / "source/diff.json"
    if not args.check and not (recipe.is_file() and diff.is_file()):
        print("等待 recipe.json 和 source/diff.json，未写入网页。")
        return
    data = compile_data(read(recipe), read(diff))
    html = render(data)
    files = [ROOT / name / f"{n:03}.jpg" for name in ("video_clips","review") for n in range(502)]
    files.append(ROOT / "sound/music.m4a")
    missing = [p for p in files if not p.is_file() or p.stat().st_size == 0]
    if args.check:
        if PAGE.read_text(encoding="utf-8") != html:
            raise ValueError("网页数据不一致，请重新运行 report.py")
        if missing:
            raise FileNotFoundError(f"仍缺 {len(missing)} 份文件，首份 {missing[0]}")
    else:
        PAGE.write_text(html, encoding="utf-8")
    print(PAGE.name, "38 镜 · 502 帧", f"已就绪 {len(files)-len(missing)} / {len(files)} 份媒体")


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    main()
