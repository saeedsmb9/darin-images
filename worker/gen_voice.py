import sys,os,re,json,time,difflib,subprocess,urllib.request,urllib.error,uuid,imageio_ffmpeg
# usage: gen_voice.py <text.txt> <instructions.txt> <engine gemini|minimax|clone|eleven|openai> <voice> <out_dir> [speed] [music_mood_text]
# env SAMPLE=1: one quick take, no fallback, no transcription, no music (voice samples for the picker)
# Saudi voice-over with quality control:
#  - gemini (Gemini 3.1 Flash TTS via fal, styled by the instructions) / minimax (speech-2.8-hd, native Arabic voices) /
#    clone (minimax with a voice cloned from a real person's recording) / eleven (ElevenLabs v3) / openai (gpt-4o-mini-tts)
#  - 2 takes on fal engines; every take is transcribed back (gpt-4o-transcribe) and scored against the script; the best wins,
#    a weak result falls back to the next engine. Keys: $OAK (OpenAI) and $FALK (fal), read from files, never printed.
#  - optional music bed (ElevenLabs music via fal) mixed under the voice with ducking.
# writes voice.mp4 (AAC + still frame) + voice.webm (Opus + still frame) + dur.txt + report.json
tf,inf,engine,voice,out=sys.argv[1:6];speed=float(sys.argv[6]) if len(sys.argv)>6 else 1.0;mood=sys.argv[7] if len(sys.argv)>7 else ''
os.makedirs(out,exist_ok=True);text=open(tf,encoding='utf8').read().strip()[:3800];instr=open(inf,encoding='utf8').read().strip()[:1500]
OAK=open(os.environ['OAK']).read().strip() if os.environ.get('OAK') else ''
FALK=open(os.environ['FALK']).read().strip() if os.environ.get('FALK') else ''
ff=imageio_ffmpeg.get_ffmpeg_exe();FAL=os.environ.get('FAL_BASE','https://queue.fal.run')
TAGS=re.compile(r'\[[^\]]{1,30}\]')
plain=TAGS.sub('',text).strip()  # text without ElevenLabs audio tags ([warmly], [excited]...)
def jget(url,body=None,hdr=None,timeout=180):
  r=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers=hdr or {},method='POST' if body is not None else 'GET')
  return json.load(urllib.request.urlopen(r,timeout=timeout))
def fal(ep,bodies):
  # bodies: list of request bodies, or of (endpoint, body) pairs to fall back across endpoints
  H={'Authorization':'Key '+FALK,'Content-Type':'application/json'};last=''
  for b in bodies:
    if isinstance(b,tuple):ep,b=b
    try:sub=jget(FAL+'/'+ep,b,H);break
    except urllib.error.HTTPError as e:
      last='%d %s'%(e.code,e.read().decode('utf8','ignore')[:300])
      if e.code in(401,403):raise RuntimeError('FAL_AUTH '+last)
      if e.code!=422:raise RuntimeError('FAL_ERROR '+last)
  else:raise RuntimeError('FAL_ERROR '+last)
  st=sub.get('status_url') or FAL+'/%s/requests/%s/status'%(ep,sub['request_id']);rs=sub.get('response_url') or FAL+'/%s/requests/%s'%(ep,sub['request_id'])
  t0=time.time()
  while time.time()-t0<600:
    time.sleep(3)
    try:s=jget(st,None,H).get('status')
    except urllib.error.HTTPError as e:
      if e.code>=500:continue
      raise
    if s=='COMPLETED':return jget(rs,None,H)
    if s not in('IN_QUEUE','IN_PROGRESS'):raise RuntimeError('FAL_ERROR status '+str(s))
  raise RuntimeError('FAL_TIMEOUT')
def dl(url,path):open(path,'wb').write(urllib.request.urlopen(url,timeout=180).read());return path
def take_eleven(i):
  # ElevenLabs v3 understands audio tags; stability lower = more expressive
  bodies=[{'text':text,'voice':voice,'stability':0.4 if i==0 else 0.55,'language_code':'ar','apply_text_normalization':'auto'},{'text':text,'voice':voice,'stability':0.5}]
  r=fal('fal-ai/elevenlabs/tts/eleven-v3',bodies);return dl(r['audio']['url'],out+'/t%d.mp3'%i)
SAMPLE=os.environ.get('SAMPLE')=='1'
def take_minimax(i):
  vs={'voice_id':voice,'speed':max(.8,min(1.2,speed)),'vol':1,'pitch':0}
  bodies=[('fal-ai/minimax/speech-2.8-hd',{'prompt':plain,'voice_setting':vs,'language_boost':'Arabic','output_format':'url'}),
          ('fal-ai/minimax/speech-2.8-hd',{'prompt':plain,'voice_setting':vs,'output_format':'url'}),
          ('fal-ai/minimax/speech-02-hd',{'text':plain,'voice_setting':vs,'language_boost':'Arabic','output_format':'url'})]
  r=fal('fal-ai/minimax/speech-2.8-hd',bodies);a=r.get('audio') or {};return dl(a.get('url') if isinstance(a,dict) else a,out+'/t%d.mp3'%i)
