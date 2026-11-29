"""Offline additions for fixed 25 hotspot and 25 comparison sites."""
from pathlib import Path
import json,zipfile,re,html
import pandas as pd,numpy as np,geopandas as gpd
from scipy.spatial import cKDTree
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parents[1]; E=R/'추가 분석자료'; H=R/'output/hotspot_candidates'; O=H/'enrichment'; O.mkdir(exist_ok=True)
def read(p):
 for enc in ('utf-8-sig','cp949'):
  try:return pd.read_csv(p,encoding=enc,low_memory=False)
  except UnicodeDecodeError:pass
def geo(d,x,y):return gpd.GeoDataFrame(d,geometry=gpd.points_from_xy(d[x],d[y]),crs=4326).to_crs(5179)
def norm(s):return s.astype(str).str.replace(r'\.0$','',regex=True).str.strip()
def csv(d,name):d.drop(columns='geometry',errors='ignore').to_csv(O/name,index=False,encoding='utf-8-sig')
c=pd.read_csv(H/'candidate_points_30m.csv').rename(columns={'cluster_id':'id'});c['group']='후보'
k=pd.read_csv(H/'control_comparison/selected_controls.csv');k['group']='비후보'
sites=geo(pd.concat([c[['id','group','lon','lat']],k[['id','group','lon','lat']]],ignore_index=True),'lon','lat')
area=sites.geometry.union_all().buffer(600)
rows=[dict(id=s.id,group=s.group,radius=r) for s in sites.itertuples() for r in (50,100,250)]
df=pd.DataFrame(rows).set_index(['id','radius']);audit={};maplayers={};labels={}
def add(key,label,values):
 labels[key]=label
 for ix,v in values.items():df.loc[ix,key]=v
for year in (2024,2025,2026):
 path=E/f'소상공인시장진흥공단_상가(상권)정보_{year}0630.zip'
 with zipfile.ZipFile(path) as z:
  n=next(n for n in z.namelist() if '서울' in n and n.endswith('.csv'))
  with z.open(n) as f:shops=pd.read_csv(f,encoding='utf-8-sig',dtype={'상가업소번호':str},low_memory=False)
 original=len(shops); shops=shops.drop_duplicates('상가업소번호');dedup=len(shops)
 for col in ('경도','위도'):shops[col]=pd.to_numeric(shops[col],errors='coerce')
 valid=shops['경도'].between(124,132)&shops['위도'].between(33,39)
 sg=geo(shops[valid].copy(),'경도','위도');sg=sg[sg.intersects(area)].copy()
 audit[f'shops_{year}']={'file':path.name,'seoul_rows':original,'unique_ids':dedup,'invalid_coordinates':int((~valid).sum()),'near_sites_rows':len(sg)}
 csv(sg,f'shops_{year}_near_sites.csv')
 cats={'shops':None,'food':'음식','retail':'소매'}
 for cat,value in cats.items():
  vals={}
  for s in sites.itertuples():
   dist=sg.geometry.distance(s.geometry)
   for rad in (50,100,250):vals[(s.id,rad)]=int(((dist<=rad)&(sg['상권업종대분류명'].eq(value) if value else True)).sum())
  add(f'{cat}_{year}',f'{year}.06 '+{'shops':'전체 점포 수','food':'음식업 점포 수','retail':'소매업 점포 수'}[cat],vals)
 if year==2025:
  show=sg[['상호명','상권업종대분류명','geometry']].rename(columns={'상호명':'name','상권업종대분류명':'detail'}).to_crs(4326)
  maplayers['상가·업종 · 2025.06']=json.loads(show.to_json())
 print('shops',year,len(sg),flush=True)
