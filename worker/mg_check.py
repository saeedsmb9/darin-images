# Measuring-guide coverage check for Darin Studio. Usage: python3 -I mg_check.py <mg_types.json> <products_dir> [words.json]
# Prints how many active products each guide type covers and lists the names that fall to the generic type (box).
import sys,json,glob,re,collections
types=json.load(open(sys.argv[1]));words=json.load(open(sys.argv[3])) if len(sys.argv)>3 else {}
keys={t['k'] for t in types};rx=[(t['k'],re.compile(t['re'])) for t in types if t.get('re')]
STAND=re.compile(r'^\s*(قاعد[ةه]|ترولي|عربي[ةه]|مغناطيس)(\s|$)')
prods=[]
for f in glob.glob(sys.argv[2].rstrip('/')+'/*.json'):
    try:d=json.load(open(f))
    except Exception:continue
    d=d.get('data',d)
    if d.get('deletedAt'):continue
    d['_id']=f.split('/')[-1][:-5];prods.append(d)
by={p.get('sku'):p for p in prods}
def detect(p):
    par=by.get(p.get('parentSku')) if p.get('parentSku') else None
    txt=' '.join(x for x in [p.get('name'),par and par.get('name'),p.get('category'),par and par.get('category')] if x)
    best='';bk=''
    for k,ws in (words or {}).items():
        if k not in keys:continue
        for w in ws or []:
            w=str(w).strip()
            if len(w)>1 and len(w)>len(best) and w in txt:best=w;bk=k
    if bk:return bk,txt
    if STAND.search(txt):return 'box',txt
    for k,r in rx:
        if r.search(txt):return k,txt
    return 'box',txt
cnt=collections.Counter();box=collections.defaultdict(list)
for p in prods:
    k,txt=detect(p);cnt[k]+=1
    if k=='box':box[(txt.split() or ['(بدون اسم)'])[0]].append({'id':p['_id'],'sku':p.get('sku'),'name':txt[:70],'photo':p.get('mainPhoto') or ''})
print(json.dumps({'active':len(prods),'counts':dict(cnt),'generic':{w:v for w,v in sorted(box.items(),key=lambda x:-len(x[1]))}},ensure_ascii=False,indent=1))
