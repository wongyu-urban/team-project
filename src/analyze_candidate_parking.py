"""Reproducible, offline candidate environment and registered parking analysis."""
from pathlib import Path
import json, html
import pandas as pd
import geopandas as gpd
from profile_yeoksam_hotspots import embedded_geojson, layer_gdf

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output'/'candidate_analysis'
OUT.mkdir(parents=True,exist_ok=True)
source=ROOT/'추가 분석자료'/'전국주차장정보표준데이터.csv'
raw=pd.read_csv(source,encoding='cp949',dtype=str).fillna('')
raw['_date']=pd.to_datetime(raw['데이터기준일자'],errors='coerce')
raw['_key']=raw['주차장관리번호'].where(raw['주차장관리번호'].ne(''),raw['주차장명']+'|'+raw['소재지지번주소'])
clean=raw.sort_values('_date',na_position='first',kind='stable').drop_duplicates('_key',keep='last').copy()
for col in ['위도','경도','주차구획수']: clean[col]=pd.to_numeric(clean[col],errors='coerce')
valid=clean['위도'].between(33,39)&clean['경도'].between(124,132)
gangnam=clean['소재지도로명주소'].str.contains('강남구')|clean['소재지지번주소'].str.contains('강남구')
p=gpd.GeoDataFrame(clean[valid].copy(),geometry=gpd.points_from_xy(clean.loc[valid,'경도'],clean.loc[valid,'위도']),crs=4326).to_crs(5179)
c=pd.read_csv(ROOT/'output/hotspot_candidates/candidate_points_30m.csv')
c=gpd.GeoDataFrame(c,geometry=gpd.points_from_xy(c.lon,c.lat),crs=4326).to_crs(5179)
p=p[p.geometry.intersects(c.geometry.union_all().buffer(2000))].copy()
p['capacity']=p['주차구획수'].where(p['주차구획수']>=0)
env=pd.read_csv(ROOT/'output/hotspot_candidates/environment_profile_preview.csv')
rows=[]; links=[]
for s in c.itertuples():
    dist=p.geometry.distance(s.geometry)
    nearest=p.loc[dist.idxmin()] if len(p) else None
    for radius in [50,100,300]:
        sub=p[dist<=radius]
        rec={'rank':s.rank,'cluster_id':s.cluster_id,'reports':s.reports,'radius_m':radius,'parking_count':len(sub),'known_capacity_sum':sub.capacity.sum(min_count=1) if len(sub) else 0,'unknown_capacity_count':int(sub.capacity.isna().sum()),'nearest_registered_parking_m':dist.min() if len(p) else None,'nearest_parking_name':nearest['주차장명'] if nearest is not None else '', 'public_count':int(sub['주차장구분'].eq('공영').sum())}
        rows.append(rec)
    for idx in dist[dist<=300].index:
        r=p.loc[idx]; links.append({'cluster_id':s.cluster_id,'parking_id':r['_key'],'parking_name':r['주차장명'],'distance_m':dist[idx],'capacity':r.capacity,'type':r['주차장구분'],'fee':r['요금정보'],'operating_days':r['운영요일'],'weekday_start':r['평일운영시작시각'],'weekday_end':r['평일운영종료시각'],'source_date':r['데이터기준일자']})
result=pd.DataFrame(rows)
result.to_csv(OUT/'candidate_parking_metrics.csv',index=False,encoding='utf-8-sig')
pd.DataFrame(links).to_csv(OUT/'candidate_parking_matches.csv',index=False,encoding='utf-8-sig')
merged=env.merge(result.rename(columns={'radius_m':'buffer_radius_m'}).drop(columns=['rank','reports']),on=['cluster_id','buffer_radius_m'],how='left')
merged['parking_facility_data_available']=True
merged.to_csv(OUT/'candidate_environment_integrated.csv',index=False,encoding='utf-8-sig')
p.drop(columns='geometry').to_csv(OUT/'parking_near_candidates.csv',index=False,encoding='utf-8-sig')
page=(ROOT/'output/yeoksam_points.html').read_text(encoding='utf-8')
roads=layer_gdf(embedded_geojson(page,'roadData'))
x0,y0,x1,y1=c.total_bounds; x0-=450;y0-=450;x1+=450;y1+=450
width=900; height=round((y1-y0)/(x1-x0)*width)
def xy(g): return [round((g.x-x0)/(x1-x0)*width,2),round((y1-g.y)/(x1-x0)*width,2)]
paths=[]
for geom in roads.geometry:
    for line in getattr(geom,'geoms',[geom]):
        if line.geom_type=='LineString': paths.append('M'+' L'.join(f'{(x-x0)/(x1-x0)*width:.1f},{(y1-y)/(x1-x0)*width:.1f}' for x,y,*_ in line.coords))
