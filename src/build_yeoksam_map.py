"""Build a toggleable yearly report map with local VWorld spatial overlays."""
from pathlib import Path
import os
import json
import zipfile
import pandas as pd
import geopandas as gpd
import pyogrio
from shapely.geometry import shape, mapping

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw'
OUT = ROOT / 'output'
WORK = ROOT.parent
BOUNDARY = WORK / '20260907_1주차/code-main/code-main/lecture04_Living_Population/data/HangJeongDong_ver20250101.geojson'
ASSET_SOURCE = WORK / '20260907_1주차/code-main/code-main/Seoul_Bike/report_assets/leaflet'
BUILDINGS_ZIP = next((WORK / '20261019_6주차').glob('AL_D010*.zip'))
BUILDINGS_READ_PATH = Path(os.path.relpath(BUILDINGS_ZIP, Path.cwd()))
EXTRA = ROOT / '추가 분석자료'


def archive_path_with_member(token):
    for archive in EXTRA.glob('*.zip'):
        with zipfile.ZipFile(archive) as zf:
            member = next((name for name in zf.namelist() if name.endswith(token)), None)
        if member:
            return f"/vsizip/{archive.resolve().as_posix()}/{member}"
    raise FileNotFoundError(f'No archive member ending with {token!r} in {EXTRA}')


def corrected_dbf_text(value):
    if value is None or pd.isna(value):
        return '용도 미상'
    value = str(value)
    try:
        return value.encode('cp1252').decode('cp949')
    except (UnicodeEncodeError, UnicodeDecodeError):
        return value


def usage_group(code):
    code = str(code or '')
    if code.startswith(('01000', '02000')):
        return '주거'
    if code.startswith(('03000', '04000')):
        return '근린생활'
    if code.startswith(('07000', '14000', '15000', '16000')):
        return '상업·업무'
    if code.startswith(('05000', '06000', '09000', '10000', '11000', '12000', '13000', '27000', '28000')):
        return '공공·교육·문화'
    if code.startswith(('17000', '18000', '19000', '20000', '21000', '22000', '25000')):
        return '산업·물류'
    return '기타'


def geojson_feature(geometry, properties):
    return {'type': 'Feature', 'geometry': mapping(geometry), 'properties': properties}


