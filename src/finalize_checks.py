from pathlib import Path
import json,re,hashlib,importlib.metadata
import pandas as pd,numpy as np
from dotenv import dotenv_values
ROOT=Path(__file__).resolve().parents[1];P=ROOT/'data/processed'
# Update coverage diagnostic to a past-only rule; prove the included sample is unchanged.
d=pd.read_csv(P/'daily.csv');r=d['count']/d['count'].rolling(28,min_periods=7).median().shift(1)
s=(r<.2)|(r>3)|d['count'].eq(0)
assert s.equals(d.suspect),'Coverage sample changed; rerun full analysis'
d['ratio_to_local_median']=r;d.to_csv(P/'daily.csv',index=False,encoding='utf-8-sig')
c=json.loads((P/'coverage.json').read_text('utf8'));c['rule']='7 observed dates; no day below 20% or above 300% of preceding 28-day median, shifted one day. No future values. Provider completeness not independently certified.';(P/'coverage.json').write_text(json.dumps(c,ensure_ascii=False,indent=2),encoding='utf8')
q=json.loads((P/'quality.json').read_text('utf8'))
assert pd.read_csv(P/'monthly.csv')['count'].sum()==q['analysis_rows']
assert pd.read_csv(P/'district_counts.csv')['count'].sum()==q['spatial_rows']
for mode in ['month','weekday','hour']:
    x=pd.read_csv(P/f'map_{mode}.csv');expected=q['spatial_rows']-(q['hour_missing'] if mode=='hour' else 0)
    assert x['count'].sum()==expected,(mode,x['count'].sum(),expected)
    assert x.g500.notna().all()
for size in [250,500,1000]:
    g=json.loads((P/f'grid_{size}.geojson').read_text('utf8'))
    assert sum(f['properties']['count'] for f in g['features'])==q['spatial_rows']
secrets=[v for v in dotenv_values(ROOT/'.env').values() if v]
scanned=0
for folder in ['output','src','notebooks']:
    for p in (ROOT/folder).rglob('*'):
        if p.suffix in ['.html','.py','.ipynb','.md','.json']:
            text=p.read_text('utf8');assert not any(s in text for s in secrets),f'Credential found in {p.name}';scanned+=1
versions={m:importlib.metadata.version(m) for m in ['pandas','numpy','requests','python-dotenv','geopandas','shapely','pyproj','scikit-learn','matplotlib','folium','nbformat']}
(ROOT/'requirements-lock.txt').write_text('\n'.join(k+'=='+v for k,v in versions.items())+'\n',encoding='utf8')
result={'monthly_equals_source':True,'district_equals_spatial_source':True,'all_grid_scales_equal_spatial_source':True,'map_cube_totals_verified':True,'past_only_coverage_same_samples':True,'credential_scan_files':scanned,'credential_leaks':0,'api_q4_vs_csv':'CSV quarantined, not forced to API count','versions':versions}
(P/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(result,ensure_ascii=False))