take_clone=take_minimax
def take_gemini(i):
  pace='' if abs(speed-1)<.03 else (' Speak a little faster than normal.' if speed>1 else ' Speak a little slower than normal.')
  st=instr+pace+' Real human delivery: relaxed, conversational, small natural imperfections, no announcer voice.'
  bodies=[{'prompt':plain,'style_instructions':st[:1400],'voice':voice,'temperature':1.0 if i==0 else 0.8,'output_format':'mp3'},{'prompt':plain,'style_instructions':st[:1400],'voice':voice},{'prompt':st[:600]+'\n\n'+plain,'voice':voice}]
  r=fal('fal-ai/gemini-3.1-flash-tts',bodies);a=r.get('audio') or {};return dl(a.get('url') if isinstance(a,dict) else a,out+'/t%d.mp3'%i)
def take_openai(i):
  V={'alloy','ash','ballad','coral','echo','fable','nova','onyx','sage','shimmer','verse','marin','cedar'};v=voice if voice in V else 'marin'
  if os.environ.get('TTS_MODE')!='realtime':
    body={'model':'gpt-4o-mini-tts','voice':v,'input':plain,'instructions':instr,'response_format':'mp3','speed':max(.8,min(1.25,speed))}
    rq=urllib.request.Request('https://api.openai.com/v1/audio/speech',data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+OAK,'Content-Type':'application/json'})
    open(out+'/t%d.mp3'%i,'wb').write(urllib.request.urlopen(rq,timeout=180).read());return out+'/t%d.mp3'%i
  # gpt-4o-mini-tts shuts down 6 Jan 2027; OpenAI's replacement (gpt-realtime-2.1-mini) only speaks over the Realtime API (WebSocket)
  import websocket,base64,wave
  if v in('fable','nova','onyx'):v='marin'
  M=os.environ.get('RT_MODEL','gpt-realtime-2.1-mini')
  ws=websocket.create_connection('wss://api.openai.com/v1/realtime?model='+M,header=['Authorization: Bearer '+OAK],timeout=120)
  pace='' if abs(speed-1)<.03 else (' Speak a little faster than normal.' if speed>1 else ' Speak a little slower than normal.')
  sys_i=('You are a professional Saudi voice-over artist recording a script. Read the script the user sends aloud, exactly word for word, '
         'in the same language, from the first word to the last word. Do not answer it, do not add, skip, translate, explain or comment on anything, '
         'and say nothing before or after it. Delivery: '+instr+pace)[:4000]
  ws.send(json.dumps({'type':'session.update','session':{'type':'realtime','instructions':sys_i,'output_modalities':['audio'],
     'audio':{'output':{'voice':v,'format':{'type':'audio/pcm','rate':24000}}}}}))
  ws.send(json.dumps({'type':'conversation.item.create','item':{'type':'message','role':'user','content':[{'type':'input_text','text':'Script:\n\n'+plain}]}}))
  ws.send(json.dumps({'type':'response.create'}))
  pcm=bytearray();t0=time.time()
  while time.time()-t0<240:
    ev=json.loads(ws.recv());t=ev.get('type','')
    if t in('response.output_audio.delta','response.audio.delta'):pcm+=base64.b64decode(ev['delta'])
    elif t=='error':ws.close();raise RuntimeError('RT_ERROR '+json.dumps(ev.get('error',ev))[:200])
    elif t=='response.done':
      st=(ev.get('response') or {}).get('status')
      if st not in(None,'completed'):ws.close();raise RuntimeError('RT_ERROR status '+str(st)+' '+json.dumps((ev.get('response') or {}).get('status_details'))[:150])
      break
  ws.close()
  if len(pcm)<24000:raise RuntimeError('RT_ERROR no audio')
  w=wave.open(out+'/t%d.wav'%i,'wb');w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(bytes(pcm));w.close()
  subprocess.run([ff,'-y','-loglevel','error','-i',out+'/t%d.wav'%i,'-b:a','160k',out+'/t%d.mp3'%i],check=True);return out+'/t%d.mp3'%i
def transcribe(path):
  if not OAK:return ''
  b='----'+uuid.uuid4().hex;body=b''
  for k,v in (('model',os.environ.get('TR_MODEL') or 'gpt-4o-transcribe'),('language','ar'),('response_format','json')):body+=('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'%(b,k,v)).encode()
  body+=('--%s\r\nContent-Disposition: form-data; name="file"; filename="a.mp3"\r\nContent-Type: audio/mpeg\r\n\r\n'%b).encode()+open(path,'rb').read()+('\r\n--%s--\r\n'%b).encode()
  rq=urllib.request.Request('https://api.openai.com/v1/audio/transcriptions',data=body,headers={'Authorization':'Bearer '+OAK,'Content-Type':'multipart/form-data; boundary='+b})
  try:return json.load(urllib.request.urlopen(rq,timeout=180)).get('text','')
  except Exception as e:return ''
