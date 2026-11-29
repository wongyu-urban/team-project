"""Illustrative environmental profile around provisional Yeoksam hotspot centers."""
from pathlib import Path
import json
import pandas as pd
import geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output' / 'hotspot_candidates'
MAP_HTML = ROOT / 'output' / 'yeoksam_points.html'
CRS_METRIC = 'EPSG:5179'


def embedded_geojson(page, variable, next_variable=None):
    start = page.index(f'const {variable}=') + len(f'const {variable}=')
    return json.JSONDecoder().raw_decode(page[start:])[0]


def layer_gdf(data, source_crs='EPSG:4326'):
    return gpd.GeoDataFrame.from_features(data['features'], crs=source_crs).to_crs(CRS_METRIC)


def clipped_features(layer, buffer_geom):
    idx = layer.sindex.query(buffer_geom, predicate='intersects')
    return layer.iloc[idx]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    page = MAP_HTML.read_text(encoding='utf-8')
    layers = {
        'buildings': layer_gdf(embedded_geojson(page, 'buildingData', 'roadData')),
        'roads': layer_gdf(embedded_geojson(page, 'roadData', 'landuseData')),
        'landuse': layer_gdf(embedded_geojson(page, 'landuseData', 'facilityData')),
        'cctv': layer_gdf(embedded_geojson(page, 'cctvData', 'boundaryData')),
    }
    candidates = pd.read_csv(OUT / 'candidate_points_30m.csv')
    centers = gpd.GeoDataFrame(candidates,
        geometry=gpd.points_from_xy(candidates.lon, candidates.lat), crs='EPSG:4326').to_crs(CRS_METRIC)
    rows = []
    for spot in centers.itertuples(index=False):
        for radius in (50, 100):
            buffer_geom = spot.geometry.buffer(radius)
            area_km2 = buffer_geom.area / 1_000_000
            record = {'rank': int(spot.rank), 'cluster_id': spot.cluster_id,
                      'reports_total': int(spot.reports), 'reports_2023': int(spot.reports_2023),
                      'reports_2024': int(spot.reports_2024), 'reports_2025': int(spot.reports_2025),
                      'center_lon': float(spot.lon), 'center_lat': float(spot.lat),
                      'cluster_bbox_width_m': float(spot.bbox_width_m),
                      'cluster_bbox_height_m': float(spot.bbox_height_m),
                      'buffer_radius_m': radius, 'buffer_area_km2': area_km2}

            buildings = clipped_features(layers['buildings'], buffer_geom)
            if len(buildings):
                clipped_area = buildings.geometry.intersection(buffer_geom).area
                profile = pd.DataFrame({'use_group': buildings['useGroup'].fillna('미상'), 'area': clipped_area})
                use_area = profile.groupby('use_group').area.sum().sort_values(ascending=False)
                record['building_intersections'] = int(len(buildings))
                record['building_footprint_m2'] = float(use_area.sum())
                record['building_footprint_share_pct'] = float(use_area.sum() / buffer_geom.area * 100)
                record['largest_building_use_group'] = str(use_area.index[0])
                record['largest_building_use_share_pct'] = float(use_area.iloc[0] / use_area.sum() * 100)
            else:
                record.update({'building_intersections': 0, 'building_footprint_m2': 0.0,
                               'building_footprint_share_pct': 0.0,
                               'largest_building_use_group': '없음', 'largest_building_use_share_pct': 0.0})

            zoning = clipped_features(layers['landuse'], buffer_geom)
            if len(zoning):
                zone_area = pd.DataFrame({'zone': zoning['name'].fillna('미상'),
                    'area': zoning.geometry.intersection(buffer_geom).area}).groupby('zone').area.sum().sort_values(ascending=False)
                record['zoning_intersections'] = int(len(zoning))
                record['dominant_zoning'] = str(zone_area.index[0])
                record['dominant_zoning_share_pct'] = float(zone_area.iloc[0] / zone_area.sum() * 100) if zone_area.sum() else 0.0
            else:
                record.update({'zoning_intersections': 0, 'dominant_zoning': '자료 없음', 'dominant_zoning_share_pct': 0.0})

            roads = clipped_features(layers['roads'], buffer_geom)
            if len(roads):
                clipped_length = roads.geometry.intersection(buffer_geom).length
                width = pd.to_numeric(roads['widthM'], errors='coerce')
                valid = width.notna() & (clipped_length > 0)
                record['road_segments_intersecting'] = int((clipped_length > 0).sum())
                record['road_centerline_length_km'] = float(clipped_length.sum() / 1000)
                record['length_weighted_road_width_m'] = float((width[valid] * clipped_length[valid]).sum() / clipped_length[valid].sum()) if valid.any() else None
            else:
                record.update({'road_segments_intersecting': 0, 'road_centerline_length_km': 0.0,
                               'length_weighted_road_width_m': None})

            distances = layers['cctv'].geometry.distance(spot.geometry)
            record['registered_cctv_within_radius'] = int((distances <= radius).sum())
            record['nearest_registered_cctv_m'] = float(distances.min()) if len(distances) else None
            record['parking_facility_data_available'] = False
            rows.append(record)

    result = pd.DataFrame(rows)
    result.to_csv(OUT / 'environment_profile_preview.csv', index=False, encoding='utf-8-sig')
    top = result[result.buffer_radius_m.eq(100)].sort_values('rank').head(5)
    note = [
        '# 역삼동 핫스팟 후보 환경 프로파일 예시', '',
        '이 표는 팀 검토 전 현재 후보 25개에 환경정보를 어떻게 붙일지 보여주는 형식 예시다. 확정 분석이나 유형 판정이 아니다.',
        '',
        '## 공간 단위',
        '- 후보 ID의 신고량 가중 중심점에서 반경 50m·100m 원형 버퍼를 각각 만들었다.',
        '- 군집 전체 범위가 아닌 중심점 주변의 예비 요약이므로, 넓거나 여러 블록을 포함하는 후보는 실제 신고좌표·도로구간을 확인한 뒤 재산출해야 한다.',
        '',
        '## 후보별로 붙인 환경 항목',
        '- 건물: 버퍼에 걸친 건축물 수, 건축면적 합계, 용도그룹 구성비',
        '- 토지이용계획: 버퍼 안 용도지역 면적 비중과 우세 용도지역',
        '- 도로: 교차 도로구간 수, 버퍼 안 중심선 길이, 길이 가중 도로폭',
        '- 단속 CCTV: 50m·100m 안 등록 지점 수와 최근접 거리',
        '- 주차장: 현재 분석에 사용할 수 있는 공간 레이어가 없어 미포함. 강남구 전체 목록, 좌표 품질, 운영·용량 기준을 확인한 뒤 결합해야 한다.',
        '',
        '## 상위 5개 후보 · 중심점 100m 예시',
        '| 순위 | 후보 ID | 신고기록 | 건물 수 | 우세 건물용도 | 우세 용도지역 | 도로폭 가중평균 | CCTV 수 | 최근접 CCTV |',
        '|---:|---|---:|---:|---|---|---:|---:|---:|',
    ]
    for r in top.itertuples(index=False):
        width = f'{r.length_weighted_road_width_m:.1f}m' if pd.notna(r.length_weighted_road_width_m) else '미상'
        nearest = f'{r.nearest_registered_cctv_m:.0f}m' if pd.notna(r.nearest_registered_cctv_m) else '미상'
        note.append(f'| {r.rank} | {r.cluster_id} | {r.reports_total:,} | {r.building_intersections} | {r.largest_building_use_group} ({r.largest_building_use_share_pct:.0f}%) | {r.dominant_zoning} | {width} | {r.registered_cctv_within_radius} | {nearest} |')
    note += ['',
        '## 해석 순서',
        '1. 지도와 후보 좌표를 대조해 각 군집이 실제로 하나의 장소인지 확인한다.',
        '2. 50m·100m 결과를 비교해 버퍼 크기에 따른 환경 프로파일 변화가 큰지 확인한다.',
        '3. 후보들끼리 환경 조합을 비교해 상업·업무 우세형, 좁은 도로 인접형 등 결과에서 지지되는 유형을 정리한다.',
        '4. 핫스팟만 보면 도시 전체나 역삼동의 일반 환경과 다르다고 단정할 수 없으므로, 도로유형·용도지역 등이 비슷한 비핫스팟 비교지점을 추가한다.',
        '',
        '## 한계',
        '- 환경 레이어는 2026년 기준 자료이므로 2023~2025년 신고 시점과 일치하지 않을 수 있다.',
        '- 도로폭은 도로구간 데이터 속성값이며 현장 실측 폭이 아니다. 계획 용도지역도 실제 이용 현황과 다르다.',
        '- CCTV는 등록 위치만 있으며 운영상태·기준일이 확인되지 않았다. 가까운 CCTV가 신고를 유발하거나 억제했다고 해석하지 않는다.',
        '- 신고자료의 2024년 날짜 필드 공백·의미 문제와 2025년 부분연도 한계가 남아 있다.',
        '- 신고 유형·고유 ID가 없으므로 기록 수는 실제 위반량과 같지 않다.',
    ]
    (OUT / 'environment_profile_preview.md').write_text('\n'.join(note), encoding='utf-8')
    print(f'Wrote {len(result)} candidate-buffer profiles to {OUT}')


if __name__ == '__main__':
    main()
