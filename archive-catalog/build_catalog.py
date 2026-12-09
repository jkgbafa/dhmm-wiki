"""Reconcile indexed public listings against Field filenames and wiki source IDs."""
import csv
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timezone
from difflib import SequenceMatcher
from html import unescape
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parent
SCAN = ROOT / 'scan'
DIST = ROOT / 'dashboard' / 'dist'
AUDIO = set('mp3 m4a wav aiff aif flac aac ogg opus wma m4b amr au ape ac3 mp2 mka caf aifc oga alac ra spx dsf dff wv tta voc'.split())
VIDEO = set('mp4 mkv mov avi m4v webm mpg mpeg vob wmv mts m2ts ts 3gp flv ogv asf rm rmvb dv'.split())
COLLECTIONS = ('Machaneh','Bosko','Euaggelizo','Poimano','Qara','Audiobooks')

def read(name, default):
    path = SCAN / name
    return json.loads(path.read_text()) if path.exists() else default

def normalized(text):
    text = ''.join(c for c in unicodedata.normalize('NFKD',unescape(text).lower()) if not unicodedata.combining(c))
    return ' '.join(re.findall(r'[a-z0-9]+',text))

def title_key(text):
    text = re.split(r'\s+\|\s+|\s+[-–]\s+dag heward.mills',text,maxsplit=1,flags=re.I)[0]
    text = re.sub(r'^\s*(?:(?:SC|C|SS|TS|FL|INT|GTWC|CON|HJC|HJMC|CS)[ ._-]*\d{1,4}(?:[.]\d{1,4})?)[ ._–-]+','',text,flags=re.I)
    text = re.sub(r'\s*[-–]\s*\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\s*$','',text)
    text = re.sub(r'^\s*(?:(?:19|20)\d\d[./-]\d\d[./-]\d\d[a-z]*|\d\d[./-]\d\d[./-]\d{2,4}|\d{1,2}[ ._-]+\d{1,2})(?:\W+|$)','',text)
    text = re.sub(r'^\s*\d{1,2}[ ._-]+','',text)
    text = re.sub(r'\s*\(day\s+\d+\s+track\s+\d+\)\s*$','',text,flags=re.I)
    return normalized(text)

def year_set(text):
    return set(re.findall(r'(?<!\d)(?:19[6-9]\d|20[0-2]\d)(?!\d)',text))

def collection_for(value):
    aliases = (
        ('Qara',r'\bqara\b|flow prayer'),
        ('Audiobooks',r'\baudiobooks?\b'),
        ('Bosko',r'\bbosko\b|\bgtwc\b|\bconferences?\b|give thyself wholly|iron sharpeneth iron'),
        ('Euaggelizo',r'euaggelizo|crusades?|healing jesus campaigns?'),
        ('Machaneh',r'\bmachaneh\b|\bcamps?\b|daghewardmillscamps'),
        ('Poimano',r'\bpoimano\b|sunday (sermons?|services?)|church services|tuesday services|international ministry|nations channel|the nations|flow church|first love experience'),
    )
    text = normalized(value)
    return next((name for name,pattern in aliases if re.search(pattern,text)), 'Unclassified')

def field_inventory():
    indexes = {'Audio':defaultdict(list),'Video':defaultdict(list)}
    result = []
    path_snapshot=SCAN/'field.paths'
    if path_snapshot.exists():
        raw=path_snapshot.read_bytes().split(b'\0')
    else:
        with (DIST/'field-inventory.csv').open(encoding='utf-8-sig',newline='') as file:
            raw=[entry['path'].encode() for entry in csv.DictReader(file)]+[b'']
    assert raw[-1] == b'' and len(raw) > 1000, 'Field scan is empty or interrupted'
    for value in raw[:-1]:
        path = PurePosixPath(value.decode(errors='replace'))
        if any(part.startswith('.') or part in {'$RECYCLE.BIN','RECYCLER.BIN','System Volume Information'} for part in path.parts): continue
        ext = path.suffix[1:].lower()
        kind = 'Audio' if ext in AUDIO else 'Video' if ext in VIDEO else ''
        if not kind: continue
        collection = collection_for(' '.join(path.parts[:-1]))
        key = title_key(path.stem)
        record = {'path':str(path),'kind':kind,'collection':collection,'title':path.stem}
        result.append(record)
        if key: indexes[kind][key].append(record)
    return indexes,result

