"""Run inside an agent workflow. The agent handles web research and still generation."""
import os,sys,subprocess,shutil,hashlib,re,json,argparse,datetime
from pathlib import Path
sys.dont_write_bytecode=True
if not sys.stdout.isatty():sys.stdout.reconfigure(encoding='utf-8')
if not __debug__:raise RuntimeError('请用普通 Python 模式运行，需保留校验逻辑')
from plan import *

def ffmpeg():
    found=shutil.which(os.environ.get('FFMPEG_BIN') or os.environ.get('FFMPEG_PATH') or 'ffmpeg')
    if found:return str(Path(found).resolve())
    roots=[Path(os.getenv('LOCALAPPDATA','C:/'))/'JianyingPro/Apps',
           Path(os.getenv('ProgramFiles','C:/Program Files'))/'JianyingPro']
    for root in roots:
        versions=sorted(root.glob('*/ffmpeg.exe'),key=lambda p:p.stat().st_mtime,reverse=True)
        if versions:return str(versions[0].resolve())
    raise FileNotFoundError('请定位现有 FFmpeg，并用 FFMPEG_BIN 指定路径。未安装任何软件。')
def song():
    for s in (os.getenv('WU_CITY_FONT'), 'C:/Windows/Fonts/simsun.ttc','C:/Windows/Fonts/STSONG.TTF',
              '/System/Library/Fonts/Supplemental/Songti.ttc','/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc'):
        if s and Path(s).is_file():return Path(s).resolve()
    raise FileNotFoundError('用 WU_CITY_FONT 指向已有的中文宋体文件')
def run(*args):
    subprocess.run(list(map(str,args)),check=True)
def image_notice():
    print('本地流程无需 OPENAI_API_KEY。内置生图工具由当前会话确认，脚本不检测权限或额度。')

def probe():
    image_notice()
    import av
    import cv2 as cv
    import numpy
    import PIL.ImageFont
    check_template()
    av.codec.Codec('libx264','w')
    ff=ffmpeg()
    result=subprocess.run([ff,'-version'],capture_output=True,check=True)
    print('Python',sys.version.split()[0],'/ OpenCV',cv.__version__,'/ PyAV',av.__version__,'/ 字体',song(),'/ FFmpeg',ff)
    print('38 镜 · 502 帧 · 25 fps。分镜时间线校验通过。')
    return ff
def inspect_music(path):
    import av
    with av.open(str(path)) as media:
        if len(media.streams.audio)!=1 or media.streams.video:
            raise ValueError('需要仅含一条 AAC 音轨的 M4A 文件')
        a=media.streams.audio[0]
        if (a.codec_context.name!='aac' or a.rate!=48000 or a.channels!=2 or
            a.duration is None or abs(float(a.duration*a.time_base)-20.096)>.0001):
            raise ValueError('配乐应为 20.096 秒、48 kHz、双声道 AAC。详见 references/run.md')
        if sum(f.samples for f in media.decode(audio=0))<int(20.08*48000):
            raise ValueError('可解码配乐不足 502 帧')

def local_guide(path):
    import av
    import cv2 as cv
    from gallery import gallery
    with av.open(str(path)) as src:
        count=0
        for i,fr in enumerate(src.decode(video=0)):
            if i>=502 or fr.pts is None or fr.pts*fr.time_base*25!=i:
                raise ValueError('参考视频须从时间零点开始，25 fps，恰好 502 帧')
            frame=fr.reformat(width=640,height=360,format='bgr24').to_ndarray()
            if not cv.imwrite(f'video_clips/{i:03}.jpg',frame,[1,93]):
                raise OSError('写入参考预览失败')
            count+=1
        if count!=502:raise ValueError('参考视频须恰好 502 帧')
    gallery([(n,Path(f'video_clips/{f:03d}.jpg')) for n,f in enumerate(CUTS[:-1],1)],'video_clips/shots.jpg',320,4)