# Passenger counts for the same calendar month; stop positions remain Nov 2026.
stops=pd.read_excel(E/'서울시버스정류소위치정보(20261102).xlsx',dtype={'NODE_ID':str})
stops['NODE_ID']=norm(stops.NODE_ID);bg=geo(stops,'X좌표','Y좌표'); bg=bg[bg.intersects(area)].copy();ids=set(bg.NODE_ID)
maplayers['버스정류장 · 2026.11']=json.loads(bg[['정류소명','NODE_ID','geometry']].rename(columns={'정류소명':'name','NODE_ID':'detail'}).to_crs(4326).to_json())
for year in (2024,2025,2026):
 path=E/f'BUS_STATION_BOARDING_MONTH_{year}06.csv';parts=[];dates=set();count=0
 for ch in pd.read_csv(path,encoding='cp949',chunksize=300000,usecols=['사용일자','표준버스정류장ID','승차총승객수','하차총승객수']):
  count+=len(ch);dates.update(ch['사용일자'].astype(int));ch['표준버스정류장ID']=norm(ch['표준버스정류장ID']);parts.append(ch[ch['표준버스정류장ID'].isin(ids)])
 local=pd.concat(parts); totals=local.groupby('표준버스정류장ID')[['승차총승객수','하차총승객수']].sum(); days=local.groupby('표준버스정류장ID')['사용일자'].nunique()
 for kind,col in [('board','승차총승객수'),('alight','하차총승객수')]:
  vals={};coverage={}
  for s in sites.itertuples():
   dist=bg.geometry.distance(s.geometry)
   for rad in (50,100,250):
    selected=set(bg.loc[dist<=rad,'NODE_ID']);seen=selected&set(totals.index)
    vals[(s.id,rad)]=totals.loc[list(seen),col].sum() if seen else (0 if not selected else np.nan)
    coverage[(s.id,rad)]=len(seen)/len(selected) if selected else np.nan
  add(f'{kind}_{year}',f'{year}.06 '+('버스 승차 합계' if kind=='board' else '버스 하차 합계'),vals)
  for ix,v in coverage.items():df.loc[ix,f'bus_id_coverage_{year}']=v
 audit[f'bus_{year}']={'file':path.name,'rows':count,'observed_dates':sorted(map(int,dates)),'missing_dates':sorted(set(range(year*10000+601,year*10000+631))-dates),'joined_stop_ids':len(totals),'nearby_stop_ids':len(bg),'stop_observed_days_min':int(days.min())}
 print('bus',year,len(totals),flush=True)
# Station coordinates: aggregate duplicate line coordinates by normalized station name.
station=read(E/'지하철역_GEOM (역사마스터).csv')
cleanname=lambda s:s.astype(str).str.replace(r'\([^)]*\)','',regex=True).str.replace(' ','').str.replace(r'역$','',regex=True)
station['name']=cleanname(station['역한글명칭'])
station=station.groupby('name',as_index=False).agg(lon=('환승역X좌표','median'),lat=('환승역Y좌표','median'))
station=geo(station,'lon','lat');station=station[station.intersects(area.buffer(1500))].copy()
sub=read(E/'서울시 지하철 호선별 역별 시간대별 승하차 인원 정보.csv'); sub['name']=cleanname(sub['지하철역']);bcols=[x for x in sub if x.endswith('승차인원')]
sub['board']=sub[bcols].apply(pd.to_numeric,errors='coerce').sum(axis=1)
for year in (2024,2025,2026):
 amounts=sub[sub['사용월']==year*100+6].groupby('name')['board'].sum();station[f'board_{year}']=station.name.map(amounts)
vals={};subvals={year:{} for year in (2024,2025,2026)};nearest=[]
for s in sites.itertuples():
 dist=station.geometry.distance(s.geometry);n=station.loc[dist.idxmin()];nearest.append(dict(id=s.id,name=n['name'],distance_m=dist.min()))
 for rad in (50,100,250):
  vals[(s.id,rad)]=dist.min()
  for year in subvals:subvals[year][(s.id,rad)]=n[f'board_{year}']
add('nearest_station','最近접 역 대표점 거리 (m)'.replace('最近','최근'),vals)
for year in subvals:add(f'station_board_{year}',f'최근접 역 {year}.06 승차 합계',subvals[year])
csv(station,'station_join.csv');csv(pd.DataFrame(nearest),'nearest_station_matches.csv')
audit['subway']={'nearby_unique_names':len(station),'unmatched_names_202506':station.loc[station.board_2025.isna(),'name'].tolist(),'method':'station name normalized; ridership summed across lines; station coordinates median across lines; not entrance coordinates'}
maplayers['지하철역 대표점']=json.loads(station[['name','geometry']].to_crs(4326).to_json())
# Extract shapefile components to controlled filenames.
folder=R/'data/processed/market_boundary';folder.mkdir(exist_ok=True)
with zipfile.ZipFile(E/'서울시 상권분석서비스(영역-상권).zip') as z:
 for n in z.namelist():
  ext=Path(n).suffix.lower()
  if ext in ('.shp','.shx','.dbf','.prj','.cpg'):(folder/f'market{ext}').write_bytes(z.read(n))
