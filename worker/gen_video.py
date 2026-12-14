import sys,os,io,json,time,base64,subprocess,urllib.request,urllib.error,imageio_ffmpeg
from PIL import Image
# usage: gen_video.py <image> <prompt.txt> <endpoint> <duration> <out_dir>
# image-to-video on fal.ai (queue API). Key read from the file in $FALK, never printed.
# writes clip.mp4 (H.264, yuv420p, faststart, no audio), poster.jpg, f1.jpg f2.jpg f3.jpg (frames for review), meta.json
img,pf,ep,dur,out=sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4]),sys.argv[5];os.makedirs(out,exist_ok=True)
P=open(pf,encoding='utf-8').read().strip();key=open(os.environ['FALK']).read().strip()
im=Image.open(img).convert('RGB');s=1536/max(im.size)
if s<1:im=im.resize((round(im.width*s),round(im.height*s)),Image.LANCZOS)
b=io.BytesIO();im.save(b,'JPEG',quality=92);uri='data:image/jpeg;base64,'+base64.b64encode(b.getvalue()).decode()
H={'Authorization':'Key '+key,'Content-Type':'application/json'}
def req(url,body=None,method=None):
  r=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers=H,method=method or ('POST' if body is not None else 'GET'))
  return json.load(urllib.request.urlopen(r,timeout=120))
neg='blur, distortion, morphing, deformed product, extra objects, text, watermark, logo, low quality'
if 'veo' in ep:bodies=[{'prompt':P,'image_url':uri,'duration':'%ds'%max(4,min(8,dur)),'generate_audio':False,'resolution':'1080p'},{'prompt':P,'image_url':uri,'duration':'8s'}]
elif ep.startswith('kling/'):bodies=[{'prompt':P,'start_image_url':uri,'duration':dur,'resolution':'1080p'}]
else:bodies=[{'prompt':P,'image_url':uri,'duration':str(dur),'negative_prompt':neg,'cfg_scale':0.5},{'prompt':P,'start_image_url':uri,'duration':str(dur),'negative_prompt':neg},{'prompt':P,'image_url':uri,'duration':str(dur)}]
t0=time.time();v=os.environ.get('FAL_VIDEO_URL','')
sub=None;last=''
if v:bodies=[]
for bd in bodies:
  try:sub=req(os.environ.get('FAL_BASE','https://queue.fal.run')+'/'+ep,bd);break
  except urllib.error.HTTPError as e:
    last='%d %s'%(e.code,e.read().decode('utf8','ignore')[:300])
    if e.code in(401,403):print('FAL_AUTH',last);sys.exit(3)
    if e.code!=422:print('FAL_ERROR',last);sys.exit(2)
if not sub and not v:print('FAL_ERROR',last);sys.exit(2)
if not v:
 st_url=sub.get('status_url') or os.environ.get('FAL_BASE','https://queue.fal.run')+'/%s/requests/%s/status'%(ep,sub['request_id'])
 res_url=sub.get('response_url') or os.environ.get('FAL_BASE','https://queue.fal.run')+'/%s/requests/%s'%(ep,sub['request_id'])
 t0=time.time()
 while True:
   time.sleep(6)
   try:st=req(st_url)
   except urllib.error.HTTPError as e:
     if e.code>=500:continue
     print('FAL_ERROR',e.code,e.read()[:200]);sys.exit(2)
   s=st.get('status')
   if s=='COMPLETED':break
   if s not in('IN_QUEUE','IN_PROGRESS'):print('FAL_ERROR',json.dumps(st)[:300]);sys.exit(2)
   if time.time()-t0>1500:print('FAL_TIMEOUT');sys.exit(4)
 r=req(res_url);v=(r.get('video') or {}).get('url') or ((r.get('videos') or [{}])[0]).get('url')
 if not v:print('FAL_ERROR no video',json.dumps(r)[:300]);sys.exit(2)
raw=out+'/raw.mp4'
try:open(raw,'wb').write(urllib.request.urlopen(v,timeout=300).read())
except Exception as e:print('FAL_DL_BLOCKED',v);sys.exit(5)
ff=imageio_ffmpeg.get_ffmpeg_exe()
subprocess.run([ff,'-y','-loglevel','error','-i',raw,'-an','-c:v','libx264','-preset','medium','-crf','19','-pix_fmt','yuv420p','-movflags','+faststart',out+'/clip.mp4'],check=True)
p=subprocess.run([ff,'-i',out+'/clip.mp4'],capture_output=True,text=True)
import re
m=re.search(r'Duration: (\d+):(\d+):([\d.]+)',p.stderr);D=int(m.group(1))*3600+int(m.group(2))*60+float(m.group(3)) if m else float(dur)
m2=re.search(r', (\d{2,5})x(\d{2,5})',p.stderr);W,Hh=(int(m2.group(1)),int(m2.group(2))) if m2 else (0,0)
for i,f in enumerate([0.05,0.5,0.95]):subprocess.run([ff,'-y','-loglevel','error','-ss','%.2f'%(D*f),'-i',out+'/clip.mp4','-frames:v','1','-q:v','3',out+'/f%d.jpg'%(i+1)],check=True)
subprocess.run([ff,'-y','-loglevel','error','-ss','0.3','-i',out+'/clip.mp4','-frames:v','1','-q:v','2',out+'/poster.jpg'],check=True)
json.dump({'dur':round(D,2),'w':W,'h':Hh,'secs':round(time.time()-t0)},open(out+'/meta.json','w'));print('OK',round(D,2),W,Hh)
