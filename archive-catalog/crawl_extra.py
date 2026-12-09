"""Collect public FLOW and Euaggelizo track listings."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import urljoin

from crawl import fetch, save

class FlowTracks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if values.get('data-track-url') and values.get('data-track-title'):
            self.items.append((values['data-track-url'], values['data-track-title']))
        if values.get('data-audio-src') and values.get('data-track-metadata'):
            self.items.append((values['data-audio-src'], json.loads(values['data-track-metadata'])['track_title']))

def collect(url):
    try:
        page = fetch(url)
        if 'dagflow.org' in url:
            parser = FlowTracks()
            parser.feed(page)
            return {'url':url,'tracks':[{'url':u,'name':t} for u,t in dict.fromkeys(parser.items)]}
        tracks=[]
        decoder=json.JSONDecoder()
        for value in re.findall(r'self.__next_f.push\((.*?)\)</script>',page):
            payload=json.loads(value)
            if len(payload)<2 or not isinstance(payload[1],str): continue
            for match in re.finditer(r'"sermons":(?=\[)',payload[1]):
                tracks.extend(decoder.raw_decode(payload[1][match.end():])[0])
        return {'url':url,'tracks':[{'id':t['id'],'url':t.get('url',url),'name':t['audioName']} for t in tracks if t.get('audioName')]}
    except Exception as error:
        return {'url':url,'error':str(error)}

flow='https://dagflow.org/'
crusades='https://daglibrary.com/collections/1067'
urls=[flow]
urls+=list(dict.fromkeys(re.findall(r'href="(https://dagflow.org/album/[^"]+)',fetch(flow))))
urls+=list(dict.fromkeys(urljoin(crusades,u) for u in re.findall(r'href="(/albums/[^"]+)',fetch(crusades))))
with ThreadPoolExecutor(5) as pool:
    save('extra-audio.json',list(pool.map(collect,urls)))