market=gpd.read_file(folder/'market.shp').to_crs(5179);market=market[market.intersects(area)].copy(); market['code']=norm(market.TRDAR_CD)
foot=read(E/'서울시 상권분석서비스(길단위인구-상권).csv');foot['code']=norm(foot['상권_코드'])
matched=[]
for s in sites.itertuples():
 choices=market[market.geometry.covers(s.geometry)].copy();choices['a']=choices.geometry.area
 if choices.empty:matched.append(dict(id=s.id,market_code=None,market_name=None));continue
 chosen=choices.sort_values('a').iloc[0];rec=dict(id=s.id,market_code=chosen.code,market_name=chosen.TRDAR_CD_N,overlapping_markets=len(choices))
 for year in (2024,2025,2026):
  q=foot[(foot.code==chosen.code)&(foot['기준_년분기_코드']==year*10+2)];rec[f'footfall_{year}']=float(q['총_유동인구_수'].iloc[0]) if len(q)==1 else np.nan
 matched.append(rec)
matched=pd.DataFrame(matched);csv(matched,'market_context_matches.csv')
for year in (2024,2025,2026):add(f'footfall_{year}',f'소속 상권 {year}Q2 유동인구 지표',{(r.id,rad):getattr(r,f'footfall_{year}',np.nan) for r in matched.itertuples() for rad in (50,100,250)})
audit['market']={'covered_sites':int(matched.market_code.notna().sum()),'uncovered_site_ids':matched.loc[matched.market_code.isna(),'id'].tolist(),'selection':'smallest containing polygon; contextual value, not buffer population; noncoverage remains missing'}
maplayers['상권 경계']=json.loads(market[['TRDAR_CD_N','geometry']].rename(columns={'TRDAR_CD_N':'name'}).to_crs(4326).to_json())
# Recover only exact unique cadastral-address matches; leave unresolved locations missing.
parkraw=read(E/'서울시 공영주차장 안내 정보.csv');parkrecords=[]
for code,group in parkraw.groupby('주차장코드',sort=False):
 rec=group.iloc[0].copy(); locs=group[['위도','경도']].dropna().drop_duplicates()
 if len(locs):rec['위도']=locs['위도'].median();rec['경도']=locs['경도'].median()
 rec['source_rows']=len(group)
 if len(group)>1 and group['총 주차면'].eq(1).all() and len(locs):
  rec['총 주차면']=len(locs);rec['capacity_rule']='distinct observed one-space coordinates; facility location is median'
 elif len(group)>1:
  rec['총 주차면']=np.nan;rec['capacity_rule']='ambiguous repeated facility records; capacity missing'
 else:rec['capacity_rule']='single record reported capacity'
 parkrecords.append(rec)
park=pd.DataFrame(parkrecords).reset_index(drop=True);nat=read(E/'전국주차장정보표준데이터.csv')
address=lambda s:s.astype(str).str.replace('서울특별시','').str.replace('서울시','').str.replace(r'\s+','',regex=True)
park['key']=address(park['주소']);nat['key']=address(nat['소재지지번주소'])
park['coordinate_source']='provided'
for i,r in park.iterrows():
 if pd.notna(r['위도']) and pd.notna(r['경도']):continue
 choices=nat[nat.key==r.key][['위도','경도']].dropna().drop_duplicates()
 if len(choices)==1:park.loc[i,['위도','경도']]=choices.iloc[0].values;park.loc[i,'coordinate_source']='exact cadastral address match'
 else:park.loc[i,'coordinate_source']='unresolved'
valid=park['위도'].between(33,39)&park['경도'].between(124,132); csv(park,'public_parking_location_audit.csv')
pg=geo(park[valid].copy(),'경도','위도');pg=pg[pg.intersects(area.buffer(1000))].copy()
for key,label in [('public_parking','좌표 확인 공영주차장 수'),('public_capacity','자료상 확인 공영주차면 수')]:
 vals={}
 for s in sites.itertuples():
  dist=pg.geometry.distance(s.geometry)
  for rad in (50,100,250):vals[(s.id,rad)]=int((dist<=rad).sum()) if key=='public_parking' else pd.to_numeric(pg.loc[dist<=rad,'총 주차면'],errors='coerce').sum(min_count=1) if (dist<=rad).any() else 0
 add(key,label,vals)