def track_sources():
    records={}
    def add(kind,title,url,source,collection='Unclassified',event='',details='',identity='',video_id=''):
        if not title or not url: return
        key = (kind,identity or url)
        if key in records:
            old=records[key]
            if source not in old['sources']: old['sources'].append(source)
            if event and event not in old['events']: old['events'].append(event)
            return
        records[key]={'kind':kind,'title':title,'url':url,'source':source,'sources':[source],'collection':collection,'event':event,'events':[event] if event else [],'details':details,'videoId':video_id}
    counts=[]
    preaching_html=(SCAN/'dagpreaching.org.html').read_text()
    preaching_types={m[2]:unescape(m[1]) for m in re.finditer(r'font-semibold" style="background-color:[^"]+">([^<]+)</span><a[^>]+href="(/album/[^"]+)">Theme:',preaching_html)}
    listed=read('sitemap-tracks.json',[])
    albums=read('albums.json',[])
    handled=set()
    for album in albums:
        if not album.get('tracks'): continue
        host=urlsplit(album['url']).hostname
        label={'dagteaching.org':'Dag Teaching','dagpreaching.org':'Dag Preaching','dagspeaking.org':'Dag Speaking'}[host]
        event=album.get('title','')
        collection={'dagteaching.org':'Poimano','dagspeaking.org':'Audiobooks'}.get(host)
        if not collection:
            category=preaching_types.get(urlsplit(album['url']).path,'')
            collection='Machaneh' if 'camp' in category.lower() else 'Bosko' if category else 'Unclassified'
        for track in album['tracks']:
            link=track.get('url') or track.get('@id')
            media=track.get('associatedMedia',{})
            if not isinstance(media,dict): media={}
            if link:
                handled.add(link.rstrip('/'))
                add('Audio',track.get('name'),link,label,collection,event,identity=media.get('contentUrl',''))
    for url in listed:
        if url.rstrip('/') in handled: continue
        host = urlsplit(url).hostname
        event_slug, title_slug = urlsplit(url).path.strip('/').split('/')[-2:]
        label,collection={'dagteaching.org':('Dag Teaching','Poimano'),'dagpreaching.org':('Dag Preaching','Unclassified'),'dagspeaking.org':('Dag Speaking','Audiobooks')}[host]
        if host=='dagpreaching.org':
            category=preaching_types.get('/album/'+event_slug,'')
            collection='Machaneh' if 'camp' in category.lower() else 'Bosko' if category else collection
        add('Audio',title_slug.replace('-',' ').title(),url,label,collection,event_slug.replace('-',' ').title(),details='Sitemap title')
    for album in read('extra-audio.json',[]):
        flow='dagflow.org' in album['url']
        for t in album.get('tracks',[]):
            add('Audio',t['name'],t['url'],'Dag Flow' if flow else 'Dag Library','Qara' if flow else 'Euaggelizo',details=album['url'],identity=str(t.get('id','')))
    podcast=SCAN/'podcast.xml'
    if podcast.exists():
        for item in ET.parse(podcast).findall('./channel/item'):
            title=item.findtext('title','')
            description=normalized(item.findtext('description',''))
            col=collection_for(title)
            if 'flow supernatural' in normalized(title) and 'prayer' in description: col='Qara'
            if re.search(r'day \d+ track \d+',title,re.I) and re.search(r'philippines|camp meeting',description):
                col='Machaneh'
            event='It Will Not Be Good for Us to Go to Heaven by Ourselves · Las Piñas, Philippines · 4 Dec 2026' if 'las pinas philippines 4 december 2026' in description else ''
            add('Audio',title,item.findtext('link'),'First Love podcast',col,event,details='Published '+item.findtext('pubDate',''))
    for page in read('podcast-archive.json',[]):
        for entry in page['episodes']:
            title=entry['title']
            add('Audio',title,entry['url'],'First Love podcast',collection_for(title),details='Published '+entry['published'])
    for i,channel_url in enumerate(read('channel-directory.json',[])):
        channel=read(f'channel-{i}.json',{})
        name=channel.get('title') or channel_url.split('/')[-1]
        host=urlsplit(channel_url).hostname
        collection=collection_for(name)
        if re.search('internationalministry',channel_url,re.I): collection='Poimano'
        if 'FlowChurchServices:6' in channel_url: collection='Qara'
        if 'daghewardmillsflowchurchservices:f' in channel_url: collection='Poimano'
        for item in channel.get('items',[]):
            identifier=item.get('id','')
            if host=='www.youtube.com':
                link='https://www.youtube.com/watch?v='+identifier
            else:
                link=item.get('webpage_url') or item.get('url') or ''
                if not link.startswith('https://'): continue
            event='It Will Not Be Good for Us to Go to Heaven by Ourselves · Las Piñas, Philippines · 4 Dec 2026' if 'las pinas philippines' in normalized(item.get('title','')) and '2026' in item.get('title','') else ''
            add('Video',item.get('title'),link,name,collection,event,details='Published '+item['upload_date'] if re.fullmatch(r'\d{8}',item.get('upload_date') or '') else '',video_id=identifier)
        counts.append({'title':name,'url':channel_url,'count':len(channel.get('items',[])),'status':'Indexed listing' if channel.get('items') else 'Pending or unavailable'})
    known_urls=[('Dag Preaching','https://dagpreaching.org/'),('Dag Teaching','https://dagteaching.org/'),('Dag Speaking','https://dagspeaking.org/'),('Dag Flow','https://dagflow.org/'),('Dag Library','https://daglibrary.com/collections/1067'),('First Love podcast','https://daghewardmillsfirstlove.podbean.com/')]
    for label,url in known_urls:
        counts.append({'title':label,'url':url,'count':sum(label in row['sources'] for row in records.values()),'status':'Indexed listing'})
    wiki_count=0
    known_ids={r['videoId'] for r in records.values() if r['videoId']}
    for item in read('wiki-index.json',{'records':[]})['records']:
        identifier=item.get('video_id','')
        url=item.get('url','')
        if not identifier or identifier in known_ids or not url.startswith('https://'): continue
        name=item.get('channel','')
        title=item['title']
        category=collection_for(name+' '+title)
        if 'tuesdayservices' in name.lower(): category='Poimano'
        add('Video',title,url,'Wiki source metadata',category,details=name,video_id=identifier)
        known_ids.add(identifier)
        wiki_count+=1
    counts.append({'title':'DHMM Wiki · additional video references','url':'https://github.com/jkgbafa/dhmm-wiki','count':wiki_count,'status':'Wiki references, availability unchecked'})
    return list(records.values()),counts

