"""Unofficial WFMU album discovery RSS generator."""
import argparse, hashlib, html, json, re, time, unicodedata
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlencode
from xml.etree import ElementTree as ET
import requests
from bs4 import BeautifulSoup

ARCHIVE='https://www.wfmu.org/recentarchives.php'
BINS='https://www.wfmu.org/Playlists/Bins/'
OLD=urljoin(BINS,'oldbin.html')
HEAVY='https://blogfiles.wfmu.org/BT/Airplay_Lists/'
# Public chart URLs independently located; discovery also follows available indexes.
SEEDS=[urljoin(HEAVY,'2025/'+x+'.html') for x in ['2025-07-14','2025-06-06','2025-04-07','2025-03-12']]+[urljoin(HEAVY,'2024/2024-12-30-2.html')]
UTC=timezone.utc
ATOM='http://www.w3.org/2005/Atom'; ET.register_namespace('atom',ATOM)
CONTENT='http://purl.org/rss/1.0/modules/content/'; ET.register_namespace('content',CONTENT)

def clean(s): return re.sub(r'\s+',' ',s or '').strip()
def norm(s): return ''.join(c for c in unicodedata.normalize('NFKC',s).casefold() if c.isalnum())
def key(a,b): return hashlib.sha256((norm(a)+'\0'+norm(b)).encode()).hexdigest()[:24]
def soup(s): return BeautifulSoup(s,'html.parser')
def text(e): return clean(e.get_text(' ',strip=True))
def date(s):
    m=re.search(r'([A-Z][a-z]+ \d{1,2}, \d{4})',s)
    if m:
        try: return datetime.strptime(m[1],'%B %d, %Y').replace(tzinfo=UTC).isoformat()
        except ValueError: pass
    return ''
def links(doc,base):
    return [(urljoin(base,a['href']),text(a)) for a in doc.select('a[href]') if not a['href'].startswith('#')]
def showlinks(doc):
    return list(dict.fromkeys('https://www.wfmu.org'+urlsplit(u).path for u,_ in links(doc,ARCHIVE) if re.fullmatch(r'/playlists/shows/\d+/?',urlsplit(u).path)))
def entry(artist,album,source,url,when='',**kw):
    return dict(artist=clean(artist),album=clean(album),source=source,url=url,date=when,**kw)
def parse_show(doc,url):
    title=text(doc.select_one('h1,h2') or doc.title or doc)
    when=date(title) or date(text(doc.title)) if doc.title else date(title)
    show=re.split(r':\s*Playlist from',title,flags=re.I)[0]
    out=[]
    for table in doc.find_all('table'):
        header=None
        for tr in table.find_all('tr'):
            if tr.find_parent('table') is not table: continue
            cells=tr.find_all(['td','th'],recursive=False)
            vals=[text(c) for c in cells]; low=[v.lower() for v in vals]
            if 'artist' in low and 'album' in low and ('track' in low or 'song' in low):
                header=low; continue
            if header is None or len(vals)<3: continue
            def get(name):
                return vals[header.index(name)] if name in header and header.index(name)<len(vals) else ''
            a,b,t=get('artist'),get('album'),get('track') or get('song')
            if not a or not b or norm(a) in {'artist','unknown','talk','micbreak','psa'} or norm(b) in {'unknown','na','album'}: continue
            # Hidden player labels sometimes duplicate the song name; prefer visible text.
            t=re.split(r'\s+"[^"\n]+"\s+by\s+"',t,maxsplit=1)[0]
            new=any(re.search(r'(?<!\*)\*(?!\*)',vals[i]) for i,h in enumerate(header) if h.startswith('new') and i<len(vals))
            art=''
            if 'images' in header and header.index('images')<len(cells):
                for img in cells[header.index('images')].select('img[src]'):
                    src=urljoin(url,img['src']); alt=clean(img.get('alt','')).lower()
                    if urlsplit(src).scheme in ('https','http') and (re.search(r'album|cover|artwork',alt) or re.search(r'album|cover|artwork',src,re.I)):
                        art=src; break
            out.append(entry(a,b,'playlist',url,when,show=show,track=t,label=get('label'),year=get('year'),new=new,art=art))
        if out: break
    return out

def split_line(s,slash=False):
    s=clean(s).lstrip('•* '); s=re.sub(r'^\d+[.)]\s+','',s)
    m=re.match(r'^(.{1,180}?)\s+(?:[-–—]|/)\s+(.{1,250}?)\s*\(([^()]{1,100})\)\s*$',s)
    if not m: return None
    if not slash and ' / ' in s and not re.search(r'\s[-–—]\s',s): return None
    return m[1],m[2].strip(' /'),m[3]
