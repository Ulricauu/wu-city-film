from scene import Writer,recipe,shots,cv,av,np,Path,Fraction,W,H
import subprocess,sys,os,time
ff=os.environ.get('WU_FFMPEG','ffmpeg')
target=Path(recipe['output'])
def paint(s):
 # All overlays are solid ink, only their alpha channel varies.
 im=cv.imread(s['overlay'],cv.IMREAD_UNCHANGED)
 left,top,w,h=cv.boundingRect(im[:,:,3].copy())
 right=(left+w+1)//2*2;bottom=(top+h+1)//2*2
 left=left//2*2;top=top//2*2
 a=im[top:bottom,left:right,3].astype('f')/255
 q=cv.resize(a,None,fx=.5,fy=.5,interpolation=cv.INTER_AREA)
 b,g,r=[int(i) for i in im[:,:,:3][im[:,:,3]==255][0]]
 yy=.2126*r+.7152*g+.0722*b
 y=16+219*yy/255;u=128+224*(b-yy)/255/1.8556;v=128+224*(r-yy)/255/1.5748
 return [(top,left,a,y),(top//2,left//2,q,u),(top//2,left//2,q,v)]
def compose():
 writer=Writer('production/labeled.mp4','14','veryfast')
 t=time.time();cur=iter(shots);s=next(cur)
 data=paint(s)
 with av.open('production/clean.mp4') as input:
  input.streams.video[0].thread_type='AUTO'
  for i,fr in enumerate(input.decode(video=0)):
   assert abs(fr.time-i/25)<.00001,(fr.time,i)
   if i==s['end']:
    s=next(cur);data=paint(s)
   fade=min(1,max(0,(i-416)/9)) if s['id']==38 else 1
   assert fr.format.name=='yuv420p'
   # avoid touching buffers used as future prediction references by the decoder
   vf=av.VideoFrame.from_ndarray(fr.to_ndarray(),format='yuv420p')
   if fade:
    for (y,x,alpha,ink),pl in zip(data,vf.planes):
     line=np.frombuffer(pl,np.uint8).reshape(-1,pl.line_size)
     r=line[y:y+alpha.shape[0],x:x+alpha.shape[1]]
     a=alpha*fade
     r[:]=r*(1-a)+ink*a+.5
   vf.pts=i;vf.time_base=Fraction(1,25)
   if i==s['start']:vf.pict_type=av.video.frame.PictureType.I
   for pkt in writer.st.encode(vf):writer.out.mux(pkt)
   if i%50==0:print(f'{i} of 502 | {(time.time()-t):.1f} seconds',flush=True)
 writer.close()
 assert i==501
 tmp=Path('production/mux.partial.mp4')
 subprocess.run([str(ff),'-v','warning','-nostdin','-y','-i','production/labeled.mp4','-i',recipe['audio'],'-map','0:v:0','-map','1:a:0','-map_metadata','-1','-metadata','title='+recipe['title'],'-metadata','comment=38 shots | Still photography generated with AI, animation in code | wu-city-film','-c','copy','-movflags','+faststart',str(tmp)],check=True)
 if target.exists():raise FileExistsError(target)
 tmp.rename(target)
 print(target,target.stat().st_size)
if __name__=='__main__':compose()
