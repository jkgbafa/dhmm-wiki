"""Collect public metadata only. Individual source failures are recorded."""
import concurrent.futures
import html
import json
import os
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent
SCAN = ROOT / 'scan'
SCAN.mkdir(exist_ok=True)
BUNDLED = ROOT.parent / 'tools' / 'yt-dlp'
YTDLP = os.environ.get('YT_DLP', str(BUNDLED) if BUNDLED.exists() else 'yt-dlp')

def fetch(url):
    return subprocess.check_output(['curl','-fsSL','--max-time','20','--retry','1',url], stderr=subprocess.DEVNULL).decode()

def save(name, value):
    (SCAN / name).write_text(json.dumps(value, ensure_ascii=False))

def sitemap(url):
    return [element.text for element in ET.fromstring(fetch(url)).iter() if element.tag.endswith('}loc')]

def structured(page):
    return [json.loads(payload) for payload in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]

def albums():
    jobs = []
    track_urls = []
    for host in ('dagpreaching.org','dagteaching.org','dagspeaking.org'):
        for url in sitemap(f'https://{host}/sitemap.xml'):
            parts = urlsplit(url).path.strip('/').split('/')
            if parts[0] != 'album': continue
            if len(parts) == 2: jobs.append(url)
            if len(parts) == 3: track_urls.append(url)
    save('sitemap-tracks.json',track_urls)
    def album(url):
        try:
            page=fetch(url)
            items=structured(page)
            tracks=[e for x in items if isinstance(x,dict) for e in x.get('episode',[])]
            if not tracks:
                tracks=[e for x in items if isinstance(x,dict) for e in x.get('track',[]) if isinstance(e,dict)]
            return {'url':url,'title':html.unescape(re.search(r'<title>(.*?)</title>',page,re.S)[1]).split(' | ')[0], 'tracks':tracks}
        except Exception as error:
            return {'url':url,'error':str(error)}
    with concurrent.futures.ThreadPoolExecutor(10) as pool:
        save('albums.json',list(pool.map(album,jobs)))

def channels():
    page=fetch('https://linktr.ee/DagHewardMillsVideos')
    urls=[]
    for href in re.findall(r'href="([^"]+)',page):
        parts=urlsplit(html.unescape(href))
        if parts.hostname not in {'www.youtube.com','odysee.com','rumble.com','www.bitchute.com'}: continue
        url=urlunsplit((parts.scheme,parts.netloc,parts.path.rstrip('/'),'',''))
        if url not in urls: urls.append(url)
    aliases = {
        'https://www.youtube.com/@DagHeward-MillsGTWC':'https://www.youtube.com/channel/UChldDpbRRb5tSvmS7S1oNMw',
        'https://www.youtube.com/@DhmmInternationalMinistry':'https://www.youtube.com/channel/UCYYQSrD0b_1jtYN649pJOUQ',
    }
    urls = [aliases.get(url,url) for url in urls]
    save('channel-directory.json',urls)
    def channel(url):
        dest=SCAN / ('channel-'+str(urls.index(url))+'.json')
        if dest.exists() and (previous:=json.loads(dest.read_text())).get('items') and previous.get('url')==url: return
        target=url+'/videos' if 'youtube.com' in url else url
        try:
            result=subprocess.run([YTDLP,'--flat-playlist','--dump-single-json','--socket-timeout','12','--extractor-retries','1',target],capture_output=True,text=True,timeout=70)
            data=json.loads(result.stdout)
            value={'url':url,'title':data.get('title'),'items':[{k:e[k] for k in ('id','title','url','webpage_url','duration','upload_date','release_timestamp') if k in e} for e in data.get('entries',[]) if e], 'error':result.stderr[-600:] if result.returncode else ''}
        except Exception as error:
            value={'url':url,'error':str(error)}
        dest.write_text(json.dumps(value,ensure_ascii=False))
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(channel,urls))

if __name__ == '__main__':
    import sys
    {'albums':albums,'channels':channels}[sys.argv[1]]()
