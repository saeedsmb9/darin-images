import sys,os,io,json,base64,uuid,random,urllib.request,numpy as np,onnxruntime as ort
from PIL import Image
from scipy import ndimage
# usage: gen_scene.py <src> <out> <WxH> <prompt.txt> [placement json]
src,out,size,pf=sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4];os.makedirs(out,exist_ok=True)
pl=json.loads(sys.argv[5]) if len(sys.argv)>5 and sys.argv[5] else {}
Q=sys.argv[6] if len(sys.argv)>6 and sys.argv[6] in('low','medium','high') else 'medium'
MODEL=os.environ.get('ISNET','isnet.onnx');P=open(pf,encoding='utf-8').read().strip()
if size not in('1024x1024','1024x1536','1536x1024'):size='1024x1536'
W,H=map(int,size.split('x'))
# 1) exact product cut-out (ISNet full model)
im=Image.open(src).convert('RGB');ses=ort.InferenceSession(MODEL,providers=['CPUExecutionProvider'])
x=(np.asarray(im.resize((1024,1024),Image.BILINEAR)).astype(np.float32)/255-0.5).transpose(2,0,1)[None]
y=ses.run(None,{ses.get_inputs()[0].name:x})[0][0,0];y=(y-y.min())/(y.max()-y.min()+1e-8)
m=np.asarray(Image.fromarray((y*255).astype(np.uint8)).resize(im.size,Image.BILINEAR)).astype(np.float32)/255
m=np.clip((m-0.15)/0.7,0,1);lab,n=ndimage.label(m>0.5)
if n>1:
  s=ndimage.sum(np.ones_like(lab),lab,range(1,n+1));keep=np.isin(lab,1+np.where(s>=s.max()*0.02)[0]);m=m*ndimage.binary_dilation(keep,iterations=3)
ys,xs=np.where(m>0.5);box=(xs.min(),ys.min(),xs.max()+1,ys.max()+1)
# 1b) optional true-colour reference (the real photo): match the cut-out's colours to it in Lab, keep the sharp details
REF=sys.argv[7] if len(sys.argv)>7 and os.path.exists(sys.argv[7]) else ''
if REF:
  import cv2
  def _mask(img):
    xx=(np.asarray(img.resize((1024,1024),Image.BILINEAR)).astype(np.float32)/255-0.5).transpose(2,0,1)[None];yy=ses.run(None,{ses.get_inputs()[0].name:xx})[0][0,0];yy=(yy-yy.min())/(yy.max()-yy.min()+1e-8)
    return np.asarray(Image.fromarray((yy*255).astype(np.uint8)).resize(img.size,Image.BILINEAR))>128
  rim=Image.open(REF).convert('RGB');mr=_mask(rim);a_=cv2.cvtColor(np.asarray(im),cv2.COLOR_RGB2LAB).astype(np.float32);b_=cv2.cvtColor(np.asarray(rim),cv2.COLOR_RGB2LAB).astype(np.float32)
  e_=cv2.erode((m>0.5).astype(np.uint8),np.ones((9,9)))>0;f_=cv2.erode(mr.astype(np.uint8),np.ones((9,9)))>0
  if e_.sum()>500 and f_.sum()>500:
    o_=a_.copy()
    for c in range(3):
      ms_,ss=a_[...,c][e_].mean(),a_[...,c][e_].std()+1e-3;mr_,sr=b_[...,c][f_].mean(),b_[...,c][f_].std()+1e-3
      if c==0:sr=ss*np.clip(sr/ss,0.8,1.25)
      o_[...,c]=a_[...,c]+0.85*(((a_[...,c]-ms_)/ss*sr+mr_)-a_[...,c])
    im=Image.fromarray(cv2.cvtColor(np.clip(o_,0,255).astype(np.uint8),cv2.COLOR_LAB2RGB))