def init(city,root,audio=None,reference=None):
    city=city_name(city);ff=probe()
    if audio:
        audio=audio.resolve(strict=True)
        if audio.suffix.lower()!='.m4a':raise ValueError('请提供本地 .m4a 文件')
        inspect_music(audio)
    if reference:reference=reference.resolve(strict=True)
    root.mkdir(exist_ok=True,parents=True)
    date=datetime.date.today();stem=f'{date.isoformat()}-city-{city}'
    for n in range(1,1000):
        job=root/(stem if n==1 else stem+f'-{n:02}')
        try:job.mkdir();break
        except FileExistsError:continue
    else:raise ValueError('同名项目过多，请更换工作目录')
    os.chdir(job)
    for folder in ['source','research','production','overlay','sound','video_clips','material','06_封面','07_发布']:
        Path(folder).mkdir()
    tag=date.strftime('%y%m%d')
    meta=dict(city=city,draft_name=f'{tag}-{city}城市宣传片-4K-{n:02}',output=f'{tag}-city-{city}-{n:02}.mp4',version=2)
    save('brief.json',blank(city))
    save('publish.json',{'cover_text':[],'douyin':{'titles':[],'body':''},'xiaohongshu':{'titles':[],'body':''}})
    for name in ('diff.json','timeline.json','beats.csv'):
        shutil.copyfile(ASSETS/name,Path('source')/name)
    music=Path('sound/music.m4a')
    if audio:
        shutil.copyfile(audio,music)
    else:
        import soundtrack
        soundtrack.build(ff,music,CUTS)
    inspect_music(music)
    if reference:
        local_guide(reference)
    else:
        import guide
        guide.build(song(),T)
    meta.update(audio_sha256=digest(music),audio_name='自备配乐' if audio else '程序配乐',
                guide_kind='自备参考' if reference else '构图示意')
    save('.city-film.json',meta)
    print('JOB='+str(job))
def open_job(job):
    root=job.resolve(strict=True)
    if not (root/'.city-film.json').is_file():raise ValueError('请传入 init 返回的工作目录')
    os.chdir(root);meta=read('.city-film.json')
    if meta.get('version')!=2:
        raise ValueError('项目格式与当前脚本不匹配，请用与原任务匹配的技能版本。保留原目录，无需重新初始化。')
    if not re.fullmatch(r'\d{6}-city-'+re.escape(city_name(meta['city']))+r'-\d{2,3}\.mp4',meta['output']):
        raise ValueError('工作目录元数据无效')
    if digest('sound/music.m4a')!=meta['audio_sha256']:raise ValueError('项目配乐已更改，请恢复原文件或新建项目')
    check_template()
    return meta
def validate_recipe():
    r=read('recipe.json');m=read('.city-film.json')
    if (r['output']!=m['output'] or r['city']!=m['city'] or r['audio']!='sound/music.m4a'
      or r['render']!='production/clean.mp4' or len(r['shots'])!=38):raise ValueError('配方与项目不一致')
    for s,a in zip(r['shots'],T['shots']):
        i=a['id']
        if any(s[key]!=a[key] for key in ['id','start','end','rate']) or s['image']!=f'material/fragment{i:02}/still.png' or s['overlay']!=f'overlay/{i:02}.png':
            raise ValueError(f'镜 {i} 配方被更改')
    return r
def call(name,*args):
    run(sys.executable,'-B','-u',BASE/'scripts'/name,*args)
def visual_digest(s):
    h=hashlib.sha256(json.dumps({k:s[k] for k in ('id','frames','rate','rigid','fx','crest','sag','crop','waterline')},sort_keys=True).encode())
    for p in [s['image'],BASE/'scripts/scene.py',BASE/'scripts/water.py']:
        h.update(bytes.fromhex(digest(p)))
    return h.hexdigest()
def generate(r,ff):
    from scene import render
    import av
    parts=Path('production/parts');parts.mkdir(exist_ok=True)
    files=[]
    for s in r['shots']:
        i=s['id'];key=visual_digest(s)
        part=parts/f'{i:02}-{key[:16]}.mp4'
        if part.exists() and part.with_suffix('.sha').is_file() and part.with_suffix('.sha').read_text('ascii')==digest(part):
            print(f'镜 {i} 已复核，沿用缓存',flush=True)
        else:
            tmp=part.with_suffix('.partial.mp4')
            render(i,i,tmp)
            with av.open(str(tmp)) as m:
                v=m.streams.video[0]
                assert (v.width,v.height,v.frames,v.average_rate)==(3840,2160,s['frames'],25)
            tmp.replace(part);part.with_suffix('.sha').write_text(digest(part),'ascii')
        files.append("file 'parts/"+part.name+"'")
    Path('production/parts.txt').write_text('\n'.join(files)+'\n','ascii')
    run(ff,'-v','error','-nostdin','-y','-f','concat','-safe','0','-i','production/parts.txt','-map','0:v:0','-c','copy','-movflags','+faststart','production/join.mp4')
    with av.open('production/join.mp4') as m:
        v=m.streams.video[0]
        assert v.frames==502 and v.average_rate==25 and v.duration*v.time_base*25==502
    Path('production/join.mp4').replace('production/clean.mp4')
    os.environ['WU_FFMPEG']=ff
    call('finish.py')