def parse_editorial(doc,url,source):
    out=[]; seen=set()
    # List items for airplay, outer list items for old bin, bold headings for reviews.
    tags=doc.find_all('li') if source!='new-bin' else doc.find_all(['b','strong','h2','h3','h4','li'])
    if source=='heavy-official':
        # Only chart region, not unrelated newsletter/event lists.
        raw=doc.get_text(' ',strip=True)
        if not re.search(r'heavy\s+airplay',raw,re.I): return []
        # Exclude list items before the chart heading or after the specials section.
        active=False; chart_tags=[]
        for node in doc.descendants:
            if isinstance(node,str):
                t=clean(node)
                if re.fullmatch(r'heavy\s+airplay',t,re.I): active=True
                elif re.match(r'Upcoming WFMU Specials',t,re.I): active=False
            elif getattr(node,'name',None)=='li' and active: chart_tags.append(node)
        if chart_tags: tags=chart_tags
    for el in tags:
        if el.name=='li':
            s=clean(' '.join(str(x) if isinstance(x,str) else text(x) for x in el.contents if getattr(x,'name',None) not in ('ol','ul')))
        else: s=text(el)
        m=split_line(s,slash=source=='new-bin')
        if not m and source=='old-bin':
            # Some old-bin entries omit a label.
            m2=re.fullmatch(r'(.{1,140}?)\s+[-–—]\s+(.{1,160})',s)
            if m2: m=(m2[1],m2[2],'')
        if not m: continue
        a,b,label=m; k=key(a,b)
        if k in seen: continue
        seen.add(k); out.append(entry(a,b,source,url,label=label))
    return out

class Fetcher:
    def __init__(self):
        self.s=requests.Session(); self.s.headers['User-Agent']='WFMURecordRadar/1.0 (unofficial personal RSS reader)'; self.last=0
    def get(self,url):
        time.sleep(max(0,0.65-(time.monotonic()-self.last)))
        try:
            r=self.s.get(url,timeout=18); r.raise_for_status(); return soup(r.text)
        finally: self.last=time.monotonic()

def run(state,now,extra):
    f=Fetcher(); warnings=[]; pages=state.setdefault('pages',{}); editorial=state.setdefault('editorial',{})
    def get(url):
        try: return f.get(url)
        except requests.RequestException as e: warnings.append(f'{url}: {type(e).__name__}'); return None
    index=get(ARCHIVE); cutoff=now-timedelta(days=7)
    if index:
        urls=showlinks(index)
        if not urls: warnings.append('No playlist URLs parsed from archive.')
        for url in urls:
            old=pages.get(url,{})
            # Recheck new or incomplete playlists; old completed shows only once daily for corrections.
            if old and old.get('date') and old['date'] < cutoff.isoformat(): continue
            if old and now-datetime.fromisoformat(old['checked']) < timedelta(hours=24 if old.get('rows') and old.get('date','')< (now-timedelta(days=1)).date().isoformat() else 2): continue
            d=get(url)
            if d is None: continue
            rows=parse_show(d,url)
            if rows:
                pages[url]={'checked':now.isoformat(),'date':rows[0]['date'] or now.isoformat(),'rows':rows}
            elif not old: pages[url]={'checked':now.isoformat(),'date':date(text(d.title)) if d.title else now.isoformat(),'rows':[]}
    for u,p in list(pages.items()):
        try: expired=datetime.fromisoformat(p['date'])<cutoff
        except (ValueError,KeyError): expired=False
        if expired:
            p['rows']=[]
            try:
                if datetime.fromisoformat(p['date']) < now-timedelta(days=30): del pages[u]
            except (ValueError,KeyError): pass
    last=state.get('editorial_checked','')
    if not last or now-datetime.fromisoformat(last)>timedelta(hours=24):
        chart_urls=set(SEEDS+extra); idx=get(HEAVY)
        if idx:
            for u,t in links(idx,HEAVY):
                if re.search(r'/Airplay_Lists/\d{4}/[^/]+\.html?$',u,re.I): chart_urls.add(u)
                elif re.fullmatch(r'20\d\d',t) and int(t)>=now.year-2 and u.rstrip('/')!=HEAVY.rstrip('/'):
                    sub=get(u)
                    if sub:
                        chart_urls.update(v for v,_ in links(sub,u) if re.search(r'/Airplay_Lists/\d{4}/[^/]+\.html?$',v,re.I))
        for url in sorted(chart_urls,reverse=True)[:12]:
            if url in editorial and editorial[url]: continue
            d=get(url)
            if d:
                rows=parse_editorial(d,url,'heavy-official')
                if rows: editorial[url]=rows
        d=get(OLD)
        if d:
            rows=parse_editorial(d,OLD,'old-bin')
            if rows: editorial[OLD]=rows
        idx=get(BINS)
        if idx:
            new=[u for u,t in links(idx,BINS) if re.search(r'New Bin,',t,re.I)]
            # Spread archive fetches across daily runs; skip successfully indexed issues.
            candidates=[u for u in new if u not in editorial]
            attempted=state.setdefault('bin_attempts',{})
            candidates.sort(key=lambda u:attempted.get(u,''))
            for u in candidates[:8]:
                attempted[u]=now.isoformat(); d=get(u)
                if d:
                    rows=parse_editorial(d,u,'new-bin')
                    if rows: editorial[u]=rows
                    else: warnings.append('No structured New Bin entries: '+u)
        state['editorial_checked']=now.isoformat()
    return warnings

