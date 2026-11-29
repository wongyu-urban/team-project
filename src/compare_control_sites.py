from pathlib import Path
import json, html, shutil
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point, shape
from scipy.spatial import cKDTree
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from profile_yeoksam_hotspots import embedded_geojson, layer_gdf, clipped_features

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/hotspot_candidates/control_comparison'
OUT.mkdir(parents=True,exist_ok=True)
page=(ROOT/'output/yeoksam_points.html').read_text('utf8')
layers={k:layer_gdf(embedded_geojson(page,v)) for k,v in [('building','buildingData'),('road','roadData'),('zone','landuseData'),('cctv','cctvData')]}
boundary=gpd.GeoSeries([shape(x) for x in embedded_geojson(page,'boundaryGeometries')],crs=4326).to_crs(5179).union_all()
# Map cache contains every retained report row, rounded to six decimal places.
coords=np.array([p for v in embedded_geojson(page,'yearCoords').values() for p in v])
reports=gpd.GeoSeries(gpd.points_from_xy(coords[:,1],coords[:,0]),crs=4326).to_crs(5179)
tree=cKDTree(np.c_[reports.x,reports.y])
c=pd.read_csv(ROOT/'output/hotspot_candidates/candidate_points_30m.csv')
cg=gpd.GeoDataFrame(c,geometry=gpd.points_from_xy(c.lon,c.lat),crs=4326).to_crs(5179)
member=pd.read_csv(ROOT/'output/hotspot_candidates/candidate_coordinates_30m.csv')
mg=gpd.GeoSeries(gpd.points_from_xy(member.lon,member.lat),crs=4326).to_crs(5179)
mt=cKDTree(np.c_[mg.x,mg.y])
road_union=layers['road'].geometry.union_all()
interior=boundary.buffer(-100)
x0,y0,x1,y1=boundary.bounds
pool=[]
for x in np.arange(np.ceil(x0/75)*75,x1,75):
    for y in np.arange(np.ceil(y0/75)*75,y1,75):
        p=Point(x,y)
        if not interior.covers(p) or p.distance(road_union)>20: continue
        if cg.geometry.distance(p).min()<200 or mt.query([x,y])[0]<30: continue
        pool.append({'x':x,'y':y,'reports100':len(tree.query_ball_point([x,y],100))})
pool=pd.DataFrame(pool)
if pool.empty: raise RuntimeError('No eligible comparison points')
threshold=float(pool.reports100.median())
low=pool[pool.reports100<=threshold].copy()
# Deterministic spatially dispersed sample; no environmental-variable matching.
selected=[]
for _ in range(25):
    candidates=low.loc[~low.index.isin(selected)]
    if candidates.empty: break
    if not selected: idx=candidates.sort_values(['reports100','x','y']).index[0]
    else:
        dist=np.linalg.norm(candidates[['x','y']].to_numpy()[:,None,:]-low.loc[selected,['x','y']].to_numpy()[None,:,:],axis=2).min(axis=1)
        if dist.max()<100: break
        idx=candidates.index[int(np.argmax(dist))]
    selected.append(idx)
