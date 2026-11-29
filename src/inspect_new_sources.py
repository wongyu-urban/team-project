from pathlib import Path
import zipfile,pandas as pd
E=Path(__file__).resolve().parents[1]/'추가 분석자료'
for f in E.iterdir():
 if any(k in f.name for k in ['상가(상권)','영역-상권']):
  with zipfile.ZipFile(f) as z:
   names=z.namelist(); decoded=[]
   for n in names:
    try: d=n.encode('cp437').decode('cp949')
    except: d=n
    decoded.append((n,d))
   print('\nZIP',f.name,decoded[:4])
   for n,d in decoded:
    if '서울' in d and n.endswith('.csv'):
     with z.open(n) as s:
      frame=pd.read_csv(s,nrows=2,encoding='utf-8-sig')
     print('SEOUL',d,frame.columns.tolist(),frame.to_dict('records')[:1]);break
 elif f.name in ['지하철역_GEOM (역사마스터).csv','서울시 공영주차장 안내 정보.csv','서울시 상권분석서비스(길단위인구-상권).csv','서울시 지하철 호선별 역별 시간대별 승하차 인원 정보.csv']:
  for enc in ['utf-8-sig','cp949']:
   try:df=pd.read_csv(f,encoding=enc,nrows=2);break
   except UnicodeDecodeError:pass
  print('\nCSV',f.name,enc,df.columns.tolist(),df.iloc[0].to_dict())
 elif '도보' in f.name:
  x=pd.ExcelFile(f);print('WALK',x.sheet_names)
  for s in x.sheet_names: print(pd.read_excel(f,sheet_name=s).head(3).to_dict('records'))
