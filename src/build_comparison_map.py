from pathlib import Path
import json
import pandas as pd
from profile_yeoksam_hotspots import embedded_geojson

def build():
    root=Path(__file__).resolve().parents[1]; out=root/'output/hotspot_candidates/control_comparison'
    candidates=pd.read_csv(root/'output/hotspot_candidates/candidate_points_30m.csv')
    controls=pd.read_csv(out/'selected_controls.csv')
    profiles=pd.read_csv(out/'comparison_profiles.csv')
    source=(root/'output/yeoksam_points.html').read_text('utf8')
    points=[]
    for group,frame in [('후보',candidates),('비후보',controls)]:
        for r in frame.itertuples():
            sid=r.cluster_id if group=='후보' else r.id
            p=profiles[(profiles.id==sid)&(profiles.radius==100)].iloc[0]
            points.append(dict(group=group,id=sid,label=f'H{int(r.rank):02d}' if group=='후보' else sid,lat=r.lat,lon=r.lon,reports100=int(p.reports),cover=round(p.building_cover,1),bus=round(p.nearest_bus,1)))
    payload=json.dumps(dict(points=points,boundaries=embedded_geojson(source,'boundaryGeometries'),roads=embedded_geojson(source,'roadData')),ensure_ascii=False).replace('</','<\\/')
    text='''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>신고 핫스팟 후보·비후보 위치</title><link rel="stylesheet" href="../../yeoksam_map_assets/leaflet.css"><style>body{margin:0;color:#111;font:15px/1.5 'Malgun Gothic',sans-serif}header{padding:10px 14px}h1{font-size:18px;margin:0 0 4px}p{margin:3px 0}#map{height:calc(100vh - 105px);min-height:360px}.pin{display:flex;align-items:center;justify-content:center;color:white;font:bold 11px sans-serif;border:2px solid white;box-shadow:0 1px 3px #555;width:29px;height:29px;box-sizing:border-box}.hot{background:#c44a08;border-radius:50%}.control{background:#0369a1;border-radius:3px}.leaflet-popup-content{font:14px/1.7 'Malgun Gothic',sans-serif}@media(max-width:550px){header{font-size:12px}h1{font-size:16px}#map{height:calc(100vh - 120px)}}</style></head><body><header><h1>신고 핫스팟 후보 25곳과 비후보 25곳</h1><p><b style="color:#c44a08">● H01–H25 후보</b> · <b style="color:#0369a1">■ C01–C25 비후보</b> · 지점을 누르면 100m 환경 확인</p><p>H 번호는 기존 군집 신고량 순위입니다. 버퍼는 오른쪽 메뉴에서 표시할 수 있습니다.</p></header><div id="map" aria-label="역삼동 후보와 비후보 위치 지도"></div><script src="../../yeoksam_map_assets/leaflet.js"></script><script>const D=__DATA__;const map=L.map('map');const tiles=L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© OpenStreetMap contributors'}).addTo(map);const bounds=L.geoJSON({type:'FeatureCollection',features:D.boundaries.map(geometry=>({type:'Feature',properties:{},geometry}))},{style:{color:'#333',weight:2,fill:false}}).addTo(map);L.geoJSON(D.roads,{style:{color:'#888',weight:1,opacity:.6},interactive:false}).addTo(map);const hot=L.layerGroup().addTo(map),control=L.layerGroup().addTo(map),b50=L.layerGroup(),b100=L.layerGroup();for(const p of D.points){const c=p.group==='후보'?'#c44a08':'#0369a1';L.marker([p.lat,p.lon],{icon:L.divIcon({className:'',html:`<span class="pin ${p.group==='후보'?'hot':'control'}">${p.label}</span>`,iconSize:[29,29],iconAnchor:[14,14]})}).bindTooltip(`${p.label} · ${p.id}`).bindPopup(`<b>${p.group} ${p.label} · ${p.id}</b><br>100m 안 신고: ${p.reports100.toLocaleString()}건<br>건물 바닥면적: ${p.cover}%<br>최근접 버스정류장: ${p.bus}m<br><small>군집 전체 신고량과 버퍼 신고량은 다릅니다.</small>`).addTo(p.group==='후보'?hot:control);for(const [radius,layer] of [[50,b50],[100,b100]])L.circle([p.lat,p.lon],{radius,color:c,weight:1,fillOpacity:.06,interactive:false}).addTo(layer)}L.control.layers({'배경지도':tiles},{'역삼1·2동 경계':bounds,'핫스팟 후보 25곳':hot,'비후보 25곳':control,'50m 버퍼':b50,'100m 버퍼':b100},{collapsed:true}).addTo(map);map.fitBounds(bounds.getBounds(),{padding:[20,20]});L.control.scale({imperial:false}).addTo(map);</script></body></html>'''
    (out/'selection_interactive_map.html').write_text(text.replace('__DATA__',payload),'utf8')

if __name__=='__main__':build()
