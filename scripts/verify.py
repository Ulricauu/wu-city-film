from finish import target,shots
from pathlib import Path
import numpy as np, av, json, cv2 as cv, hashlib
from gallery import gallery
from fractions import Fraction
from PIL import Image
cv.setNumThreads(4)
source=Path('sound/music.m4a')
def getaudio(path):
 with av.open(str(path)) as m:
  a=m.streams.audio[0]
  d=hashlib.sha256()
  pts=[];pkts=0
  for p in m.demux(a):
   if p.pts is None:continue
   d.update(bytes(p));pkts+=1;pts.append((p.pts*p.time_base,p.duration*p.time_base))
  return dict(sha256=d.hexdigest(),packets=pkts,rate=a.rate,channels=a.channels,duration=round(float(a.duration*a.time_base),5)),pts
def pcm(path):
 with av.open(str(path)) as m:
  frames=np.concatenate([f.to_ndarray() for f in m.decode(audio=0)],axis=1)
  return hashlib.sha256(np.ascontiguousarray(frames).tobytes()).hexdigest()
def caption(k):
 img=cv.imread(shots[k]['overlay'],cv.IMREAD_UNCHANGED)
 mask=img[:,:,3]
 x,y,w,h=cv.boundingRect(mask.copy())
 a=mask[y:y+h,x:x+w]
 white=np.where(a>230);bg=np.where((a<10)&(cv.dilate(a,np.ones((11,11),np.uint8))>80))
 return x,y,w,h,white,bg
def inspect():
 a1,p1=getaudio(source);a2,p2=getaudio(target)
 print('audio',a2,a1==a2,p1==p2,flush=True)
 assert a1==a2 and p1==p2 and a1['packets']>0, '配乐数据或时间戳变化'
 assert a1['rate']==48000 and a1['channels']==2 and abs(a1['duration']-20.096)<.0001
 assert pcm(source)==pcm(target)
 results=dict(file=target.name,bytes=target.stat().st_size,sha256=hashlib.sha256(target.read_bytes()).hexdigest(),audio=a2,bitstream_matches=True,packet_timestamps_match=True,decoded_audio_matches=True)
 folder=Path('review');folder.mkdir(exist_ok=True)
 cuts=[];frames=[];last=None;captions=[]
 index=0;report=[]
 with av.open(str(target)) as video:
  st=video.streams.video[0];st.thread_type='AUTO'
  print(st,st.duration,st.time_base,st.average_rate,st.frames,flush=True)
  assert (st.width,st.height,st.average_rate,st.frames)==(3840,2160,25,502)
  results.update(duration_seconds=video.duration/1e6,width=st.width,height=st.height,fps=float(st.average_rate),codec=st.codec_context.name,format=st.pix_fmt,color_space=st.codec_context.colorspace,video_duration=float(st.duration*st.time_base))
  for i,fr in enumerate(video.decode(video=0)):
   assert fr.pts*fr.time_base==Fraction(i,25)
   if i==shots[index]['end']:index+=1
   s=shots[index]
   if i==s['start']:x,y,w,h,white,bg=caption(index)
   # Verify the luma difference on the actual glyph pixels and their immediate surround.
   pl=fr.planes[0];roi=np.frombuffer(pl,dtype='uint8').reshape(-1,pl.line_size)[y:y+h,x:x+w]
   delta=round(float(roi[white].mean()-roi[bg].mean()),2)
   captions.append(delta)
   img=fr.reformat(width=768,height=432,format='bgr24',src_colorspace='ITU709',interpolation='AREA').to_ndarray()
   cv.imwrite(str(folder/f'{i:03}.jpg'),img,[1,94])
   small=cv.resize(img,(256,144),interpolation=cv.INTER_AREA)
   diff=round(float(cv.absdiff(small,last).mean()),3) if last is not None else 0
   last=small;frames.append(diff)
   if diff>10:cuts.append(i)
   if i%100==0:print('checked',i,flush=True)
   report.append([i,s['id'],round(i/25,3),diff,delta])
 expected=[s['start'] for s in shots[1:]]
 results.update(frame_count=len(frames),cut_frames=cuts,expected_cuts=expected,frames_with_caption=sum(abs(q)>12 for q in captions),end_title_contrast=captions[416:426],max_internal_difference=max(d for i,d in enumerate(frames) if i not in expected),min_cut_difference=min(frames[i] for i in expected),min_main_title_contrast=min(abs(q) for q in captions[:400]),native_stills=sorted({Image.open(s['image']).size for s in shots}))
 Path('production/render_frames.json').write_text(json.dumps(report),'utf-8')
 Path('成片校验.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),'utf-8')
 print(results,flush=True)
 assert len(frames)==502 and cuts==expected,('检查视觉切点',sorted(set(cuts)^set(expected)))
 assert all(abs(x)>30 for x in captions[:400]) and max(abs(x) for x in captions[400:417])<10
 assert min(captions[425:])>60
 assert min(np.diff(captions[416:426]))>0
 paths=[(s['id'],folder/('%03d.jpg'%(s['start'] if s['id']<38 else 425))) for s in shots]
 gallery(paths,'production/review-all.jpg',376,5)
 gallery([(i,folder/f'{i:03d}.jpg') for i in (400,405,410,412,413,415,417,421,425,431,439,453,470,490,501)],'production/review-end.jpg',360,3)
 print('Verified all 502 frames and 37 cuts.')
if __name__=='__main__':inspect()
