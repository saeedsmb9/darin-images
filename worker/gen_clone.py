import sys,os,re,json,time,base64,subprocess,urllib.request,urllib.error,imageio_ffmpeg
# usage: gen_clone.py <recording> <out_dir> <preview_text.txt>
# Clones a real person's voice (with their consent) on MiniMax via fal, then speaks a preview with speech-2.8-hd
# (using the voice once also keeps it: unused cloned voices are deleted after 7 days). Key in $FALK, never printed.
# writes preview.mp4 (AAC) + report.json {voiceId, dur, model}
src,out,pf=sys.argv[1:4];os.makedirs(out,exist_ok=True);preview=open(pf,encoding='utf8').read().strip()[:300]
FALK=open(os.environ['FALK']).read().strip();FAL=os.environ.get('FAL_BASE','https://queue.fal.run');ff=imageio_ffmpeg.get_ffmpeg_exe()
H={'Authorization':'Key '+FALK,'Content-Type':'application/json'}
def jget(url,body=None,timeout=180):
  r=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers=H,method='POST' if body is not None else 'GET')
  return json.load(urllib.request.urlopen(r,timeout=timeout))
def fal(pairs):
  last=''
  for ep,b in pairs:
    try:sub=jget(FAL+'/'+ep,b);break
    except urllib.error.HTTPError as e:
      last='%d %s'%(e.code,e.read().decode('utf8','ignore')[:300])
      if e.code in(401,403):raise RuntimeError('FAL_AUTH '+last)
      if e.code!=422:raise RuntimeError('FAL_ERROR '+last)
  else:raise RuntimeError('FAL_ERROR '+last)
  st=sub.get('status_url') or FAL+'/%s/requests/%s/status'%(ep,sub['request_id']);rs=sub.get('response_url') or FAL+'/%s/requests/%s'%(ep,sub['request_id'])
  t0=time.time()
  while time.time()-t0<600:
    time.sleep(3)
    try:s=jget(st).get('status')
    except urllib.error.HTTPError as e:
      if e.code>=500:continue
      raise
    if s=='COMPLETED':return jget(rs)
    if s not in('IN_QUEUE','IN_PROGRESS'):raise RuntimeError('FAL_ERROR status '+str(s))
  raise RuntimeError('FAL_TIMEOUT')
def dur(p):
  m=re.search(r'Duration: (\d+):(\d+):([\d.]+)',subprocess.run([ff,'-i',p],capture_output=True,text=True).stderr)
  return int(m.group(1))*3600+int(m.group(2))*60+float(m.group(3)) if m else 0
# clean mono mp3, silence trimmed, max 120 s
mp3=out+'/sample.mp3'
subprocess.run([ff,'-y','-loglevel','error','-i',src,'-vn','-ac','1','-ar','44100','-af','silenceremove=start_periods=1:start_threshold=-45dB,highpass=f=70,loudnorm=I=-18:TP=-2','-t','120','-b:a','128k',mp3],check=True)
D=dur(mp3)
if D<10:print('CLONE_SHORT %.1f'%D);sys.exit(3)
uri='data:audio/mpeg;base64,'+base64.b64encode(open(mp3,'rb').read()).decode()
try:
  r=fal([('fal-ai/minimax/voice-clone',{'audio_url':uri,'noise_reduction':True,'need_volume_normalization':True,'text':preview,'model':'speech-02-hd'}),
         ('fal-ai/minimax/voice-clone',{'audio_url':uri,'text':preview})])
except Exception as e:print('CLONE_ERROR',str(e)[:200]);sys.exit(2)
vid=r.get('custom_voice_id') or ''
if not vid:print('CLONE_ERROR no voice id',json.dumps(r)[:200]);sys.exit(2)
url='';model='speech-2.8-hd'
try:
  t=fal([('fal-ai/minimax/speech-2.8-hd',{'prompt':preview,'voice_setting':{'voice_id':vid,'speed':1,'vol':1,'pitch':0},'language_boost':'Arabic','output_format':'url'}),
         ('fal-ai/minimax/speech-2.8-hd',{'prompt':preview,'voice_setting':{'voice_id':vid},'output_format':'url'})])
  a=t.get('audio') or {};url=a.get('url') if isinstance(a,dict) else a
except Exception as e:
  model='speech-02-hd';a=r.get('audio') or {};url=a.get('url') if isinstance(a,dict) else a;print('WARN 2.8 failed:',str(e)[:160])
if not url:print('CLONE_ERROR no preview');sys.exit(2)
open(out+'/p.mp3','wb').write(urllib.request.urlopen(url,timeout=180).read())
subprocess.run([ff,'-y','-loglevel','error','-f','lavfi','-i','color=c=0xEFE8D8:s=320x320:r=1','-i',out+'/p.mp3','-map','0:v','-map','1:a','-af','adelay=150|150,loudnorm=I=-14:TP=-1.5','-ar','48000','-c:v','libx264','-tune','stillimage','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-shortest','-movflags','+faststart',out+'/preview.mp4'],check=True)  # still frame: the asset store and share review need a video track
json.dump({'voiceId':vid,'dur':round(dur(out+'/preview.mp4'),2),'sampleSec':round(D,1),'model':model},open(out+'/report.json','w'))
print('OK',json.dumps({'dur':round(D,1),'model':model}))