def main():
    frames = []
    for path in sorted(RAW.glob('reports_*.csv')):
        content = path.read_bytes()
        if content.count(b'\0') > 1000:
            continue
        def repair(row):
            if len(row) > 5:
                return row[:2] + [','.join(row[2:-2])] + row[-2:]
            raise ValueError('Malformed source row')
        frame = pd.read_csv(path, encoding='cp949', encoding_errors='replace', dtype=str,
                            **({'engine': 'python', 'on_bad_lines': repair} if path.name == 'reports_8.csv' else {}))
        frame = frame.iloc[:, :5].copy()
        frame.columns = ['date', 'time', 'address', 'lon', 'lat']
        frame['date'] = pd.to_datetime(frame.date, format='%Y%m%d', errors='coerce')
        frame['lon'] = pd.to_numeric(frame.lon, errors='coerce')
        frame['lat'] = pd.to_numeric(frame.lat, errors='coerce')
        frame = frame[frame.date.between('2023-01-01', '2025-09-30')]
        frames.append(frame[['date', 'lon', 'lat']])
        print(path.name, len(frame), flush=True)
    reports = pd.concat(frames, ignore_index=True).dropna(subset=['lon', 'lat'])

    boundary_data = json.loads(BOUNDARY.read_text(encoding='utf-8'))
    yeoksam = [f for f in boundary_data['features'] if f['properties'].get('adm_cd2') in {'1168064000', '1168065000'}]
    if len(yeoksam) != 2:
        raise RuntimeError(f'Expected two Yeoksam dong boundaries; found {len(yeoksam)}')
    boundary = gpd.GeoSeries([shape(f['geometry']) for f in yeoksam], crs=4326).union_all()

    report_points = gpd.GeoDataFrame(reports, geometry=gpd.points_from_xy(reports.lon, reports.lat), crs=4326)
    report_points = report_points[report_points.geometry.intersects(boundary)].copy()
    years = {}
    for year in [2023, 2024, 2025]:
        subset = report_points[report_points.date.dt.year.eq(year)]
        years[str(year)] = subset[['lon', 'lat']].round(6).apply(lambda r: [round(float(r.lat), 6), round(float(r.lon), 6)], axis=1).tolist()

    # Gangnam illegal-parking enforcement CCTV locations, clipped to the two Yeoksam dongs.
    cctv_file = next(p for p in EXTRA.glob('*.csv') if 'CCTV' in p.name)
    cctv = pd.read_csv(cctv_file, encoding='cp949', dtype=str)
    cctv['lat'] = pd.to_numeric(cctv.iloc[:, 1], errors='coerce')
    cctv['lon'] = pd.to_numeric(cctv.iloc[:, 2], errors='coerce')
    cctv = cctv.dropna(subset=['lat', 'lon']).copy()
    cctv_points = gpd.GeoDataFrame(cctv, geometry=gpd.points_from_xy(cctv.lon, cctv.lat), crs=4326)
    cctv_points = cctv_points[cctv_points.geometry.intersects(boundary)].copy()
    cctv_features = [geojson_feature(row.geometry, {
        'address': str(row.iloc[0] or ''),
        'siteName': str(row.iloc[4] or ''),
        'siteType': str(row.iloc[5] or ''),
    }) for _, row in cctv_points.iterrows()]
    cctv_geojson = {'type': 'FeatureCollection', 'features': cctv_features}

    # VWorld GIS building integration layer, downloaded as a local SHP archive.
    boundary_5186 = gpd.GeoSeries([boundary], crs=4326).to_crs(5186).iloc[0]
    bx1, by1, bx2, by2 = boundary_5186.bounds
    buildings = pyogrio.read_dataframe(BUILDINGS_READ_PATH, bbox=(bx1-20, by1-20, bx2+20, by2+20))
    buildings = buildings[buildings.intersects(boundary_5186)].copy()
    buildings = buildings[buildings.geometry.notna() & ~buildings.geometry.is_empty]
    building_features = []
    for row in buildings.itertuples(index=False):
        record = row._asdict()
        geom = record.get('geometry')
        if geom is None or geom.is_empty:
            continue
        clipped = geom.intersection(boundary_5186)
        if clipped.is_empty:
            continue
        code = str(record.get('A8') or '')
        building_features.append(geojson_feature(clipped, {
            'useCode': code,
            'useName': corrected_dbf_text(record.get('A9')),
            'useGroup': usage_group(code),
        }))
    # Reproject using GeoPandas serialization to preserve multipolygons and UTF-8 labels.
    building_gdf = gpd.GeoDataFrame.from_features(building_features, crs=5186).to_crs(4326)
    buildings_geojson = json.loads(building_gdf.to_json(drop_id=True))

    # Detailed Seoul road segments include centerlines and numeric road width.
    road_path = archive_path_with_member('TL_SPRD_MANAGE_11_202611.shp')
    road_crs = pyogrio.read_info(road_path)['crs']
    boundary_road = gpd.GeoSeries([boundary], crs=4326).to_crs(road_crs).iloc[0]
    rx1, ry1, rx2, ry2 = boundary_road.bounds
    roads = pyogrio.read_dataframe(road_path, bbox=(rx1-20, ry1-20, rx2+20, ry2+20), encoding='CP949')
    roads = roads[roads.intersects(boundary_road)].copy()
    route_file = next(p for p in EXTRA.glob('*.csv') if 'CCTV' not in p.name)
    routes = pd.read_csv(route_file, encoding='cp949', dtype=str).fillna('')
    route_lookup = {}
    for name, group in routes.groupby(routes.columns[1], dropna=True):
        descriptions = group.iloc[:, 2:6].drop_duplicates()
        if len(descriptions) == 1:
            route_lookup[str(name)] = descriptions.iloc[0].tolist()
    road_features = []
    for row in roads.itertuples(index=False):
        record = row._asdict()
        geom = record.get('geometry')
        if geom is None or geom.is_empty:
            continue
        clipped = geom.intersection(boundary_road)
        if clipped.is_empty:
            continue
        route_info = route_lookup.get(str(record.get('RN') or ''), ['', '', '', ''])
        width = record.get('ROAD_BT')
        road_features.append(geojson_feature(clipped, {
            'name': str(record.get('RN') or ''),
            'roadCode': str(record.get('RN_CD') or ''),
            'widthM': float(width) if pd.notna(width) else None,
            'lengthM': float(record.get('ROAD_LT')) if pd.notna(record.get('ROAD_LT')) else None,
            'roadType': route_info[0],
            'roadFunction': route_info[1],
            'roadSize': route_info[2],
            'widthCategory': route_info[3],
        }))
    road_gdf = gpd.GeoDataFrame.from_features(road_features, crs=roads.crs).to_crs(4326)
    roads_geojson = json.loads(road_gdf.to_json(drop_id=True))

    # Land-use zoning polygons (UQ111) and planned urban-facility road polygons (UQ151).
    land_path = archive_path_with_member('UPIS_C_UQ111.shp')
    land_crs = pyogrio.read_info(land_path)['crs']
    boundary_land = gpd.GeoSeries([boundary], crs=4326).to_crs(land_crs).iloc[0]
    lx1, ly1, lx2, ly2 = boundary_land.bounds
    landuse = pyogrio.read_dataframe(land_path, bbox=(lx1-20, ly1-20, lx2+20, ly2+20), encoding='CP949')
    landuse = landuse[landuse.intersects(boundary_land)].copy()
    land_features = []
    for row in landuse.itertuples(index=False):
        record = row._asdict()
        geom = record.get('geometry')
        if geom is None or geom.is_empty:
            continue
        clipped = geom.intersection(boundary_land)
        if clipped.is_empty:
            continue
        land_features.append(geojson_feature(clipped, {
            'name': str(record.get('DGM_NM') or '용도지역 미상'),
            'classCode': str(record.get('SCLAS_CL') or ''),
            'majorCode': str(record.get('LCLAS_CL') or ''),
            'areaM2': float(record.get('DGM_AR')) if pd.notna(record.get('DGM_AR')) else None,
            'created': str(record.get('CREATE_DAT') or ''),
        }))
    landuse_gdf = gpd.GeoDataFrame.from_features(land_features, crs=land_crs).to_crs(4326)
    landuse_geojson = json.loads(landuse_gdf.to_json(drop_id=True))

    facility_path = archive_path_with_member('UPIS_C_UQ151.shp')
    facility_crs = pyogrio.read_info(facility_path)['crs']
    boundary_facility = gpd.GeoSeries([boundary], crs=4326).to_crs(facility_crs).iloc[0]
    fx1, fy1, fx2, fy2 = boundary_facility.bounds
    facilities = pyogrio.read_dataframe(facility_path, bbox=(fx1-20, fy1-20, fx2+20, fy2+20), encoding='CP949')
    facilities = facilities[facilities.intersects(boundary_facility)].copy()
    facility_features = []
    for row in facilities.itertuples(index=False):
        record = row._asdict()
        geom = record.get('geometry')
        if geom is None or geom.is_empty:
            continue
        clipped = geom.intersection(boundary_facility)
        if clipped.is_empty:
            continue
        facility_features.append(geojson_feature(clipped, {
            'name': str(record.get('DGM_NM') or '도시계획시설 도로'),
            'classCode': str(record.get('ATRB_SE') or ''),
            'roadType': str(record.get('ROAD_TY') or ''),
            'roadNo': str(record.get('ROAD_NO') or ''),
            'areaM2': float(record.get('DGM_AR')) if pd.notna(record.get('DGM_AR')) else None,
        }))
    facility_gdf = gpd.GeoDataFrame.from_features(facility_features, crs=facility_crs).to_crs(4326)
    facilities_geojson = json.loads(facility_gdf.to_json(drop_id=True))

    OUT.mkdir(exist_ok=True)
    assets = OUT / 'yeoksam_map_assets'
    assets.mkdir(exist_ok=True)
    for name in ['leaflet.js', 'leaflet.css']:
        (assets / name).write_bytes((ASSET_SOURCE / name).read_bytes())
    image_assets = assets / 'images'
    image_assets.mkdir(exist_ok=True)
    for name in ['layers.png', 'layers-2x.png']:
        (image_assets / name).write_bytes((ASSET_SOURCE / 'images' / name).read_bytes())
    heat = WORK / '20260907_1주차/code-main/code-main/.venv/Lib/site-packages/folium/templates/leaflet_heat.min.js'
    (assets / 'leaflet_heat.min.js').write_bytes(heat.read_bytes())

    year_counts = {year: len(coords) for year, coords in years.items()}
    metadata = {
        'area': '강남구 역삼1동·역삼2동', 'period': '2023-01-01~2025-09-30',
        'source_rows': int(len(report_points)), 'unique_coordinates': int(report_points[['lon', 'lat']].drop_duplicates().shape[0]),
        'years': year_counts, 'building_features': len(building_features), 'road_features': len(road_features),
        'unique_road_names': int(roads['RN'].nunique()), 'landuse_features': len(land_features),
        'route_attributes_matched_names': int(sum(name in route_lookup for name in roads['RN'].dropna().astype(str).unique())),
        'planned_road_features': len(facility_features),
        'cctv_features': len(cctv_features), 'cctv_source_rows': int(len(cctv)),
        'building_source': '국토교통부 GIS건물통합정보 AL_D010_11_20261009.zip (VWorld 데이터, 2026-10-09 기준)',
        'road_source': '도로명주소 도로구간_서울 TL_SPRD_MANAGE_11_202611 (ROAD_BT 도로폭 m, 2026-11 자료) + 서울시 도로노선 정보.csv (도로명으로 유형·기능·규모·폭 구간 연결)',
        'landuse_source': 'VWorld 국토계획 용도지역(도시지역) UQ111, 2026-09 자료',
        'planned_road_source': 'VWorld 도시계획시설(도로) UQ151, 2026-09 자료',
        'cctv_source': f'{cctv_file.name} (CP949 CSV; 수집 기준일·운영상태 미확인)',
        'boundary_vintage': '2025-01-01 행정동 경계 GeoJSON',
        'limitations': ['2024-03-14~2024-12-31 날짜 열은 단속일 의미', '2025년 자료는 1~9월만 포함', '신고 유형·고유 신고 ID 없음', '신고 좌표 datum 및 위치 정확도 미검증', 'CCTV 위치자료는 수집 기준일·운영상태 미확인', '세부 도로폭은 도로구간 속성이며 실제 현장 폭과 차이가 있을 수 있음', '용도지역은 도시지역 중심 자료이며 법정 계획정보이지 실제 토지이용이 아님', '주차장 공간자료 미포함', '환경 레이어는 2026년 자료로 과거 신고와 시점 차이 있음']
    }
    (OUT / 'yeoksam_map_meta.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')

    boundary_json = json.dumps([f['geometry'] for f in yeoksam], separators=(',', ':'))
    year_json = json.dumps(years, separators=(',', ':'))
    buildings_json = json.dumps(buildings_geojson, ensure_ascii=False, separators=(',', ':'))
    roads_json = json.dumps(roads_geojson, ensure_ascii=False, separators=(',', ':'))
    landuse_json = json.dumps(landuse_geojson, ensure_ascii=False, separators=(',', ':'))
    facilities_json = json.dumps(facilities_geojson, ensure_ascii=False, separators=(',', ':'))
    cctv_json = json.dumps(cctv_geojson, ensure_ascii=False, separators=(',', ':'))
    year_chips = ''.join(f'<span class="yearchip"><i style="background:{color}"></i>{year}: {year_counts[str(year)]:,}건</span>' for year, color in [(2023,'#2563eb'),(2024,'#e87516'),(2025,'#7c3aed')])
    html = '''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>강남구 역삼동 신고 위치와 환경 레이어</title><link rel="stylesheet" href="yeoksam_map_assets/leaflet.css"><style>
*{box-sizing:border-box}body{margin:0;background:#fff;color:#17283e;font:16px/1.65 "Malgun Gothic",sans-serif}main{max-width:1240px;margin:auto;padding:26px 24px 42px}h1{font-size:28px;line-height:1.35;margin:0 0 8px}p{margin:8px 0 14px}.meta,.caption{font-size:14px;color:#526277}#map{height:min(72vh,760px);min-height:500px;border:1px solid #9aabc0;margin:16px 0}.yearchips{display:flex;gap:10px 18px;flex-wrap:wrap;margin:12px 0}.yearchip{display:inline-flex;align-items:center;gap:7px;font-size:14px}.yearchip i{width:13px;height:13px;border-radius:50%;display:inline-block}.note{border-top:1px solid #9aabc0;padding-top:12px;margin-top:18px}.legend{display:flex;gap:12px 20px;flex-wrap:wrap;margin:12px 0}.legend span{display:inline-flex;align-items:center;gap:7px;font-size:14px}.swatch{width:13px;height:13px;border-radius:3px;display:inline-block}.linekey{width:24px;border-top:3px solid #f59e0b;display:inline-block}ul{padding-left:20px}@media(max-width:600px){main{padding:20px 14px}h1{font-size:23px}#map{height:65vh;min-height:430px}}
</style><script src="yeoksam_map_assets/leaflet.js"></script><script src="yeoksam_map_assets/leaflet_heat.min.js"></script></head><body><main><h1>강남구 역삼동 신고 위치와 환경 레이어</h1><p class="meta">2023-01-01~2025-09-30 · 역삼1동·역삼2동 · 신고기록 __TOTAL__건 · 고유 좌표 __UNIQUE__곳</p><p>레이어 메뉴에서 연도별 신고 점·밀도, 건축물 용도, 용도지역, 세부 도로구간, 도시계획시설 도로, 단속 CCTV 위치를 각각 켜고 끌 수 있습니다.</p><div class="yearchips">__YEAR_CHIPS__</div><div class="legend"><span><i class="swatch" style="background:#2f855a"></i>건축물 주거</span><span><i class="swatch" style="background:#e87516"></i>건축물 근린생활</span><span><i class="swatch" style="background:#7c3aed"></i>건축물 상업·업무</span><span><i class="swatch" style="background:#2563eb"></i>주거 용도지역</span><span><i class="swatch" style="background:#9333ea"></i>상업 용도지역</span><span><i class="swatch" style="background:#15803d"></i>녹지 용도지역</span><span><i class="linekey" style="border-color:#64748b"></i>도로폭 ≤4m</span><span><i class="linekey" style="border-color:#e87516"></i>도로폭 4~10m</span><span><i class="linekey" style="border-color:#b91c1c"></i>도로폭 &gt;10m</span><span><i class="swatch" style="border-radius:50%;background:#dc2626;border:2px solid #991b1b"></i>단속 CCTV</span></div><div id="map" role="img" aria-label="역삼동 연도별 신고 및 환경 레이어 지도"></div><div class="note"><b>자료와 해석 범위</b><ul><li>신고 위치: 서울 열린데이터광장 불법주정차 신고자료 OA-22189. 주소·정확한 시간·신고 ID는 지도에 넣지 않았습니다.</li><li>연도별 기록 수는 2023년·2024년·2025년(1~9월) __YEAR_COUNTS__입니다. 신고 자료의 수집 완전성이 독립적으로 확인된 것은 아닙니다.</li><li>2024-03-14~2024-12-31 날짜 필드는 접수일이 아닌 단속일 의미로 기록되어 연도별 반복성을 같은 기준으로 비교하기 어렵습니다. 해당 기간은 해석 주의가 필요합니다.</li><li>건축물 용도는 VWorld GIS건물통합정보(2026-10-09 자료)에서 가져왔습니다. 용도지역은 VWorld 국토계획 용도지역(도시지역) 자료로, 실제 토지이용과 구분되는 계획상 지정정보입니다.</li><li>세부 도로구간은 도로명주소 서울 자료의 ROAD_BT 폭 속성을 사용하고, 서울시 도로노선 정보 CSV의 유형·기능·규모·폭 구간을 도로명으로 연결했습니다. 기준은 2026년 수집자료이며 실제 현장 폭과 차이가 있을 수 있습니다.</li><li>도시계획시설 도로는 지정된 시설구역이며 실제 통행 가능한 도로 경계와 같다고 단정할 수 없습니다. 해당 레이어는 별도 토글입니다.</li><li>빨간 원은 CCTV 위치자료의 점으로, 등록 위치를 표시하며 현재 운영·작동 상태를 뜻하지 않습니다. 파일 기준일은 확인되지 않았습니다. 주소와 단속지점명은 지점 팝업에서 확인할 수 있습니다.</li><li>주차장 위치자료는 프로젝트에 아직 없어 지도에 포함하지 않았습니다. 환경 레이어는 신고 집중의 맥락 비교용이며 원인이나 정책효과를 뜻하지 않습니다.</li><li>행정동 경계는 2025-01-01 GeoJSON 기준입니다. 신고 좌표 datum 및 위치 정확도는 별도 검증되지 않았습니다. 환경자료는 2026년 기준으로 과거 신고시점과 차이가 있습니다.</li></ul><p class="caption">배경지도: VWorld(로컬 서버) 또는 OpenStreetMap. 건축물: 국토교통부 GIS건물통합정보 AL_D010_11_20261009. 용도지역: VWorld UQ111. 세부 도로선·폭: 도로명주소 도로구간_서울 TL_SPRD_MANAGE_11_202611; 도로노선 CSV 속성 연계. 도시계획시설 도로: VWorld UQ151. 단속 CCTV: 서울시 강남구 불법주정차 위반 단속 CCTV 위치정보 CSV (제공 기준일 미상). 좌표와 경계는 공간 비교용이며 측량자료가 아닙니다.</p></div></main><script>
const boundaryGeometries=__BOUNDARY__;
const yearCoords=__YEARS__;
const buildingData=__BUILDINGS__;
const roadData=__ROADS__;
const landuseData=__LANDUSE__;
const facilityData=__FACILITIES__;
const cctvData=__CCTV__;
const map=L.map('map',{preferCanvas:true});
const osm=L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© OpenStreetMap contributors'});
const baseLayers={'OpenStreetMap':osm};
if(['localhost','127.0.0.1'].includes(location.hostname)){
 const vworld=L.tileLayer('/tiles/{z}/{x}/{y}.png',{minZoom:7,maxZoom:18,attribution:'VWorld(국토교통부) · 공간정보 오픈플랫폼'});
 baseLayers['VWorld 배경지도']=vworld;
}
osm.addTo(map);
const boundary=L.geoJSON({type:'FeatureCollection',features:boundaryGeometries.map((geometry,i)=>({type:'Feature',properties:{name:i?'역삼2동':'역삼1동'},geometry}) )},{style:{color:'#075985',weight:3,fill:false,dashArray:'7 5'}}).addTo(map);
map.fitBounds(boundary.getBounds(),{padding:[12,12]});
const renderer=L.canvas({padding:.5});const colors={'2023':'#2563eb','2024':'#e87516','2025':'#7c3aed'};const overlays={};
for(const year of ['2023','2024','2025']){
 const points=L.layerGroup();for(const coord of yearCoords[year])L.circleMarker(coord,{renderer,radius:2.3,color:'#fff',weight:.5,fillColor:colors[year],fillOpacity:.76}).addTo(points);
 overlays[`신고 좌표 · ${year}년 (${yearCoords[year].length.toLocaleString()}건)`]=points;points.addTo(map);
 const pale={2023:'#dbeafe',2024:'#ffedd5',2025:'#ede9fe'}[year];
 const density=L.heatLayer(yearCoords[year],{radius:24,blur:20,maxZoom:17,minOpacity:.3,gradient:{0.15:pale,0.55:colors[year],1:colors[year]}});
 overlays[`신고 밀도 · ${year}년`]=density;
}
const usageColors={'주거':'#2f855a','근린생활':'#e87516','상업·업무':'#7c3aed','공공·교육·문화':'#0891b2','산업·물류':'#64748b','기타':'#94a3b8'};
map.createPane('environmentPane');map.getPane('environmentPane').style.zIndex=350;
map.createPane('roadPane');map.getPane('roadPane').style.zIndex=425;
map.createPane('cctvPane');map.getPane('cctvPane').style.zIndex=450;
const buildings=L.geoJSON(buildingData,{pane:'environmentPane',style:f=>({color:'#fff',weight:.5,fillColor:usageColors[f.properties.useGroup]||usageColors['기타'],fillOpacity:.48}),onEachFeature:(f,l)=>l.bindPopup(`<b>${f.properties.useName||'용도 미상'}</b><br>분류: ${f.properties.useGroup||'기타'}<br>용도 코드: ${f.properties.useCode||'없음'}`)});
overlays[`건축물 용도 (${buildingData.features.length.toLocaleString()}동)`]=buildings;
const zoneColor=n=>n.includes('상업')?'#9333ea':n.includes('공업')?'#dc2626':n.includes('녹지')?'#15803d':n.includes('주거')?'#2563eb':'#64748b';
const landuse=L.geoJSON(landuseData,{pane:'environmentPane',style:f=>({color:zoneColor(f.properties.name||''),weight:1.1,fillColor:zoneColor(f.properties.name||''),fillOpacity:.24}),onEachFeature:(f,l)=>l.bindPopup(`<b>${f.properties.name||'용도지역 미상'}</b><br>세부 코드: ${f.properties.classCode||'정보 없음'}<br>계획 면적: ${f.properties.areaM2?Math.round(f.properties.areaM2).toLocaleString()+'㎡':'정보 없음'}`)});
overlays[`용도지역(도시지역) (${landuseData.features.length.toLocaleString()}개)`]=landuse;
const facilities=L.geoJSON(facilityData,{pane:'environmentPane',style:f=>({color:'#0f766e',weight:1.5,fillColor:'#14b8a6',fillOpacity:.14}),onEachFeature:(f,l)=>l.bindPopup(`<b>도시계획시설 도로 · ${f.properties.name||'명칭 미상'}</b><br>도로 유형 코드: ${f.properties.roadType||'정보 없음'}<br>시설 코드: ${f.properties.classCode||'정보 없음'}`)});
overlays[`도시계획시설 도로 (${facilityData.features.length.toLocaleString()}개)`]=facilities;
const roadColor=v=>{const n=Number(v);return !n||n<=4?'#64748b':n<=6?'#eab308':n<=10?'#e87516':'#b91c1c'};
const roads=L.geoJSON(roadData,{pane:'roadPane',style:f=>({color:roadColor(f.properties.widthM),weight:2.3,opacity:.9}),onEachFeature:(f,l)=>l.bindPopup(`<b>${f.properties.name||'도로명 미상'}</b><br>도로폭: ${f.properties.widthM??'정보 없음'}m<br>노선 폭 구간: ${f.properties.widthCategory||'정보 없음'}<br>도로 유형: ${f.properties.roadType||'정보 없음'}<br>기능: ${f.properties.roadFunction||'정보 없음'}<br>규모: ${f.properties.roadSize||'정보 없음'}<br>구간 길이: ${f.properties.lengthM?Math.round(f.properties.lengthM)+'m':'정보 없음'}`)});
overlays[`세부 도로구간 · 도로폭 (${roadData.features.length.toLocaleString()}개)`]=roads;
const escapeHtml=value=>String(value||'정보 없음').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const cctvLayer=L.geoJSON(cctvData,{pane:'cctvPane',pointToLayer:(f,ll)=>L.circleMarker(ll,{pane:'cctvPane',radius:7,color:'#991b1b',weight:2,fillColor:'#dc2626',fillOpacity:.96}),onEachFeature:(f,l)=>l.bindPopup(`<b>${escapeHtml(f.properties.siteName)}</b><br>주소: ${escapeHtml(f.properties.address)}<br>현장 구분: ${escapeHtml(f.properties.siteType)}<br><span style="color:#526277">자료상 등록 위치 · 운영 상태 미확인</span>`)});
overlays[`불법주정차 단속 CCTV (${cctvData.features.length.toLocaleString()}개)`]=cctvLayer;
L.control.layers(baseLayers,overlays,{collapsed:true,position:'topright'}).addTo(map);
</script></body></html>'''
    html = (html.replace('__TOTAL__', f'{len(report_points):,}')
        .replace('__UNIQUE__', f"{report_points[['lon','lat']].drop_duplicates().shape[0]:,}")
        .replace('__YEAR_CHIPS__', year_chips)
        .replace('__YEAR_COUNTS__', ' · '.join(f'{y}: {year_counts[str(y)]:,}건' for y in [2023,2024,2025]))
        .replace('__BOUNDARY__', boundary_json).replace('__YEARS__', year_json)
        .replace('__BUILDINGS__', buildings_json).replace('__ROADS__', roads_json)
        .replace('__LANDUSE__', landuse_json).replace('__FACILITIES__', facilities_json)
        .replace('__CCTV__', cctv_json))
    (OUT / 'yeoksam_points.html').write_text(html, encoding='utf-8')
    print(json.dumps(metadata, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