audit['public_parking']={'rows':len(park),'coordinates_original':int((park.coordinate_source=='provided').sum()),'recovered_exact_address':int((park.coordinate_source=='exact cadastral address match').sum()),'unresolved':int((~valid).sum()),'unresolved_yeoksam':park.loc[(~valid)&park['주소'].str.contains('역삼',na=False),'주차장명'].tolist()}
audit['public_parking']['raw_rows']=len(parkraw)
audit['public_parking']['repeated_rows_rule']='one-space records count distinct coordinates; representative location median; ambiguous capacities missing'
csv(pg,'public_parking_joined.csv');maplayers['공영주차장 · 좌표 확인']=json.loads(pg[['주차장명','coordinate_source','geometry']].rename(columns={'주차장명':'name','coordinate_source':'detail'}).to_crs(4326).to_json())
audit['walking']={'status':'not joined','reason':'xlsx has only node/link type definitions; no node coordinates or edge geometry'}
audit['periods']={'historical_snapshots':['202406','202506'],'post_report_snapshot':'202606','missing_2023':True,'bus_geometry':'20261102','warning':'June snapshots do not represent every month of 2023-2025'}
data=df.reset_index();csv(data,'additional_profiles.csv')
base=pd.read_csv(H/'control_comparison/comparison_profiles.csv');csv(base.merge(data,on=['id','group','radius'],how='left',validate='one_to_one'),'environment_comparison_integrated.csv')
stats=[]
for rad in (50,100,250):
 for key,label in labels.items():
  a=data[(data.group=='후보')&(data.radius==rad)][key].dropna();b=data[(data.group=='비후보')&(data.radius==rad)][key].dropna()
  stats.append(dict(radius=rad,metric=key,label=label,candidate_n=len(a),control_n=len(b),candidate_median=a.median(),control_median=b.median(),delta=np.sign(a.to_numpy()[:,None]-b.to_numpy()[None,:]).mean() if len(a)*len(b) else np.nan))
