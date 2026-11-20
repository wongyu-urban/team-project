"""Cached official downloads and small API probes. Never log credential URLs."""
from pathlib import Path
import json, time, hashlib, argparse
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'data/raw'
RAW.mkdir(parents=True,exist_ok=True)
KEYS=dotenv_values(ROOT/'.env')
S=requests.Session()
S.mount('https://', HTTPAdapter(max_retries=Retry(total=2,backoff_factor=1,status_forcelist=[429,500,502,503,504],allowed_methods=['GET','POST'])))
def safe(text):
    for value in KEYS.values():
        if value: text=text.replace(value,'[REDACTED]')
    return text
def get_file(name,url,**kwargs):
    p=RAW/name
    if p.exists(): return p
    try:
        r=S.request('POST' if 'data' in kwargs else 'GET',url,timeout=(15,180),**kwargs)
        r.raise_for_status()
        if name.endswith('.csv') and ('html' in r.headers.get('Content-Type','') or len(r.content)<1000):
            raise ValueError('Unexpected download format')
        p.write_bytes(r.content)
        meta={'name':name,'retrieved_at':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),'bytes':len(r.content),'sha256':hashlib.sha256(r.content).hexdigest(),'source':safe(url),'parameters':kwargs.get('data',{}),'http_status':r.status_code}
        p.with_suffix(p.suffix+'.meta.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf8')
        print(name, len(r.content),flush=True)
        return p
    except Exception as e:
        print(name,type(e).__name__,flush=True)
        return None
def probe(name,url,params=None,headers=None):
    p=RAW/(name+'.json')
    if p.exists(): return
    result={'checked_at':datetime.now(ZoneInfo('Asia/Seoul')).isoformat()}
    try:
        r=S.get(url,params=params,headers=headers,timeout=30)
        result.update(status=r.status_code,content_type=r.headers.get('Content-Type'))
        try:
            obj=json.loads(safe(r.text))
            result['response']=({'service_status':obj.get('response',{}).get('status'),'note':'VWorld geocoding result not persisted'} if name.startswith('vworld_') else obj)
        except ValueError: result['response']=safe(r.text[:1500]) if not r.headers.get('Content-Type','').startswith('image') else 'Image received'
    except Exception as e: result['error_type']=type(e).__name__
    p.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(name,result.get('status',result.get('error_type')),flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--all',action='store_true');args=ap.parse_args()
    get_file('api_spec.html','https://data.seoul.go.kr/dataList/openApiView.do?infId=OA-22189&srvType=A')
    for seq in ([8,7,6,5,4,3,1] if args.all else [8]):
        get_file(f'reports_{seq}.csv','https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?useCache=false',data={'infId':'OA-22189','seq':str(seq),'infSeq':'1','seqNo':''})
    if KEYS.get('SEOUL_API_KEY'):
        probe('parking_api_probe','https://openapi.seoul.go.kr:8088/'+KEYS['SEOUL_API_KEY']+'/json/GetParkInfo/1/2/')
        for svc in ['TbIllegalParking','GetParkInfo']:
            probe(svc+'_https_probe','https://openapi.seoul.go.kr/'+KEYS['SEOUL_API_KEY']+'/json/'+svc+'/1/2/')
        for date in ['20230101','20250101','20251231']:
            probe('reports_api_'+date,'http://openapi.seoul.go.kr:8088/sample/json/TbIllegalParking/1/2/'+date+'/')
        probe('reports_api_latest','http://openapi.seoul.go.kr:8088/sample/json/TbIllegalParking/1/2/')
        probe('parking_api_sample','http://openapi.seoul.go.kr:8088/sample/json/GetParkInfo/1/2/')
    if KEYS.get('VWORLD_API_KEY'):
        probe('vworld_geocoder_probe','https://api.vworld.kr/req/address',params={'service':'address','request':'getCoord','version':'2.0','crs':'EPSG:4326','address':'서울특별시 중구 세종대로 110','type':'ROAD','format':'json','key':KEYS['VWORLD_API_KEY']})
        probe('vworld_tile_local_probe','https://api.vworld.kr/req/wmts/1.0.0/'+KEYS['VWORLD_API_KEY']+'/Base/10/395/873.png',headers={'Referer':'http://localhost:8000/'})
