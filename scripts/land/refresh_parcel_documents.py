#!/usr/bin/env python3
"""Refresh the cadastral documentary index from official project source URLs.
Exact parcel numbers are keys. Automatic findings are candidates, never title
certificates or a claim that the project investor was the seller.
"""
import argparse, concurrent.futures, datetime, hashlib, html.parser, json, pathlib, re, subprocess, tempfile, urllib.parse, urllib.request
REF=re.compile(r'(?<![\d.])\d{5}\.\d+\.\d+(?![\d.])')
PRIMARY=re.compile(r'(?:поземлен\s+имот|\bПИ)(?:\s*\(ПИ\))?\s*(?:с\s+)?(?:идентификатор\s*|№\s*)+',re.I)
RIGHTS=re.compile(r'нотариален\s+акт|покупко.?продажба|право\s+на\s+строеж|(?:общинска|държавна)\s+собственост|собственици\s+по\s+данни|собственост\s+на\s+възложителя',re.I)
HOSTS={'dker.bg','moew.government.bg','riosv.vracakarst.com','riosvbl.org','obspazardzhik.com','radomir.bg','radnevo.bg','straldzha.bg'}
def official(url):
    p=urllib.parse.urlsplit(url); host=(p.hostname or '').lower().removeprefix('www.')
    return p.scheme=='https' and not p.username and (host in HOSTS or host.endswith('.gov.bg'))