def audit():
    validate_recipe()
    call('verify.py')
    call('report.py')
    call('report.py','--check')
def draft():
    validate_recipe()
    bundle=Path('jianying_draft')
    if not bundle.exists():shutil.copytree(ASSETS/'draft',bundle)
    for file in ('build.py','schema.json'):
        if digest(bundle/file)!=digest(ASSETS/'draft'/file):raise ValueError('草稿模板已变化，保留现有草稿，不执行外部脚本')
    script=bundle/'build.py'
    run(sys.executable,'-P','-B',script)
    run(sys.executable,'-P','-B',script,'--check')
def show_status(meta,as_json):
    state=status()
    has_video=Path(meta['output']).is_file()
    if state['brief_error']:step='brief'
    elif has_video:step='verify'
    elif state['refresh']:step='prompts'
    elif len(state['ready'])<38:step='ingest'
    else:step='preview'
    if as_json:
        print(json.dumps(dict(city=meta['city'],job=str(Path.cwd()),has_video=has_video,
                              next_step=step,**state),ensure_ascii=False))
        return
    print('城市',meta['city'],'JOB='+str(Path.cwd()))
    image_notice()
    if step=='brief':
        print('请先核实调研与分镜，完善原 brief.json。',state['brief_error'])
        print('已有静帧待核对',state['unverified'],'缺图',state['missing'])
        return
    print('归档有效',len(state['ready']),'/ 38。缺图',state['missing'],'需复核',state['stale'])
    if step=='verify':
        print('已有 MP4，请保留原片并运行 verify。')
    elif step=='prompts':
        print('请先运行 prompts 更新提示词，再复查镜号',state['refresh'])
    elif step=='preview':
        print('请运行 preview 检查重复画面、构图与字幕。')
    else:
        print('运行 prompts 刷新 image-tasks.json，仅补待处理镜号。可用 ingest --folder 导入现有素材。')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(required=True,dest='action')
    sub.add_parser('doctor')
    x=sub.add_parser('init');x.add_argument('city');x.add_argument('--root',type=Path,default=Path('work'))
    x.add_argument('--audio',type=Path,help='自备有使用权的 20.096 秒 48 kHz 双声道 AAC M4A')
    x.add_argument('--guide',type=Path,help='自备 502 帧 25 fps 参考视频，只用于比对')
    for k in ['status','prompts','ingest','preview','make','verify','draft','extras']:
        x=sub.add_parser(k);x.add_argument('--job',type=Path,required=True)
        if k=='status':x.add_argument('--json',action='store_true',help='以 JSON 返回进度和下一步')
        if k=='ingest':
            source=x.add_mutually_exclusive_group(required=True)
            source.add_argument('--map',type=Path,help='镜号与图片绝对路径的 JSON 映射')
            source.add_argument('--folder',type=Path,help='从 01.png 至 38.png 中补齐待处理镜头')
    args=parser.parse_args();k=args.action
    if k=='doctor':probe();return
    if k=='init':init(args.city,args.root.resolve(),args.audio,args.guide);return
    if k=='ingest':
        if args.folder:folder=args.folder.resolve(strict=True)
        else:paths=read(args.map)
    m=open_job(args.job)
    if k=='status':show_status(m,args.json)
    if k=='prompts':prompts()
    if k=='ingest':
        if args.folder:ingest_folder(folder)
        else:ingest(paths)
    if k in ('preview','make'):
        if k=='make' and Path(m['output']).exists():
            raise ValueError('成片已存在。复验使用 verify，修改请用 init 创建新任务，保留已有作品。')
        r=prepare(song())
        if k=='preview':
            call('scene.py','preview',1,20);call('scene.py','preview',21,38)
            print('检查 production/preview1.jpg 和 production/preview21.jpg')
        else:
            generate(r,ffmpeg());audit();draft()
            print('已完成视频、复核及草稿。封面和发布文案准备后运行 extras。')
    if k=='verify':audit()
    if k=='draft':draft()
    if k=='extras':
        validate_recipe();call('extras.py','--job',Path.cwd(),'--ffmpeg',ffmpeg())
if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,TypeError,subprocess.CalledProcessError) as e:
        sys.exit(f'步骤未完成。{e}')