prod=im.crop(box);pa=Image.fromarray((m*255).astype(np.uint8)).crop(box);prodHi,paHi=prod.copy(),pa.copy()
# 2) place it on the canvas (hero size, varied composition)
fw=pl.get('w',random.choice([.50,.56,.62]));fh=pl.get('h',.46 if H>W else .58);cx=pl.get('x',random.choice([.5,.5,.42,.58]));fy=pl.get('y',random.choice([.80,.84,.88]))
sc=min(W*fw/prod.width,H*fh/prod.height);pw,ph=max(1,round(prod.width*sc)),max(1,round(prod.height*sc))
prod=prod.resize((pw,ph),Image.LANCZOS);pa=pa.resize((pw,ph),Image.LANCZOS);X=int(round(W*cx-pw/2));Y=int(round(H*fy-ph));X=max(8,min(W-pw-8,X));Y=max(8,min(H-ph-8,Y))
canvas=Image.new('RGB',(W,H),(236,228,214));canvas.paste(prod,(X,Y),pa);canvas.save(out+'/in.png')
A=np.zeros((H,W),np.float32);A[Y:Y+ph,X:X+pw]=np.asarray(pa).astype(np.float32)/255
keepm=ndimage.binary_erosion(A>0.5,iterations=2)
mask=Image.new('RGBA',(W,H),(0,0,0,0));mk=np.zeros((H,W,4),np.uint8);mk[keepm]=(0,0,0,255);Image.fromarray(mk,'RGBA').save(out+'/mask.png')
# 3) generate the scene around the locked product
key=open(os.environ.get('OAK',os.path.expanduser('~/oak'))).read().strip()
b='----'+uuid.uuid4().hex;parts=[]
def f(n,v):parts.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'%(b,n,v)).encode())
def fl(n,fn):parts.append(('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\nContent-Type: image/png\r\n\r\n'%(b,n,os.path.basename(fn))).encode()+open(fn,'rb').read()+b'\r\n')
f('model',os.environ.get('IMG_MODEL') or 'gpt-image-2');f('prompt',P);f('size',size);f('quality',Q);fl('image',out+'/in.png');fl('mask',out+'/mask.png')
req=urllib.request.Request('https://api.openai.com/v1/images/edits',data=b''.join(parts)+('--%s--\r\n'%b).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'multipart/form-data; boundary='+b})
try:r=json.load(urllib.request.urlopen(req,timeout=500))
except urllib.error.HTTPError as e:print('OPENAI_ERROR',e.code,e.read()[:300]);sys.exit(2)
g=Image.open(io.BytesIO(base64.b64decode(r['data'][0]['b64_json']))).convert('RGB')
if g.size!=(W,H):g=g.resize((W,H),Image.LANCZOS)
g.save(out+'/gen.jpg',quality=90)
# 4) find where the model actually drew the product (it may shift/rescale it), then lock the REAL product there
import cv2
ga=np.asarray(g);gg=cv2.cvtColor(ga,cv2.COLOR_RGB2GRAY);k=0.25;gs=cv2.resize(gg,None,fx=k,fy=k,interpolation=cv2.INTER_AREA)
pg=cv2.cvtColor(np.asarray(prod),cv2.COLOR_RGB2GRAY);pm=np.asarray(pa);best=(-9,X,Y,1.0)
for s2 in np.linspace(0.75,1.25,11):
  tw,th=max(8,int(pw*s2*k)),max(8,int(ph*s2*k))
  if tw>=gs.shape[1] or th>=gs.shape[0]:continue
  t=cv2.resize(pg,(tw,th),interpolation=cv2.INTER_AREA);tm=((cv2.resize(pm,(tw,th))>128)*255).astype(np.uint8)
  rr=np.nan_to_num(cv2.matchTemplate(gs,t,cv2.TM_CCORR_NORMED,mask=tm),nan=0,posinf=0,neginf=0)
  r2=cv2.matchTemplate(cv2.Canny(gs,40,120),cv2.Canny(t,40,120)&tm,cv2.TM_CCORR_NORMED);rr=0.4*rr+0.6*np.nan_to_num(r2)
  _,v,_,loc=cv2.minMaxLoc(rr);bx,by=loc[0]/k,loc[1]/k;d=np.hypot(bx-X,by-Y)/max(W,H);v=v-0.25*d
  if v>best[0]:best=(v,int(bx),int(by),s2)
