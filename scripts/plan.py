"""City research → prompts → fitted stills and frame-accurate shot plan."""
import json, re, csv, shutil, hashlib, math, os
from pathlib import Path
from urllib.parse import urlsplit

BASE=Path(__file__).resolve().parents[1]
ASSETS=BASE/'assets'
def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def save(p,x):
    Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
T=read(ASSETS/'timeline.json')
CUTS=[0,32,58,84,95,101,107,120,135,148,162,177,190,204,219,227,237,245,256,268,276,286,294,302,313,320,326,334,342,349,357,363,370,377,384,390,395,400,502]
URL='https://x.com/xin_pai88825/status/2131961768876691662'
def check_template():
    if (T['source']!=URL or len(T['shots'])!=38 or
        any((x['id'],x['start'],x['end'])!=(i+1,CUTS[i],CUTS[i+1]) for i,x in enumerate(T['shots'])) or
        (T['width'],T['height'],T['fps'],T['total_frames'])!=(3840,2160,25,502)):
        raise ValueError("时间线参数异常，请恢复 assets/timeline.json")
    if [i for i,_,d,_,_ in read(ASSETS/'diff.json') if d>10]!=CUTS[1:-1]:
        raise ValueError("原片帧差与固定时间线不符")
    with (ASSETS/'beats.csv').open(encoding='utf-8-sig',newline='') as inp:
        rows=list(csv.reader(inp))[1:]
        if len(rows)!=502 or any(int(r[0])!=i or not CUTS[int(r[4])-1]<=i<CUTS[int(r[4])] for i,r in enumerate(rows)):
            raise ValueError('逐帧记录与时间线不符')
FX={'cloud':'流云','mist':'薄雾','river':'下部水波','shore':'上部水波','sun':'右侧晨光','glint':'掠光','steam':'蒸汽','lights':'流动灯光','fire':'火光'}
GROUPS=[(3,'本地自然景观与城市水土'),(6,'从自然进入日常的器物'),(14,'地方风味与日常生活'),(18,'工艺与本地文化'),(24,'古今地标与天际线'),(28,'节日、事件或当代生活'),(31,'回到本地风物'),(37,'片尾饮品的产地、材料、制作与器皿'),(38,'一滴落进本地饮品或清水')]
def blank(city):
    rows=[]
    for s in T['shots']:
        i=s['id']
        rows.append(dict(id=i,role=next(v for n,v in GROUPS if n>=i),name=('一盏'+city if i==38 else ''),subject='',contour='',sources=[],fx=[],rigid=19<=i<=24))
    return dict(city=city,sources={},shots=rows)
def line(v,label,limit=800):
    if not isinstance(v,str) or not v.strip() or len(v)>limit or any(ord(c)<32 for c in v):
        raise ValueError(f'{label} 需为非空单行文本，最多 {limit} 字符')
    return v.strip()
def city_name(s):
    s=line(s,'城市名',48)
    if not re.fullmatch(r"[\w·.' \-]+",s) or not any(c.isalpha() for c in s) or s.endswith('.'):
        raise ValueError("请使用明确的城市名，不含路径符号")
    return s
def location(i):
    return Path('material')/f'fragment{i:02}'
def validate():
    meta=read('.city-film.json')
    b=read('brief.json')
    city=city_name(b['city'])
    if city!=meta['city']:raise ValueError("城市与工作目录不一致")
    src=b['sources']
    if not isinstance(src,dict) or not src:raise ValueError('先联网核查并填写 sources')
    for key,item in src.items():
        url=urlsplit(line(item['url'],key))
        host=(url.hostname or '').rstrip('.').lower()
        reserved=('example.org','example.com','example.net','localhost','example','test','invalid')
        if (url.scheme not in ('http','https') or '.' not in host or url.username is not None
            or any(c.isspace() for c in host) or any(host==h or host.endswith('.'+h) for h in reserved)):
            raise ValueError(f'请为 {key} 提供真实的直接来源网址')
        for k in ('title','fact'):line(item[k],key+' '+k)
    if len(b['shots'])!=38:raise ValueError("分镜必须恰好 38 镜")
    for i,x in enumerate(b['shots'],1):
        if x['id']!=i:raise ValueError(f'镜号顺序异常，预期 {i}')
        for k in ('name','subject','contour'):
            x[k]=line(x[k],f'镜 {i} {k}',24 if k=='name' else 1200)
        if not isinstance(x['sources'],list) or not x['sources'] or any(z not in src for z in x['sources']):
            raise ValueError(f'镜 {i} 缺可核实的来源编号')
        if not isinstance(x.get('fx',[]),list) or set(x.get('fx',[]))-FX.keys():raise ValueError(f'镜 {i} 光效名称无效')
        if 'river' in x.get('fx',[]) and 'waterline' not in x:raise ValueError(f'镜 {i} 请填写水面上缘 waterline')
        if not isinstance(x.get('rigid',False),bool):raise ValueError(f'镜 {i} rigid 应为布尔值')
    return b,meta

