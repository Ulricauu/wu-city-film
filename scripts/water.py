"""Analytic projections of gravity-driven drops, the crown and specular capillary waves.
Units: 768 x 432 reference plane, camera looking down at 14 degrees. 5x final scale.
"""
import numpy as np, math, cv2 as cv
S=5;X=460;Y=321
def bell(x):return np.exp(-x*x)
def sat(x):return np.clip(x,0,1)
def smooth(x):
 x=sat(x);return x*x*(3-2*x)
def over(im,ox,oy,col,a,blur=0):
 h,w=a.shape
 if blur:
  r=blur*S
  rgb=cv.GaussianBlur(col*a[:,:,None],(0,0),r)
  a=cv.GaussianBlur(a,(0,0),r)
 else:rgb=col*a[:,:,None]
 x0=max(0,ox);x1=min(3840,ox+w);y0=max(0,oy);y1=min(2160,oy+h)
 if x1<=x0 or y1<=y0:return
 dest=im[y0:y1,x0:x1]; sl=np.s_[y0-oy:y1-oy,x0-ox:x1-ox]
 dest[:]=np.clip(dest*(1-a[sl][:,:,None])+rgb[sl],0,255)
def bead(im,cx,cy,r,ratio=1.,density=1.,focus=.32,angle=0):
 # A water lens with curved refraction, two long softbox reflections and a caustic.
 if r<.1 or cy+r*ratio<0:return
 b=int(S*(r*max(1,ratio)+3*focus+1)); oy=round(cy*S)-b; ox=round(cx*S)-b
 u,v=np.meshgrid((np.arange(2*b,dtype='f')+.5-b)/(S*r),(np.arange(2*b,dtype='f')+.5-b)/(S*r))
 x=math.cos(angle)*u+math.sin(angle)*v;y=(-math.sin(angle)*u+math.cos(angle)*v)/ratio
 d=x*x+y*y;z=np.sqrt(sat(1-d))
 alpha=sat((1-d)*r*S*.5)*density
 # reflected bright tea below, dark green studio above, two vertical sources
 h=y+.21*x*x+.045*np.sin(9*x)
 strength=.13+.84*smooth((.06-h)*12)*bell((h+.18)/.58)+.38*bell((h-.68)/.19)
 rim=(1-z)**2.7
 sparkle=(2.7*bell((x-.80)/.070)*bell((y-.02)/.47)+2.0*bell((x+.71)/.063)*bell((y+.25)/.29)
 +1.7*bell((y+.48+.22*x*x)/.046)*bell((x-.36)/.32)+2.1*bell((y-.74+.32*x*x)/.058)*bell(x/.47)
 +.3*bell((x+.26)/.19)*bell((y+.2)/.68)+.45*rim)
 color=np.array([7,16,9],'f')+strength[:,:,None]*np.array([64,170,202],'f')+sparkle[:,:,None]*np.array([241,248,255],'f')
 over(im,ox,oy,color,alpha,focus)
def waves(im,n):
 # The pressure impulse at frame 413 and a second one from collapse of the jet.
 # Damped, dispersive radial wave packets are projected onto the water plane.
 t=n-13
 if t<0:return
 rx=min(474,100+t*17)
 x0=max(0,X-rx);x1=min(768,X+rx)
 y0=max(213,int(Y-rx*.29-8));y1=min(432,int(Y+rx*.29+8))
 w=x1-x0;h=y1-y0
 res=2 if t>12 else 3
 x,y=np.meshgrid(x0-X+(np.arange(w*res,dtype='f')+.5)/res,y0-Y+(np.arange(h*res,dtype='f')+.5)/res)
 # slight perspective foreshortening on the back surface
 q=y/(.236+.00036*y);rad=np.sqrt(x*x+q*q+.01);rxn=x/rad;ryn=q/rad
 rad+=.55*np.sin(.035*x+.048*q-.15*t)+.38*np.sin(.087*x-.035*q+.2*t)
 height=np.zeros_like(x);slope=np.zeros_like(x)
 for dt,r0,vel,ampl in [(t,30,12.8,8.9),(t-17,13,11.7,6.2),(t-26,7,10.8,2.6)]:
  if dt<0:continue
  radius=r0+vel*dt/(1+.0048*dt)
  width=27+1.56*dt
  l=rad-radius;wl=48+1.45*dt
  k=math.tau/wl;theta=k*l-.000055*l*l
  envelope=bell(l/width)
  amp=ampl*math.exp(-dt/22)*(1-math.exp(-.7*(dt+1)))*envelope*.72
  height+=amp*np.cos(theta)
  slope+=amp*(-np.sin(theta)*(k-.00011*l)-np.cos(theta)*2*l/width**2)
 # central cavity and upward-moving slip stream
 A=-14*math.exp(-((t-3.6)/3.3)**2)+11.2*math.exp(-((t-13.6)/5.7)**2)-5*math.exp(-((t-22)/3.8)**2)
 height+=A*bell(rad/52)
 slope+=(-A*2/52**2)*rad*bell(rad/52)
 # a smoothly varying field of refracted light from the key
 dx=slope*rxn;dz=slope*ryn
 strength=smooth((y+Y-223-46*((x+X-384)/384)**2)/27.)*smooth((100-t)/35)
 active=sat((np.abs(slope)*2.0+np.abs(height)*.054))*strength
 focus=3.2*bell((dz+.24)/.038)*bell((dx+.048)/.115)+2.6*bell((dz-.32)/.048)*bell((dx-.18)/.065)
 focus+=1.35*bell((dx+.40)/.05)*bell((dz-.11)/.12)
 # Brew-colored transmission, Fresnel reflection off a dark wall and bright light stripes
 dark=.47*np.tanh(np.abs(slope)*2.8)*(.84+.12*rxn+.07*np.sin(.052*x+t*.33))
 key=(.13*np.tanh(dz*5.4)+.055*rxn+.72*focus)*active
 scale=1-dark*strength
 glint=key*255
 xm=(x+X-x0+dx*16)*S;ym=(y+Y-y0+dz*11+height*.47)*S
 patch=im[y0*S:y1*S,x0*S:x1*S]
 size=(w*S,h*S)
 # Correct pixel centers. Outside each wave leave the plate untouched.
 distortion=cv.resize(np.dstack((xm,ym)),size,interpolation=cv.INTER_LINEAR)-.5
 refr=cv.remap(patch,distortion,None,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT)
 shade=cv.resize(np.stack([scale,glint*0.90,glint],axis=2),size)
 for j in range(3):
  patch[:,:,j]=np.clip(refr[:,:,j]*shade[:,:,0]+shade[:,:,1 if j==0 else 2],0,255)
