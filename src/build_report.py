from pathlib import Path
import json,io,base64,html,shutil,zipfile
import pandas as pd,numpy as np,geopandas as gpd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, to_hex
from matplotlib.patches import Patch
import folium
from folium.plugins import MarkerCluster
import nbformat
ROOT=Path(__file__).resolve().parents[1];P=ROOT/'data/processed';O=ROOT/'output';O.mkdir(exist_ok=True)
plt.rcParams.update({'font.family':'Malgun Gothic','axes.unicode_minus':False,'font.size':11,'axes.spines.top':False,'axes.spines.right':False})
BLUE='#2563eb';TEAL='#0d9488';ORANGE='#ea580c'
MAP_CMAP=LinearSegmentedColormap.from_list('reports',['#e0f2fe','#38bdf8','#1e3a8a'])
def read(n):return pd.read_csv(P/n)
def js(n):return json.loads((P/n).read_text('utf8'))
def table(d):return '<div class="tablewrap">'+d.to_html(index=False,border=0,float_format=lambda x:f'{x:,.3f}',escape=False)+'</div>'
def fig(name):
    b=io.BytesIO();plt.savefig(b,format='png',dpi=145,bbox_inches='tight');plt.close();(O/(name+'.png')).write_bytes(b.getvalue());return '<img class="figure" alt="'+name+'" src="data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()+'">'
def tag(kind,text):return f'<p class="note {kind}"><strong>'+{'fact':'확인된 사실','interpret':'해석','check':'추가 확인 필요'}[kind]+f'</strong> {text}</p>'
CSS='''*{box-sizing:border-box}body{margin:0;background:#fff;color:#111;font:17px/1.75 "Malgun Gothic",sans-serif;word-break:keep-all;overflow-wrap:anywhere}main{max-width:1180px;margin:auto;padding:42px 30px 80px}h1{font-size:38px;line-height:1.3;letter-spacing:-1.5px;max-width:950px}h2{font-size:26px;line-height:1.4;margin:65px 0 20px;border-top:2px solid #111;padding-top:25px}h3{font-size:20px;margin-top:30px}p{max-width:1000px}a{color:inherit;text-underline-offset:4px}small,.caption{font-size:14px;color:#444}.note{padding:10px 16px;border-left:4px solid}.note strong{margin-right:12px}.fact{border-color:#14624c;color:#124b3e}.interpret{border-color:#23598d;color:#204f7a}.check{border-color:#9a4b0b;color:#773b0d}table{border-collapse:collapse;width:100%;font-size:14px;line-height:1.6}th,td{padding:11px 12px;border-bottom:1px solid #ccc;text-align:left;vertical-align:top}th{background:#f4f4f4;color:#111}td{font-variant-numeric:tabular-nums}.tablewrap{overflow:auto;margin:20px 0}.figure{width:100%;height:auto}nav{display:flex;gap:20px;flex-wrap:wrap;border-bottom:1px solid #aaa;padding:15px 0}.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:20px;margin:30px 0}.stats b{display:block;font-size:30px}.stats span{font-size:15px;color:#444}label{display:inline-block;margin:5px 15px 5px 0;font-size:15px}select,button{font:inherit;padding:6px 9px;border:1px solid #888;background:white;color:black}.map{width:100%;display:block;background:#fafafa;touch-action:manipulation}.gridcell:hover{stroke:#111;stroke-width:2}.mapinfo{min-height:52px;font-size:15px;padding:10px 0;border-bottom:1px solid #bbb}code{font-size:14px;word-break:break-all}.pair{display:grid;grid-template-columns:1fr 1fr;gap:25px}@media(max-width:650px){main{padding:20px 16px}h1{font-size:28px}h2{font-size:23px;margin-top:42px}.stats{grid-template-columns:1fr}.pair{grid-template-columns:1fr}table{min-width:650px}label{display:block}.caption{font-size:14px}}'''
CSS+='''h1,h2{color:#16345a}h2{border-color:#2563eb}a{color:#1d4ed8}th{background:#e8f0fc;color:#16345a}tbody tr:nth-child(even){background:#f8fafc}.stats b{color:#1d4ed8}.fact{background:#f0fdf4}.interpret{background:#eff6ff}.check{background:#fff7ed}.map{background:#f4f8fc}.maplegend{display:flex;align-items:center;gap:12px;flex-wrap:wrap;font-size:14px;margin:10px 0}.ramp{width:180px;height:14px;background:linear-gradient(to right,#e0f2fe,#38bdf8,#1e3a8a)}'''
def map_content():
    grid=gpd.read_file(P/'grid_500.geojson').to_crs(5179);gu=gpd.read_file(P/'districts.geojson').to_crs(5179)
    xmin,ymin,xmax,ymax=gu.total_bounds;scale=850/(xmax-xmin);H=(ymax-ymin)*scale+40
    def path(geom):
        polys=list(geom.geoms) if geom.geom_type=='MultiPolygon' else [geom]
        result=''
        for poly in polys:
            if poly.geom_type!='Polygon':continue
            for ring in [poly.exterior,*poly.interiors]:
                arr=[f'{20+(x-xmin)*scale:.1f},{20+(ymax-y)*scale:.1f}' for x,y in ring.coords]
                result+='M'+'L'.join(arr)+'Z'
        return result
    ids=grid.grid_id.tolist();idx={x:i for i,x in enumerate(ids)};names=sorted(gu.gu.tolist());ni={x:i for i,x in enumerate(names)}
    data={}
    for mode in ['month','weekday','hour']:
        c=read('map_'+mode+'.csv');c['g500']=c.g500.map(idx);c['gu']=c.gu.map(ni)
        data[mode]=c.values.tolist()
    svg=''.join(f'<path class="gridcell" id="g{i}" d="{path(g.simplify(10))}" fill="#eee" fill-rule="evenodd" stroke="white" stroke-width=".12"/>' for i,g in enumerate(grid.geometry))
    svg+=''.join(f'<path d="{path(r.geometry.simplify(20))}" fill="none" stroke="#333" stroke-width="1"/>' for r in gu.itertuples())
    svg+=''.join(f'<text x="{20+(r.geometry.representative_point().x-xmin)*scale:.1f}" y="{20+(ymax-r.geometry.representative_point().y)*scale:.1f}" text-anchor="middle" style="font-size:13px;paint-order:stroke;stroke:white;stroke-width:3px;fill:#111">{r.gu}</text>' for r in gu.itertuples())
    controls='''<label>집계 기준 <select id="mode"><option value="month">기간(월)</option><option value="weekday">요일</option><option value="hour">시간대</option></select></label><label>값 <select id="value"></select></label><label>자치구 <select id="district"><option value="all">서울 전체</option>'''+''.join(f'<option value="{i}">{n}</option>' for i,n in enumerate(names))+'''</select></label><div id="maptotal" class="mapinfo"></div>'''
    script='''<script>
const cube=DATA,gridIds=IDS,gridArea=AREAS;let mapCounts=[],currentMode='month';
const mode=document.getElementById('mode'),val=document.getElementById('value'),district=document.getElementById('district');
function setOptions(){let values=[...new Set(cube[mode.value].map(r=>r[2]))].sort((a,b)=>String(a).localeCompare(String(b),undefined,{numeric:true}));val.innerHTML='<option value="all">전체</option>'+values.map(v=>'<option value="'+v+'">'+(mode.value==='weekday'?['월','화','수','목','금','토','일'][v]+'요일':mode.value==='hour'?v+'시 ~ '+(+v+1)+'시':v)+'</option>').join('');updateMap()}
function updateMap(){mapCounts=Array(gridIds.length).fill(0);let total=0;cube[mode.value].forEach(r=>{if((val.value==='all'||String(r[2])===val.value)&&(district.value==='all'||String(r[1])===district.value)){mapCounts[r[0]]+=r[3];total+=r[3]}});let max=Math.max(...mapCounts);mapCounts.forEach((n,i)=>{let t=n?Math.log1p(n)/Math.log1p(max):0;let a=t<.5?[224,242,254]:[56,189,248],b=t<.5?[56,189,248]:[30,58,138],u=t<.5?t*2:(t-.5)*2;let color=n?'rgb('+a.map((v,j)=>Math.round(v+(b[j]-v)*u)).join(',')+')':'#ffffff';document.getElementById('g'+i).setAttribute('fill',color)});document.getElementById('maptotal').textContent=district.options[district.selectedIndex].text+' · '+mode.options[mode.selectedIndex].text+' '+val.options[val.selectedIndex].text+' · '+total.toLocaleString()+'건 | 흰색: 해당 조건의 관측 0건, 짙은 파랑일수록 많음(로그 척도). 최대 '+max.toLocaleString()+'건';document.getElementById('mapdetail').textContent='격자를 선택하면 건수와 면적당 건수를 확인합니다.';window.auditMapTotal=total}
mode.onchange=setOptions;val.onchange=updateMap;district.onchange=updateMap;
document.querySelectorAll('.gridcell').forEach((e,i)=>e.onclick=()=>{document.getElementById('mapdetail').textContent='격자 '+gridIds[i]+' · '+mapCounts[i].toLocaleString()+'건 · 서울 안 면적 '+gridArea[i].toFixed(3)+'㎢ · '+Math.round(mapCounts[i]/gridArea[i]).toLocaleString()+'건/㎢. 분모는 격자의 서울 경계 내 면적이며 자치구 필터의 잘린 면적은 아닙니다.'});setOptions();
</script>'''.replace('DATA',json.dumps(data,ensure_ascii=False,separators=(',',':'))).replace('IDS',json.dumps(ids)).replace('AREAS',json.dumps(grid.area_km2.tolist()))
    return controls+'<div class="maplegend"><span>관측 적음</span><span class="ramp"></span><span>관측 많음 · 로그 척도</span></div>'+f'<svg aria-label="서울 500m 격자 신고 분포" class="map" viewBox="0 0 890 {H:.0f}">{svg}</svg><div id="mapdetail" class="mapinfo"></div><p class="caption">기간·요일·시간대는 한 번에 하나의 집계 기준으로 탐색하며 자치구와 함께 적용됩니다. 요일·시간대 기준의 기간은 2023-01~2025-09 전체입니다. 2024년 날짜 의미 및 무기록 날짜 유의. 2025년 4분기는 원본 손상으로 미포함. 경계: 기존 프로젝트 서울구경계.geojson(원 출처·제작시점 미확인). 지도 투영 EPSG:5179, 500m 격자.</p>'+script