score,X2,Y2,s2=best;moved=score>0.30
if not moved:X2,Y2,s2=X,Y,1.0
pw2,ph2=max(1,round(pw*s2)),max(1,round(ph*s2));prod2=prod.resize((pw2,ph2),Image.LANCZOS);pa2=pa.resize((pw2,ph2),Image.LANCZOS)
X2=max(0,min(W-pw2,X2));Y2=max(0,min(H-ph2,Y2))
C=np.zeros((H,W,3),np.float32);A=np.zeros((H,W),np.float32);C[Y2:Y2+ph2,X2:X2+pw2]=np.asarray(prod2);A[Y2:Y2+ph2,X2:X2+pw2]=np.asarray(pa2).astype(np.float32)/255
G=ga.astype(np.float32)
# remove any leftover of the model's own copy around the real product (thin slivers) by inpainting
y2=ses.run(None,{ses.get_inputs()[0].name:(np.asarray(g.resize((1024,1024),Image.BILINEAR)).astype(np.float32)/255-0.5).transpose(2,0,1)[None]})[0][0,0];y2=(y2-y2.min())/(y2.max()-y2.min()+1e-8)
Mg=np.asarray(Image.fromarray((y2*255).astype(np.uint8)).resize((W,H),Image.BILINEAR))>128
near=np.zeros((H,W),bool);ex=int(max(pw2,ph2)*0.12);near[max(0,Y2-ex):Y2+ph2+ex,max(0,X2-ex):X2+pw2+ex]=True
ours=ndimage.binary_dilation(A>0.3,iterations=3);lab,n=ndimage.label(Mg&near);ghost=np.zeros((H,W),bool)
for i in range(1,n+1):
  comp=lab==i
  if (comp&ours).any() or ndimage.binary_dilation(comp,iterations=4)[ours].any():ghost|=comp&~ours
if ghost.sum()<0.35*(A>0.5).sum() and ghost.any():
  G=cv2.inpaint(G.astype(np.uint8),(ndimage.binary_dilation(ghost,iterations=4)*255).astype(np.uint8),9,cv2.INPAINT_TELEA).astype(np.float32)
# soft contact shadow under the real product + borrow only the scene's low-frequency lighting
ys,xs=np.where(A>0.5);yb=ys.max()+1;oh=yb-ys.min();sz=max(oh,xs.max()-xs.min()+1);top=yb-max(4,int(oh*0.12));Mb=np.zeros_like(A);Mb[top:yb]=A[top:yb]
ds=0.55*ndimage.gaussian_filter(Mb,sz*0.012)+0.30*ndimage.gaussian_filter(Mb,sz*0.04);ds=np.clip(ds*np.clip((np.arange(H)[:,None]-(top+oh*0.03))/(oh*0.05+1),0,1),0,0.45)
G=G*(1-ds[...,None]*0.75)
sig=max(pw2,ph2)*0.06;w=ndimage.gaussian_filter(A,sig)+1e-4
lg=np.stack([ndimage.gaussian_filter(np.asarray(ga,np.float32)[...,c]*A,sig)/w for c in range(3)],-1);lc=np.stack([ndimage.gaussian_filter(C[...,c]*A,sig)/w for c in range(3)],-1)
ratio=np.clip((lg+10)/(lc+10),0.85,1.15) if moved else np.ones_like(lg);ratio=1+(ratio-1)*0.6
# 5) final composite at 2x: soft scene upscaled, the REAL product placed from the full-resolution original (crisp details)
F=2;WF,HF=W*F,H*F;GF=np.asarray(Image.fromarray(np.clip(G,0,255).astype(np.uint8)).resize((WF,HF),Image.LANCZOS)).astype(np.float32)
pwF,phF=pw2*F,ph2*F;XF,YF=X2*F,Y2*F;P=np.asarray(prodHi.resize((pwF,phF),Image.LANCZOS)).astype(np.float32);PA=np.asarray(paHi.resize((pwF,phF),Image.LANCZOS)).astype(np.float32)/255
rt=ratio[Y2:Y2+ph2,X2:X2+pw2];rt=np.stack([np.asarray(Image.fromarray(rt[...,c].astype(np.float32),'F').resize((pwF,phF),Image.BILINEAR)) for c in range(3)],-1)
PA=ndimage.gaussian_filter(PA,0.9)[...,None];reg=GF[YF:YF+phF,XF:XF+pwF]
GF[YF:YF+phF,XF:XF+pwF]=np.clip(P*rt,0,255)*PA+reg*(1-PA)
Image.fromarray(GF.astype(np.uint8)).save(out+'/scene.jpg',quality=93);W,H=WF,HF
print('OK',W,H,'match=%.2f'%score,'moved' if moved else 'kept',json.dumps(r.get('usage',{})))
