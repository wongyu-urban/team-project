from pathlib import Path
from html.parser import HTMLParser
import json
import pandas as pd
import numpy as np
R=Path(__file__).resolve().parents[1];O=R/'output/hotspot_candidates/enrichment'
d=pd.read_csv(O/'additional_profiles.csv');s=pd.read_csv(O/'additional_summary.csv')
assert len(d)==150 and not d.duplicated(['id','radius']).any()
assert d.groupby(['group','radius']).size().eq(25).all()
for key in ['shops_2024','shops_2025','shops_2026','food_2025','retail_2025']:
 p=d.pivot(index='id',columns='radius',values=key)
 assert (p[50]<=p[100]).all() and (p[100]<=p[250]).all()
for year in (2024,2025,2026):
 assert (d[f'food_{year}']+d[f'retail_{year}']<=d[f'shops_{year}']).all()
for row in s.itertuples():
 a=d[(d.radius==row.radius)&(d.group=='후보')][row.metric].dropna()
 b=d[(d.radius==row.radius)&(d.group=='비후보')][row.metric].dropna()
 assert len(a)==row.candidate_n and len(b)==row.control_n
 assert np.isclose(a.median(),row.candidate_median,equal_nan=True)
 assert np.isclose(b.median(),row.control_median,equal_nan=True)
joined=pd.read_csv(O/'environment_comparison_integrated.csv');assert len(joined)==100
assert joined.groupby('group').size().eq(50).all()
audit=json.loads((O/'source_audit.json').read_text('utf8'))
for sid in audit['market']['uncovered_site_ids']:assert d.loc[d.id==sid,'footfall_2025'].isna().all()
class Links(HTMLParser):
 def __init__(self):super().__init__();self.refs=[];self.ids=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if 'id' in a:self.ids.append(a['id'])
  for k in ('href','src'):
   if k in a:self.refs.append(a[k])
for f in [R/'site/index.html',R/'site/yeoksam_points.html',R/'site/hotspot_candidates/enrichment/index.html']:
 p=Links();p.feed(f.read_text('utf8'))
 assert len(p.ids)==len(set(p.ids))
 for ref in p.refs:
  if ref.startswith(('http','data:','javascript:')):continue
  if ref.startswith('#'):assert ref[1:] in p.ids
  elif ref:assert (f.parent/ref.split('#')[0]).exists(),ref
assert (R/'site/index.html').read_bytes()==(R/'output/topic_brief.html').read_bytes()
print('PASS: 50 sites, 3 radii, unique rows, nested counts, median summaries, missing-value preservation, HTML links, output/site parity')