stats=pd.DataFrame(stats);csv(stats,'additional_summary.csv')
(O/'source_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),'utf8')
payload=json.dumps(maplayers,ensure_ascii=False).replace('</','<\\/')
js='const additionalFacilities='+payload+''';const addedLayers={};for(const [name,data] of Object.entries(additionalFacilities)){const color=name.includes('상가')?'#ea580c':name.includes('상권')?'#7c3aed':name.includes('지하철')?'#0369a1':'#0d9488';addedLayers[name]=L.geoJSON(data,{style:{color,weight:2,fillOpacity:.05},pointToLayer:(f,ll)=>L.circleMarker(ll,{radius:4,color,fillOpacity:.7}),onEachFeature:(f,l)=>{const p=f.properties;l.bindPopup(String(p.name||'').replace(/[<>&]/g,' ')+'<br>'+String(p.detail||'').replace(/[<>&]/g,' '))}})}L.control.layers(null,addedLayers,{collapsed:true,position:'topleft'}).addTo(map);'''
(O/'facilities.js').write_text(js,'utf8')
plt.rcParams.update({'font.family':'Malgun Gothic','axes.unicode_minus':False,'svg.fonttype':'none'})
keys=['shops_2024','shops_2025','shops_2026','food_2025','retail_2025','nearest_station']
for rad in (50,100):
 fig,axs=plt.subplots(2,3,figsize=(13,8),layout='constrained');rng=np.random.default_rng(29)
 for ax,key in zip(axs.flat,keys):
  for pos,g,col in [(1,'후보','#ea580c'),(2,'비후보','#0284c7')]:
   vals=data[(data.group==g)&(data.radius==rad)][key].dropna().to_numpy();ax.boxplot([vals],positions=[pos],widths=.4,showfliers=False,patch_artist=True,boxprops={'facecolor':col,'alpha':.25},medianprops={'color':'black'});ax.scatter(pos+rng.uniform(-.1,.1,len(vals)),vals,c=col,s=13)
  ax.set_title(labels[key]);ax.set_xticks([1,2],['후보','비후보']);ax.grid(axis='y',alpha=.2)
 fig.suptitle(f'추가 환경자료 비교 · {rad}m (역 거리는 반경과 무관)');fig.savefig(O/f'additional_{rad}.svg');fig.savefig(O/f'additional_{rad}.png',dpi=120);plt.close(fig)
summaryrows=''.join(f'<tr><td>{r.radius}m</td><td>{r.label}</td><td>{r.candidate_median:,.1f} ({r.candidate_n})</td><td>{r.control_median:,.1f} ({r.control_n})</td><td>{r.delta:+.2f}</td></tr>' for r in stats.itertuples())
note=f'''상가는 2024·2025·2026년 6월 서울 파일을 업소번호 중복 정리 후 반경으로 집계했습니다. 버스는 같은 연도의 6월 승하차를 정류장 ID로 연결했지만 위치는 2026.11 자료입니다. 2026년 자료는 신고기간 이후의 참고값이며 2023년 자료는 없습니다. 지하철은 부역명을 제거한 역명으로 호선별 승차를 합산하고 대표좌표에 연결했습니다(출입구 아님). 상권 유동인구는 중심점이 속한 가장 작은 상권의 분기값으로, 버퍼 인구로 배분하지 않았습니다. 상권이 없는 {50-audit['market']['covered_sites']}곳은 결측으로 유지했습니다. 공영주차장 {len(park)}건 중 원좌표 {audit['public_parking']['coordinates_original']}건, 기존 전국주차장과 지번주소 정확일치로 보완 {audit['public_parking']['recovered_exact_address']}건, 좌표 미확정 {audit['public_parking']['unresolved']}건입니다. 기존 전국주차장 수와 더하지 않았습니다. 요금·운영시간은 연결 CSV에 보존했습니다. 도보 XLSX는 코드 설명표여서 경로 분석은 보류했습니다.'''
htmlpage=f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>추가 시설자료 결합 결과</title><style>body{{font:17px/1.7 'Malgun Gothic',sans-serif;color:#111}}main{{max-width:1200px;margin:auto;padding:24px}}img{{width:100%}}table{{border-collapse:collapse;min-width:800px;width:100%;font-size:14px}}td,th{{padding:8px;border-bottom:1px solid #ccc;text-align:left}}.scroll{{overflow:auto}}</style><main><h1>추가 시설자료 결합 · 후보 25곳 / 비후보 25곳</h1><p>{note}</p><p>후보와 비교지 위치·선정 기준은 고정했습니다. 아래는 전체 신고기간으로 선정된 집단의 환경 비교이며, 연도별 환경이 그해 신고를 설명한다는 검정이 아닙니다. 중앙값 뒤 괄호는 유효 지점 수입니다. δ는 두 집단의 분포 방향·차이 크기이며 유의확률이나 인과효과가 아닙니다. 표본 선택과 공간 중첩의 한계가 남습니다.</p><img src="additional_100.svg" alt="추가 환경지표 100m 분포"><details><summary>50m 분포</summary><img src="additional_50.svg" alt="추가 환경지표 50m 분포"></details><div class="scroll"><table><thead><tr><th>반경</th><th>지표</th><th>후보 중앙값 (n)</th><th>비후보 중앙값 (n)</th><th>δ</th></tr></thead><tbody>{summaryrows}</tbody></table></div><p><a href="additional_profiles.csv">추가 지표 CSV</a> · <a href="environment_comparison_integrated.csv">기존·추가 통합 CSV</a> · <a href="source_audit.json">자료 품질·결합 기록</a> · <a href="public_parking_location_audit.csv">공영주차장 위치 보완 기록</a> · <a href="market_context_matches.csv">상권 연결표</a> · <a href="station_join.csv">역 연결표</a></p></main></html>'''
htmlpage=htmlpage.replace('<div class="scroll">','<p>공영주차장 반복 행 중 1면씩 다른 좌표를 가진 기록은 관측된 좌표별 면수를 합치고 시설 대표위치는 중앙값으로 정리했습니다. 위치 미확정 시설이 많아 공영주차장 수·면수는 확인된 일부 공급입니다. 0은 주차장이 없다는 뜻이 아닙니다. 버스 지표도 연결된 정류장 관측값의 합이며, 일부 ID·관측일 누락이 있습니다. 상가 파일의 연도별 수록 범위 변화가 있어 점포 수 증가를 실제 개업 증가로 해석하지 않습니다.</p><div class="scroll">',1)
(O/'index.html').write_text(htmlpage,'utf8')
(O/'method_note.txt').write_text(note,'utf8')
print(json.dumps(audit,ensure_ascii=False,indent=2));print(stats[(stats.radius==100)&stats.metric.isin(['shops_2024','shops_2025','shops_2026','food_2025','retail_2025','nearest_station'])].to_string(index=False))
