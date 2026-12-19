import sys,os,io,json,base64,uuid,urllib.request
from PIL import Image
# usage: gen_shot.py <prompt.txt> <out.jpg> <WxH> <quality> <ref1> [ref2 ...]
# one photo-session shot: gpt-image-2 edits with the product photos (+ optional style/anchor image) as references.
# The product is redrawn from the references (natural integration); the worker reviews it against the real photo afterwards.
pf,out,size,Q=sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4];refs=sys.argv[5:]
P=open(pf,encoding='utf-8').read().strip()
if size not in('1024x1024','1024x1536','1536x1024'):size='1024x1536'
if Q not in('low','medium','high'):Q='medium'
key=open(os.environ['OAK']).read().strip()
def png(path):
  im=Image.open(path).convert('RGB');s=1536/max(im.size)
  if s<1:im=im.resize((round(im.width*s),round(im.height*s)),Image.LANCZOS)
  b=io.BytesIO();im.save(b,'PNG');return b.getvalue()
def call(fid):
  b='----'+uuid.uuid4().hex;parts=[]
  def f(n,v):parts.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'%(b,n,v)).encode())
  f('model',os.environ.get('IMG_MODEL') or 'gpt-image-2');f('prompt',P);f('size',size);f('quality',Q)
  if fid:f('input_fidelity','high')
  for i,r in enumerate(refs[:6]):parts.append(('--%s\r\nContent-Disposition: form-data; name="image[]"; filename="ref%d.png"\r\nContent-Type: image/png\r\n\r\n'%(b,i)).encode()+png(r)+b'\r\n')
  rq=urllib.request.Request('https://api.openai.com/v1/images/edits',data=b''.join(parts)+('--%s--\r\n'%b).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'multipart/form-data; boundary='+b})
  return json.load(urllib.request.urlopen(rq,timeout=500))
try:r=call(True)
except urllib.error.HTTPError as e:
  msg=e.read().decode('utf8','ignore')[:400]
  if e.code==400 and 'fidelity' in msg.lower():r=call(False)
  else:print('OPENAI_ERROR',e.code,msg);sys.exit(2)
g=Image.open(io.BytesIO(base64.b64decode(r['data'][0]['b64_json']))).convert('RGB')
g.save(out,quality=93);print('OK',g.size[0],g.size[1],json.dumps(r.get('usage',{})))