spots=[]
for s in c.itertuples():
    e=env[(env.cluster_id==s.cluster_id)&(env.buffer_radius_m==100)].iloc[0]
    spots.append(dict(id=s.cluster_id,rank=s.rank,reports=s.reports,xy=xy(s.geometry),annual=[s.reports_2023,s.reports_2024,s.reports_2025],extent=[s.bbox_width_m,s.bbox_height_m],use=e.largest_building_use_group,useShare=e.largest_building_use_share_pct,road=e.length_weighted_road_width_m,cctv=int(e.registered_cctv_within_radius),zone=e.dominant_zoning))
parks=[dict(id=r['_key'],name=r['주차장명'],xy=xy(r.geometry),capacity=None if pd.isna(r.capacity) else r.capacity) for _,r in p.iterrows()]
counts={str(r):int((result[result.radius_m.eq(r)].parking_count==0).sum()) for r in [50,100,300]}
audit=dict(source_rows=len(raw),deduplicated_rows=len(clean),duplicate_rows_removed=len(raw)-len(clean),gangnam_unique=int(gangnam.sum()),gangnam_invalid_coordinates=int((gangnam&~valid).sum()),local_parking=len(p),gangnam_types=clean[gangnam]['주차장구분'].value_counts().to_dict(),zero_parking_candidates=counts,source_dates=sorted(p['데이터기준일자'].unique().tolist()))
(OUT/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
data=json.loads(pd.DataFrame(rows).to_json(orient='records',force_ascii=False))
matches=json.loads(pd.DataFrame(links).to_json(orient='records',force_ascii=False))
payload=json.dumps(dict(spots=spots,parks=parks,metrics=data,matches=matches,scale=width/(x1-x0)),ensure_ascii=False,allow_nan=False).replace('</','<\\/')
template='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>역삼동 후보지 · 주차·환경 분석</title>
<style>*{box-sizing:border-box}body{margin:0;background:#fff;color:#111;font:17px/1.65 'Malgun Gothic',sans-serif;word-break:keep-all}main{max-width:1360px;margin:auto;padding:32px}h1{font-size:32px;line-height:1.3}h2{font-size:23px;margin-top:38px}h3{font-size:19px}p{max-width:1000px}.muted{color:#555;font-size:14px}.facts{display:flex;gap:36px;flex-wrap:wrap;border-block:1px solid #111;padding:18px 0}.facts strong{font-size:28px;display:block}.layout{display:grid;grid-template-columns:1.2fr 1fr;gap:28px;margin-top:20px}svg{display:block;width:100%;height:auto}#map{border:1px solid #aaa;max-height:720px}button,select{font:inherit;padding:7px 12px;background:white;color:#111;border:1px solid #555}button{cursor:pointer}button[aria-pressed=true]{background:#111;color:#fff}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:15px}th,td{padding:9px;text-align:left;border-bottom:1px solid #ccc;white-space:nowrap}th{background:#f3f3f3}tr.active{outline:2px solid #111;outline-offset:-2px}a{color:inherit}#detail{border-top:2px solid #111}.row{display:flex;align-items:center;gap:12px;margin:8px 0}.bar{height:14px;background:#222;min-width:1px}#scatter{max-width:720px}.toolbar{display:flex;gap:12px;align-items:center;flex-wrap:wrap}summary{cursor:pointer}@media(max-width:760px){main{padding:18px}.layout{grid-template-columns:1fr}h1{font-size:26px}.facts{gap:20px}#map{max-height:none}}</style>
<main><p class="muted">역삼1·2동 / 후보 25곳 / 분석 작성 2026.11.25</p><h1>신고 집중 후보지의 주차 공급과 주변 환경</h1><p>등록 주차장의 위치·면수와 후보 주변 건물·도로·CCTV를 비교합니다. 주차장 포인트까지의 직선거리이며, 실제 출입구·보행 경로·빈 주차면을 뜻하지 않습니다.</p>
<div class="facts"><div><strong>25곳</strong>신고 집중 후보</div><div><strong>__GANGNAM__곳</strong>강남구 등록 주차장 · 중복 정리 후</div><div><strong>__ZERO100__곳</strong>100m 안 등록 주차장 없는 후보</div><div><strong>__ZERO300__곳</strong>300m 안 등록 주차장 없는 후보</div></div>
<h2>후보별 위치와 환경</h2><div class="toolbar"><label>후보 <select id="candidate"></select></label><span>중심점 반경</span><button data-r="50">50m</button><button data-r="100" aria-pressed="true">100m</button><button data-r="300">300m</button></div>
<div class="layout"><div><svg id="map" viewBox="0 0 900 __HEIGHT__" aria-label="도로와 후보 및 등록 주차장 지도"><defs><clipPath id="clip"><rect width="900" height="__HEIGHT__"/></clipPath></defs><g clip-path="url(#clip)"><g fill="none" stroke="#ccc" stroke-width="1">__ROADS__</g><g id="buffer"></g><g id="parks"></g><g id="spots"></g></g></svg><p class="muted">숫자 원: 신고량 순위 후보 · 사각형: 등록 주차장 · 점선 원: 선택 반경. 원을 누르면 상세 정보가 바뀝니다. 북쪽은 위쪽입니다. 도로 배경은 기존 프로젝트 자료입니다.</p></div><section id="detail"></section></div>
<h2>주차면수와 신고기록 비교</h2><p>선택 반경의 등록 주차면수와 전체기간 신고기록을 나란히 봅니다. 표본은 신고 상위 후보만 포함하며, 공급과 신고의 인과관계를 검증하는 그래프가 아닙니다.</p><svg id="scatter" viewBox="0 0 720 360" aria-label="주차면수와 신고기록 산점도"></svg>
<h2>25개 후보 비교표</h2><p class="muted">행을 누르면 해당 후보로 이동합니다. 건물·도로·CCTV는 중심점 100m 기준이며, 주차 지표만 선택 반경에 따라 바뀝니다.</p><div class="scroll"><table><thead><tr><th>순위 / 후보</th><th>신고기록</th><th>주차장 수</th><th>등록 면수</th><th>최근접 거리</th><th>우세 건물용도</th><th>도로폭</th><th>CCTV</th></tr></thead><tbody id="table"></tbody></table></div>
<h2>해석과 다음 현장 확인</h2><p>등록 주차장이 가까운 후보는 운영시간·요금·이용 자격과 실제 접근 경로를 확인하고, 등록 주차장이 잡히지 않는 후보는 민간·부설 주차장 누락 여부를 먼저 확인해야 합니다. 군집이 넓은 후보는 중심점 버퍼 대신 실제 도로구간별 분석이 필요합니다.</p><details open><summary>자료 범위와 처리 기준</summary><ul><li>주차장 원본 __RAW__행. 관리번호 기준 최신 데이터기준일 우선, 같은 날짜는 원본 마지막 행을 유지했습니다. 전국 중복 __DUP__행을 제거했습니다. 관리번호가 없으면 이름·지번주소를 보조 키로 사용합니다.</li><li>강남구 주소의 고유 주차장 __GANGNAM__곳, 좌표 오류·결측 __INVALID__곳. 구분별 구성: __TYPES__. 따라서 민간·부설 주차장 전체 공급을 대표한다고 볼 수 없습니다.</li><li>거리 계산은 EPSG:5179 미터 좌표. 후보에서 2km 안 전국 주차장을 검색해 최근접 거리를 구했습니다. 반경별 주차면수는 등록 면수의 합계이며 중복되는 후보 버퍼의 합계를 지역 총량으로 합산하면 안 됩니다.</li><li>근방 주차장 기준일: __DATES__. 신고자료는 2023.01~2025.09, 기존 환경자료는 2026년 자료로 시점이 다릅니다.</li><li>동일 관리번호만 중복 제거했습니다. 다른 번호로 등록된 같은 시설 가능성은 남습니다. 주차장 좌표는 시설 대표점으로 면적이나 출입구를 표현하지 않습니다.</li><li>2024년 날짜 의미·누락 문제와 2025년 부분연도 때문에 연도 막대는 추세나 연간 발생률 비교용이 아닙니다. 신고기록은 실제 위반 건수와 같지 않습니다.</li><li>건물용도 구성비는 100m 버퍼에 걸친 건물 평면 면적 기준입니다. 도로폭은 데이터 속성의 길이 가중평균이며 현장 실측값이 아닙니다. CCTV는 등록 지점 수입니다.</li></ul></details>
<p><a href="candidate_environment_integrated.csv" download>환경·주차 통합 CSV</a> · <a href="candidate_parking_metrics.csv" download>반경별 주차 지표 CSV</a> · <a href="candidate_parking_matches.csv" download>후보·주차장 연결 CSV</a> · <a href="audit.json">자료 점검 결과</a></p><p class="muted">출처: 사용자 제공 전국주차장정보표준데이터.csv 및 프로젝트 후보·환경 분석 결과. 최신 데이터기준일 우선은 이번 분석의 정리 규칙입니다.</p></main>
<script>const D=__DATA__;let selected=D.spots[0].id,radius=100;const $=s=>document.querySelector(s),fmt=n=>n==null?'미상':Math.round(n).toLocaleString('ko-KR'),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));const metric=s=>D.metrics.find(m=>m.cluster_id===s.id&&m.radius_m===radius);$('#candidate').innerHTML=D.spots.map(s=>`<option value="${s.id}">${s.rank}위 · ${s.id}</option>`).join('');function choose(id){selected=id;$('#candidate').value=id;render()}function render(){const s=D.spots.find(s=>s.id===selected),m=metric(s);document.querySelectorAll('[data-r]').forEach(b=>b.setAttribute('aria-pressed',+b.dataset.r===radius));$('#buffer').innerHTML=`<circle cx="${s.xy[0]}" cy="${s.xy[1]}" r="${radius*D.scale}" fill="#eee" fill-opacity=".5" stroke="#111" stroke-dasharray="6 4"/>`;$('#parks').innerHTML=D.parks.map(p=>`<rect x="${p.xy[0]-4}" y="${p.xy[1]-4}" width="8" height="8" fill="white" stroke="#111"><title>${esc(p.name)} · ${fmt(p.capacity)}면</title></rect>`).join('');$('#spots').innerHTML=D.spots.map(p=>`<g onclick="choose('${p.id}')" style="cursor:pointer"><circle cx="${p.xy[0]}" cy="${p.xy[1]}" r="${p.id===selected?16:12}" fill="${p.id===selected?'#111':'white'}" stroke="#111"/><text x="${p.xy[0]}" y="${p.xy[1]+5}" text-anchor="middle" font-size="13" fill="${p.id===selected?'white':'#111'}">${p.rank}</text></g>`).join('');const nearby=D.matches.filter(p=>p.cluster_id===s.id&&p.distance_m<=radius).sort((a,b)=>a.distance_m-b.distance_m);$('#detail').innerHTML=`<h3>${s.rank}위 · ${s.id}</h3><p><b>${fmt(s.reports)}건</b>의 신고기록 · 군집 범위 약 ${fmt(s.extent[0])} × ${fmt(s.extent[1])}m</p><p>반경 ${radius}m 등록 주차장 <b>${m.parking_count}곳 · ${fmt(m.known_capacity_sum)}면</b><br>최근접: ${esc(m.nearest_parking_name)} · ${fmt(m.nearest_registered_parking_m)}m</p><p>100m 환경: ${esc(s.use)} 우세 (${Math.round(s.useShare)}%) · ${esc(s.zone)}<br>도로폭 ${s.road==null?'미상':s.road.toFixed(1)+'m'} · CCTV ${s.cctv}곳</p><p class="muted">${m.unknown_capacity_count?`면수 미상 ${m.unknown_capacity_count}곳은 면수 합계에서 제외.`:''}${s.extent.some(n=>n>2*radius)?'군집 폭이 선택 버퍼 지름보다 큽니다. 중심 주변 지표로 전체 군집을 설명하지 마세요.':''}</p><h3>연도별 기록 구성</h3>${s.annual.map((v,i)=>`<div class="row"><span>${2023+i}</span><div class="bar" style="width:${v/Math.max(...s.annual)*55}%"></div><span>${fmt(v)}건</span></div>`).join('')}<p class="muted">2025년은 1~9월. 연간 발생률 비교 불가.</p><h3>선택 반경의 등록 주차장</h3>${nearby.length?nearby.map(p=>`<p><b>${esc(p.parking_name)}</b> · ${fmt(p.distance_m)}m · ${fmt(p.capacity)}면<br><span class="muted">${esc(p.type)} · ${esc(p.fee)} · ${esc(p.operating_days)}<br>평일 ${esc(p.weekday_start)}–${esc(p.weekday_end)} · 기준 ${esc(p.source_date)}</span></p>`).join(''):'<p>포함되는 등록 지점이 없습니다. 주차시설이 전혀 없다는 뜻은 아닙니다.</p>'}`;
$('#table').innerHTML=D.spots.map(p=>{const q=metric(p);return `<tr class="${p.id===selected?'active':''}" onclick="choose('${p.id}')" style="cursor:pointer"><td><button onclick="choose('${p.id}')">${p.rank} · ${p.id}</button></td><td>${fmt(p.reports)}</td><td>${q.parking_count}</td><td>${fmt(q.known_capacity_sum)}</td><td>${fmt(q.nearest_registered_parking_m)}m</td><td>${esc(p.use)}</td><td>${p.road==null?'미상':p.road.toFixed(1)+'m'}</td><td>${p.cctv}</td></tr>`}).join('');const xmax=Math.max(1,...D.spots.map(p=>metric(p).known_capacity_sum||0)),ymax=Math.max(...D.spots.map(p=>p.reports));$('#scatter').innerHTML=`<path d="M65 20V300H690" fill="none" stroke="black"/><text x="65" y="325">0</text><text x="560" y="345">등록 면수 (${fmt(xmax)}면 최대)</text><text x="8" y="18">신고기록</text><text x="8" y="42">${fmt(ymax)}</text>`+D.spots.map(p=>`<g onclick="choose('${p.id}')" style="cursor:pointer"><circle cx="${65+(metric(p).known_capacity_sum||0)/xmax*600}" cy="${295-p.reports/ymax*255}" r="${p.id===selected?8:5}" fill="${p.id===selected?'#111':'white'}" stroke="black"/><text x="${73+(metric(p).known_capacity_sum||0)/xmax*600}" y="${290-p.reports/ymax*255}" font-size="12">${p.rank}</text><title>${p.id} · ${fmt(metric(p).known_capacity_sum)}면 · ${fmt(p.reports)}건</title></g>`).join('')};$('#candidate').onchange=e=>choose(e.target.value);document.querySelectorAll('[data-r]').forEach(b=>b.onclick=()=>{radius=+b.dataset.r;render()});render();</script></html>'''
replacements={'__DATA__':payload,'__HEIGHT__':str(height),'__ROADS__':''.join('<path d="'+v+'"/>' for v in paths),'__GANGNAM__':str(audit['gangnam_unique']),'__ZERO100__':str(counts['100']),'__ZERO300__':str(counts['300']),'__RAW__':str(len(raw)),'__DUP__':str(audit['duplicate_rows_removed']),'__INVALID__':str(audit['gangnam_invalid_coordinates']),'__TYPES__':html.escape(str(audit['gangnam_types'])),'__DATES__':', '.join(audit['source_dates'])}
for key,value in replacements.items(): template=template.replace(key,value)
(OUT/'index.html').write_text(template,encoding='utf-8')
print(json.dumps(audit,ensure_ascii=True))
print(str(OUT/'index.html'))
