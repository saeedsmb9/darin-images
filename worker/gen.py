import sys,os,json,base64,uuid,urllib.request,numpy as np,onnxruntime as ort
from PIL import Image
from scipy import ndimage
src,out=sys.argv[1],sys.argv[2];os.makedirs(out,exist_ok=True);MODEL=os.environ.get('ISNET','isnet.onnx')
key=open(os.environ.get('OAK',os.path.expanduser('~/oak'))).read().strip()
im=Image.open(src).convert('RGB');c=Image.new('RGB',(1024,1024),'white');s=1024/max(im.size);im=im.resize((max(1,round(im.width*s)),max(1,round(im.height*s))),Image.LANCZOS);c.paste(im,((1024-im.width)//2,(1024-im.height)//2));c.save(out+'/in.png')
LOOK=os.environ.get('LOOK','')
PC="Professional e-commerce studio photograph of EXACTLY this product from the input photo. It is made of clear transparent plastic. GEOMETRY IS LOCKED: keep the exact same outline, proportions, dome height and curvature, rim width, corners, moulded lines and every part (for example a small metal knob stays metal, chrome and the same size). Same camera angle and perspective as the input; do not straighten, re-imagine or redesign it. Only change: replace the room with a pure white seamless studio background (#FFFFFF) that shows through the clear material, remove dust, smudges and light surface scuffs, and remove a stuck-on barcode label completely (with its printing) if there is one, and make the plastic look clean and crystal clear (no milky haze) with crisp edges and soft studio highlights. PRINTED AND MOULDED MARKINGS ARE PART OF THE PRODUCT: keep every measurement scale, graduation line, number and letter that is printed or moulded on it in exactly the same place, size and spacing, with exactly the same digits as the input (never invent, change, blur or drop a number); make these markings crisp, sharp and clearly legible, slightly more visible than in the input but the same colour. Faint soft contact shadow under it. Whole product visible with white margin. No props, no added text or logos beyond what is on the product."
P0="Professional e-commerce studio product photograph of the exact same product shown in the input image. Keep the product 100% identical: same shape, proportions, colors, materials, surface texture, logo and any engraved or printed text. Do not add, remove, restyle or redraw any part of the product. The ONLY exception: if a stuck-on BARCODE label (a paper/plastic sticker carrying a barcode) is on the product, remove that whole label — its barcode, numbers, small text, small logo and border all go with it — and show the bare product surface there, matching the surrounding surface exactly, with no mark left. Change nothing else at all: keep every other logo, engraving, print and detail of the product. Only improve the photography: pure white seamless background (#FFFFFF), soft diffused studio key light from the upper left through a large softbox, gentle fill light, clean natural highlights that follow the real surface, a soft, subtle contact shadow only directly under the product (no cast shadow), crisp focus and high detail, the whole product fully visible with clear white margin on every side. No props, no added text, no environment reflections."
def trendyol(crop):
  W,H=1200,1800;s=min(W*.82/crop.width,H*.82/crop.height);cc=crop.resize((max(1,round(crop.width*s)),max(1,round(crop.height*s))),Image.LANCZOS);cv=Image.new('RGB',(W,H),(255,255,255));cv.paste(cc,((W-cc.width)//2,(H-cc.height)//2));cv.save(out+'/trendyol.jpg',quality=92)
b='----'+uuid.uuid4().hex;parts=[]
def f(n,v):parts.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'%(b,n,v)).encode())
f('model',os.environ.get('IMG_MODEL') or 'gpt-image-2');P=PC if LOOK=='clear' else P0
f('prompt',P);f('size','1024x1024');f('quality',os.environ.get('QUALITY','high') if os.environ.get('QUALITY','high') in ('low','medium','high') else 'high')
parts.append(('--%s\r\nContent-Disposition: form-data; name="image"; filename="p.png"\r\nContent-Type: image/png\r\n\r\n'%b).encode()+open(out+'/in.png','rb').read()+b'\r\n')
req=urllib.request.Request('https://api.openai.com/v1/images/edits',data=b''.join(parts)+('--%s--\r\n'%b).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'multipart/form-data; boundary='+b})
try:r=json.load(urllib.request.urlopen(req,timeout=400))
except urllib.error.HTTPError as e:print('OPENAI_ERROR',e.code,e.read()[:300]);sys.exit(2)
open(out+'/gen.png','wb').write(base64.b64decode(r['data'][0]['b64_json']))
if LOOK=='clear':
  g=Image.open(out+'/gen.png').convert('RGB');a=np.asarray(g).astype(np.float32);t=np.clip((a.min(axis=2,keepdims=True)-240)/12,0,1);a=a+(255-a)*t*t*(3-2*t)
  d=(255-a.min(axis=2))>6;d=ndimage.binary_opening(d,iterations=2);ys,xs=np.where(d);H,W=d.shape;p=10
  crop=Image.fromarray(a.astype(np.uint8)).crop((max(0,xs.min()-p),max(0,ys.min()-p),min(W,xs.max()+p+1),min(H,ys.max()+p+1)))
  for name,size,fill in [('salla',1500,.75),('amazon',2000,.85)]:
    s=size*fill/max(crop.size);cc=crop.resize((max(1,round(crop.width*s)),max(1,round(crop.height*s))),Image.LANCZOS);cv=Image.new('RGB',(size,size),(255,255,255));cv.paste(cc,((size-cc.width)//2,(size-cc.height)//2));cv.save(out+'/'+name+'.jpg',quality=92)
  trendyol(crop);print('OK',json.dumps(r.get('usage',{})));sys.exit(0)
# --- studio finish: exact product cut-out (ISNet) + clean, smooth, neutral shadow on pure white ---
g=Image.open(out+'/gen.png').convert('RGB');a=np.asarray(g).astype(np.float32);H,W=a.shape[:2];k=max(H,W)/1024
ses=ort.InferenceSession(MODEL,providers=['CPUExecutionProvider']);x=(np.asarray(g.resize((1024,1024),Image.BILINEAR)).astype(np.float32)/255-0.5).transpose(2,0,1)[None]
y=ses.run(None,{ses.get_inputs()[0].name:x})[0][0,0];y=(y-y.min())/(y.max()-y.min()+1e-8)
mask=np.asarray(Image.fromarray((y*255).astype(np.uint8)).resize((W,H),Image.BILINEAR)).astype(np.float32)/255
M=np.clip((mask-0.06)/0.88,0,1);hard=M>0.5;ys,xs=np.where(hard);y1=ys.max()+1;oh=y1-ys.min();sz=max(oh,xs.max()-xs.min()+1)
# tight soft contact shadow from the product's own footprint (the generated cast shadow is discarded)
top=y1-max(4,int(oh*0.12));Mb=np.zeros_like(M);Mb[top:y1]=M[top:y1];Mb=ndimage.shift(Mb,(sz*0.006,0),order=1)
ds=0.70*ndimage.gaussian_filter(Mb,sz*0.010)+0.38*ndimage.gaussian_filter(Mb,sz*0.030)+0.15*ndimage.gaussian_filter(Mb,sz*0.07)
ds=np.clip(ds*np.clip((np.arange(H)[:,None]-(top+oh*0.02))/(oh*0.06+1),0,1),0,0.65)
ds=np.clip((ds-0.02)/0.98,0,0.65)
bg=255-ds[...,None]*np.array([150,148,145]);t=np.clip((a-247)/8,0,1);pr=a+(255-a)*t*t*(3-2*t);m=M[...,None]
a=np.clip(pr*m+bg*(1-m),0,255);ds=ds*150
# framing: product + visible shadow, never cut
keep=(M>0.3)|(ds>4);lab,n=ndimage.label(ndimage.binary_closing(keep,iterations=2));sizes=ndimage.sum(np.ones_like(lab),lab,range(1,n+1));keep=np.isin(lab,1+np.where(sizes>=sizes.max()*0.002)[0])
ys,xs=np.where(keep);p=6;crop=Image.fromarray(a.astype(np.uint8)).crop((max(0,xs.min()-p),max(0,ys.min()-p),min(W,xs.max()+p+1),min(H,ys.max()+p+1)))
for name,size,fill in [('salla',1500,.75),('amazon',2000,.85)]:
  s=size*fill/max(crop.size);cc=crop.resize((max(1,round(crop.width*s)),max(1,round(crop.height*s))),Image.LANCZOS);cv=Image.new('RGB',(size,size),(255,255,255));cv.paste(cc,((size-cc.width)//2,(size-cc.height)//2));cv.save(out+'/'+name+'.jpg',quality=92)
trendyol(crop)
print('OK',json.dumps(r.get('usage',{})))