controls=low.loc[selected].copy().reset_index(drop=True)
controls['id']=[f'C{i+1:02d}' for i in range(len(controls))]
controlgeom=gpd.GeoSeries(gpd.points_from_xy(controls.x,controls.y),crs=5179)
ll=controlgeom.to_crs(4326); controls['lon']=ll.x;controls['lat']=ll.y
controls.to_csv(OUT/'selected_controls.csv',index=False,encoding='utf-8-sig')
pool.assign(low_report_eligible=pool.reports100<=threshold,selected=pool.index.isin(selected)).to_csv(OUT/'control_sampling_pool.csv',index=False,encoding='utf-8-sig')
bus=pd.read_excel(next((ROOT/'추가 분석자료').glob('*20261102*.xlsx')),dtype={'NODE_ID':str})
bg=gpd.GeoSeries(gpd.points_from_xy(bus['X좌표'],bus['Y좌표']),crs=4326).to_crs(5179)
parking=pd.read_csv(ROOT/'output/candidate_analysis/parking_near_candidates.csv')
pg=gpd.GeoSeries(gpd.points_from_xy(parking['경도'],parking['위도']),crs=4326).to_crs(5179)
metrics={'reports':'동일 반경 신고 기록 수','building_cover':'건물 바닥면적 비율 (%)','road_width':'길이 가중 도로폭 (m)','road_length':'도로 중심선 길이 (m)','cctv':'등록 CCTV 수','parking':'등록 주차장 수','bus':'버스정류장 수','nearest_bus':'최근접 정류장 거리 (m)'}
rows=[]
points=[('후보',r.cluster_id,r.geometry) for r in cg.itertuples()]+[('비후보',r.id,p) for r,p in zip(controls.itertuples(),controlgeom)]
for group,sid,p in points:
    for radius in (50,100):
        b=p.buffer(radius); build=clipped_features(layers['building'],b); road=clipped_features(layers['road'],b)
        area=build.geometry.intersection(b).area
        use=area.groupby(build.useGroup).sum() if len(build) else pd.Series(dtype=float)
        length=road.geometry.intersection(b).length; width=pd.to_numeric(road.widthM,errors='coerce'); valid=(length>0)&width.notna()
        rows.append(dict(group=group,id=sid,radius=radius,reports=len(tree.query_ball_point([p.x,p.y],radius)),building_cover=area.sum()/b.area*100,road_width=(length[valid]*width[valid]).sum()/length[valid].sum() if valid.any() else np.nan,road_length=length.sum(),cctv=int((layers['cctv'].geometry.distance(p)<=radius).sum()),parking=int((pg.distance(p)<=radius).sum()),bus=int((bg.distance(p)<=radius).sum()),nearest_bus=bg.distance(p).min(),dominant_use=use.idxmax() if len(use) else '없음'))
data=pd.DataFrame(rows); data.to_csv(OUT/'comparison_profiles.csv',index=False,encoding='utf-8-sig')
summary=[]
for rad in (50,100):
    for key,label in metrics.items():
        a=data[(data.group=='후보')&(data.radius==rad)][key].dropna();b=data[(data.group=='비후보')&(data.radius==rad)][key].dropna()
        delta=float(np.sign(a.to_numpy()[:,None]-b.to_numpy()[None,:]).mean()) if len(a)*len(b) else np.nan
        summary.append(dict(radius=rad,metric=key,label=label,candidate_n=len(a),control_n=len(b),candidate_median=a.median(),control_median=b.median(),candidate_q1=a.quantile(.25),candidate_q3=a.quantile(.75),control_q1=b.quantile(.25),control_q3=b.quantile(.75),median_difference=a.median()-b.median(),cliffs_delta=delta))
summary=pd.DataFrame(summary); summary.to_csv(OUT/'comparison_summary.csv',index=False,encoding='utf-8-sig')
plt.rcParams.update({'font.family':'Malgun Gothic','axes.unicode_minus':False,'svg.fonttype':'none'})
for rad in (50,100):
    fig,axs=plt.subplots(2,4,figsize=(15,8),layout='constrained')
    rng=np.random.default_rng(20261129)
    for ax,(key,label) in zip(axs.flat,metrics.items()):
        for pos,group,color in [(1,'후보','#ea580c'),(2,'비후보','#0284c7')]:
            vals=data[(data.group==group)&(data.radius==rad)][key].dropna().to_numpy()
            ax.boxplot([vals],positions=[pos],widths=.45,showfliers=False,patch_artist=True,boxprops={'facecolor':color,'alpha':.25},medianprops={'color':'black'})
            ax.scatter(pos+rng.uniform(-.12,.12,len(vals)),vals,s=15,c=color,alpha=.7)
        ax.set_xticks([1,2],['후보','비후보']);ax.set_title(label);ax.grid(axis='y',alpha=.2)
    fig.suptitle(f'{rad}m 환경 분포 · 점: 각 지점 / 상자: 중앙 50% / 검은 선: 중앙값',fontsize=17)
    fig.savefig(OUT/f'distributions_{rad}.svg');fig.savefig(OUT/f'distributions_{rad}.png',dpi=130);plt.close(fig)
