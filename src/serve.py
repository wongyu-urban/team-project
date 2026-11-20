"""Local-only viewer. Only output files are served; credentials/raw data are inaccessible."""
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit,unquote
import re,requests
from dotenv import dotenv_values
ROOT=Path(__file__).resolve().parents[1]
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT/'output'),**kw)
    def log_message(self,*a):pass
    def do_GET(self):
        path=urlsplit(self.path).path
        if '..' in unquote(path).split('/') or any(x.startswith('.') for x in unquote(path).split('/') if x):self.send_error(403);return
        tile=re.fullmatch(r'/tiles/(\d+)/(\d+)/(\d+)\.png',path)
        if tile:
            z,x,y=map(int,tile.groups())
            if not(7<=z<=18 and 0<=x<2**z and 0<=y<2**z):self.send_error(400);return
            key=dotenv_values(ROOT/'.env').get('VWORLD_API_KEY')
            if not key:self.send_error(503);return
            try:
                r=requests.get(f'https://api.vworld.kr/req/wmts/1.0.0/{key}/Base/{z}/{y}/{x}.png',headers={'Referer':'http://localhost:8000/'},timeout=15)
                if r.status_code!=200 or not r.headers.get('Content-Type','').startswith('image/'):self.send_error(502);return
                self.send_response(200);self.send_header('Content-Type','image/png');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(r.content)
            except Exception:self.send_error(502)
            return
        super().do_GET()
if __name__=='__main__':
    print('http://localhost:8000/report.html',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8000),Handler).serve_forever()
