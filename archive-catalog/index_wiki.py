"""Index source IDs and titles in transcript Markdown, without exporting transcript bodies."""
import json
import re
import subprocess
import sys
from pathlib import Path

from crawl import save

wiki=Path(sys.argv[1])
records=[]
for root in ('Messages','FLOW'):
    for path in sorted((wiki/root).rglob('*.md')):
        sections=path.read_text(errors='replace').split('---',2)
        if len(sections)<3 or len(sections[2].strip())<250:
            continue
        fields=dict(re.findall(r'^([a-z_]+):\s*(.+)$',sections[1],re.M))
        metadata={key:value.strip('"') for key,value in fields.items() if key in {'title','url','channel','video_id','platform','year','source','match'}}
        if metadata.get('title'):
            records.append({**metadata,'path':str(path.relative_to(wiki))})
commit=subprocess.check_output(['git','-C',str(wiki),'rev-parse','HEAD'],text=True).strip()
save('wiki-index.json',{'commit':commit,'records':records})