def canonical(url):return urllib.parse.urldefrag(url)[0]
class HTML(html.parser.HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.out=[];self.skip=0
    def handle_starttag(self,t,a):
        if t in ('script','style'):self.skip+=1
        if t in ('p','li','br','div','tr','h1','h2','h3'):self.out.append('\n')
    def handle_endtag(self,t):
        if t in ('script','style') and self.skip:self.skip-=1
        if t in ('p','li','div','tr'):self.out.append('\n')
    def handle_data(self,d):
        if not self.skip:self.out.append(d)
def extract(raw,path,ocr):
    if raw.startswith(b'%PDF'):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/'document.pdf';p.write_bytes(raw)
            text=subprocess.check_output(['pdftotext','-layout',str(p),'-'],timeout=50).decode('utf-8','replace')
            if len(text.strip())<150 and ocr:
                # Limited scan of the beginning; never claim whole-document coverage.
                subprocess.run(['pdftoppm','-f','1','-l','4','-r','170','-png',str(p),td+'/page'],check=True,timeout=60,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                pages=[subprocess.check_output(['tesseract',str(p),'stdout','-l','bul+eng'],timeout=45,stderr=subprocess.DEVNULL).decode('utf-8','replace') for p in sorted(pathlib.Path(td).glob('page-*.png'))]
                text='\f'.join(pages)
            return text.split('\f')
    parser=HTML();parser.feed(raw.decode('utf-8','replace'));return [''.join(parser.out)]
def findings(url,raw,refs,ocr=False):
    pages=extract(raw,url,ocr); normalized=' '.join(' '.join(p.split()) for p in pages)
    out={}
    for i,page in enumerate(pages):
        flat=' '.join(page.split())
        for m in PRIMARY.finditer(flat):
            match=REF.match(flat,m.end())
            if not match or match[0] not in refs:continue
            ref=match[0]
            # Do not let a subsequent property's ownership leak onto this property.
            nxt=PRIMARY.search(flat,match.end()); block=flat[match.end(): min(nxt.start() if nxt else len(flat),match.end()+900)]
            # Exclude overlapping references in neighbour lists by considering only
            # primary ID matches. Even with rights words, require review.
            relevant=bool(RIGHTS.search(block))
            if ref in out and (not relevant or out[ref]['rightsMention']):continue
            category=None
            cat=re.search(r'(публична|частна)\s+общинска\s+собственост',block,re.I)
            if cat:category='Възможна '+cat[0].lower()+'; за проверка.'
            summary=('В описанието на този ПИ има сведения за документи за собственост или вещни права. Изисква проверка.' if relevant else 'ПИ е посочен в официалния документ за проекта; собствеността не е установена.')
            if category:summary+=' '+category
            out[ref]={'id':'auto-'+hashlib.sha256((url+'|'+ref).encode()).hexdigest()[:20],'refs':[ref],'projects':[],'date':'','authority':urllib.parse.urlsplit(url).hostname,'title':'Официален документ · автоматично съвпадение','url':url+('#page='+str(i+1) if raw.startswith(b'%PDF') else ''),'summary':summary,'confidence':'candidate','scope':'parcel','rightsMention':relevant}
    return list(out.values())
def main():
    p=argparse.ArgumentParser();p.add_argument('--inventory',type=pathlib.Path,required=True);p.add_argument('--seed',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);p.add_argument('--limit',type=int,default=24);p.add_argument('--ocr',action='store_true');p.add_argument('--local',type=pathlib.Path);a=p.parse_args()
    seed=json.loads(a.seed.read_text())['events']; old=json.loads(a.output.read_text()) if a.output.exists() else {}
    inventory=json.loads(a.inventory.read_text()); jobs={}
    for f in inventory['features']:
        q=f['properties']
        if q.get('technology') not in ('solar','wind'):continue
        refs={str(x) for x in (q.get('parcels') or [])+[q.get('parcelRef',''),q.get('locationParcelRef','') if q.get('geometryQuality')=='cadastral-parcels' else ''] if REF.fullmatch(str(x))}
        if not refs:continue
        for url in set([q.get('source',''),*(q.get('sources') or [])]):
            if isinstance(url,str) and official(url):jobs.setdefault(canonical(url),set()).update(refs)
    # Include reviewed official documents as refreshable sources.
    for e in seed:
        if e['refs'] and official(e['url']):jobs.setdefault(canonical(e['url']),set()).update(e['refs'])
    state=old.get('sources',{}); data={e['id']:e for e in old.get('events',[]) if e.get('confidence')=='candidate'}
    today=datetime.datetime.now(datetime.timezone.utc).isoformat()
    ordered=sorted(jobs,key=lambda u:(state.get(u,{}).get('checkedAt',''),u))
    todo=ordered[:a.limit]
    def work(u):
        try:
            if a.local:
                file=a.local/pathlib.Path(urllib.parse.urlsplit(u).path).name
                if not file.exists():return u,None,'not in local fixture'
                raw=file.read_bytes()
            else:
                req=urllib.request.Request(u,headers={'User-Agent':'EnergoKarta/1.0 public-document-index'})
                with urllib.request.urlopen(req,timeout=25) as r:
                    if not official(r.geturl()):raise ValueError('redirect outside official hosts')
                    raw=r.read(30*1024*1024+1)
                if len(raw)>30*1024*1024:raise ValueError('document too large')
            digest=hashlib.sha256(raw).hexdigest(); signature=hashlib.sha256('|'.join(sorted(jobs[u])).encode()).hexdigest()
            if state.get(u,{}).get('sha256')==digest and state[u].get('refsHash')==signature:return u,('unchanged',digest,signature),None
            return u,(findings(u,raw,jobs[u],a.ocr),digest,signature),None
        except Exception as e:return u,None,str(e)[:160]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for u,result,error in ex.map(work,todo):
            if error=='not in local fixture':continue
            if error:state[u]={**state.get(u,{}),'checkedAt':today,'status':'retained' if state.get(u,{}).get('sha256') else 'unavailable','error':error};continue
            rows,digest,sig=result
            if rows!='unchanged' and not rows and any(canonical(v['url'])==u for v in data.values()):
                state[u]={**state.get(u,{}),'checkedAt':today,'status':'retained','error':'No matching text in refreshed document'};continue
            if rows!='unchanged':
                data={k:v for k,v in data.items() if canonical(v['url'])!=u}
                data.update({e['id']:e for e in rows})
            state[u]={'checkedAt':today,'status':'ok','sha256':digest,'refsHash':sig}
    # Reviewed entries supersede an automatic finding from the same document/PI.
    reviewed={(canonical(e['url']),r) for e in seed for r in e['refs']}
    events=seed+[e for e in data.values() if not any((canonical(e['url']),r) in reviewed for r in e['refs'])]
    result={'schema':'bgwf-parcel-document-index-v1','events':events,'sources':state,'coverage':{'reviewedEvents':len(seed),'automaticEvents':len(events)-len(seed),'parcels':len({r for e in events for r in e['refs']}),'sourceCandidates':len(jobs),'checkedSources':len(state)}}
    a.output.parent.mkdir(exist_ok=True,parents=True);a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(result['coverage'])
if __name__=='__main__':main()
