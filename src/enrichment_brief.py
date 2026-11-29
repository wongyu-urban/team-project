import json,re
import pandas as pd

def integrate(v,s1,s4,s6,s7,s8):
    folder=v['O']/'hotspot_candidates/enrichment'
    if not (folder/'additional_summary.csv').exists():return s1,s4,s6,s7,s8
    a=json.loads((folder/'source_audit.json').read_text('utf8'));d=pd.read_csv(folder/'additional_summary.csv')
    rows=[
      ('상가·업종','2024·2025·2026년 6월 서울 CSV','업소번호 중복 정리 → 좌표와 50·100·250m 버퍼 교차 → 전체·음식·소매 점포 수','2023년 없음. 2026년은 사후 참고. 연도별 업소 수 변화에는 수록 범위 변화도 포함될 수 있음.'),
      ('버스 승하차','2024·2025·2026년 6월 CSV + 2026.11 정류소 좌표','정류장 ID 연결 → 50·100·250m 승차·하차 합계. 후보와 비후보 모두 계산','모든 파일에 6월 30일이 존재하나 정류장별 관측일은 다를 수 있음. 과거 위치가 아니며 ID 미연결분이 있음.'),
      ('지하철 위치·승하차','역사마스터 + 역별 시간대별 승하차 CSV','역명 정규화 → 호선별 승차 합산 → 최근접 역 대표점 거리·6월 승차량','역 좌표는 출입구가 아님. 동일 역을 공유하는 지점이 있어 독립적인 이용량이 아님.'),
      ('상권 경계·유동인구','영역-상권 SHP + 길단위인구-상권 CSV','EPSG:5181→5179 변환 → 중심점이 속한 최소 면적 상권 → 상권 코드로 2024·2025·2026년 2분기 연결',f"50곳 중 {a['market']['covered_sites']}곳 연결. 7곳은 결측. 상권 전체 맥락값이며 50·100m 인구가 아님."),
      ('공영주차장 운영정보','강남구 공영주차장 CSV + 기존 전국주차장 주소',f"153행을 주차장코드 기준 {a['public_parking']['rows']}개 시설로 정리. 원좌표 {a['public_parking']['coordinates_original']}개·지번주소 정확일치 보완 {a['public_parking']['recovered_exact_address']}개 시설만 공간 결합",f"좌표 미확정 {a['public_parking']['unresolved']}개 시설(역삼동 주요 7곳 포함). 요금·운영시간은 연결 CSV에 보존. 기존 주차장 수와 합산하지 않음."),
      ('도보 네트워크','링크노드유형코드.xlsx','미결합: 코드의 뜻을 설명하는 표이며 실제 노드 좌표·연결선이 없음','경로거리 분석에는 실제 노드·링크 데이터가 필요함.'),
    ]
    table='<div class="scroll"><table class="compact-table"><thead><tr><th>자료</th><th>확보 파일·시점</th><th>결합 방식·계산 지표</th><th>한계</th></tr></thead><tbody>'+''.join(f'<tr><th>{x}</th><td>{y}</td><td>{z}</td><td>{w}</td></tr>' for x,y,z,w in rows)+'</tbody></table></div>'
    # Replace the old data inventory rather than leaving stale unjoined notices.
    base=[r for r in v['dataset_rows'] if not any(k in r[0] for k in ['버스','행정동 유동인구'])]
    old='<div class="scroll"><table class="compact-table"><thead><tr><th>기존 자료</th><th>내용</th><th>결합</th><th>한계</th></tr></thead><tbody>'+''.join(f'<tr><th>{n}</th><td>{src}</td><td>{join}</td><td>{note}</td></tr>' for n,src,join,note in base)+'</tbody></table></div>'
    s1='<section id="stage-1"><h2><span class="sectionno">01</span>확보한 자료</h2><p>신고·행정동 경계·건물·도로·용도지역·등록 주차장·CCTV에 상가업종, 과거 6월 버스 승하차, 역 좌표, 상권 경계를 추가했습니다. 새 자료의 기준일과 연결 방식은 04 시설데이터 결합에서 확인할 수 있습니다.</p><p class="caption">상가·버스는 2024·2025·2026년 6월이며 2023년 파일은 없습니다. 2026년은 신고기간 이후 참고값입니다. 도보 파일은 코드 설명표만 있어 경로를 계산할 수 없습니다. 행정동 인구는 이번 지점 비교에 포함하지 않았습니다.</p><details><summary>기존 자료 출처와 결합 방식</summary>'+old+'</details></section>'
    s4=s4.replace('<iframe ', '<h3>이번에 결합한 자료</h3>'+table+'<p>아래 지도 왼쪽 상단의 추가 레이어 메뉴에서 <b>2025.06 상가·업종, 지하철역 대표점, 상권 경계, 좌표 확인 공영주차장</b>을 켤 수 있습니다. 기존 시설·신고 메뉴는 오른쪽에 있습니다.</p><iframe ',1)
    s4=s4.replace('주차장과 버스자료는 후보지별 거리·반경 집계에 추가 결합했습니다.','추가 자료는 동일한 후보 25곳·비후보 25곳에 연결했습니다. 상권 유동인구는 버퍼 집계와 구분한 맥락값입니다.')
    s4=s4.replace('상가·업종, 지하철역 대표점','상가·업종, 버스정류장, 지하철역 대표점')
    s4=s4.replace('기존 주차장 수와 합산하지 않음.','기존 주차장 수와 합산하지 않음. 반복 1면 행은 서로 다른 좌표를 집계하고 대표위치는 중앙값 사용. 0은 시설 부재가 아닌 위치 확인자료 내 값.')
    s6=s6.replace('hotspot_candidates/candidate_transit_review.html','hotspot_candidates/enrichment/index.html').replace('25개 후보 대중교통 상세 비교','추가 시설자료·교통 지표 상세 비교').replace('hotspot_candidates/candidate_environment_with_transit.csv','hotspot_candidates/enrichment/environment_comparison_integrated.csv')
    selected=d[((d.radius==100)&d.metric.isin(['shops_2024','shops_2025','shops_2026','food_2025','retail_2025','nearest_station']))|((d.radius==250)&d.metric.isin(['board_2024','board_2025','board_2026']))]
    result='<div class="scroll"><table class="compact-table"><thead><tr><th>반경</th><th>추가 지표</th><th>후보 중앙값 (n)</th><th>비후보 중앙값 (n)</th><th>분포 차이 δ</th></tr></thead><tbody>'+''.join(f'<tr><td>{r.radius}m</td><th>{r.label}</th><td>{r.candidate_median:,.1f} ({r.candidate_n})</td><td>{r.control_median:,.1f} ({r.control_n})</td><td>{r.delta:+.2f}</td></tr>' for r in selected.itertuples())+'</tbody></table></div>'
    food=d[(d.radius==100)&(d.metric=='food_2025')].iloc[0];shops=d[(d.radius==100)&(d.metric=='shops_2025')].iloc[0]
    extra=f'''<h3>추가 자료로 확인한 점포·교통 환경 차이</h3><p>2025년 6월 기준 100m 전체 점포 수 중앙값은 후보 <b>{shops.candidate_median:.0f}개</b>, 비후보 <b>{shops.control_median:.0f}개</b>입니다. 음식업은 <b>{food.candidate_median:.0f}개 대 {food.control_median:.0f}개</b>로 후보 쪽이 높습니다. 2024년 스냅샷에서도 점포 수 차이는 같은 방향입니다. 건물의 지면 점유뿐 아니라 점포·음식업 집중도 함께 검토할 근거가 생겼습니다.</p>{result}<a href="hotspot_candidates/enrichment/additional_100.svg"><img class="mapimg" src="hotspot_candidates/enrichment/additional_100.svg" alt="상가·음식업·소매업과 역 접근성의 후보 비후보 분포"></a><p class="caption">점포는 층별 업소를 포함하며 노상 점포나 1층 영업만을 뜻하지 않습니다. δ는 집단 분포의 차이 크기이며 인과효과·유의확률이 아닙니다. 2026년은 사후 참고값입니다. 연도별 수록 규모의 차이를 실제 개업 증가로 해석하지 않습니다. 버스 합계는 2026년 위치와 연결된 정류장 중 관측된 값이며 미연결 ID가 있습니다.</p><details><summary>50m 추가지표 분포</summary><img class="mapimg" src="hotspot_candidates/enrichment/additional_50.svg" alt="50m 추가지표 분포"></details><p><a href="hotspot_candidates/enrichment/index.html">전체 추가 비교표·결합 한계</a> · <a href="hotspot_candidates/enrichment/environment_comparison_integrated.csv">기존+추가 환경 통합 CSV</a> · <a href="hotspot_candidates/enrichment/source_audit.json">좌표·기간·결측 점검 기록</a></p>'''
    s7=s7.replace('</section>',extra+'</section>')
    s7=s7.replace('승하차·노선 운행량은 이번 집단 비교에는 미포함입니다.','6월 버스 승하차 비교는 아래 추가 결과에 포함했으며, 주간 노선 운행량은 기존 후보 분석에만 포함됩니다.')
    s8=s8.replace('신고기간에 맞는 교통자료, 역 출입구·상권 경계, 보행망 거리를 확보해 추가 비교합니다.','2023년 상가·교통자료, 과거 정류장 위치, 실제 역 출입구와 도보 노드·링크를 확보합니다. 미확정 공영주차장 좌표를 보완합니다.')
    return s1,s4,s6,s7,s8