fig,ax=plt.subplots(figsize=(9,9),layout='constrained')
gpd.GeoSeries([boundary],crs=5179).boundary.plot(ax=ax,color='#333')
layers['road'].plot(ax=ax,color='#ddd',linewidth=.6)
ax.scatter(cg.geometry.x,cg.geometry.y,c='#ea580c',label='후보 25곳',s=35)
ax.scatter(controls.x,controls.y,c='#0284c7',label=f'비후보 {len(controls)}곳',s=35,marker='s')
for r in controls.itertuples():ax.annotate(r.id,(r.x,r.y),fontsize=8)
ax.legend();ax.set_aspect('equal');ax.set_axis_off();fig.savefig(OUT/'selection_map.svg');plt.close(fig)
audit={'grid_spacing_m':75,'road_max_distance_m':20,'boundary_inset_m':100,'candidate_center_exclusion_m':200,'candidate_member_exclusion_m':30,'eligible_pool':len(pool),'low_report_pool':len(low),'low_report_threshold_100m':threshold,'selected_controls':len(controls),'seed':'deterministic lowest report first then maximin','control_min_separation_m':100,'report_cache_rows':len(reports),'report_coordinates_precision':'6 decimal places','period':'2023-01-01 through 2025-09-30'}
(OUT/'selection_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),'utf8')
table=''.join(f'<tr><td>{r.radius}m</td><th>{r.label}</th><td>{r.candidate_median:.1f} [{r.candidate_q1:.1f}, {r.candidate_q3:.1f}]</td><td>{r.control_median:.1f} [{r.control_q1:.1f}, {r.control_q3:.1f}]</td><td>{r.median_difference:+.1f}</td><td>{r.cliffs_delta:+.2f}</td></tr>' for r in summary.itertuples())
result=summary[(summary.radius==100)&(summary.metric!='reports')].sort_values('cliffs_delta',key=lambda s:s.abs(),ascending=False).head(3)
findings=''.join(f'<li>{r.label}: 후보 중앙값 {r.candidate_median:.1f}, 비후보 {r.control_median:.1f} · 분포 차이 δ={r.cliffs_delta:+.2f}.</li>' for r in result.itertuples())
doc=f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>후보·비후보 환경 비교</title><style>body{{font:17px/1.7 "Malgun Gothic",sans-serif;color:#111;margin:0}}main{{max-width:1200px;margin:auto;padding:30px 22px}}h1{{font-size:30px}}img{{width:100%;height:auto}}.flow{{display:flex;gap:12px;flex-wrap:wrap}}.flow span{{padding:12px;border-top:4px solid #0284c7;background:#f0f9ff;flex:1;min-width:150px}}table{{border-collapse:collapse;font-size:14px;width:100%;min-width:850px}}td,th{{padding:9px;border-bottom:1px solid #ccc;text-align:left}}.scroll{{overflow:auto}}.note{{border-left:4px solid #ea580c;padding:12px 20px;background:#fff7ed}}a{{color:#0369a1}}</style><main><h1>신고 집중 후보와 비후보의 환경 차이</h1><p>후보 25곳과 비후보 {len(controls)}곳을 동일한 중심점 반경 50m·100m로 비교했습니다. 비후보는 신고가 상대적으로 적은 도로 주변 지점이며, 환경 특성을 사전에 맞추지 않은 탐색 비교입니다.</p><div class="flow"><span>역삼1·2동<br>75m 격자 → 도로 20m 이내</span><span>경계 안쪽 100m<br>후보 중심 200m·군집 좌표 30m 밖</span><span>가능 지점 {len(pool)}곳<br>100m 신고 중앙값 {threshold:.0f}건 이하 {len(low)}곳</span><span>공간적으로 분산 선정<br>비후보 {len(controls)}곳</span></div><h2>선정 위치</h2><img src="selection_map.svg" alt="후보와 비후보의 분포 지도"><p>파랑 사각형은 선정된 비후보, 주황 원은 기존 후보입니다. 비후보 상호 간격은 최소 100m이며, 100m 버퍼끼리 일부 겹칠 수 있습니다. 후보끼리도 겹칠 수 있어 지점들이 완전히 독립적이지 않습니다.</p><h2>관찰된 차이 · 100m</h2><ul>{findings}</ul><p>δ는 후보값이 비후보보다 큰 쌍의 비율에서 작은 쌍의 비율을 뺀 값입니다. +1에 가까울수록 후보값이 크고, −1에 가까울수록 비후보값이 큽니다. 통계적 유의성이나 인과효과를 뜻하지 않습니다.</p><h2>비교표</h2><p>중앙값 [25%, 75% 분위수] · 차이=후보−비후보. 신고 수는 두 집단 모두 같은 버퍼 안 기록을 다시 집계했으며 군집 전체 신고 건수와 다릅니다.</p><div class="scroll"><table><thead><tr><th>반경</th><th>지표</th><th>후보</th><th>비후보</th><th>중앙값 차이</th><th>분포 차이 δ</th></tr></thead><tbody>{table}</tbody></table></div><h2>50m 분포</h2><a href="distributions_50.svg"><img src="distributions_50.svg" alt="50m 반경 지표별 상자그림과 개별 지점"></a><h2>100m 분포</h2><a href="distributions_100.svg"><img src="distributions_100.svg" alt="100m 반경 지표별 상자그림과 개별 지점"></a><h2>자료와 해석 범위</h2><div class="note">신고가 적은 지점을 선정했으므로 신고량 차이는 선정 결과이며 환경의 설명력을 입증하지 않습니다. 75m 격자·도로 거리·하위 50% 기준에 따라 결과가 달라질 수 있습니다. 도로폭·용도지역·활동량을 통제하지 않았고, 군집 가중 중심과 도로 주변 격자의 선정 방식도 다릅니다. 이번 결과는 선택된 표본의 기술적 비교이며 일반화나 원인 판정은 보류합니다.</div><p>신고는 기존 전체 지도에 저장된 2023.01–2025.09 기록을 사용했습니다(좌표 소수점 6자리 반올림). 건물·도로·CCTV는 기존 지도 레이어, 주차장은 기존 중복 정리 등록자료, 버스는 2026.11.02 전체 정류소 위치입니다. 모든 지점에 같은 계산법을 적용했습니다. 경계에서 잘린 환경자료의 영향을 줄이기 위해 비후보의 100m 원은 동 통합 경계 안에 포함되도록 했지만 기존 후보는 경계에 가까울 수 있습니다. 환경자료는 주로 2026년으로 신고 시점과 다릅니다. 2024년 날짜 필드의 의미·누락 및 2025년 1~9월 범위의 한계가 남습니다.</p><p>승하차·노선 운행량, 용도지역별 구성과 시간대별 신고 비교는 이번 비교 지표에 포함하지 않았습니다. 다음 단계는 비교지 선정 간격·신고 기준을 바꾼 민감도 분석과 대표 지점 현장 확인입니다.</p><p><a href="selected_controls.csv">선정 비교지 좌표</a> · <a href="comparison_profiles.csv">전체 환경 지표</a> · <a href="comparison_summary.csv">비교 통계</a> · <a href="control_sampling_pool.csv">전체 선정 후보군</a> · <a href="selection_audit.json">선정 기준 기록</a></p></main></html>'''
doc=doc.replace('후보끼리도 겹칠 수 있어 지점들이 완전히 독립적이지 않습니다.','후보끼리도 겹칠 수 있어 지점들이 완전히 독립적이지 않습니다. 후보 중심 버퍼와는 겹치지 않지만 넓은 후보 군집의 일부 신고 좌표는 비후보 버퍼에 포함될 수 있습니다.')
(OUT/'index.html').write_text(doc,'utf8')
print(json.dumps(audit,ensure_ascii=False));print(result.to_string(index=False))
