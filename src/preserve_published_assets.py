"""Restore same-origin linked assets from the existing publication before version 2 deploy."""
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit,unquote
import subprocess
R=Path(__file__).resolve().parents[1];S=R/'site';base='https://team-project-6a5.pages.dev/'
class Links(HTMLParser):
    def __init__(self):super().__init__();self.links=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        self.links.extend(a[k] for k in ('href','src') if k in a)
queue=[('',(R/'output/published_before_week2.html').read_text('utf8'))];seen=set()
while queue:
    parent,text=queue.pop();p=Links();p.feed(text)
    for ref in p.links:
        u=urlsplit(urljoin(base+parent,ref))
        if u.netloc!=urlsplit(base).netloc or not u.path.strip('/') or ref.startswith(('#','data:')):continue
        rel=unquote(u.path.lstrip('/'))
        if rel in seen:continue
        seen.add(rel);dest=S/rel
        if S.resolve() not in dest.resolve().parents:raise ValueError(rel)
        dest.parent.mkdir(parents=True,exist_ok=True)
        subprocess.run(['curl.exe','-L','--fail','--silent','--show-error',base+u.path.lstrip('/'),'-o',str(dest)],check=True)
        if dest.suffix=='.html':queue.append((rel,dest.read_text('utf8')))
print('Preserved published assets:',len(seen))
