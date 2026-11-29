"""Add current bus access context to the fixed 25 historical report hotspots."""
from pathlib import Path
import html, json, zipfile
import shutil
import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
EXTRA = ROOT / '추가 분석자료'
OUT = ROOT / 'output' / 'hotspot_candidates'
ANALYSIS = ROOT / 'output' / 'candidate_analysis'
CRS = 'EPSG:5179'

def norm(s):
    return s.astype(str).str.replace(r'\.0$', '', regex=True).str.strip()

def main():
    centers = pd.read_csv(OUT / 'candidate_points_30m.csv')
    members = pd.read_csv(OUT / 'candidate_coordinates_30m.csv')
    cg = gpd.GeoDataFrame(centers, geometry=gpd.points_from_xy(centers.lon, centers.lat), crs=4326).to_crs(CRS)
    mg = gpd.GeoDataFrame(members, geometry=gpd.points_from_xy(members.lon, members.lat), crs=4326).to_crs(CRS)
    stopfile = next(EXTRA.glob('서울시버스정류소위치정보*.xlsx'))
    stops = pd.read_excel(stopfile, dtype={'NODE_ID':str,'ARS_ID':str})
    stops['NODE_ID']=norm(stops.NODE_ID); stops['ARS_ID']=norm(stops.ARS_ID)
    stops['X좌표']=pd.to_numeric(stops['X좌표'],errors='coerce'); stops['Y좌표']=pd.to_numeric(stops['Y좌표'],errors='coerce')
    stops=stops.dropna(subset=['X좌표','Y좌표']).drop_duplicates('NODE_ID').copy()
    sg=gpd.GeoDataFrame(stops,geometry=gpd.points_from_xy(stops['X좌표'],stops['Y좌표']),crs=4326).to_crs(CRS)
    xy=np.c_[sg.geometry.x,sg.geometry.y]; tree=cKDTree(xy); ids=stops.NODE_ID.astype(str).to_numpy()
    nearids=set()
    rows=[]
    for c in cg.itertuples(index=False):
        d=np.asarray(sg.geometry.distance(c.geometry)); nearids.update(ids[d<=500])
        local=mg[mg.cluster_id.eq(c.cluster_id)]
        md, _=tree.query(np.c_[local.geometry.x,local.geometry.y],k=1)
        w=local.reports.to_numpy(float); order=np.argsort(md); med=float(md[order][np.searchsorted(np.cumsum(w[order]),w.sum()/2)])
        r={'rank':int(c.rank),'cluster_id':c.cluster_id,'reports_2023_2025_09':int(c.reports),
           'nearest_bus_stop_name':str(stops.iloc[int(np.argmin(d))]['정류소명']),
           'nearest_bus_stop_from_center_m':float(d.min()),'report_point_nearest_stop_weighted_median_m':med,
           'cluster_coordinates':len(local)}
        for rad in (50,100,250,500):
            ids_r=set(ids[d<=rad]); r[f'bus_stop_count_{rad}m']=len(ids_r)
            if rad in (50,100,250): r[f'report_weight_within_{rad}m_of_stop_pct']=float(w[md<=rad].sum()/w.sum()*100)
        rows.append(r)
    nearids=nearids
    # October passenger counts are joined by the official standard stop ID.
    board={i:[0,0,set(),set()] for i in nearids}; dates=set(); total_rows=local_rows=0
    busfile=EXTRA/'BUS_STATION_BOARDING_MONTH_202610.csv'
    cols=['사용일자','노선번호','표준버스정류장ID','승차총승객수','하차총승객수']
    for ch in pd.read_csv(busfile,encoding='cp949',usecols=cols,chunksize=300000,low_memory=False):
        total_rows+=len(ch); dt=pd.to_numeric(ch['사용일자'],errors='coerce').dropna().astype(int); dates.update(dt.unique())
        ch['표준버스정류장ID']=norm(ch['표준버스정류장ID']); ch=ch[ch['표준버스정류장ID'].isin(nearids)]; local_rows+=len(ch)
        for sid,g in ch.groupby('표준버스정류장ID',sort=False):
            a=board[sid]; a[0]+=int(pd.to_numeric(g['승차총승객수'],errors='coerce').fillna(0).sum()); a[1]+=int(pd.to_numeric(g['하차총승객수'],errors='coerce').fillna(0).sum()); a[2].update(g['노선번호'].astype(str)); a[3].update(pd.to_numeric(g['사용일자'],errors='coerce').dropna().astype(int))
    # Weekly bus service is attached by stop NODE_ID.
    zf=next(EXTRA.glob('tpss_sta_route_hturn_*.zip'))
    with zipfile.ZipFile(zf) as z:
        member=next(n for n in z.namelist() if n.lower().endswith('.csv'))
        with z.open(member) as f: service=pd.read_csv(f,encoding='cp949',low_memory=False)
    service['정류장_ID']=norm(service['정류장_ID']); service=service[service['정류장_ID'].isin(nearids)].copy()
    service['버스운행횟수']=pd.to_numeric(service['버스운행횟수'],errors='coerce').fillna(0)
    svc={sid:g for sid,g in service.groupby('정류장_ID')}
    for r,c in zip(rows,cg.itertuples(index=False)):
        d=np.asarray(sg.geometry.distance(c.geometry))
        for rad in (50,100,250,500):
            ids_r=set(ids[d<=rad]); groups=[board[s] for s in ids_r if s in board]
            r[f'oct_2026_boardings_{rad}m']=sum(x[0] for x in groups); r[f'oct_2026_alightings_{rad}m']=sum(x[1] for x in groups)
            r[f'oct_2026_route_count_{rad}m']=len(set().union(*(x[2] for x in groups))) if groups else 0
            sgp=[svc[s] for s in ids_r if s in svc]
            r[f'nov_2026_weekly_bus_trips_{rad}m']=int(sum(g['버스운행횟수'].sum() for g in sgp))
            r[f'nov_2026_route_count_{rad}m']=len(set().union(*(set(g['노선_ID'].astype(str)) for g in sgp))) if sgp else 0
    m=pd.DataFrame(rows).sort_values('rank')
    m.to_csv(OUT/'candidate_transit_environment.csv',index=False,encoding='utf-8-sig')
    base=pd.read_csv(ANALYSIS/'candidate_environment_integrated.csv')
    base=base.merge(m,on=['rank','cluster_id'],how='left',validate='many_to_one')
    base.to_csv(ANALYSIS/'candidate_environment_with_transit.csv',index=False,encoding='utf-8-sig')
    shutil.copy2(ANALYSIS/'candidate_environment_with_transit.csv',OUT/'candidate_environment_with_transit.csv')
    nearby=sg[sg.NODE_ID.isin(nearids)].copy(); nearby['nearest_candidate_distance_m']=nearby.geometry.apply(lambda p:min(float(p.distance(c.geometry)) for c in cg.itertuples(index=False)))
    nearby['oct_2026_boardings']=nearby.NODE_ID.map(lambda s:board.get(str(s),[0])[0]); nearby['nov_2026_weekly_trips']=nearby.NODE_ID.map(lambda s:int(svc[str(s)]['버스운행횟수'].sum()) if str(s) in svc else 0)
    pd.DataFrame({'NODE_ID':nearby.NODE_ID,'ARS_ID':nearby.ARS_ID,'stop_name':nearby['정류소명'],'lon':nearby['X좌표'],'lat':nearby['Y좌표'],'nearest_candidate_distance_m':nearby.nearest_candidate_distance_m,'oct_2026_boardings':nearby.oct_2026_boardings,'nov_2026_weekly_trips':nearby.nov_2026_weekly_trips}).to_csv(OUT/'bus_stops_near_candidates.csv',index=False,encoding='utf-8-sig')
    audit={'candidate_count':len(m),'candidate_period':'2023-01-01 to 2025-09-30','stop_file':stopfile.name,'bus_stop_total':len(stops),'stops_within_500m_any_candidate':len(nearids),'boarding_file':busfile.name,'boarding_rows':total_rows,'boarding_local_rows':local_rows,'boarding_dates':sorted(map(int,dates)),'boarding_missing_date':['20261027'],'service_file':zf.name,'service_rows_within_500m':len(service),'center_stop_counts':{str(r):int(m[f'bus_stop_count_{r}m'].gt(0).sum()) for r in (50,100,250,500)},'median_nearest_stop_center_m':float(m.nearest_bus_stop_from_center_m.median()),'member_report_weight_near_stop_pct':{str(r):float(np.average(m[f'report_weight_within_{r}m_of_stop_pct'],weights=m.reports_2023_2025_09)) for r in (50,100,250)},'limitations':'Transit observations are from Oct/Nov 2026, after the historic report period. Boarding totals are stop counts, not unique people. Straight-line proximity is not walking-network distance.'}
    (OUT/'transit_data_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    colors=['#2563eb','#0d9488','#ea580c','#7c3aed']
    maxv=max(1,int(m.oct_2026_boardings_250m.max()))
    bars=''.join(f"<div class='bar'><span>{int(x.rank):02d} · {html.escape(x.cluster_id)}</span><i><b style='width:{100*x.oct_2026_boardings_250m/maxv:.2f}%;background:{colors[int(x.rank)%4]}'></b></i><strong>{int(x.oct_2026_boardings_250m):,}</strong></div>" for x in m.sort_values('oct_2026_boardings_250m',ascending=False).itertuples())
    table=''.join(f"<tr><td>{int(x.rank)}</td><th>{x.cluster_id}</th><td>{int(x.reports_2023_2025_09):,}</td><td>{html.escape(x.nearest_bus_stop_name)} · {x.nearest_bus_stop_from_center_m:.0f}m</td><td>{int(x.bus_stop_count_100m)}</td><td>{int(x.bus_stop_count_250m)}</td><td>{int(x.oct_2026_boardings_250m):,}</td><td>{int(x.nov_2026_weekly_bus_trips_250m):,}</td><td>{x.report_weight_within_100m_of_stop_pct:.1f}%</td><td>{x.report_weight_within_250m_of_stop_pct:.1f}%</td></tr>" for x in m.itertuples())
    page=f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>역삼 후보지 대중교통 환경 검토</title><style>*{{box-sizing:border-box}}body{{margin:0;color:#17283e;font:16px/1.65 "Malgun Gothic",sans-serif}}main{{max-width:1150px;margin:auto;padding:30px 22px}}h1{{font-size:30px}}.lead{{font-size:18px}}.cards{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:22px 0}}.card{{padding:14px;background:#f2f6fa;border-top:4px solid #2563eb}}.card:nth-child(2){{border-color:#0d9488}}.card:nth-child(3){{border-color:#ea580c}}.card:nth-child(4){{border-color:#7c3aed}}.card b{{display:block;font-size:25px}}.bar{{display:grid;grid-template-columns:150px 1fr 90px;gap:12px;align-items:center;margin:7px 0;font-size:14px}}.bar i{{background:#edf2f7;height:15px;border-radius:8px;overflow:hidden}}.bar i b{{display:block;height:100%}}.bar strong{{text-align:right}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;min-width:1100px;font-size:14px}}td,th{{padding:9px;border-bottom:1px solid #dbe4ec;text-align:right}}thead th{{background:#f1f5f9;white-space:nowrap}}tbody th{{text-align:left}}.note{{padding:14px 18px;margin:18px 0;background:#fff7ed;border-left:4px solid #ea580c}}small{{color:#526277}}@media(max-width:650px){{main{{padding:20px 14px}}.cards{{grid-template-columns:repeat(2,1fr)}}.bar{{grid-template-columns:120px 1fr 76px;gap:7px;font-size:12px}}h1{{font-size:25px}}}}</style><main><small>팀 프로젝트 · 30m DBSCAN 반복 신고 후보 25곳</small><h1>후보지별 버스 접근 환경 재검토</h1><p class="lead">후보지 선정과 신고 건수 순위는 유지하고, 실제 신고 좌표와 버스정류장 위치를 결합했습니다. 추가로 정류장별 월 승하차와 주간 노선 운행횟수를 반경별로 산출해 후보 입지를 검토합니다.</p><div class="cards"><div class="card"><b>{int(m.bus_stop_count_100m.gt(0).sum())}/25</b>중심 100m 안 정류장</div><div class="card"><b>{int(m.bus_stop_count_250m.gt(0).sum())}/25</b>중심 250m 안 정류장</div><div class="card"><b>{m.nearest_bus_stop_from_center_m.median():.0f}m</b>최근접 정류장 거리 중앙값</div><div class="card"><b>{np.average(m.report_weight_within_100m_of_stop_pct,weights=m.reports_2023_2025_09):.1f}%</b>신고가중 좌표 100m 안 정류장</div></div><h2>후보별 250m 내 2026년 10월 승차량 상위 8곳</h2>{bars}<div class="note"><b>분석 자료와 한계</b><br>후보 선정 신고는 2023.01–2025.09, 정류장 위치는 2026.11.02, 승하차는 2026년 10월(10월 27일 누락), 노선 운행은 2026.11.09–15 자료입니다. 시점이 달라 과거 신고의 원인이나 당시 교통량으로 해석할 수 없습니다. 승차량은 정류장 누계이지 고유 인원 수가 아니며 거리는 직선거리입니다. 버스 위치는 정류장 NODE_ID와 표준버스정류장ID로 결합했습니다.</div><h2>25개 후보지 검토표</h2><div class="scroll"><table><thead><tr><th>기존 순위</th><th>후보</th><th>신고 건수</th><th>가까운 정류장</th><th>정류장 100m</th><th>정류장 250m</th><th>10월 승차 250m</th><th>11월 주간 운행 250m</th><th>신고가중 좌표 100m 안</th><th>신고가중 좌표 250m 안</th></tr></thead><tbody>{table}</tbody></table></div><h2>검토 요약</h2><p>25개 후보의 중심 주변 정류장 수와 10월 승하차·11월 주간 운행을 비교하고, 군집을 이룬 실제 신고 좌표 각각의 최근접 정류장 거리도 신고건수 가중으로 산출했습니다. 50·100·250m 접근성과 250m 승차·운행량은 <a href="candidate_environment_with_transit.csv">통합 환경자료</a>에서 확인할 수 있습니다. 행정동 유동인구·상권 유동인구·지하철 승하차 파일은 각각 공간 단위 또는 위치정보가 맞지 않아 후보 버퍼 분석에는 넣지 않았습니다.</p><p><a href="candidate_transit_environment.csv">후보지별 분석 CSV</a> · <a href="bus_stops_near_candidates.csv">주변 정류장 CSV</a> · <a href="transit_data_audit.json">자료 결합 감사 기록</a></p></main></html>'''
    (OUT/'candidate_transit_review.html').write_text(page,encoding='utf-8')
    print(json.dumps(audit,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
