from pathlib import Path
import pandas as pd
import html

def render():
    root=Path(__file__).resolve().parents[1]/'output/hotspot_candidates/matched_comparison'
    p=pd.read_csv(root/'selected_matched_controls.csv')
    balance=pd.read_csv(root/'balance.csv').set_index('metric')
    review=pd.read_csv(root/'pairs_for_review.csv')
    unmatched=pd.read_csv(root/'unmatched_candidates.csv')
    base='hotspot_candidates/matched_comparison/'
    def table(headers,rows):
        return '<div class="scroll"><table class="matched-summary-table"><thead><tr>'+''.join('<th>'+v+'</th>' for v in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(('<th>' if j==0 else '<td>')+str(v)+('</th>' if j==0 else '</td>') for j,v in enumerate(row))+'</tr>' for row in rows)+'</tbody></table></div>'
    method=table(['항목','재선정 내용'],[
      ('목적','비슷한 상업활동·건물 밀도 조건에서 거리 공간의 구성과 신고량의 관계를 살펴볼 조사 대상 선정'),
      ('맞춘 배경 조건','100m 내 전체 점포 수·음식업 비중·건물 바닥면적 비율, 최근접 역 대표점 거리'),
      ('나중에 조사할 공간 특성','보도·차도 분리, 진입 억제 시설, 주차구획, 지정 하역·승하차 공간, 건물 전면 후퇴 공간'),
      ('선정 방식','도로 위 261개 지점을 검토. 도로폭의 큰 범주를 맞추고 배경 차이가 작은 짝 선정. 신고량은 선정에 사용하지 않음'),
      ('공간 조건','기존 후보 중심에서 200m 이상, 새 비교지끼리 100m 이상 이격. 사용자 지정 제외 조건 유지'),
      ('결과',f'기존 후보 25곳 중 {len(p)}곳에 비교지 연결. 새 비교지는 M 번호로 구분하며 번호는 연결된 H 후보와 동일'),
    ])
    values=[]
    for key,label,mult,unit in [('shops_2025_100','전체 점포 수 · 2025.06',1,'개'),('food_share_2025_100','음식업 비중 · 2025.06',100,'%'),('building_cover_100','건물 바닥면적 비율',1,'%'),('nearest_station','역 대표점 직선거리',1,'m')]:
        r=balance.loc[key];values.append((label,f'{r.candidate_median*mult:,.1f}{unit}',f'{r.control_median*mult:,.1f}{unit}'))
    medians=table(['배경 조건','연결된 후보 23곳','새 비교지 23곳'],values)
    limits=table(['구분','내용'],[
      ('미선정 후보',', '.join(unmatched.label)+' — 현재 조건을 만족하는 비교지가 없어 무리하게 연결하지 않음'),
      ('추가 검토할 6쌍',', '.join(review.candidate_label)+' — 점포 수(+1)의 큰 값/작은 값 비율이 1.5배를 넘음'),
      ('현재 해석 범위','배경 조건이 가까운 잠정 조사 대상을 선정한 결과. 모든 짝이 완전히 유사하거나 공간 개선 효과가 입증된 것은 아님'),
      ('다음 작업','공공 통행 여부·영상 품질 확인, 공간 특성 판독 기준 마련, 일부 짝 중복 판독 후 조사 확대'),
    ])
    return f'''<section id="matched-update"><h2><span class="sectionno">09</span> 유사 조건 비교지 재선정 결과</h2><p>2026.11.30 업데이트 · 기존 C 비교군의 초기 분석에 이어, 신고량을 보지 않고 배경 조건으로 비교지를 다시 선정했습니다.</p>{method}<h3>배경 조건 비교</h3><p class="caption">연결된 23쌍의 중앙값입니다. 역 거리는 중심점 기준이며 다른 지표는 100m 주변 기준입니다. 집단의 중앙값이 비슷해도 개별 짝의 차이는 남을 수 있습니다.</p>{medians}<h3>후보와 새 비교지 지도</h3><p class="caption"><b>좌표 확인:</b> H 후보지·M 비교지 마커를 클릭하면 위도·경도가 표시됩니다. M 비교지는 도로명도 함께 표시하며 건물번호는 미확인입니다. 좌표 입력칸을 클릭해 전체 선택한 뒤 복사하세요. 지도 빈 곳을 클릭해도 해당 위치의 좌표를 확인할 수 있습니다.</p><iframe class="team-map" title="유사 조건 비교지 재선정 지도" src="{base}map.html?v=coordinates-20261130" loading="lazy"></iframe><p><a href="{base}map.html?v=coordinates-20261130">지도 크게 열기</a> · <a href="{base}index.html">짝별 수치와 상세 선정 기준</a></p><h3>남은 검토 사항</h3>{limits}<p class="caption">기존 7단계의 C 지도·수치는 초기 분석 기록입니다. 새 M 비교지는 위 지도에서 확인하세요. 신고 건수는 선정이 끝난 뒤 집계했고, 거리 공간 특성의 판독은 아직 수행하지 않았습니다.</p></section>'''

CSS='''.matched-summary-table{width:100%;border-collapse:collapse;font-size:16px;line-height:1.7;margin:14px 0 24px}.matched-summary-table th,.matched-summary-table td{padding:12px 14px;border-bottom:1px solid #cbd5e1;text-align:left;vertical-align:top}.matched-summary-table thead{background:#f1f5f9}.matched-summary-table tbody th{width:24%;min-width:120px}@media(max-width:700px){.matched-summary-table{min-width:540px}}'''

CSS += "#matched-update .team-map{height:1250px}@media(max-width:700px){#matched-update .team-map{height:1400px}}"