def make():
    indexes,files=field_inventory()
    refs,sources=track_sources()
    wiki=read('wiki-index.json',{'records':[]})
    wiki_ids={}
    wiki_titles=defaultdict(list)
    for entry in wiki['records']:
        if entry.get('video_id'): wiki_ids[entry['video_id']]=entry
        wiki_titles[title_key(entry['title'])].append(entry)
    overrides={}
    if (ROOT/'verified-matches.csv').exists():
        with (ROOT/'verified-matches.csv').open() as f:
            overrides={(r['URL'],r['Medium']):r for r in csv.DictReader(f)}
    tokens={'Audio':defaultdict(set),'Video':defaultdict(set)}
    for kind, lookup in indexes.items():
        for key in lookup:
            for word in set(key.split()):
                if len(word)>=4: tokens[kind][word].add(key)
    for row in refs:
        key=title_key(row['title'])
        candidates=indexes[row['kind']].get(key,[]) if key else []
        original_years=year_set(row['title']+' '+row['event'])
        exact = bool(candidates)
        if not candidates and len(key.split())>=4:
            pool=tokens[row['kind']]
            words=[word for word in set(key.split()) if len(word)>=4 and word in pool]
            if words:
                anchor=min(words,key=lambda word:len(pool[word]))
                similar=[(SequenceMatcher(None,key,other).ratio(),other) for other in pool[anchor]]
                for score,other in sorted(similar,reverse=True)[:3]:
                    if score>=0.87:
                        candidates.extend(c for c in indexes[row['kind']][other] if not original_years or not year_set(c['path']) or original_years & year_set(c['path']))
        dated=[c for c in candidates if original_years & year_set(c['path'])]
        row['status']='Review' if candidates else 'No match'
        row['matchBasis']='Exact normalized title' if exact else 'Similar title; verify event and session' if candidates else 'No title candidate found in Field scan'
        if exact and len(dated)==1 and len(key.split())>=4:
            row['status']='Have'
            row['matchBasis']='Distinctive title and matching year'
        override=overrides.get((row['url'],row['kind']))
        if override and override['Status'] in {'Have','Missing','Review'}:
            row['status']=override['Status']
            row['matchBasis']=override['Evidence']
        if row['event'].startswith('It Will Not Be Good for Us to Go to Heaven by Ourselves · Las Piñas') and row['status']=='No match':
            row['status']='Missing'
            row['matchBasis']='Archive owner reported audio and video absent for this camp; the scan found no title candidate'
        row['candidates']=[c['path'] for c in (dated or candidates)[:6]]
        entry=wiki_ids.get(row['videoId']) if row['videoId'] else None
        row['transcript']='Have' if entry else 'Review' if wiki_titles.get(key) else 'No match'
        row['wiki']='https://github.com/jkgbafa/dhmm-wiki/blob/'+wiki.get('commit','main')+'/'+quote(entry['path']) if entry else ''
    events={}
    for row in refs:
        if row['collection'] not in {'Machaneh','Bosko'}: continue
        for label in row['events']:
            group=events.setdefault((row['collection'],label),{'collection':row['collection'],'title':label,'audio':0,'video':0,'matched':0,'review':0,'missing':0,'unmatched':0})
            group[row['kind'].lower()]+=1
            group[{'Have':'matched','Review':'review','Missing':'missing','No match':'unmatched'}[row['status']]]+=1
    public_counts={kind:Counter(row['status'] for row in refs if row['kind']==kind) for kind in ('Audio','Video')}
    field_counts=Counter(item['kind'] for item in files)
    data={'updated':datetime.now(timezone.utc).isoformat(timespec='minutes'),'rows':refs,'events':list(events.values()),'fieldCounts':field_counts,'fieldCollections':{c:dict(Counter(f['kind'] for f in files if f['collection']==c)) for c in (*COLLECTIONS,'Unclassified')},'counts':public_counts,'sources':sources,'wikiCount':len(wiki['records']),'wikiCommit':wiki.get('commit'),'scanErrors':(SCAN/'field-errors.log').read_text() if (SCAN/'field-errors.log').exists() else ''}
    DIST.mkdir(exist_ok=True,parents=True)
    (DIST/'catalog.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
    with (ROOT/'field-media-inventory.csv').open('w',newline='',encoding='utf-8-sig') as file:
        writer=csv.DictWriter(file,fieldnames=['path','kind','collection','title'])
        writer.writeheader()
        writer.writerows(files)
    print(json.dumps({'field':field_counts,'sourceCoverage':public_counts,'wiki':len(wiki['records']),'rows':len(refs),'sources':len(sources),'date':data['updated']}))

if __name__=='__main__':
    make()