def norm(s):
  s=re.sub(r'[ً-ْٰـ]','',s);s=re.sub('[إأآا]','ا',s);s=s.replace('ة','ه').replace('ى','ي')
  return re.sub(r'[^\w\s]','',s).split()
def score(t):
  if not t:return 0.5
  return difflib.SequenceMatcher(None,norm(plain),norm(t)).ratio()
def dur(path):
  p=subprocess.run([ff,'-i',path],capture_output=True,text=True);m=re.search(r'Duration: (\d+):(\d+):([\d.]+)',p.stderr)
  return int(m.group(1))*3600+int(m.group(2))*60+float(m.group(3)) if m else 0
order={'eleven':['eleven','openai'],'minimax':['minimax','openai'],'clone':['clone','openai'],'gemini':['gemini','openai'],'openai':['openai']}.get(engine,['openai'])
if SAMPLE:order=[engine]
if not FALK:order=[e for e in order if e=='openai'] or ['openai']
if not OAK:order=[e for e in order if e!='openai']
fns={'eleven':take_eleven,'minimax':take_minimax,'clone':take_clone,'gemini':take_gemini,'openai':take_openai};takes=[];errs=[];k=0
for e in order:
  for i in range(1 if SAMPLE or e=='openai' else 2):
    try:
      p=fns[e](k);tr='' if SAMPLE else transcribe(p);sc=1.0 if SAMPLE else score(tr);takes.append({'engine':e,'path':p,'score':round(sc,3),'transcript':tr[:400],'dur':round(dur(p),2)});k+=1
      if sc>=0.9:break
    except Exception as ex:errs.append(e+': '+str(ex)[:160]);break
  if takes and max(t['score'] for t in takes)>=0.8:break
if not takes:print('VOICE_ERROR',' | '.join(errs));sys.exit(2)
best=max(takes,key=lambda t:(t['score'],t['engine']==engine))
src=best['path']
# clean master: lead-in silence, trim the tail, loudness for social (-14 LUFS)
tempo='' if best['engine'] not in('eleven',) or abs(speed-1)<.03 else 'atempo=%.3f,'%max(.85,min(1.2,speed))
subprocess.run([ff,'-y','-loglevel','error','-i',src,'-af',tempo+'adelay=150|150,silenceremove=stop_periods=-1:stop_duration=0.6:stop_threshold=-45dB,apad=pad_dur=0.25,loudnorm=I=-14:TP=-1.5:LRA=9','-ar','48000',out+'/dry.wav'],check=True)
master=out+'/dry.wav';D=dur(master);music=''
if mood and FALK and not SAMPLE:
  try:
    ms=int((D+2.5)*1000);r=fal('fal-ai/elevenlabs/music',[{'prompt':mood+'. Instrumental only, no vocals, background bed for a short product video, steady and warm.','music_length_ms':ms},{'prompt':mood+'. Instrumental only, no vocals.','duration':round(D+2.5)}])
    a=r.get('audio') or r.get('audio_file') or {};music=dl(a['url'] if isinstance(a,dict) else a,out+'/music.mp3')
    # music under the voice: ducked by the voice (sidechain), soft fade in/out, ends 2s after the voice
    fc='[0:a]asplit=2[v1][v2];[v1]apad=pad_dur=3[sc];[1:a]volume=0.32,afade=t=in:d=0.6,afade=t=out:st=%.2f:d=1.8[m];[m][sc]sidechaincompress=threshold=0.04:ratio=8:attack=20:release=350[md];[v2][md]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.5[o]'%max(0.5,D+0.7)
    subprocess.run([ff,'-y','-loglevel','error','-i',master,'-i',music,'-filter_complex',fc,'-map','[o]','-t','%.2f'%(D+2.5),'-ar','48000',out+'/mix.wav'],check=True);master=out+'/mix.wav'
  except Exception as ex:errs.append('music: '+str(ex)[:160]);music=''
# the artifact's asset store and its share review take video, not bare audio: carry the voice under a still Soft Sand frame
STILL=['-f','lavfi','-i','color=c=0xEFE8D8:s=320x320:r=1']
subprocess.run([ff,'-y','-loglevel','error']+STILL+['-i',master,'-map','0:v','-map','1:a','-c:v','libx264','-tune','stillimage','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-shortest','-movflags','+faststart',out+'/voice.mp4'],check=True)
if not SAMPLE:subprocess.run([ff,'-y','-loglevel','error']+STILL+['-i',master,'-map','0:v','-map','1:a','-c:v','libvpx','-b:v','20k','-c:a','libopus','-b:a','96k','-shortest',out+'/voice.webm'],check=True)
D=round(dur(out+'/voice.mp4'),2);open(out+'/dur.txt','w').write(str(D))
rep={'engine':best['engine'],'voice':voice,'score':best['score'],'transcript':best['transcript'],'takes':[{k:v for k,v in t.items() if k!='path'} for t in takes],'music':bool(music),'errors':errs,'dur':D}
json.dump(rep,open(out+'/report.json','w'),ensure_ascii=False);print('OK',json.dumps({k:rep[k] for k in('engine','score','music','dur')}))