STYLE="""Create one independent landscape still, 16:9 full bleed, premium cinematic photoreal travel photography. Critical graphic match cut: one main silhouette fills the lower half, extending past BOTH side edges and the bottom. Its upper edge draws a very shallow upward convex arc. Crest at x=50%, y=48.5% from top. Ends at y=58.7%. Keep the entire area around x=50% y=41% clean negative space. Quiet soft tonal gradient in upper half. Beautifully detailed local material, subtle left rim light, believable lens, natural shadows, rich color separation. No lettering, calligraphy, legible signs, watermarks, logos, frames, badges or collage. No copied reference imagery."""
LAST="""Macro of the still surface of a clear local infusion or clear water in a smooth thin pale porcelain bowl. Only the rear rim is visible. It spans both edges and curves as specified. No front or side edges. Dark plain studio background, warm grazing light at right. Quiet liquid entirely fills the bottom half, especially at x=60%, y=74%. Absolutely no droplet, pouring, foam, splashes, rings, hands or utensils. A few leaves only if appropriate, at far lower left. The animation and title will be composited separately."""
def prompt(b,x):
    k=x['id']
    return '\n'.join([STYLE,'Location: '+b['city']+'.',x['subject'],'Silhouette: '+x['contour'],
            ('Preserve the authentic proportions and real structural features of this subject.' if x.get('rigid') else ''),
            LAST if k==38 else '']).strip()+'\n'
def prompts():
    b,_=validate()
    info=['# '+b['city']+'取材记录','',f'[剪辑节奏参考 · Paidax]({URL})','']
    for key,s in b['sources'].items():
        info.append(f"* {key} [{s['title']}]({s['url']})。{s['fact']}")
    info+=['','## 画面依据','']
    for x in b['shots']:
        i=x['id'];d=location(i);d.mkdir(exist_ok=True,parents=True)
        content=prompt(b,x)
        p=d/'prompt.txt'
        if not matches_prompt(p,content):
            p.write_text(content,encoding='utf-8')
        info.append(f"* {i:02d} {x['name']}，{x['contour']}。依据 {'、'.join(x['sources'])}")
    Path('research/取材记录.md').write_text('\n'.join(info)+'\n',encoding='utf-8')
    export_pending(b)
    return b

def matches_prompt(path,expected):
    try:
        return path.is_file() and path.read_text('utf-8')==expected
    except UnicodeDecodeError:
        return False

def current(i):
    d=location(i);tag=d/'source.json';p=d/'prompt.txt';im=d/'still.png'
    try:
        return all(x.is_file() for x in [p,tag,im]) and read(tag)=={'prompt':digest(p),'image':digest(im)}
    except (json.JSONDecodeError,UnicodeDecodeError):
        return False

def status(b=None):
    """Read-only. An incomplete brief cannot attest to the validity of existing images."""
    result=dict(ready=[],missing=[],stale=[],refresh=[],unverified=[],brief_error=None)
    if b is None:
        try:
            b,_=validate()
        except (ValueError,KeyError,TypeError,FileNotFoundError) as exc:
            result['brief_error']=str(exc)
    for i in range(1,39):
        d=location(i)
        if b and not matches_prompt(d/'prompt.txt',prompt(b,b['shots'][i-1])):
            result['refresh'].append(i)
        if not (d/'still.png').is_file():
            result['missing'].append(i)
        elif b is None:
            result['unverified'].append(i)
        elif i in result['refresh'] or not current(i):
            result['stale'].append(i)
        else:
            result['ready'].append(i)
    return result

def export_pending(b):
    # Rebuild from the job on disk. Never treat an old export as the source of truth.
    pending=[]
    ready=set(status(b)['ready'])
    for x in b['shots']:
        i=x['id']
        if i not in ready:
            pending.append(dict(id=i,filename=f'{i:02}.png',name=x['name'],prompt=prompt(b,x)))
    save('image-tasks.json',dict(city=b['city'],format='PNG, 16:9, at least 1280x720',pending=pending))
    print('待补镜号',[x['id'] for x in pending],'清单',Path('image-tasks.json').resolve())

