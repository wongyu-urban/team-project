from pathlib import Path
import pandas as pd
import html

def parking_payload(root):
    national=pd.read_csv(root/'output/candidate_analysis/parking_near_candidates.csv')
    extra=pd.read_csv(root/'output/hotspot_candidates/enrichment/public_parking_joined.csv')
    def text(v):return '자료 없음' if pd.isna(v) else html.escape(str(v))
    def value(v):return '자료 없음' if pd.isna(v) else f'{float(v):,.0f}'
    result={}
    for key,df in [('registeredParking',national),('additionalParking',extra)]:
        records=[]
        for _,r in df.iterrows():
            if pd.isna(r['위도']) or pd.isna(r['경도']):continue
            if key=='registeredParking':
                detail=f"<b>{text(r['주차장명'])}</b><br>출처: 전국주차장정보표준데이터<br>구분·유형: {text(r['주차장구분'])} / {text(r['주차장유형'])}<br>등록 주차면: {value(r['capacity'])}면<br>주소: {text(r['소재지도로명주소'])}<br>요금: {text(r['요금정보'])}<br>기본요금: {value(r['주차기본시간'])}분 / {value(r['주차기본요금'])}원<br>평일 운영: {text(r['평일운영시작시각'])}–{text(r['평일운영종료시각'])}<br>자료 기준일: {text(r['데이터기준일자'])}"
            else:
                detail=f"<b>{text(r['주차장명'])}</b><br>출처: 추가 공영주차장 안내자료<br>유형: {text(r['주차장 종류명'])}<br>자료상 확인 주차면: {value(r['총 주차면'])}면<br>주소: {text(r['주소'])}<br>기본요금: {value(r['기본 주차 시간(분 단위)'])}분 / {value(r['기본 주차 요금'])}원<br>동기화 시점: {text(r['최종데이터 동기화 시간'])}<br>좌표 확인: {'지번주소 일치로 연결' if r['coordinate_source']=='exact cadastral address match' else '제공 좌표'}<br>기존 전국자료와 중복될 수 있어 합산하지 않습니다."
            detail+='<br><small>실시간 빈자리·현재 운영 여부가 아닌 자료상 정보입니다.</small>'
            records.append({'lat':float(r['위도']),'lon':float(r['경도']),'name':str(r['주차장명']),'popup':detail})
        result[key]=records
    return result

SCRIPT='''function parkingLayer(records,extra){const layer=L.layerGroup();for(const p of records){L.marker([p.lat,p.lon],{icon:L.divIcon({className:'parking-marker',iconSize:[26,26],iconAnchor:extra?[0,26]:[13,13],html:`<span style="display:block;background:${extra?'#be123c':'#334155'};color:white;border:2px solid white;border-radius:50%;box-shadow:0 0 2px #222;font:bold 13px/22px sans-serif;text-align:center">${extra?'P+':'P'}</span>`}),zIndexOffset:400}).bindTooltip(safe(p.name)).bindPopup(p.popup).addTo(layer)}return layer.addTo(map)}const registeredParking=parkingLayer(D.registeredParking,false),additionalParking=parkingLayer(D.additionalParking,true);'''
