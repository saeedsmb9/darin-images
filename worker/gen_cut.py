import sys,os,io,json,time,base64,urllib.request,urllib.error
from PIL import Image
# usage: gen_cut.py <src.jpg> <out_dir> "<model 1>|<model 2>|..."
# BiRefNet v2 on fal (background removal that keeps partial transparency, for clear/glass products).
# Key: $FALK (file path), never printed. Writes cut_<n>.png (RGBA) + mask_<n>.png + cut.json
src,out,models=sys.argv[1],sys.argv[2],sys.argv[3].split('|');os.makedirs(out,exist_ok=True)
FALK=open(os.environ['FALK']).read().strip();FAL='https://queue.fal.run';EP='fal-ai/birefnet/v2'
im=Image.open(src).convert('RGB');s=2048/max(im.size)
if s<1:im=im.resize((round(im.width*s),round(im.height*s)),Image.LANCZOS)
b=io.BytesIO();im.save(b,'JPEG',quality=95);uri='data:image/jpeg;base64,'+base64.b64encode(b.getvalue()).decode()
H={'Authorization':'Key '+FALK,'Content-Type':'application/json'}
def jget(url,body=None):
  r=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers=H,method='POST' if body is not None else 'GET')
  return json.load(urllib.request.urlopen(r,timeout=180))
res=[]
for n,m in enumerate(models):
  body={'image_url':uri,'model':m,'operating_resolution':'2304x2304' if m=='General Use (Dynamic)' else '2048x2048','output_format':'png','refine_foreground':True,'output_mask':True}
  try:
    sub=jget(FAL+'/'+EP,body);st=sub.get('status_url');rs=sub.get('response_url');t0=time.time();r=None
    while time.time()-t0<300:
      time.sleep(3);s_=jget(st).get('status')
      if s_=='COMPLETED':r=jget(rs);break
      if s_ not in('IN_QUEUE','IN_PROGRESS'):raise RuntimeError('status '+str(s_))
    if r is None:raise RuntimeError('timeout')
    open(out+'/cut_%d.png'%n,'wb').write(urllib.request.urlopen(r['image']['url'],timeout=180).read())
    if r.get('mask_image'):open(out+'/mask_%d.png'%n,'wb').write(urllib.request.urlopen(r['mask_image']['url'],timeout=180).read())
    res.append({'n':n,'model':m,'ok':True})
  except urllib.error.HTTPError as e:res.append({'n':n,'model':m,'ok':False,'error':('%d %s'%(e.code,e.read().decode('utf8','ignore')))[:200]})
  except Exception as e:res.append({'n':n,'model':m,'ok':False,'error':str(e)[:200]})
json.dump(res,open(out+'/cut.json','w'),ensure_ascii=False);print('CUT',json.dumps(res,ensure_ascii=False))