def ingest_folder(folder):
    """Only fill pending slots. Explicit --map remains available for deliberate replacements."""
    if not folder.is_dir():
        raise ValueError('请提供独立静帧所在目录')
    found={}
    for src in folder.iterdir():
        if not re.fullmatch(r'(0[1-9]|[12][0-9]|3[0-8])\.png',src.name,re.I):
            continue
        i=int(src.stem)
        if i in found or src.is_symlink() or not src.is_file():
            raise ValueError(f'镜 {i} 请提供唯一的普通 PNG 文件')
        found[i]=src
    if not found:
        raise ValueError('未找到 01.png 至 38.png，请按两位镜号命名')
    b,_=validate()
    state=status(b)
    if state['refresh']:
        raise ValueError(f"请先执行 prompts 更新镜号 {state['refresh']}")
    paths={i:found[i] for i in sorted(found) if i not in state['ready']}
    if paths:
        ingest(paths)
    else:
        print('目录中对应的镜头均已归档，保留原图。')
        export_pending(b)

def ingest(paths):
    from PIL import Image
    b,_=validate()
    if not isinstance(paths,dict) or not paths:raise ValueError('请提供非空的镜号与路径映射')
    batch={}
    for key,src in paths.items():
        i=int(key)
        if i not in range(1,39):raise ValueError(f'镜号 {i} 无效')
        if i in batch:raise ValueError(f'镜号 {i} 重复')
        d=location(i);p=d/'prompt.txt';im=d/'still.png'
        if not matches_prompt(p,prompt(b,b['shots'][i-1])):raise ValueError(f'镜 {i} 请先更新 prompts')
        src=Path(src).resolve(strict=True)
        with Image.open(src) as f:
            if f.format!='PNG' or f.width<1280 or f.height<720 or abs(f.width/f.height-16/9)>.08:
                raise ValueError(f'镜 {i} 请生成接近 16:9 的高清横向 PNG，当前 {f.format} {f.size}')
            f.verify()
        h=digest(src);ph=digest(p)
        if im.exists() and digest(im)==h and not current(i):
            raise ValueError(f'镜 {i} 旧图与当前提示词或归档记录不符，请检查原件和 source.json，必要时单独补图')
        batch[i]=(src,h,ph)
    for i,(src,h,ph) in batch.items():
        d=location(i);p=d/'prompt.txt';im=d/'still.png';tag=d/'source.json'
        if im.exists() and digest(im)!=h:
            bak=d/'versions'/digest(im)[:16];bak.mkdir(exist_ok=True,parents=True)
            for a in [im,tag,d/'used-prompt.txt']:
                if a.is_file():shutil.copy2(a,bak/a.name)
        if not im.exists() or im.resolve()!=src:shutil.copyfile(src,im)
        shutil.copyfile(p,d/'used-prompt.txt')
        save(tag,{'prompt':ph,'image':h})
    print('已归档',len(paths),'镜。')
    export_pending(b)

def clock(f):
    return f'00:00:{f//25:02d},{(f%25)*40:03d}'
