"""Build an interactive map of provisional hotspot environmental profiles."""
from pathlib import Path
import html
import json
import pandas as pd
import geopandas as gpd
import folium
from folium.plugins import Fullscreen
import matplotlib.pyplot as plt
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output' / 'hotspot_candidates'
WORK = ROOT.parent
MAP_HTML = ROOT / 'output' / 'yeoksam_points.html'
BOUNDARY = WORK / '20260907_1주차/code-main/code-main/lecture04_Living_Population/data/HangJeongDong_ver20250101.geojson'
CRS_METRIC = 'EPSG:5179'
COLORS = {'상업·업무': '#d95f02', '근린생활': '#1b9e77', '주거': '#7570b3',
          '산업·물류': '#e7298a', '공공·교육·문화': '#66a61e', '기타': '#666666', '없음': '#9e9e9e'}


def embedded_geojson(page, variable):
    start = page.index(f'const {variable}=') + len(f'const {variable}=')
    return json.JSONDecoder().raw_decode(page[start:])[0]


def fmt(value, suffix=''):
    return '자료 없음' if pd.isna(value) else f'{float(value):.1f}{suffix}'


def popup_html(row, camera_names):
    rows = []
    for radius, data in camera_names.items():
        rows.append(f'''<tr><th>{radius}m 주변</th><td>건물 {int(data['building_intersections'])}동 · 건축면적 우세용도 {html.escape(str(data['largest_building_use_group']))} {float(data['largest_building_use_share_pct']):.0f}%<br>
        우세 용도지역 {html.escape(str(data['dominant_zoning']))} {float(data['dominant_zoning_share_pct']):.0f}%<br>
        도로폭 가중평균 {fmt(data['length_weighted_road_width_m'],'m')} · CCTV {int(data['registered_cctv_within_radius'])}곳</td></tr>''')
    return f'''<div style="font:14px/1.55 'Malgun Gothic',sans-serif;min-width:280px">
      <strong style="font-size:17px">{int(row.rank)}위 · {html.escape(str(row.cluster_id))}</strong>
      <div>신고기록 {int(row.reports_total):,}건 · 좌표 중심 {row.center_lat:.6f}, {row.center_lon:.6f}</div>
      <div>연도별: 2023 {int(row.reports_2023):,} · 2024 {int(row.reports_2024):,} · 2025* {int(row.reports_2025):,}</div>
      <table style="border-collapse:collapse;width:100%;margin-top:6px">{''.join(rows)}</table>
      <div style="color:#555;font-size:12px;margin-top:6px">군집 범위: 약 {row.cluster_bbox_width_m:.0f}×{row.cluster_bbox_height_m:.0f}m. 프로파일은 중심점 버퍼 기준.</div>
      <div style="color:#555;font-size:12px">*2025년 1~9월 · 지도 점 크기는 신고기록 수</div>
    </div>'''


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    profiles = pd.read_csv(OUT / 'environment_profile_preview.csv')
    base = profiles[profiles.buffer_radius_m.eq(100)].sort_values('rank').copy()
    p50 = profiles[profiles.buffer_radius_m.eq(50)].set_index('cluster_id')
    p100 = profiles[profiles.buffer_radius_m.eq(100)].set_index('cluster_id')
    page = MAP_HTML.read_text(encoding='utf-8')
    cctv = embedded_geojson(page, 'cctvData')
    boundary_data = json.loads(BOUNDARY.read_text(encoding='utf-8'))
    boundary_features = [f for f in boundary_data['features'] if f['properties'].get('adm_cd2') in {'1168064000','1168065000'}]
    boundary = gpd.GeoSeries([shape(f['geometry']) for f in boundary_features], crs='EPSG:4326').union_all()

    map_view = folium.Map(location=[base.center_lat.mean(), base.center_lon.mean()], zoom_start=14,
                          tiles='OpenStreetMap', control_scale=True)
    folium.GeoJson({'type':'Feature','geometry':boundary.__geo_interface__,'properties':{}},
        name='역삼1·2동 경계', style_function=lambda _: {'color':'#263238','weight':2,'fillOpacity':0}).add_to(map_view)
    use50 = folium.FeatureGroup(name='50m 프로파일 버퍼', show=True)
    use100 = folium.FeatureGroup(name='100m 프로파일 버퍼', show=False)
    candidates_layer = folium.FeatureGroup(name='핫스팟 후보 중심점', show=True)
    transit_file = OUT / 'bus_stops_near_candidates.csv'
    bus_layer = folium.FeatureGroup(name='후보 500m 이내 버스정류장 · 2026', show=False)
    if transit_file.exists():
        bus_stops = pd.read_csv(transit_file)
        for stop in bus_stops.itertuples(index=False):
            size = min(8, 3 + 5 * stop.oct_2026_boardings / max(1, bus_stops.oct_2026_boardings.max()))
            folium.CircleMarker([stop.lat, stop.lon], radius=size, color='#176b87', weight=1,
                fill=True, fill_color='#38bdf8', fill_opacity=.78,
                tooltip=f'{html.escape(str(stop.stop_name))} · 10월 승차 {int(stop.oct_2026_boardings):,}회',
                popup=f'<b>{html.escape(str(stop.stop_name))}</b><br>ARS {html.escape(str(stop.ARS_ID))}<br>후보 최근접 중심 {stop.nearest_candidate_distance_m:.0f}m<br>2026년 10월 승차 {int(stop.oct_2026_boardings):,}회<br>2026.11.09~15 운행 {int(stop.nov_2026_weekly_trips):,}회').add_to(bus_layer)
    for row in base.itertuples(index=False):
        p50row, p100row = p50.loc[row.cluster_id], p100.loc[row.cluster_id]
        color50 = COLORS.get(str(p50row.largest_building_use_group), COLORS['기타'])
        color100 = COLORS.get(str(p100row.largest_building_use_group), COLORS['기타'])
        info = {'50': p50row.to_dict(), '100': p100row.to_dict()}
        folium.Circle([row.center_lat,row.center_lon], radius=50, color=color50, weight=2,
            fill=True, fill_color=color50, fill_opacity=.16, tooltip=f'{row.cluster_id} · 50m').add_to(use50)
        folium.Circle([row.center_lat,row.center_lon], radius=100, color=color100, weight=2,
            dash_array='6 5', fill=True, fill_color=color100, fill_opacity=.07,
            tooltip=f'{row.cluster_id} · 100m').add_to(use100)
        marker_radius = min(13, 5 + 8 * row.reports_total / base.reports_total.max())
        folium.CircleMarker([row.center_lat,row.center_lon], radius=marker_radius,
            color=color100, weight=2, fill=True, fill_color=color100, fill_opacity=.92,
            tooltip=f'{int(row.rank)}위 {row.cluster_id} · {int(row.reports_total):,}건',
            popup=folium.Popup(popup_html(row, info), max_width=390)).add_to(candidates_layer)
    use50.add_to(map_view); use100.add_to(map_view); candidates_layer.add_to(map_view); bus_layer.add_to(map_view)
    camera_layer = folium.FeatureGroup(name='단속 CCTV 등록 위치', show=False)
    for feature in cctv['features']:
        lon, lat = feature['geometry']['coordinates']
        prop = feature.get('properties', {})
        details = '<br>'.join(html.escape(str(prop.get(k,''))) for k in ('siteName','address','siteType') if prop.get(k))
        folium.CircleMarker([lat,lon], radius=5, color='#b2182b', weight=1.5,
            fill=True, fill_color='#ef3b2c', fill_opacity=.9, tooltip=html.escape(str(prop.get('siteName','CCTV'))),
            popup=folium.Popup(details+'<br><small>자료상 등록 위치 · 운영상태 미확인</small>',max_width=280)).add_to(camera_layer)
    camera_layer.add_to(map_view)
    folium.LayerControl(collapsed=False).add_to(map_view)
    Fullscreen(position='topleft', title='전체 화면', title_cancel='전체 화면 닫기').add_to(map_view)
    legend = '''<div style="position:fixed;right:16px;bottom:22px;z-index:9999;background:#fff;border:1px solid #aaa;padding:10px 12px;font:13px/1.6 'Malgun Gothic',sans-serif;box-shadow:0 1px 4px #8888"><b>버퍼 색상 · 우세 건물용도</b><br>'''+''.join(f'<span style="color:{c}">●</span> {html.escape(k)}<br>' for k,c in COLORS.items() if k not in {'없음'})+'''<small>점 크기: 신고기록 수<br>*중심점 기준 예비 프로파일</small></div>'''
    map_view.get_root().html.add_child(folium.Element(legend))
    map_view.save(str(OUT / 'environment_profile_map.html'))

    # A static overview helps users understand the profile map before opening it.
    plt.rcParams['font.family'] = 'Malgun Gothic'
    plt.rcParams['axes.unicode_minus'] = False
    boundary_gdf = gpd.GeoDataFrame(geometry=[boundary], crs='EPSG:4326').to_crs(CRS_METRIC)
    points = gpd.GeoDataFrame(base, geometry=gpd.points_from_xy(base.center_lon,base.center_lat), crs='EPSG:4326').to_crs(CRS_METRIC)
    x0,y0,_,_ = boundary_gdf.total_bounds
    fig,ax=plt.subplots(figsize=(12,10),dpi=160)
    boundary_gdf.translate(xoff=-x0,yoff=-y0).boundary.plot(ax=ax,color='#333333',linewidth=1.3)
    for row in points.itertuples(index=False):
        x,y=row.geometry.x-x0,row.geometry.y-y0
        color=COLORS.get(str(row.largest_building_use_group),COLORS['기타'])
        ax.add_patch(plt.Circle((x,y),100,edgecolor=color,facecolor=color,alpha=.07,linewidth=1.2,linestyle='--'))
        ax.scatter(x,y,s=25+115*row.reports_total/base.reports_total.max(),color=color,edgecolor='#222',linewidth=.5,zorder=3)
        if row.rank <= 15: ax.annotate(str(row.rank),(x,y),xytext=(4,4),textcoords='offset points',fontsize=8)
    ax.set_title('역삼동 핫스팟 후보 주변 환경 프로파일 · 중심점 100m',loc='left',fontsize=15,pad=18)
    ax.text(0,1.005,'원 크기: 신고기록 수 · 원 색: 100m 버퍼 안 건축면적 우세용도 · 점선 원: 100m',transform=ax.transAxes,fontsize=9)
    ax.set_xlabel('분석영역 서남쪽 기준 동향 거리 (km)'); ax.set_ylabel('분석영역 서남쪽 기준 북향 거리 (km)')
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v,_: f'{v/1000:.1f}'))
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v,_: f'{v/1000:.1f}'))
    ax.grid(color='#ddd',linewidth=.5); ax.set_aspect('equal',adjustable='datalim')
    handles=[plt.Line2D([0],[0],marker='o',color='w',markerfacecolor=c,markeredgecolor='#333',label=k,markersize=8) for k,c in COLORS.items() if k not in {'없음'}]
    ax.legend(handles=handles,title='우세 건물용도',loc='lower right',framealpha=.95,fontsize=8)
    fig.subplots_adjust(top=.88,right=.95,left=.12,bottom=.1)
    fig.savefig(OUT/'environment_profile_map_overview.png',bbox_inches='tight'); plt.close(fig)
    print(f'Created interactive map and overview under {OUT}')


if __name__ == '__main__':
    main()
