from pathlib import Path
import numpy as np, cv2 as c
import sys
def gallery(paths,outname,w=400,col=4,grid=False):
 h=int(w*9/16); out=np.zeros((((len(paths)+col-1)//col)*(h+20),w*col,3),np.uint8)
 for k,(i,p) in enumerate(paths):
  if not Path(p).exists():continue
  frame=c.imread(str(p));x=k%col*w;y=k//col*(h+20)
  out[y:y+h,x:x+w]=c.resize(frame,(w,h),interpolation=c.INTER_AREA)
  if grid:
   points=np.array([[u,int(h*(.485+.103*((u-w/2)/(w/2))**2))] for u in range(w)])
   for q in range(0,len(points),10):c.polylines(out[y:y+h,x:x+w],[points[q:q+5].astype('int32')],False,(244,0,241),1,c.LINE_AA)
  c.putText(out,f"{i:02d}   {frame.shape[1]} x {frame.shape[0]}", (x+6,y+h+15),c.FONT_HERSHEY_SIMPLEX,.45,(238,238,238),1,c.LINE_AA)
 c.imwrite(str(outname),out,[1,94])
if __name__=='__main__':
 n,m=map(int,sys.argv[1:3])
 gallery([(i,Path(f'material/fragment{i:02d}/still.png')) for i in range(n,m+1)],f'production/grid{n}.jpg',432,4,True)
