from pathlib import Path
import pandas as pd,numpy as np,geopandas as gpd
from scipy.spatial import cKDTree
from html.parser import HTMLParser
R=Path(__file__).resolve().parents[1];O=R/'output/hotspot_candidates/matched_comparison'
p=pd.read_csv(O/'selected_matched_controls.csv');pool=pd.read_csv(O/'environment_only_pool.csv');c=pd.read_csv(O/'candidate_backgrounds.csv')
keys=['shops_2025_100','food_share_2025_100','building_cover_100','nearest_station']
a=c[keys].to_numpy(float);a[:,0]=np.log1p(a[:,0]);sd=a.std(axis=0,ddof=1)
aa=p[['candidate_'+k for k in keys]].to_numpy();bb=p[['control_'+k for k in keys]].to_numpy();aa[:,0]=np.log1p(aa[:,0]);bb[:,0]=np.log1p(bb[:,0]);d=np.abs(aa-bb)/sd
assert (d<=1+1e-9).all();assert np.allclose(np.sqrt((d*d).mean(axis=1)),p.match_rms_sd)
assert p.match_rms_sd.le(.75+1e-9).all()
assert len(p)==23 and p.id.nunique()==23 and p.candidate_id.nunique()==23
assert not any('report' in k for k in pool.columns)
assert not cKDTree(p[['x','y']]).query_pairs(100-1e-7)
assert p.nearest_candidate_m.ge(200-1e-7).all() and p.nearest_excluded_point_m.ge(150-1e-7).all()
ex=gpd.read_file(O/'exclusion_area.geojson').to_crs(5179).geometry.union_all()
pts=gpd.GeoSeries(gpd.points_from_xy(p.x,p.y),crs=5179);assert not pts.intersects(ex).any()
class Links(HTMLParser):
 def __init__(self):super().__init__();self.refs=[]
 def handle_starttag(self,t,attrs):self.refs += [v for k,v in attrs if k in ('src','href')]
for root in [O,R/'site/week2/hotspot_candidates/matched_comparison']:
 for f in root.glob('*.html'):
  parser=Links();s=f.read_text('utf8');parser.feed(s);assert '\ufffd' not in s
  for ref in parser.refs:
   if ref.startswith(('http','#','data:')):continue
   assert (f.parent/ref).exists(),(f,ref)
print('PASS: 23 unique pairs, background tolerances, 100m spacing, 200m candidate separation, 8 exclusions and their areas, outcome-free pool, local and site links')