def build():
    q=js('quality.json');quar=js('quarantined_file.json');f=read('file_inventory.csv');gr=read('grid_comparison.csv');met=read('model_metrics.csv');design=js('model_design.json');daily=read('daily.csv');monthly=read('monthly.csv');dc=read('district_counts.csv');wh=read('weekday_hour.csv')
    monthly['year']=monthly.date.str[:4];yr=monthly.groupby('year')['count'].sum()
    plt.figure(figsize=(11,3.7));plt.plot(pd.to_datetime(daily.date),daily['count'].where(daily['count']>0),color=BLUE,lw=.85);plt.ylabel('일별 기록 수(건)');plt.xlabel('원자료 날짜');plt.grid(axis='y',alpha=.2);dailyfig=fig('daily_counts')
    year_colors={'2023':BLUE,'2024':TEAL,'2025':ORANGE}
    plt.figure(figsize=(11,3.7));plt.bar(monthly.date,monthly['count'],color=monthly.year.map(year_colors));plt.legend(handles=[Patch(color=c,label=y+'년') for y,c in year_colors.items()],frameon=False,ncol=3);plt.xticks(range(0,len(monthly),3),monthly.date.iloc[::3],rotation=45,ha='right');plt.ylabel('월별 기록 수(건)');plt.grid(axis='y',alpha=.2);monthfig=fig('monthly_counts')
    figobj,axs=plt.subplots(1,2,figsize=(11,3.7));wd=wh.groupby('weekday')['count'].sum();hr=wh.groupby('hour')['count'].sum();axs[0].bar(['월','화','수','목','금','토','일'],wd,color=[BLUE]*5+[ORANGE]*2);axs[0].set_title('요일별 합계 · 주말 주황색');axs[0].set_ylabel('건');axs[1].bar(hr.index,hr,color=[ORANGE if v==hr.max() else TEAL for v in hr]);axs[1].set_title('시간대별 합계 · 최댓값 주황색');axs[1].set_xlabel('시');plt.tight_layout();timefig=fig('weekday_hour')
    figobj,axs=plt.subplots(1,2,figsize=(11,5));dc.head(10).sort_values('count').plot.barh(x='gu',y='count',ax=axs[0],color=BLUE,legend=False);dc.sort_values('count_per_km2',ascending=False).head(10).sort_values('count_per_km2').plot.barh(x='gu',y='count_per_km2',ax=axs[1],color=TEAL,legend=False);axs[0].set_title('신고 기록 합계 상위 10구');axs[1].set_title('면적당 기록 상위 10구');axs[0].set_xlabel('건');axs[1].set_xlabel('건/㎢');axs[0].set_ylabel('');axs[1].set_ylabel('');plt.tight_layout();districtfig=fig('district_comparison')
    gu=gpd.read_file(P/'districts.geojson');figobj,axs=plt.subplots(1,3,figsize=(12,4));
    for ax,size in zip(axs,[250,500,1000]):
        g=gpd.read_file(P/f'grid_{size}.geojson');g['log_count']=np.log1p(g['count']);g.plot(column='log_count',cmap=MAP_CMAP,ax=ax);g[g['count'].eq(0)].plot(color='white',ax=ax);gu.boundary.plot(ax=ax,color='#64748b',linewidth=.35);ax.set_title(f'{size}m');ax.axis('off')
    comparefig=fig('grid_size_maps')
    sample=read('map_point_sample.csv');figobj,ax=plt.subplots(figsize=(9,6));gu.plot(ax=ax,color='#f0f7fc',edgecolor='#94a3b8',lw=.5);ax.scatter(sample.lon,sample.lat,s=3,c=BLUE,alpha=.45);ax.axis('off');samplefig=fig('point_sample')
    test=met[met.split.eq('test')];figobj,axs=plt.subplots(1,2,figsize=(11,3.8))
    for ax,metric in zip(axs,['MAE','RMSE']):
        bars=ax.bar(['직전 주','최근 4주 평균','랜덤포레스트'],test[metric],color=[BLUE,TEAL,ORANGE]);ax.bar_label(bars,fmt='%.3f',padding=4);ax.set_ylim(0,test[metric].max()*1.2);ax.set_title(metric+' · 낮을수록 우수');ax.set_ylabel('건 / 격자·주');ax.grid(axis='y',alpha=.15)
    plt.tight_layout();modelfig=fig('model_comparison')
    # Local online map, no credential included in HTML.
    m=folium.Map(location=[37.56,126.98],zoom_start=11,tiles=None)
    folium.TileLayer('/tiles/{z}/{x}/{y}.png',attr='브이월드(국토교통부) · 공간정보 오픈플랫폼',name='브이월드 배경지도(로컬 서버)',min_zoom=7,max_zoom=18).add_to(m)
    folium.GeoJson(json.loads(gu.to_json()),name='자치구 경계',style_function=lambda f:{'color':'black','weight':1,'fillOpacity':0},tooltip=folium.GeoJsonTooltip(fields=['gu'])).add_to(m)
    for size in [250,500,1000]:
        g=gpd.read_file(P/f'grid_{size}.geojson');g.geometry=g.geometry.simplify(.00005);mx=float(g['count'].max())
        def style(feature,mx=mx):
            n=feature['properties']['count'];return {'color':'#64748b','weight':.2,'fillColor':to_hex(MAP_CMAP(np.log1p(n)/np.log1p(mx))) if n else '#ffffff','fillOpacity':.7 if n else 0}
        folium.GeoJson(json.loads(g.to_json()),name=f'{size}m 격자 · 전체 분석기간',show=size==500,style_function=style,tooltip=folium.GeoJsonTooltip(fields=['grid_id','count'],aliases=['격자','기록 수'])).add_to(m)
    cluster=MarkerCluster(name='무작위 표본 2,000건(seed=42), 전체기간',show=False)
    for r in sample.itertuples():folium.Marker([r.lat,r.lon]).add_to(cluster)
    cluster.add_to(m);folium.LayerControl().add_to(m);m.save(O/'vworld_local_map.html')
    maphtml=map_content();(O/'seoul_map.html').write_text('<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>서울 신고 분포</title><style>'+CSS+'</style><main><h1>서울 불법주정차 신고자료 분포</h1>'+maphtml+'</main></html>',encoding='utf8')
    decision=pd.DataFrame([
        ['서울 전체 신고 분포 진단','조건부 가능','공개된 기록의 공간분포는 관찰 가능. 전 채널 접수 총량·2024년 날짜 의미·Q4 손상 확인 전 전체 신고 모집단으로 일반화 불가.'],
        ['요일·시간대 분석','조건부 가능','2023·2025년 접수일/시간 기준 가능. 무기록 날짜를 제외하고 요일별 유효 일수로 보정 필요. 2024년 일부 날짜는 단속일 표기.'],
        ['격자 단위 주변 환경 진단','조건부 가능','500m 집계 가능. 과거 시점 상권·도로·주차장 자료 결합은 미수행, 원인·효과 판단 보류.'],
        ['도로 구간 단위 분석','현재 자료로 어려움','좌표의 현장 정확도·도로측 구분 미검증. 구 수준 주소 비교만 통과한 표본으로 도로 매칭 정확도를 보증할 수 없음.'],
        ['과거 다음 주 예측 실험','조건부 가능','2025년 상반기 학습, 7~9월 순차 1주 예측 완료. 수집 완전성 조건부·동일 지역 미래 예측이며 도시환경 개선 효과 미시험.'],
        ['매주 최신 운영 서비스','현재 자료로 어려움','공개자료 갱신 비정기, 목록 최신 대상 2025-12-31. 주 종료 시점까지 자료 이용 가능 여부를 보증하지 않음.']
    ],columns=['기능','판단','근거'])
    inventory=f.rename(columns={'file':'파일','rows':'행 수','columns':'열 수','date_field':'날짜 열 원문','min_date':'시작','max_date':'종료','invalid_date':'날짜 오류','replacement_characters':'문자 대체 수','comma_repaired_rows':'쉼표 복원','exact_duplicate_rows':'완전 중복 후보'})
    quality=pd.DataFrame([
        ['분석 대상 / 공간분석 포함',f"{q['analysis_rows']:,} / {q['spatial_rows']:,}건"],['주소 보유율',f"{q['address_present']/q['analysis_rows']:.2%}"],['좌표 결측',f"{q['coordinate_missing']:,}건 ({q['coordinate_missing']/q['analysis_rows']:.3%})"],['위경도 광역 범위 오류',f"{q['coordinate_invalid_range']:,}건"],['서울 경계 밖',f"{q['outside_seoul_valid_range']:,}건"],['접수 시간 오류',f"{q['hour_missing']:,}건"],['완전 동일 행 후보',f"{q['exact_duplicate_rows']:,}건, 삭제 0건"],['동일 날짜·시간·좌표 추가 기록',f"{q['same_datetime_coordinate_extra']:,}건, 삭제 0건"],['최다 동일 좌표 / 상위 10 좌표 비중',f"{q['max_same_coordinate']:,}건 / {q['top10_coordinate_share']:.2%}"],['주소의 구명 vs 좌표의 구 불일치',f"{q['address_gu_mismatch']:,} / 비교 가능 {q['address_gu_comparable']:,}건"],['200건 무작위 표본의 구명 불일치',f"{q['sample_mismatch']}건 (seed=42), 건물·도로 정확도 점검 아님"],['기록 없는 날짜',f"{q['days_without_rows']}일, 신고 0건으로 확정하지 않음"]
    ],columns=['점검','결과'])
    grids=gr.copy();grids['zero_share']=(grids.zero_share*100).round(1);grids['persistent_share_ge_75pct_weeks']=(grids.persistent_share_ge_75pct_weeks*100).round(1)
    grids=grids.rename(columns={'size_m':'격자(m)','grids':'격자 수','weeks':'주 수','combinations':'격자×주','zero_share':'관측0 비율(%)','mean':'평균','median':'중앙값','p90':'90분위','p95':'95분위','p99':'99분위','max':'최대','persistent_share_ge_75pct_weeks':'75% 이상 주에 기록(%)'})
    env=pd.DataFrame([
        ['<a href="https://data.seoul.go.kr/dataList/OA-15577/F/1/datasetView.do">점포-상권 · 서울신용보증재단</a>','기준년분기, 상권코드, 업종코드, 점포수','서울 상권 / 공식 2023~2025 ZIP 목록 확인. 파일 갱신 연간 표기, 관측 분기','상권코드→동시점 경계→격자 면적 교차 또는 점포 지점 집계','연도 ZIP은 존재, 실제 다운로드·내용 확인 미수행. 2024년 이후 표준단위구역 전환과 2026년 제공기준 변경 주의. 분기 종료 당시 공개 여부 확인.'],
        ['<a href="https://data.seoul.go.kr/dataList/OA-13122/A/1/datasetView.do">공영주차장 안내 · 서울시</a>','PKLT_CD, ADDR, LAT, LOT, TPKCT, 현재 주차대수·정보제공여부','서울 현재 운영정보 / 비정기 갱신','위경도→격자별 시설·면수, 거리 또는 버퍼','공개 sample 2건 정상, 총 2,244행 응답. 전체 수집·과거 스냅샷 미확보. 현재 면수와 실시간 빈자리 구분, 노상 구획 중복 합산 점검.'],
        ['<a href="https://www.its.go.kr/file/opendata/traffic/traffic_road_section_info.pdf">표준노드링크 · 국가교통정보센터</a>','LINK_ID, 도로등급, 연장, 형상, 차로수(보유 확인 필요)','전국 도로 / 프로젝트에 2026년 9월 표기 파일 존재','투영좌표 변환 후 격자 내부 도로 길이, 검증된 거리 기준 도로 매칭','2023~2025판·갱신주기 미확인. 현행 도로를 과거에 소급하지 않음. 이면도로 누락 및 도로측 구분 확인 필요.']
    ],columns=['자료·공식 링크','필요 컬럼','공간·시간·갱신','결합 방법','확보 근거·제한·추가 작업'])
    rf=float(met[(met.split=='test')&(met.model=='random_forest')].MAE.iloc[0]);b=float(met[(met.split=='test')&(met.model=='last4_mean')].MAE.iloc[0])
    zero_dates=', '.join(daily.loc[daily['count'].eq(0),'date'].tolist())
    scope_table=pd.DataFrame([
        ['정상 해석 가능한 원본 6개',f"{f.min_date.min()} ~ {f.max_date.max()}",f"{int(f.rows.sum()):,}건",'2022년 11~12월 포함'],
        ['추가 확보한 원본 1개','파일명 기준 2025-10-01 ~ 2025-12-31','정확한 행 수 미확정','파일 손상으로 전체 격리'],
        ['실제 현황 분석',f"{q['start']} ~ {q['end']}",f"{q['analysis_rows']:,}건",'2022년 11~12월 제외'],
        ['지도·격자 공간분석',f"{q['start']} ~ {q['end']}",f"{q['spatial_rows']:,}건",'서울 경계 안 유효 좌표 기록']
    ],columns=['구분','기간','기록 수','범위·처리'])
    annual_rows=[]
    for year,part in daily.groupby(daily.date.str[:4]):
        observed=part.loc[part['count'].gt(0),'count']
        annual_rows.append([year+'년',part.date.min()+' ~ '+part.date.max(),f"{int(part['count'].sum()):,}",len(part),len(observed),int(part['count'].eq(0).sum()),f"{observed.mean():,.1f}"])
    annual_table=pd.DataFrame(annual_rows,columns=['연도','실제 분석 기간','기록 수(건)','기간 일수','기록 존재 일수','무기록 일수','기록 존재일 평균(건/일)'])
    missing_table=daily.loc[daily.suspect,['date','count']].copy()
    missing_table['판단']=np.where(missing_table['count'].eq(0),'기록 없음 · 자료 누락 여부 미확인','급감 의심 · 주변 날짜 대비 현저히 적음')
    missing_table=missing_table.rename(columns={'date':'날짜','count':'확보 기록 수(건)'})
    exclusion_table=pd.DataFrame([
        ['좌표 결측',f"{q['coordinate_missing']:,}"],['좌표 범위 오류',f"{q['coordinate_invalid_range']:,}"],['서울 경계 밖',f"{q['outside_seoul_valid_range']:,}"],['공간분석 제외 합계',f"{q['analysis_rows']-q['spatial_rows']:,}"]
    ],columns=['공간분석 제외 사유','기록 수(건)'])
    ngrid=int(gr.loc[gr.size_m.eq(500),'grids'].iloc[0]);model_rows=[]
    for title,key in [('학습','train_weeks'),('검증','validation_weeks'),('최종 평가','test_weeks')]:
        weeks=design[key];end=(pd.Timestamp(weeks[-1])+pd.Timedelta(days=6)).strftime('%Y-%m-%d')
        model_rows.append([title,weeks[0]+' ~ '+end,len(weeks),f'{ngrid*len(weeks):,}'])
    model_scope=pd.DataFrame(model_rows,columns=['구분','예측 대상 기간(월요일~일요일)','주 수','격자×주 표본 수'])
    basic_stats=f'''<section id="basic"><h2>자료 데이터 기초통계</h2>
    <p><strong>실제 현황 분석은 {q['start']}~{q['end']}의 {q['analysis_rows']:,}건</strong>을 대상으로 한다. 분석 기간 {len(daily):,}일 중 기록이 존재하는 날은 {int(daily['count'].gt(0).sum()):,}일, 기록이 전혀 없는 날은 {q['days_without_rows']}일이다. 아래의 건수는 고유 신고자나 고유 사건 수가 아닌 원자료의 기록 수다.</p>
    <h3>확보 범위와 실제 사용 범위</h3>{table(scope_table)}
    <p>정상 해석 가능한 원본 중 2022년 11~12월의 {int(f.rows.sum())-q['analysis_rows']:,}건은 분석 기간 밖이므로 제외했다. 2025년 4분기는 파일을 확보했지만 손상 때문에 분석하지 않았다. 따라서 2025년 전체를 분석한 결과가 아니다.</p>
    <h3>연도별 분석 건수와 날짜 보유 현황</h3>{table(annual_table)}
    <p class="caption">기록 존재일 평균은 각 연도 기록 수를 기록이 한 건 이상 존재하는 날짜 수로 나눈 값이다. 무기록 날짜를 실제 신고 0건으로 간주하지 않았으며, 부분 누락 가능성까지 해소된 평균은 아니다. 2025년은 1~9월만 포함하므로 연간 합계와 직접 비교하지 않는다.</p>
    <h3>결측·누락 의심 날짜</h3>{table(missing_table)}
    {tag('check','무기록 4일은 실제 신고가 없었던 것인지 수집·공개 과정에서 누락된 것인지 확인되지 않았다. 2024-02-11의 94건도 급감 의심으로 분류했다. 예측용 주간 표본에서는 의심 날짜가 포함된 구간을 제외했다. 정상 분석 파일에서 날짜 필드 자체가 비어 있거나 해석되지 않는 행은 0건이다.')}
    <h3>현황 통계와 공간분석의 건수 차이</h3>{table(exclusion_table)}
    <p>현황 분석 {q['analysis_rows']:,}건에서 위 {q['analysis_rows']-q['spatial_rows']:,}건을 공간분석에서만 제외해, 지도·격자에는 {q['spatial_rows']:,}건을 사용했다. 완전 동일 행 후보 {q['exact_duplicate_rows']:,}건은 신고 식별자가 없어 중복 저장과 실제 반복 신고를 구분할 수 없으므로 유지했다. 중복 후보 삭제 건수는 0건이다.</p>
    <h3>머신러닝에 실제 사용한 기간과 표본</h3>{table(model_scope)}
    <p>예측은 2025년 자료만 사용했고, 첫 예측의 과거 4주 입력은 2025-01-06부터다. 공간 단위는 500m 격자 {ngrid:,}개다. 위 표본 수는 신고 건수가 아니라 <strong>격자와 주의 조합 수</strong>이며, 공개자료에서 관측된 0건 조합도 포함한다. 최종 평가 전에는 학습·검증 기간을 합쳐 2025-07-06까지의 관측으로 재학습했다.</p>
    {tag('check','2024-03-14~12-31 파일의 날짜 열은 “단속일”로 표기되어 있다. 해당 기간은 현황 분포에 잠정 포함했지만, 접수일과 같은 의미인지 확인되지 않아 머신러닝 학습에서는 제외했다.')}
    <p class="caption">집계 근거: data/processed/file_inventory.csv, daily.csv, quality.json, model_design.json. 이 절은 저장된 실행 결과에서 생성하며 새로운 API 수집이나 모델 학습을 수행하지 않았다.</p></section>'''
    body=f'''<header><p class="caption">스마트시티 융합기술세미나 · 데이터 적합성 검토 · 2026-11-20</p><h1>서울 불법주정차 신고자료로<br>어디까지 진단하고 예측할 수 있는가</h1><p>공개된 기록의 공간 집계와 제한된 과거 예측 실험은 가능하다. <strong>원자료 손상, 날짜 의미의 불일치, 비정기 공개</strong> 때문에 전체 신고량의 확정과 최신 주간 서비스 운영은 보류한다.</p></header>
    <nav><a href="#basic">자료 기초통계</a><a href="#data">확보 범위</a><a href="#quality">품질</a><a href="#map">서울 분포</a><a href="#time">시간 동향</a><a href="#ml">예측 실험</a><a href="#next">다음 단계</a></nav>
    <div class="stats"><div><b>{q['analysis_rows']:,}</b><span>2023-01-01~2025-09-30 분석 기록</span></div><div><b>{q['spatial_rows']:,}</b><span>서울 경계 내 공간분석 기록</span></div><div><b>{int(gr.loc[gr.size_m.eq(500),'grids'].iloc[0]):,}개</b><span>서울과 교차하는 500m 격자</span></div></div>
    {tag('fact','실제 불법주정차 발생량이 아니라 공개된 신고자료의 기록 수다. 과태료·단속 실적이나 신고자 수로 해석하지 않는다.')}
    {table(decision)}
    {basic_stats}
    <h2 id="data">1. 확보한 자료와 확보하지 못한 범위</h2>
    <p>서울특별시 미래첨단교통과의 <a href="https://data.seoul.go.kr/dataList/OA-22189/S/1/datasetView.do">서울시 불법주정차 신고 현황(OA-22189)</a>. 2023~2025년을 포괄하는 CSV 7개를 실제 다운로드했고, 정상 해석 가능한 6개를 분석에 사용했다. 2022년 11~12월은 원본 보존 후 분석에서 제외했다. 원자료 5개 열은 날짜·접수시간·주소·경도·위도이며, 신고 유형과 식별자는 없다. 수집시각·크기·SHA-256은 원본별 메타데이터에 기록했다.</p>
    {table(inventory)}
    {tag('check',f"2025년 4분기 reports_8.csv: {quar['bytes']:,}바이트, NUL {quar['null_bytes']:,}개, CP949 디코딩 대체문자 {quar['decode_replacements']:,}개. 재다운로드 해시 동일 여부: {quar['same_hash_on_redownload']}. 이 파일 전체를 격리했으며 건수·추세·예측에서 제외했다. 날짜와 주소가 뒤섞인 자료를 자동 복원한 결과로 결론 내리지 않았다.")}
    {tag('check','2024-03-14~2024-12-31 파일은 날짜 열이 “단속일”이다. 목록 제목은 신고자료이고 시간 열은 민원접수시간이어서 의미가 충돌한다. 본 보고서의 해당 기간 집계는 잠정 기록 분포이며, 접수일인지 단속일인지 제공기관 확인 전 장기 추세·예측 학습에 합치지 않는다.')}
    <h3>API 실제 응답과 명세</h3>
    <p><a href="https://data.seoul.go.kr/dataList/openApiView.do?infId=OA-22189&srvType=A">TbIllegalParking 공식 명세</a>는 RECEIPT_DATE(민원접수일시, yyyymmdd), RECEIPT_TIME, ADDRESS, LONG, LAT를 제공한다. 날짜 필터는 있고 지역 필터는 명세에 없다. 페이지당 최대 1,000건, 공개 sample 키는 5건이다. 일일 호출 상한·위치 정확도·좌표 원점/측지계는 이번 명세에서 확인하지 못했다.</p>
    <p>공개 샘플로 2건씩 시험한 결과, 무필터 총건수는 364,865건이며 첫 날짜는 2025-10-01이다. 2025-12-31 필터는 총 4,222건을 반환하지만 2023-01-01과 2025-01-01은 INFO-200이다. 따라서 과거 CSV와 API의 범위는 같지 않다. API 전체의 최솟값·최댓값은 전 페이지를 수집하지 않아 확정하지 않았다.</p>
    <p>공식 목록 갱신일은 2026-03-24, 갱신주기는 비정기다. 최신 대상 종료일(2025-12-31)과 목록 갱신일 사이 약 83일, 검토일(2026-11-20)까지는 324일이다. 이는 현재 관찰된 지연이며 정기 제공 지연의 보장값이 아니다. 인증키 HTTPS 시험은 8088 포트 SSL 오류 및 443 연결 시간초과였고, HTTP 인증키 전송은 자동 승인 검토에서 차단되어 수행하지 않았다. 공개 sample HTTP만 정상 응답했다. SEOUL_API_KEY 자체의 유효성은 확인되지 않았다.</p>
    <h2 id="quality">2. 품질 점검: 보존한 기록과 제외한 기록</h2>{table(quality)}
    <p>완전 동일 행은 5개 원문 필드의 해시로 비교했다. 신고 ID가 없어 완전 중복 후보와 별도 반복 신고를 판별할 수 없으므로 <strong>모든 후보를 유지</strong>했다. 날짜·시간·좌표가 같은 행도 같은 이유로 삭제하지 않았다. 중복 후보 포함 여부에 따른 민감도 분석은 후속 과제다.</p>
    <p>서울 공간분석은 경도 124~132, 위도 33~39의 수치 범위를 먼저 확인한 뒤 서울 경계와 교차하는 점만 포함했다. 전수 일별·시간 집계는 위치 오류가 있는 행도 유지하므로 지도 합계와 분모가 다르다. 원본 좌표를 경위도로 해석해 EPSG:4326으로 지정하고 미터 단위 EPSG:5179로 변환했다. 공식 측지계 확인은 남아 있다.</p>
    <p>주소와 좌표는 주소에서 식별 가능한 자치구명을 공간결합 결과와 비교했다. 200건 고정 난수 표본도 같은 방식으로 점검했다. 이는 건물·필지·도로 정확도 검증이 아니며 주소를 외부 API로 전송하지 않았다. 동일 좌표 집중은 대표점 사용 가능성을 조사할 단서지만 실제 반복 신고일 수도 있다. 대표점 여부는 확정하지 않았다.</p>
    <h2 id="map">3. 서울 공간 분포</h2>{maphtml}
    <p><a href="seoul_map.html">독립 지도 열기</a> · <a href="vworld_local_map.html">브이월드 배경지도 열기(로컬 서버 필요)</a></p>
    {districtfig}<p>단순 건수 상위는 {html.escape(str(dc.iloc[0].gu))}, 면적당 건수 상위는 {html.escape(str(dc.sort_values('count_per_km2',ascending=False).iloc[0].gu))}다. 면적은 경계자료의 투영면적이며 도로 면적·차량 노출량으로 보정한 위험도가 아니다. 자치구별 신고 성향과 수집 채널 차이를 배제할 수 없다.</p>
    {tag('interpret','밀집 구역은 현장 확인과 추가 자료 결합의 후보지다. 상권 밀도나 주차 부족이 신고 집중의 원인이라는 결론은 이번 분석에서 도출하지 않았다.')}
    <details><summary>원시 지점 분포 표본 2,000건 보기</summary>{samplefig}<p class="caption">서울 경계 내 전체 분석기록에서 단순무작위 비복원 추출(seed=42). 주소·일시·신고자·차량 정보 미표시. 분포 확인용 표본이며 밀집도 계산은 전수 집계를 사용했다.</p></details>
    <h3>브이월드 사용 확인과 공유 방식</h3><p>서울시청 공공주소 지오코딩은 OK, localhost 리퍼러를 붙인 WMTS 타일 1건은 HTTP 200 image/png를 반환했다. 이 시험은 해당 서비스의 단일 호출 결과이며 키 관리화면의 허용 도메인·서비스 전체 설정은 열람하지 않았다. 브이월드 배경지도는 serve.py가 .env를 서버에서 읽고 HTTPS로 타일을 중계한다. 브라우저에는 키를 보내지 않으며 서버는 127.0.0.1에만 바인딩하고 output 폴더만 공개한다. 타일을 디스크에 저장하지 않는다. 공유 보고서·독립 지도는 키와 타일을 포함하지 않는 경계 기반 지도다.</p><p class="caption">지도 출처: 브이월드(국토교통부). <a href="https://www.vworld.kr/v4po_prcint_a001.do">공식 이용약관</a>·<a href="https://www.vworld.kr/v4po_brdfaq_s001.do">FAQ</a> 원문은 이번 접속에서 시간초과로 확인하지 못했다. 공개 배포·상업 서비스 전 적용 약관, 출처표시 방식, 중계 및 도메인 등록 조건을 확인해야 한다. 이번 결과물은 외부 배포하지 않았다.</p>
    <h2 id="time">4. 시간 동향과 누락 의심</h2>{dailyfig}{monthfig}{timefig}
    <p>분석 범위 내 기록 없는 날짜: {zero_dates}. 무기록은 0건으로 확정하지 않고 미확인 상태로 표시했다. 전후 29일 중앙값 대비 20% 미만·300% 초과를 점검 후보로 표시했다. 이 기준은 탐색용 선택이며 이상 여부의 공식 판정이 아니다. 휴일·접수 중단·파일 누락 등 원인은 확인되지 않았다.</p>
    <p>요일·시간대 그래프는 관측 합계다. 요일의 출현 횟수와 누락이 달라 평균 일당 발생률로 읽으면 안 된다. 최대 시간대는 {int(hr.idxmax())}시, 최대 요일 합계는 {['월','화','수','목','금','토','일'][int(wd.idxmax())]}요일이다. 연도별 시간 분포는 year_weekday_hour.csv에 보존했다. 장기 반복성은 아래의 격자별 활동 주 비율로 확인하되, 개별 지점의 영구적 위험을 뜻하지 않는다.</p>
    <h2 id="ml">5. 격자 크기와 학습 표본</h2>{comparefig}{table(grids)}
    <p>격자는 EPSG:5179의 원점 기준 정수 배수로 생성하고 서울 경계와 교차하는 모든 칸을 포함했다. 산지·하천도 포함되므로 무신고 비율에는 토지이용 영향이 있다. 경계 칸은 서울 안 면적으로 잘라 면적을 계산했다. 일시 집중과 지속 집중을 구분하기 위해 유효 주의 75% 이상에서 1건 이상 기록된 격자 비율을 산출했다.</p>
    <p>7일 모두 기록이 있고 위의 급감·급증 후보 날짜가 없는 완전한 주만 비교표에 넣었다. <strong>0은 해당 공개 파일에서 관측되지 않았다는 뜻</strong>이며 수집기관의 완전성 인증은 아니다. 오류·격리 구간은 격자×주를 만들지 않았다. 2024년 날짜 의미를 포함하는 전체기간 비교표는 탐색용이며 예측 표본은 별도로 2025년에 제한했다. 경계에 걸친 주와 누락 주는 제외했다.</p>
    <h3>2025년 순차 1주 예비 예측</h3>
    <p>학습 목표 주: {design['train_weeks'][0]}~{design['train_weeks'][-1]} ({len(design['train_weeks'])}주). 검증 목표 주: {design['validation_weeks'][0]}~{design['validation_weeks'][-1]} ({len(design['validation_weeks'])}주). 평가 목표 주: {design['test_weeks'][0]}~{design['test_weeks'][-1]} ({len(design['test_weeks'])}주). 모두 월요일 시작 주이며 마지막 주 일요일까지의 신고량을 목표로 한다.</p>
    {table(met.rename(columns={'split':'구간','model':'모델','n':'격자×주 수'}))}
    {modelfig}
    <p>동일한 평가 격자·주에서 직전 주, 최근 4주 평균, 랜덤포레스트를 비교했다. 랜덤포레스트 평가 MAE는 {rf:.3f}, 4주 평균은 {b:.3f}건/격자·주다. 검증 후 6월까지의 자료로 다시 학습한 모델을 고정하고, 평가 중에는 매주 직전 일요일까지 관측한 실제 신고 이력만 입력했다. 다주 일괄 예측이 아니다. 4주 평균·표준편차·전주 증감·최근 4주 비영 기록 횟수와 목표 주의 월·주차 주기 변수를 사용했다.</p>
    {tag('check','미래 목표값은 학습·입력에 사용하지 않았다. 공휴일 변수는 공식 달력 확보 전이라 이번 모델에 미포함. 도시환경 자료도 미결합하여 환경 변수를 추가했을 때의 개선 효과는 평가하지 않았다. 랜덤 분할을 하지 않았고, 새로운 지역에 대한 성능도 주장하지 않는다. 실제 당시 공개 지연은 모사하지 않은 후향 실험이다.')}
    <h2 id="next">6. 주변 환경자료와 다음 단계</h2>{table(env)}
    <p><strong>추천 시작 범위는 서울 전체의 2025년 1~9월, 500m 격자</strong>다. 현장 검증은 건수·면적당 건수 상위 구와 낮은 구를 함께 골라 신고성향 차이를 비교한다. 500m는 250m의 희소성을 줄이면서 1km보다 지역 차이를 남기는 절충안이며 최적 크기가 입증된 것은 아니다. 산지·수면을 제거한 도로·시가화지역 격자와 1km 모델을 후속 비교한다.</p>
    <ol><li>제공기관에 2024년 “단속일”의 의미, 2025년 4분기 CSV 손상, 빠진 날짜와 접수 채널·모집단·ID·좌표 생성 방식 및 공개 지연을 확인한다.</li><li>복구된 원본을 확보하고 월별 기관 통계와 대조한다. 중복 유지/제외 민감도와 주소·좌표의 도로 수준 정확도를 검증한다.</li><li>동시점 상권·도로·주차장 자료와 공휴일을 결합한다. 과거 공개시점까지 고려해 동일 시계열 평가에서 환경 변수의 추가 효과를 비교한다.</li><li>일정 주기의 최신 제공이 확보된 뒤 운영 수집 모니터링, 미수집 경고, 모델 갱신을 설계한다.</li></ol>
    <h2>7. 재실행과 근거 파일</h2><p>README.md의 프로젝트 Python 경로로 <code>src/collect.py --all</code>, <code>src/analyze.py</code>, <code>src/build_report.py</code> 순서로 실행한다. 수집은 파일 캐시가 있으면 재다운로드하지 않는다. 노트북은 같은 분석 함수를 호출하므로 집계 규칙이 분리되지 않는다. 원본은 data/raw, 집계와 상세 점검은 data/processed에 있다. 원본 주소에는 개인정보가 포함될 수 있으므로 공유 대상은 output 보고서와 지도다.</p>
    <p>필수 패키지: pandas, numpy, requests, python-dotenv, geopandas, shapely, pyproj, scikit-learn, matplotlib, folium, nbformat. 원본 조회는 네트워크가 필요하고 공유용 보고서와 경계 지도는 오프라인 동작한다. 브이월드 지도는 로컬 서버와 인터넷이 필요하다.</p>
    <p class="caption">신고자료 출처: 서울특별시 서울 열린데이터광장 OA-22189, 공공누리 제1유형(출처표시). 수집 2026-11-20. 원본을 삭제·덮어쓰지 않음. .env 변수값·인증 URL 미포함. 팀프로젝트 및 상위 경로는 Git 저장소가 아니며, 향후 추적 방지를 위한 .gitignore를 추가했다.</p>'''
    body=body.replace('원문은 이번 접속에서 시간초과로 확인하지 못했다. 공개 배포·상업 서비스 전 적용 약관, 출처표시 방식, 중계 및 도메인 등록 조건을 확인해야 한다.','원문을 직접 확보하여 결과물·캡처 출처표시, 인증키 신청의 도메인 등록 정보, 제공 데이터의 무단 저장 금지 조항을 확인했다. 타일은 영구 저장하지 않고 브이월드 지오코딩 결과도 보존하지 않는다. 키 관리화면의 허용 도메인과 중계 방식에 대한 개별 승인은 확인하지 않았으므로 공개 배포·상업 서비스 전에 별도 확인해야 한다.')
    body=body.replace('전후 29일 중앙값','직전 28일 중앙값(하루 시차 적용)').replace('검증 후 6월까지의 자료로 다시 학습한 모델','검증 후 첫 평가 주 직전인 2025-07-06까지의 관측으로 다시 학습한 모델')
    body=body.replace('<a href="vworld_local_map.html">브이월드 배경지도 열기(로컬 서버 필요)</a>','브이월드 배경지도: <code>vworld_local_map.html</code> (README의 로컬 서버로 실행)')
    body=body.replace('다주 일괄 예측이 아니다.','다주 일괄 예측이 아니다. <strong>이번 평가에서는 4주 평균이 랜덤포레스트보다 MAE와 RMSE 모두 낮았다.</strong> 랜덤포레스트의 개선은 확인되지 않았으며, 단순 기준선을 우선 유지한다.')
    body=body.replace('격자는 EPSG:5179의 원점','세 지도는 옅은 하늘색에서 짙은 파랑으로 관측량을 표시한다(로그 척도). 각 지도 범위에 맞춰 색을 조정하므로 격자 크기가 다른 지도 사이에서 같은 색이 같은 건수를 뜻하지 않는다. 흰색은 관측 0건이다. 격자는 EPSG:5179의 원점')
    body=body.replace('개별 지점의 영구적 위험을 뜻하지 않는다.','개별 지점의 영구적 위험을 뜻하지 않는다. 격자별 최댓값에는 매우 큰 집중 기록이 있어 전수 시계열의 급변 기준만으로 국지적 이상을 걸러냈다고 볼 수 없다. 최다 좌표·격자 원자료 검증을 후속 단계로 남겼다.')
    (O/'report.html').write_text('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>서울 신고데이터 적합성 검토</title><style>'+CSS+'</style></head><body><main>'+body+'</main></body></html>',encoding='utf8')
    # Executed-result notebook, with exact reusable analysis code entry point.
    nb=nbformat.v4.new_notebook();nb.metadata.kernelspec={'display_name':'Python (project .venv)','language':'python','name':'python3'}
    nb.cells=[nbformat.v4.new_markdown_cell('# 서울 불법주정차 신고자료 적합성 검토\n실제 실행한 src/analyze.py 및 저장된 결과를 재사용합니다. 2025년 4분기는 원본 손상으로 제외했습니다. README의 프로젝트 환경에서 실행하세요.'),nbformat.v4.new_code_cell("from pathlib import Path\nimport sys, pandas as pd, json\nROOT = Path.cwd()\nif ROOT.name == 'notebooks': ROOT = ROOT.parent\nsys.path.insert(0, str(ROOT / 'src'))\nfrom analyze import run\n# 원본 CSV가 있으면 네트워크 없이 재분석 가능\n# run()"),nbformat.v4.new_code_cell("inventory = pd.read_csv(ROOT/'data/processed/file_inventory.csv')\ninventory"),nbformat.v4.new_code_cell("quality = json.loads((ROOT/'data/processed/quality.json').read_text(encoding='utf8'))\nquality"),nbformat.v4.new_code_cell("pd.read_csv(ROOT/'data/processed/grid_comparison.csv')"),nbformat.v4.new_code_cell("pd.read_csv(ROOT/'data/processed/model_metrics.csv')"),nbformat.v4.new_markdown_cell('공간분포·추세·해석은 ../output/report.html에서 확인합니다. 예측은 2025년 관측완전성이 조건부인 주만 사용한 후향 실험입니다. 도시환경·공휴일 결합은 미수행입니다.')]
    # Execute the inexpensive review cells against current persisted results.
    envv={}
    import os
    old=Path.cwd();os.chdir(ROOT)
    for i,c in enumerate(nb.cells):
        if c.cell_type!='code':continue
        lines=c.source.splitlines();last=lines[-1];prefix='\n'.join(lines[:-1])
        try:
            if prefix:exec(prefix,envv)
            try:result=eval(last,envv)
            except SyntaxError:exec(last,envv);result=None
            c.execution_count=i+1
            if result is not None:
                content={'text/plain':str(result)}
                if isinstance(result,pd.DataFrame):content['text/html']=result.to_html(index=False)
                c.outputs=[nbformat.v4.new_output('execute_result',data=content,execution_count=c.execution_count)]
        except Exception as e:raise RuntimeError('Notebook review execution failed') from e
    os.chdir(old);nbformat.write(nb,ROOT/'notebooks/01_parking_feasibility.ipynb')
    with zipfile.ZipFile(O/'share_report.zip','w',zipfile.ZIP_DEFLATED) as z:
        for name in ['report.html','seoul_map.html']:z.write(O/name,name)
    print('report and maps built',flush=True)
if __name__=='__main__':build()
