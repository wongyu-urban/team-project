"""Derive preliminary Yeoksam report hotspots for map-based review."""
from pathlib import Path
import json
import pandas as pd
import geopandas as gpd
import folium
import matplotlib.pyplot as plt
from sklearn.cluster import DBSCAN

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data' / 'raw'
OUT = ROOT / 'output' / 'hotspot_candidates'
WORK = ROOT.parent
BOUNDARY = WORK / '20260907_1주차/code-main/code-main/lecture04_Living_Population/data/HangJeongDong_ver20250101.geojson'
START, END = '2023-01-01', '2025-09-30'
CRS_METRIC = 'EPSG:5179'


def repair_report_row(row):
    if len(row) > 5:
        return row[:2] + [','.join(row[2:-2])] + row[-2:]
    raise ValueError('Malformed report row')


def load_reports():
    frames = []
    for path in sorted(RAW.glob('reports_*.csv')):
        raw = path.read_bytes()
        if raw.count(b'\0') > 1000:
            print(f'Excluded corrupt source: {path.name}')
            continue
        frame = pd.read_csv(path, encoding='cp949', encoding_errors='replace', dtype=str,
                            **({'engine': 'python', 'on_bad_lines': repair_report_row} if path.name == 'reports_8.csv' else {}))
        frame = frame.iloc[:, :5].copy()
        frame.columns = ['date', 'time', 'address', 'lon', 'lat']
        frame['date'] = pd.to_datetime(frame['date'], format='%Y%m%d', errors='coerce')
        frame['lon'] = pd.to_numeric(frame['lon'], errors='coerce')
        frame['lat'] = pd.to_numeric(frame['lat'], errors='coerce')
        frame = frame[frame['date'].between(START, END)]
        frames.append(frame[['date', 'lon', 'lat']])
        print(f'Loaded {path.name}: {len(frame):,}', flush=True)
    return pd.concat(frames, ignore_index=True).dropna(subset=['date', 'lon', 'lat'])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    reports = load_reports()
    boundary_data = json.loads(BOUNDARY.read_text(encoding='utf-8'))
    selected = [f for f in boundary_data['features'] if f['properties'].get('adm_cd2') in {'1168064000', '1168065000'}]
    if len(selected) != 2:
        raise RuntimeError(f'Expected two Yeoksam boundaries; found {len(selected)}')
    from shapely.geometry import shape
    boundary = gpd.GeoSeries([shape(f['geometry']) for f in selected], crs='EPSG:4326').union_all()
    points = gpd.GeoDataFrame(reports, geometry=gpd.points_from_xy(reports.lon, reports.lat), crs='EPSG:4326')
    points = points[points.geometry.intersects(boundary)].copy()
    points['year'] = points.date.dt.year
    # Identical recorded coordinates are aggregated, while every report remains a weight.
    grouped = points.groupby(['lon', 'lat'], as_index=False).agg(
        reports=('date', 'size'),
        y2023=('year', lambda s: int((s == 2023).sum())),
        y2024=('year', lambda s: int((s == 2024).sum())),
        y2025=('year', lambda s: int((s == 2025).sum())),
    )
    gdf = gpd.GeoDataFrame(grouped, geometry=gpd.points_from_xy(grouped.lon, grouped.lat), crs='EPSG:4326').to_crs(CRS_METRIC)
    coords = list(zip(gdf.geometry.x, gdf.geometry.y))
    results = {}
    candidate_sets = {}
    for radius in (20, 25, 30, 50):
        labels = DBSCAN(eps=radius, min_samples=50, metric='euclidean', algorithm='kd_tree').fit_predict(coords, sample_weight=gdf['reports'].to_numpy())
        work = gdf.assign(cluster=labels)
        clusters = []
        for label, group in work[work.cluster >= 0].groupby('cluster'):
            weights = group.reports.to_numpy()
            total = int(weights.sum())
            center_x = float((group.geometry.x.to_numpy() * weights).sum() / total)
            center_y = float((group.geometry.y.to_numpy() * weights).sum() / total)
            center = gpd.GeoSeries.from_xy([center_x], [center_y], crs=CRS_METRIC).to_crs(4326).iloc[0]
            extent_x = float(group.geometry.x.max() - group.geometry.x.min())
            extent_y = float(group.geometry.y.max() - group.geometry.y.min())
            max_distance = float((((group.geometry.x.to_numpy() - center_x) ** 2 + (group.geometry.y.to_numpy() - center_y) ** 2) ** .5).max())
            annual = {str(y): int(group[f'y{y}'].sum()) for y in (2023, 2024, 2025)}
            years_active = sum(v > 0 for v in annual.values())
            clusters.append({'cluster_id': f'{radius}m-{int(label)+1:03d}', 'radius_m': radius,
                             'reports': total, 'unique_coordinates': int(len(group)), 'years_active': years_active,
                             'reports_2023': annual['2023'], 'reports_2024': annual['2024'], 'reports_2025': annual['2025'],
                             'bbox_width_m': round(extent_x, 1), 'bbox_height_m': round(extent_y, 1),
                             'max_distance_from_weighted_center_m': round(max_distance, 1),
                             'lon': float(center.x), 'lat': float(center.y)})
        frame = pd.DataFrame(clusters).sort_values(['reports', 'years_active'], ascending=False).reset_index(drop=True)
        frame['rank'] = frame.index + 1
        frame.to_csv(OUT / f'clusters_{radius}m.csv', index=False, encoding='utf-8-sig')
        # Candidate review set: recurring in >=2 calendar years; rank by count, retain top 25.
        selected_frame = frame[frame.years_active >= 2].head(25).copy()
        candidate_sets[radius] = selected_frame
        if radius == 30:
            selected_labels = {int(value.split('-')[-1]) - 1 for value in selected_frame.cluster_id}
            members = work[work.cluster.isin(selected_labels)].copy()
            members['cluster_id'] = members.cluster.map(lambda value: f'30m-{int(value)+1:03d}')
            members[['cluster_id','lon','lat','reports','y2023','y2024','y2025']].to_csv(
                OUT / 'candidate_coordinates_30m.csv', index=False, encoding='utf-8-sig')
        results[str(radius)] = {'clusters': int(len(frame)), 'noise_coordinate_count': int((labels == -1).sum()),
                                'clustered_reports': int(work.loc[work.cluster >= 0, 'reports'].sum()),
                                'candidates_recurring_2plus_years': int((frame.years_active >= 2).sum()),
                                'top_10': frame.head(10).to_dict(orient='records')}
    # Use 30m as a preliminary walkable-block scale; 50m collapses most of the dong into one cluster.
    candidates = candidate_sets[30].copy()
    candidates.to_csv(OUT / 'candidate_points_30m.csv', index=False, encoding='utf-8-sig')
    marker_map = folium.Map(location=[37.50, 127.04], zoom_start=14, tiles='OpenStreetMap', control_scale=True)
    folium.GeoJson({'type': 'Feature', 'geometry': boundary.__geo_interface__, 'properties': {}},
                   name='역삼동 분석 경계', style_function=lambda _: {'color': '#222', 'weight': 2, 'fillOpacity': 0}).add_to(marker_map)
    for row in candidates.itertuples(index=False):
        popup = (f'<b>{row.cluster_id}</b><br>후보 순위: {row.rank}<br>신고기록: {row.reports:,}건<br>'
                 f'좌표수: {row.unique_coordinates:,}<br>관측 연도: {row.years_active}/3<br>'
                 f'2023 {row.reports_2023:,} · 2024 {row.reports_2024:,} · 2025 {row.reports_2025:,}')
        folium.CircleMarker([row.lat, row.lon], radius=min(14, 5 + (row.reports / candidates.reports.max()) * 9),
                            color='#a51c30', fill=True, fill_color='#e76f51', fill_opacity=.78,
                            tooltip=f'{row.cluster_id} · {row.reports:,}건', popup=popup).add_to(marker_map)
    folium.LayerControl(collapsed=False).add_to(marker_map)
    marker_map.save(str(OUT / 'candidate_review_map.html'))
    plt.rcParams['font.family'] = 'Malgun Gothic'
    plt.rcParams['axes.unicode_minus'] = False
    boundary_gdf = gpd.GeoDataFrame(geometry=[boundary], crs='EPSG:4326').to_crs(CRS_METRIC)
    cand_gdf = gpd.GeoDataFrame(candidates, geometry=gpd.points_from_xy(candidates.lon, candidates.lat), crs='EPSG:4326').to_crs(CRS_METRIC)
    x0, y0, _, _ = boundary_gdf.total_bounds
    boundary_plot = boundary_gdf.translate(xoff=-x0, yoff=-y0)
    fig, ax = plt.subplots(figsize=(12, 10), dpi=160)
    boundary_plot.boundary.plot(ax=ax, color='#333333', linewidth=1.3)
    px = cand_gdf.geometry.x - x0
    py = cand_gdf.geometry.y - y0
    scatter = ax.scatter(px, py, c=cand_gdf['reports'],
                         s=30 + 150 * cand_gdf['reports'] / cand_gdf['reports'].max(),
                         cmap='YlOrRd', edgecolor='#333333', linewidth=.5, alpha=.88, zorder=3)
    for row in cand_gdf.sort_values('rank').head(15).itertuples(index=False):
        ax.annotate(str(row.rank), (row.geometry.x - x0, row.geometry.y - y0), xytext=(4, 4),
                    textcoords='offset points', fontsize=8, fontweight='bold', color='#181818')
    ax.set_title('역삼동 신고 핫스팟 후보 · DBSCAN 30m\n상위 25개 반복 후보 | 원 크기·색상은 신고기록 수 | 숫자는 상위 15위',
                 loc='left', fontsize=14, linespacing=1.6, pad=20)
    ax.set_xlabel('분석영역 서남쪽 기준 동향 거리 (km)')
    ax.set_ylabel('분석영역 서남쪽 기준 북향 거리 (km)')
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda value, _: f'{value/1000:.1f}'))
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda value, _: f'{value/1000:.1f}'))
    ax.grid(color='#dddddd', linewidth=.5, alpha=.7)
    ax.set_aspect('equal', adjustable='datalim')
    cbar = fig.colorbar(scatter, ax=ax, shrink=.75, pad=.02)
    cbar.set_label('신고기록 수', rotation=270, labelpad=18)
    fig.subplots_adjust(top=.88, right=.88, left=.13, bottom=.12)
    fig.savefig(OUT / 'candidate_map_overview.png', bbox_inches='tight')
    plt.close(fig)
    (OUT / 'summary.json').write_text(json.dumps({
        'period': f'{START}~{END}', 'area': 'Yeoksam 1-dong + Yeoksam 2-dong',
        'report_rows_in_area': int(len(points)), 'unique_exact_coordinates': int(len(grouped)),
        'method': 'DBSCAN over EPSG:5179 unique recorded coordinates; eps 20m/25m/30m/50m; min_samples=50 weighted by report count',
        'selection_rule': '30m preliminary set: clusters reported in at least two of 2023, 2024, 2025; top 25 by total report rows',
        'excluded_sources': ['reports_8.csv (corrupt NUL/malformed file; quarantined previously)'],
        'limitations': ['DBSCAN can chain adjacent dense blocks; inspect each cluster extent and road-network context before defining final sites',
                        '2024-03-14~2024-12-31 date-field coverage is missing/uncertain in source audit',
                        '2025 contains only Jan-Sep', 'report type and unique report ID are unavailable',
                        'coordinate datum/positional accuracy is not certified',
                        'cluster totals count source rows and may include repeated records at the same coordinate',
                        'cluster boundaries are exploratory and not final field sites'],
        'sensitivity': results
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'rows': len(points), 'unique_coordinates': len(grouped), 'sensitivity': {k: {x: v[x] for x in ['clusters','noise_coordinate_count','clustered_reports','candidates_recurring_2plus_years']} for k,v in results.items()}, 'candidate_count': len(candidates), 'outputs': str(OUT)}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