def aggregate(state,now):
    releases={}
    def add(r):
        k=key(r['artist'],r['album']); x=releases.setdefault(k,dict(id=k,artist=r['artist'],album=r['album'],label='',year='',plays=0,tracks=set(),shows=set(),sources=set(),urls=set(),new=False,date='',editorial_urls=set()))
        x['sources'].add(r['source']); x['urls'].add(r['url'])
        for field in ['label','year','art']:
            if r.get(field) and not x.get(field): x[field]=r[field]
        if r['source']=='playlist':
            x['plays']+=1; x['tracks'].add(r.get('track','')); x['shows'].add(r.get('show','')); x['new'] |= r.get('new',False); x['date']=max(x['date'],r.get('date',''))
        else: x['editorial_urls'].add(r['url'])
    for p in state['pages'].values():
        for r in p['rows']: add(r)
    for rows in state['editorial'].values():
        for r in rows: add(r)
    first=state.setdefault('first_seen',{})
    for k,x in releases.items():
        x['first_seen']=first.setdefault(k,now.isoformat()); x['date']=x['date'] or x['first_seen']
    return list(releases.values())

def render(releases,state,out,base,now,warnings):
    out.mkdir(parents=True,exist_ok=True); (out/'albums').mkdir(exist_ok=True)
    editorial=lambda x: bool(x['sources']-{'playlist'})
    fav=lambda x: bool(x['sources'] & {'old-bin','new-bin'})
    official=lambda x: 'heavy-official' in x['sources']
    recent=sorted((x for x in releases if x['plays']),key=lambda x:x['date'],reverse=True)
    # Rotate archival recommendations every day, independently of current radio playback.
    day=now.date().isoformat()
    def rotation(items,n): return sorted(items,key=lambda x:hashlib.sha256((day+x['id']).encode()).hexdigest())[:n]
    old=rotation([x for x in releases if 'old-bin' in x['sources']],15)
    newbin=rotation([x for x in releases if 'new-bin' in x['sources']],15)
    chart=rotation([x for x in releases if official(x)],25)
    heavy=sorted((x for x in recent if x['plays']>=2),key=lambda x:(x['plays'],x['date']),reverse=True)
    def uniq(items): return list({x['id']:x for x in items}.values())
    feeds={'wfmu-all.xml':('WFMU Record Radar',uniq(chart+old+newbin+heavy[:25]+recent)), 'wfmu-new.xml':('WFMU — DJ-marked new releases',[x for x in recent if x['new']]),'wfmu-heavy.xml':('WFMU — official archival charts and recent repeat plays',uniq(chart+heavy)), 'wfmu-favorites.xml':('WFMU — New & Old Bin favorites',uniq(old+newbin))}
    def description(x):
        a,b=html.escape(x['artist']),html.escape(x['album']); search='https://music.apple.com/us/search?'+urlencode({'term':x['artist']+' '+x['album']})
        bits=[f'<p><strong>{a}</strong> — <em>{b}</em></p>']
        if x.get('art'): bits.append(f'<p><img src="{html.escape(x["art"],quote=True)}" alt="Album artwork" loading="lazy"></p>')
        if x['label'] or x['year']: bits.append('<p>'+html.escape(' · '.join(filter(None,[x['label'],x['year']])))+'</p>')
        if x['plays']: bits.append('<p>Recent WFMU playlist appearances: '+str(x['plays'])+' · '+html.escape('; '.join(sorted(x['shows']- {''})))+'</p>')
        if x['tracks']-{''}: bits.append('<p>Tracks played: '+html.escape('; '.join(sorted(x['tracks']-{''})))+'</p>')
        if official(x): bits.append('<p>Listed in WFMU’s official Heavily Played archive (not necessarily current).</p>')
        if fav(x): bits.append('<p>WFMU record-bin archival recommendation.</p>')
        bits.append(f'<p><a href="{html.escape(search,quote=True)}">Find {a} — {b} on Apple Music</a></p>')
        bits.extend(f'<p><a href="{html.escape(u,quote=True)}">Original WFMU source</a></p>' for u in sorted(x['urls'])[:12])
        return ''.join(bits)
    for filename,(title,items) in feeds.items():
        rss=ET.Element('rss',version='2.0'); ch=ET.SubElement(rss,'channel')
        def sub(parent,tag,value): ET.SubElement(parent,tag).text=str(value)
        sub(ch,'title',title); sub(ch,'link',base+'/'); sub(ch,'description','Unofficial album discovery from public WFMU playlists and editorial archives.'); sub(ch,'language','en-us'); sub(ch,'lastBuildDate',format_datetime(now)); ET.SubElement(ch,'{'+ATOM+'}link',href=base+'/'+filename,rel='self',type='application/rss+xml')
        # Master feed includes all unique records in the rolling window; no silent cap.
        for x in items:
            i=ET.SubElement(ch,'item'); title=x['artist']+' — '+x['album']; url=base+'/albums/'+x['id']+'.html'; desc=description(x)
            sub(i,'title',title); sub(i,'link',url); ET.SubElement(i,'guid',isPermaLink='true').text=url; sub(i,'pubDate',format_datetime(datetime.fromisoformat(x['first_seen']))); sub(i,'description',desc); sub(i,'{'+CONTENT+'}encoded',desc)
            for s in sorted(x['sources']): sub(i,'category',s)
            (out/'albums'/ (x['id']+'.html')).write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>'+html.escape(title)+'</title><h1>'+html.escape(title)+'</h1>'+desc+'<p><a href="../">Record Radar</a></p></html>',encoding='utf-8')
        ET.ElementTree(rss).write(out/filename,encoding='utf-8',xml_declaration=True)
    # Expose a status report and a feed directory.
    counts={k:len(v[1]) for k,v in feeds.items()}
    status={'updated':now.isoformat(),'playlists':sum(bool(p['rows']) for p in state['pages'].values()),'feed_items':counts,'editorial_records':len([x for x in releases if editorial(x)]),'warnings':warnings}
    (out/'status.json').write_text(json.dumps(status,indent=2),encoding='utf-8')
    index='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>WFMU Record Radar</title><style>body{max-width:740px;margin:40px auto;padding:0 20px;font:18px system-ui;line-height:1.6}a{color:inherit}button{padding:8px}</style><h1>WFMU Record Radar</h1><p>Unofficial music discovery from WFMU. Copy a feed URL into Manual Play.</p>'
    for k,(title,items) in feeds.items(): index+=f'<p><a href="{k}">{html.escape(title)}</a> ({len(items)}) <button onclick="navigator.clipboard.writeText(new URL(\'{k}\',location.href).href).then(()=>this.textContent=\'Copied\')">Copy RSS URL</button></p>'
    index+='<p>Official charts and bin favorites are archival. Repeat-play counts are calculated from recent public playlists.</p><p><a href="status.json">Update status and warnings</a></p><h2>Recent discoveries</h2><ul>'
    for x in feeds['wfmu-all.xml'][1][:100]: index+=f'<li><a href="albums/{x["id"]}.html">{html.escape(x["artist"]+" — "+x["album"])}</a></li>'
    (out/'index.html').write_text(index+'</ul></html>',encoding='utf-8')
    return status

def main():
    p=argparse.ArgumentParser(); p.add_argument('--base',required=True); p.add_argument('--state',default='.state/state.json'); p.add_argument('--out',default='public'); p.add_argument('--extra-charts',default='extra-charts.txt'); args=p.parse_args()
    path=Path(args.state); state=json.loads(path.read_text()) if path.exists() else {'pages':{},'editorial':{}}; now=datetime.now(UTC)
    extra=Path(args.extra_charts); urls=[l.strip() for l in extra.read_text().splitlines() if l.strip().startswith('https://')] if extra.exists() else []
    warnings=run(state,now,urls); releases=aggregate(state,now)
    if not releases: raise SystemExit('No release data retrieved; refusing to publish empty site. '+str(warnings[:5]))
    status=render(releases,state,Path(args.out),args.base.rstrip('/'),now,warnings); path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(state,ensure_ascii=False),encoding='utf-8'); print(json.dumps(status,indent=2))
if __name__=='__main__': main()
