"""Index the First Love podcast archive beyond the RSS feed's item limit."""
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from html import unescape

from crawl import save

BASE = 'https://daghewardmillsfirstlove.podbean.com'
EPISODE = re.compile(r'<h3[^>]+e-title[^>]*><a href="(/e/[^"]+)"[^>]*>(.*?)</a></h3>.*?<span class="episode-date">(.*?)</span>', re.S)

def read_page(number):
    result = subprocess.run(['curl','-sSL','--max-time','15','-w','\n%{http_code}',f'{BASE}/page/{number}/'],capture_output=True,text=True)
    page, _, code = result.stdout.rpartition('\n')
    return {'page':number,'status':code,'episodes':[{'url':BASE+url,'title':unescape(re.sub(r'<[^>]+>','',title)).strip(),'published':date} for url,title,date in EPISODE.findall(page)]}

pages=[]
with ThreadPoolExecutor(8) as pool:
    for start in range(1,401,25):
        batch=list(pool.map(read_page,range(start,start+25)))
        pages.extend(batch)
        if all(page['status']=='404' for page in batch):
            break
save('podcast-archive.json',pages)
