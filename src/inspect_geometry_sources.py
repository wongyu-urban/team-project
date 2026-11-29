from pathlib import Path
import pandas as pd,geopandas as gpd,zipfile
R=Path(__file__).resolve().parents[1];E=R/'추가 분석자료';O=R/'data/processed/market_boundary';O.mkdir(exist_ok=True)
with zipfile.ZipFile(E/'서울시 상권분석서비스(영역-상권).zip') as z:
 for n in z.namelist():
  if Path(n).suffix.lower() in ['.shp','.dbf','.shx','.prj','.cpg']:(O/('market'+Path(n).suffix)).write_bytes(z.read(n))
g=gpd.read_file(O/'market.shp');print('MARKET',g.crs,g.columns.tolist(),g.drop(columns='geometry').head(2).to_dict('records'))
p=pd.read_csv(E/'서울시 공영주차장 안내 정보.csv',encoding='cp949');print('PARK',len(p),p[['위도','경도']].notna().sum().to_dict(),p['주소'].str.contains('강남').sum());print(p[p['주소'].str.contains('역삼',na=False)][['주차장명','주소','위도','경도','총 주차면']].to_string(index=False))
print(p[p.duplicated('주차장코드',False)][['주차장코드','주차장명','총 주차면','위도','경도']].head(12).to_string(index=False))
