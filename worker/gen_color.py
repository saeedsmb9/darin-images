import sys,os,json,numpy as np,cv2,onnxruntime as ort
from PIL import Image
from scipy import ndimage
# usage: gen_color.py <shot.jpg> <real_product_ref.jpg> [out.jpg]
# AI shots redraw the product and drift its colour (e.g. a beige clay pot turns orange).
# Find the product in both images (ISNet), match the shot product's Lab colour to the real one, only inside the product, feathered.
shot,ref=sys.argv[1],sys.argv[2];out=sys.argv[3] if len(sys.argv)>3 else shot
ses=ort.InferenceSession(os.environ.get('ISNET','isnet.onnx'),providers=['CPUExecutionProvider'])
def mask(im):
  x=(np.asarray(im.resize((1024,1024),Image.BILINEAR)).astype(np.float32)/255-0.5).transpose(2,0,1)[None]
  y=ses.run(None,{ses.get_inputs()[0].name:x})[0][0,0];y=(y-y.min())/(y.max()-y.min()+1e-8)
  return np.asarray(Image.fromarray((y*255).astype(np.uint8)).resize(im.size,Image.BILINEAR)).astype(np.float32)/255
S=Image.open(shot).convert('RGB');R=Image.open(ref).convert('RGB')
ms,mr=mask(S),mask(R)
def core(m):
  b=m>0.6;lab,n=ndimage.label(b)
  if n>1:
    sz=ndimage.sum(np.ones_like(lab),lab,range(1,n+1));b=lab==(1+int(np.argmax(sz)))
  return ndimage.binary_erosion(b,iterations=6)
cs,cr=core(ms),core(mr)
if cs.sum()<3000 or cr.sum()<3000:print('SKIP small mask');sys.exit(0)
a=cv2.cvtColor(np.asarray(S),cv2.COLOR_RGB2LAB).astype(np.float32);b=cv2.cvtColor(np.asarray(R),cv2.COLOR_RGB2LAB).astype(np.float32)
# robust stats: ignore specular highlights and deep shadows
def stats(L,c):
  v=L[c];l=L[...,0][c];k=(l>np.percentile(l,8))&(l<np.percentile(l,92));v=v[k]
  return v.mean(0),v.std(0)+1e-3
(m1,s1),(m2,s2)=stats(a,cs),stats(b,cr)
dE=float(np.linalg.norm((m1-m2)*np.array([0.5,1,1])))
if dE<2.5:print('OK already close dE=%.1f'%dE);Image.fromarray(np.asarray(S)).save(out,quality=93);sys.exit(0)
if dE>60:print('SKIP too different dE=%.1f (probably another object)'%dE);sys.exit(0)
# move only the chroma (a,b) half-way toward the real product, capped, never the brightness: the scene's warm light is legitimate
d=(m2-m1)*np.array([0,0.5,0.5]);n=np.linalg.norm(d[1:])
if n>10:d=d*10/n
o=a+d;o=cv2.cvtColor(np.clip(o,0,255).astype(np.uint8),cv2.COLOR_LAB2RGB).astype(np.float32)
# blend only inside the product itself (largest object, soft edge), keep the scene untouched
big=ndimage.binary_dilation(cs,iterations=4)&(ms>0.35)
M=ndimage.gaussian_filter(big.astype(np.float32),2.0)[...,None]
res=np.asarray(S).astype(np.float32)*(1-M)+o*M
Image.fromarray(np.clip(res,0,255).astype(np.uint8)).save(out,quality=93)
print('OK corrected dE=%.1f'%dE)
