"""Enumerate stream archives and retain the channel's existing upload listings."""
from concurrent.futures import ThreadPoolExecutor
import json
import subprocess

from crawl import SCAN, YTDLP

urls=json.loads((SCAN/'channel-directory.json').read_text())
def collect(job):
    index,url=job
    try:
        results=subprocess.run([YTDLP,'--flat-playlist','--dump-single-json','--socket-timeout','8','--extractor-retries','1',url+'/streams'],capture_output=True,text=True,timeout=75)
        data=json.loads(results.stdout) or {}
        entries=[{k:e[k] for k in ('id','title','url','webpage_url','duration','upload_date') if k in e} for e in data.get('entries',[]) if e]
    except (ValueError,TypeError,subprocess.TimeoutExpired):
        entries=[]
    path=SCAN/f'channel-{index}.json'
    if entries and path.exists():
        current=json.loads(path.read_text())
        previous={e['id']:e for e in current.get('items',[]) if e.get('id')}
        for entry in entries:
            if entry.get('id'): previous.setdefault(entry['id'],entry)
        current['items']=list(previous.values())
        current['title']=current.get('title') or data.get('title')
        current['streams']=len(entries)
        path.write_text(json.dumps(current,ensure_ascii=False))

with ThreadPoolExecutor(4) as pool:
    list(pool.map(collect,[(i,u) for i,u in enumerate(urls) if 'youtube.com' in u]))