def crown(im,t):
 if t<0 or t>6:return
 # front and rear lips of the impact crater. Lobes separate into individual beads.
 R=31+8*t;H=21*math.exp(-((t-1.35)/2.4)**2);life=min(1,(6.5-t)/3.5)
 b=int((R+14)*S)
 for sign in [-1,1]:
  x,y=np.meshgrid((np.arange(2*b,dtype='f')-b)/S,(np.arange(96*S,dtype='f')/S)-60)
  s=x/R; c=np.sqrt(sat(1-s*s));ang=np.arctan2(sign*c,s)
  lobes=(.5+.5*np.cos(9*ang+.45*sign+.3*np.sin(5*ang)))**4
  top=sign*c*R*.237-H*(.44+lobes*.72)
  bottom=sign*c*R*.237+2
  v=(y-top)/np.maximum(1,bottom-top)
  a=smooth((1-np.abs(s))*20)*sat(4*(y-top))*sat((bottom-y)*.65)*life
  refl=1.3*bell(v/.11)+1.2*bell((s-.53)/.066)+.84*bell((s+.74)/.09)+.46*bell((v-.71)/.14)+.9*lobes*bell(v/.48)
  color=np.array([16,56,58],'f')+np.array([162,212,243],'f')*refl[:,:,None]
  over(im,int(X*S)-b,(Y-60)*S,color,.83*a,.40)
def jet(im,t):
 if t<6 or t>22:return
 # Capillary recoil: fluid narrows above the foot of the returning column.
 L=62*math.sin(math.pi*(t-6)/16)**1.18
 if L<2:return
 a0=math.sin(math.pi*(t-6)/16)
 cx=X-.22*t
 x,y=np.meshgrid(np.arange(-72*S,72*S,dtype='f')/S,np.arange(-80*S,112*S,dtype='f')/S)
 for sign in [1,-1]:
  h=-y*sign
  r=(8+45*np.exp(-np.maximum(h,0)/14.5)+.25*np.maximum(0,h-.73*L))*(.58+.42*a0)
  p=x/r;v=h/L
  bottom=-11*a0*sat(1-(x/(r+.1))**2)
  coverage=smooth((1-np.abs(p))*14)*smooth((h-bottom)*.32)*smooth((L-h)*.38)
  line=(1.20*bell((p-.79)/.105)+1.41*bell((p+.76)/.082)+.38*bell((p-.41)/.24))*(.67+.34*np.cos(.22*h+.12*t))
  shade=.38+.28*np.sin((h+12*p*p)*.29)+.43*bell((v-.31)/.24)+line
  coverage*=.68+.30*smooth(v*1.8)
  color=np.array([6,21,16],'f')+np.array([65,166,194],'f')*shade[:,:,None]+(line**1.4)[:,:,None]*176
  if sign<0:coverage*=.31*sat(1-v*.8)
  over(im,round(cx*S)-72*S,(Y-80)*S,color,coverage,.44 if sign>0 else 1.3)
 bead(im,cx,Y-L,13.5*a0,1.04,1.,.34)
def solve(im,n):
 # 405 first visible, 413 first contact. A small satellite drop trails by three frames.
 if n>=13:waves(im,n)
 if 5<=n<13:
  u=n-5;y=-24+34.1*u+1.23*u*u
  if n>=10:bead(im,X,2*Y-y,25,1.13,.37,1.64)
  bead(im,X,y,25.8,1.395,1,1.00)
 if 9<=n<=15:
  u=n-9
  bead(im,X+1,9+37.6*u+1.38*u*u,5.45,2.19,.88,.93)
 t=n-13
 crown(im,t);jet(im,t)
 if 0<=t<=17:
  for i in range(14):
   ang=math.tau*i/14+.32
   r=30+t*(11+5*math.sin(i*4.76))
   xx=math.cos(ang)*r
   vy=12.2+7*math.cos(i*2.84);h=vy*t-1.095*t*t
   if h<0:continue
   yy=.241*r*math.sin(ang)-h-7
   bead(im,X+xx,Y+yy,1.2+1.17*(i%3==0),1.3,.93*min(1,(19-t)/8),.43+.1*(i%6),math.atan2(11*math.cos(ang),vy-2.19*t))
 if 8<=t<=27:
  h=53+12.8*(t-8)-.826*(t-8)**2
  if h>0:bead(im,X-.77*t,Y-h,4.65,1.15,.96,.54)
 if 19<=t<28:bead(im,X-2.7,Y-15+1.6*(t-19),3.4,1.32,.9,.55)