def overlay(k,label,dark,font_path):
    from PIL import Image, ImageDraw, ImageFont
    final=k==38
    size,center,gap=(174,859,17) if final else (124,891,2)
    size=min(size,(3000//len(label))-gap)
    font=ImageFont.truetype(str(font_path),3*size)
    mask=Image.new('L',((size+gap)*3*len(label)+360,960))
    draw=ImageDraw.Draw(mask)
    for n,ch in enumerate(label):
        draw.text((120+3*(size+gap)*n,480),ch,255,font,anchor='lm',stroke_width=2)
    mask=mask.crop(mask.getbbox())
    mask=mask.resize(tuple(round(x/3) for x in mask.size),Image.Resampling.LANCZOS)
    tile=Image.new('RGBA',mask.size,(37,25,20) if dark else (255,246,234));tile.putalpha(mask)
    o=Image.new('RGBA',(3840,2160))
    o.paste(tile,(1920-tile.width//2,center-tile.height//2))
    o.save('overlay/%02d.png'%k,compress_level=2)
def prepare(font):
    import cv2 as cv
    from alignment import measure
    b,m=validate()
    missing=[i for i in range(1,39) if not current(i)]
    if missing:raise ValueError(f'静帧缺失或已变更，请复核 prompts 与 ingest。镜号 {missing}')
    shots=[];matches=[];subs=[];seen={};proof=[];warn=[]
    for ref,x in zip(T['shots'],b['shots']):
        i=x['id'];d=location(i);src=d/'still.png';label=x['name']
        if (d/'prompt.txt').read_text('utf-8')!=prompt(b,x):raise ValueError(f'镜 {i} 提示词已失效')
        raw=cv.imread(str(src))
        if raw is None:raise ValueError(f'镜 {i} 解码失败')
        h=hashlib.sha256(raw.tobytes()).hexdigest()
        if h in seen:raise ValueError(f'镜 {i} 与镜 {seen[h]} 像素完全重复，请重新生成')
        seen[h]=i
        small=cv.resize(raw,(64,36),interpolation=cv.INTER_AREA)
        for j,previous in enumerate(proof,1):
            if cv.absdiff(small,previous).mean()<9:warn.append(f'核对 {i} 与 {j} 两张相近图')
        proof.append(small)
        rigid=x.get('rigid',False)
        measured=measure(raw,rigid)
        if measured['review']:warn.append(f'目检镜 {i} 弧顶')
        ink=x.get('ink',measured['ink'])
        if ink not in ('白','墨'):raise ValueError(f'镜 {i} 字色应为白或墨')
        frame={}
        for key,low,high in [('crest',.30,.68),('sag',0,.38),('crop',1,1.55),('waterline',0,1)]:
            num=float(x.get(key,measured.get(key,.8)))
            if not low<=num<=high:raise ValueError(f'镜 {i} {key} 超出范围')
            frame[key]=round(num,5)
        fx=x.get('fx',[])
        a,stop=ref['start'],ref['end']
        effects=[FX[v] for v in fx]
        if ref['rate']:effects.insert(0,'缓推')
        if i==38:effects+=['水滴入盏','水柱回弹','波纹扩散','片名淡入']
        row=dict(ref,**frame,name=label,frames=stop-a,seconds=(stop-a)/25,fx=fx,rigid=rigid,ink=ink,contour=x['contour'],effect='、'.join(effects) or '定机位',image=src.as_posix(),overlay=f'overlay/{i:02d}.png')
        if i==38:row.update(overlay_start=416,overlay_fade_frames=9)
        overlay(i,label,ink=='墨',font)
        shots.append(row)
        subs.append(f'{i}\n{clock(417 if i==38 else a)} --> {clock(stop)}\n{label}\n')
        matches.append(dict(id=i,source=row['image'],sha256=digest(src),native=[raw.shape[1],raw.shape[0]],estimate=measured,sources=x['sources'],reference_frame=f'video_clips/{a:03d}.jpg'))
    title=shots[-1]['name'];city=b['city']
    r=dict(city=city,title=title,draft_name=m['draft_name'],output=m['output'],source=URL,width=3840,height=2160,fps=25,total_frames=502,audio='sound/music.m4a',audio_name=m['audio_name'],guide_kind=m['guide_kind'],render='production/clean.mp4',shots=shots)
    save('recipe.json',r);save('matches.json',matches)
    Path('script.txt').write_text('\n'.join(z['name'] for z in shots),'utf-8-sig')
    Path('字幕.srt').write_text('\n'.join(subs),'utf-8-sig')
    notes=[f'# {title} · 逐镜拆解','',f'[剪辑节奏参考 · Paidax]({URL}) · [调研依据](research/取材记录.md)','',
           '画面 25 fps，帧号从 0 起算，表内含首尾帧。第 405 帧水滴入画，413 帧触水，417 帧见字，425 帧全显。','',
           '| 镜 | 帧段 | 入点秒 | 长度秒 | 参考 | 本片 | 轮廓 | 动作 |','|---|---|---|---|---|---|---|---|']
    for s in shots:notes.append(f"| {s['id']:02} | {s['start']} 至 {s['end']-1} | {s['start']/25:.2f} | {s['seconds']:.2f} | {s['reference']} | {s['name']} | {s['contour']} | {s['effect']} |")
    Path('逐镜拆解.md').write_text('\n'.join(notes)+'\n','utf-8')
    with (ASSETS/'beats.csv').open(encoding='utf-8-sig',newline='') as inp,Path('逐帧拆解.csv').open('w',encoding='utf-8-sig',newline='') as dst:
        table=csv.reader(inp);writer=csv.writer(dst)
        headers=next(table)
        headers[14:]=['参考片'+name for name in headers[14:]]
        writer.writerow(headers+['本片字幕','字层不透明度','本片轮廓','本片光效'])
        for data in table:
            f=int(data[0]);z=shots[int(data[4])-1];alpha=1 if f<400 else min(1,max(0,(f-416)/9))
            cells=[z['name'] if alpha else '',round(alpha,4),z['contour'],z['effect']]
            writer.writerow(data+[("'"+s if isinstance(s,str) and s.startswith(('=','+','-','@')) else s) for s in cells])
    print('已完成38镜配方与逐帧表。', '，'.join(warn))
    return r
