"""Run from the working folder. Visuals are rendered exclusively from the still plates.
Guide diagrams and optional reference footage are used for review only.
"""
import cv2 as cv,numpy as np,math,time,os,json,av,sys
from pathlib import Path
from fractions import Fraction
cv.setNumThreads(5)
recipe=json.loads(Path('recipe.json').read_text('utf-8'))
shots=recipe['shots']
W,H=3840,2160
def clip(a):return np.clip(a,0.,1.)
def ease(a):
 a=clip(a);return a*a*(3-2*a)
def bell(a):return np.exp(-a*a)
def field(rng,w,h):
 # independent octaves are advected at differing rates
 f=np.zeros((h,w),np.float32)
 for i in range(5):
  d=2**i
  f+=cv.resize(rng.standard_normal((5*d,10*d),dtype=np.float32),(w,h),interpolation=cv.INTER_CUBIC)*(.56**i)
 return f
def smoothmask(a):return cv.GaussianBlur(a,(0,0),2)
class Camera:
 def __init__(self,s):
  self.s=s;k=self.k=s['id'];src=cv.imread(s['image'])
  self.fx=set(s['fx'])
  self.rng=np.random.default_rng(2007+k)
  self.im=cv.addWeighted(src,1.19,cv.GaussianBlur(src,(0,0),1.05),-.19,0)
  self.h,self.w=src.shape[:2]
  self.u,self.v=u,v=np.meshgrid((np.arange(640,dtype=np.float32)+.5)/640,(np.arange(360,dtype=np.float32)+.5)/360)
  self.arc=.485+.102*(2*u-1)**2
  self.front=ease((v-self.arc+.025)/.05)
  self.noise=field(self.rng,640,360)
  self.fog=field(self.rng,640,360)
  self.tx,self.ty=u*640,v*360
  # Real camera moves around the crest. The background is at a greater distance.
  self.depth=.59+.41*ease((v-self.arc+.04)*13)
  if s['rigid']: self.depth=np.ones_like(v)
  self.prepare()
 def prepare(self):
  k=self.k;s=self.s;z=s['crop'];u,v=self.u,self.v
  x=u-.5;y=v-.485
  # Reframe around a manually marked crest, keeping side details on structures.
  # Decentering lens correction only at setup, no time-varying silhouette deformations.
  shape=s['sag']/z**2-.102/z
  if s['rigid']:shape=0
  self.x0=x/z+.5
  self.y0=s['crest']+y/z+shape*(2*x)**2*bell((v-.55)/.40)
  # Limit sample windows to available pixels without cutting off landmarks.
  self.y0-=np.maximum(self.y0[-1:,:]-.999,0.)*ease((v-.625)/.36)
  self.y0+=np.maximum(.001-self.y0[:1,:],0.)*ease((.32-v)/.31)
  self.mx=cv.resize(self.x0*self.w-.5,(W,H),interpolation=cv.INTER_LINEAR)
  self.my=cv.resize(self.y0*self.h-.5,(W,H),interpolation=cv.INTER_LINEAR)
  # continue the projection to the last image pixel, avoiding a held border
  for a in (self.mx,self.my):
   for i in (2,1,0):
    a[i,:]=2*a[i+1,:]-a[i+2,:];a[-1-i,:]=2*a[-2-i,:]-a[-3-i,:]
    a[:,i]=2*a[:,i+1]-a[:,i+2];a[:,-1-i]=2*a[:,-2-i]-a[:,-3-i]
  sample=cv.remap(self.im,self.x0*self.w,self.y0*self.h,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
  self.luma=cv.cvtColor(sample,cv.COLOR_BGR2GRAY).astype('f')/255.
  self.spec=cv.GaussianBlur(self.luma**3,(0,0),.8)
 def draw(self,f):
  s=self.s;k=self.k;u,v=self.u,self.v
  p=f/(s['frames']-1);t=f/25
  z=self.s['rate']*f
  fx=self.fx
  sx=self.depth*(u-.5)*(-z/(1+z))*self.w/s['crop']
  sy=self.depth*(v-.485)*(-z/(1+z))*self.h/s['crop']
  lum=self.luma; spec=self.spec
  add=np.zeros_like(lum)
  # Simulate depth-dependent side light on convex objects
  if 'glint' in fx:
   add+=(3*lum+13*spec)*bell((u+.1-.92*p-.21*(v-.45))/.18)*self.front
  if fx & {'cloud','mist'}:
   q=cv.remap(self.fog,self.tx-28*t,self.ty+6*t,cv.INTER_CUBIC,borderMode=cv.BORDER_REFLECT)
   band=bell((v-self.arc-.125)/.165)
   shade=bell((v-self.arc-.15)/.44)
   add+=((q+.5*self.noise)*5+6)*band+7*(p-.5)*shade
   if 'cloud' in fx:
    # clouds below the ridge move at different speeds according to depth and local density
    fac=self.front*ease((v-.46)/.25)*ease((lum-.29)/.42)
    sx-=t*(13+8*self.noise)*fac;sy-=t*(5+4*q)*fac
  if 'river' in fx or 'shore' in fx or k==38:
   start=s['waterline']
   water=ease((v-start)*26)
   if 'shore' in fx:water=(1-self.front)*(1-ease((u-.65)*20))
   if k==38:water=ease((v-self.arc-.052)*23)
   wav=np.sin(189*v+17*u+3.2*self.noise+t*13)+.6*np.sin(308*v-7*u+1.5*self.fog-t*9)
   strength=1.8 if k==38 else (2.4 if 'sun' in fx else .85)
   sy+=strength*water*wav; sx+=strength*water*.7*np.sin(v*107+3.5*self.fog+7*t)
   add+=water*(3+15*spec)*wav
   if k==38:
    add+=water*bell((u-.88)/.2)*(5*np.sin(96*v+self.fog+5*t)+6*np.cos(56*v+12*u-3*t))
  if 'steam' in fx:
   # A rising, meandering thermal plume. Each scale has a different advection speed.
   a=cv.remap(self.fog,self.tx+8*np.sin(6*v+t*3),self.ty+t*35,cv.INTER_CUBIC,borderMode=cv.BORDER_REFLECT)
   b=cv.remap(self.noise,self.tx+2*a,self.ty+t*51,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT)
   heat=ease((self.arc+.04-v)*9)*ease((v+.08)*3)
   pos=.141+.055*np.sin(10*v-t*2)+.023*a
   plume=bell((u-pos)/.086)+.48*bell((u-.84-.018*b)/.065)
   add+=heat*plume*(4+14*bell(1.74*a+.38*b)+8*bell(1.26*b+.84*a))
   if k==38:
    veil=heat*ease((.32-u)*6)*ease((self.arc-.052-v)*6)
    sx+=veil*(2.6*np.sin(v*14+t*2)+.9*a)
    sy+=veil*9*t
  if 'lights' in fx:
   add+=(20*spec+8*lum)*np.sin(u*28-p*5.4+v*12)*self.front
  if 'fire' in fx:
   fire=bell((v-self.arc)/.035)*ease((lum-.22)/.28)
   sy+=fire*(2.4*np.sin(93*u+t*47)+1.8*np.sin(170*u-t*37))
   add+=fire*26*np.sin(u*172+self.fog+t*53)
  if 'sun' in fx:add+=bell((u-.815)/.12)*bell((v-.372)/.20)*(8+9*p)
  xx=cv.add(self.mx,cv.resize(sx,(W,H))); yy=cv.add(self.my,cv.resize(sy,(W,H)))
  im=cv.remap(self.im,xx,yy,cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
  del xx,yy
  if np.max(abs(add))>.07:
   color=(.82,.96,1.) if 'lights' not in fx else (1.,.94,.87)
   sh=np.stack([add*q for q in color],axis=-1)
   # Apply on stripes to keep memory stable in the 4K pass.
   for i in range(0,360,60):
    a=max(0,i-1);b=min(360,i+61)
    q=cv.resize(sh[a:b],(W,(b-a)*6),interpolation=cv.INTER_LINEAR)[(i-a)*6:(i-a+60)*6]
    part=im[6*i:6*i+360]
    cv.add(part,q,dst=part,dtype=cv.CV_8U)
  if k==38:
   from water import solve
   solve(im,f)
  return im
def stamp(img,s,f):
 rgba=cv.imread(s['overlay'],-1)
 x,y,w,h=cv.boundingRect(rgba[:,:,3].copy())
 tile=rgba[y:y+h,x:x+w]
 a=tile[:,:,3:4].astype('f')/255
 if s['id']==38:a*=min(1,max(0,(f-16)/9))
 region=img[y:y+h,x:x+w];region[:]=region*(1-a)+tile[:,:,:3]*a+.5
 return img
class Writer:
 def __init__(self,name,crf='14',speed='veryfast'):
  out=self.out=av.open(str(name),'w',options={'movflags':'+faststart'})
  st=self.st=out.add_stream('libx264',rate=25)
  st.width,st.height=W,H;st.pix_fmt='yuv420p'
  st.options={'preset':speed,'crf':crf,'threads':'5','x264-params':'keyint=100:min-keyint=1:scenecut=25:colorprim=bt709:transfer=bt709:colormatrix=bt709:aq-mode=2'}
  st.codec_context.colorspace=1;st.codec_context.color_trc=1;st.codec_context.color_primaries=1
  self.n=0
 def write(self,img,key=False):
  vf=av.VideoFrame.from_ndarray(img,format='bgr24').reformat(format='yuv420p',dst_colorspace='ITU709')
  vf.pts=self.n;vf.time_base=Fraction(1,25)
  if key:vf.pict_type=av.video.frame.PictureType.I
  self.n+=1
  for pkt in self.st.encode(vf):self.out.mux(pkt)
 def close(self):
  for pkt in self.st.encode():self.out.mux(pkt)
  self.out.close()
def preview(ids):
 from gallery import gallery
 Path('production/preview').mkdir(exist_ok=True)
 items=[]
 for k in ids:
  s=shots[k-1];camera=Camera(s);frame=0 if k!=38 else 25
  im=camera.draw(frame)
  stamp(im,s,frame)
  dst='production/preview/%02d.jpg'%k
  cv.imwrite(dst,cv.resize(im,(1152,648),interpolation=cv.INTER_AREA),[1,95]);items.append((k,dst));del camera
 gallery(items,'production/preview%d.jpg'%ids[0],392,4,True)
def render(a,b,dest):
 t=time.time();vid=Writer(dest)
 for k in range(a,b+1):
  s=shots[k-1];camera=Camera(s)
  for f in range(s['frames']):
   im=camera.draw(f);vid.write(im,f==0)
   if f%25==24:print(f'  {k} +{f}: {time.time()-t:.1f}s',flush=True)
  del camera
  print(f'{k} > {vid.n} frames {time.time()-t:.1f}s',flush=True)
 vid.close()
if __name__=='__main__':
 if sys.argv[1]=='preview':preview(list(range(int(sys.argv[2]),int(sys.argv[3])+1)))
 if sys.argv[1]=='render':render(int(sys.argv[2]),int(sys.argv[3]),sys.argv[4])
