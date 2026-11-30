"""Outcome-blind matched-site selection. Existing controls remain unchanged."""
from pathlib import Path
import json, zipfile, html
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import shape, Point
from scipy.spatial import cKDTree
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import lil_matrix
from profile_yeoksam_hotspots import embedded_geojson,layer_gdf,clipped_features

R=Path(__file__).resolve().parents[1];H=R/'output/hotspot_candidates';O=H/'matched_comparison';O.mkdir(exist_ok=True)
EXCLUDED=['C01','C14','C20','C21','C15','C09','C18','C08']
page=(R/'output/yeoksam_points.html').read_text('utf8')
build=layer_gdf(embedded_geojson(page,'buildingData'));roads=layer_gdf(embedded_geojson(page,'roadData'))
boundary=gpd.GeoSeries([shape(x) for x in embedded_geojson(page,'boundaryGeometries')],crs=4326).to_crs(5179).union_all()
def geo(d):return gpd.GeoDataFrame(d,geometry=gpd.points_from_xy(d.lon,d.lat),crs=4326).to_crs(5179)
c=geo(pd.read_csv(H/'candidate_points_30m.csv')).sort_values('rank').reset_index(drop=True)
old=geo(pd.read_csv(H/'control_comparison/selected_controls.csv'));ex=old[old.id.isin(EXCLUDED)].copy()
# Conservative exclusion, not a cadastral apartment boundary. Expand to connected large multifamily footprints.
disks=ex.geometry.buffer(150).union_all()
apt=build[(build.useName=='공동주택')&(build.geometry.area>=250)]
expanded=apt.geometry.buffer(40).union_all()
parts=list(expanded.geoms) if hasattr(expanded,'geoms') else [expanded]
joined=[p for p in parts if p.intersects(disks)]
exclusion=gpd.GeoSeries([disks]+joined,crs=5179).union_all()
gpd.GeoDataFrame({'reason':['user flagged apartment interiors; 150m disks plus connected multifamily footprint buffers']},geometry=[exclusion],crs=5179).to_crs(4326).to_file(O/'exclusion_area.geojson',driver='GeoJSON')
ex.drop(columns='geometry').to_csv(O/'excluded_previous_controls.csv',index=False,encoding='utf-8-sig')
def roadclass(w):return 'arterial' if pd.notna(w) and w>=20 else 'local'
pool=[];seen=set();build_union=build.geometry.union_all()
for ri,road in roads.iterrows():
 if not road['name'] or pd.isna(road.widthM):continue
 lines=list(road.geometry.geoms) if road.geometry.geom_type=='MultiLineString' else [road.geometry]
 for line in lines:
  for d in np.arange(25,line.length,50):
   p=line.interpolate(d);key=(round(p.x,1),round(p.y,1))
   if key in seen:continue
   seen.add(key)
   if not boundary.buffer(-100).covers(p) or exclusion.covers(p) or build_union.contains(p):continue
   if c.geometry.distance(p).min()<200:continue
   pool.append(dict(pool_id=f'P{len(pool)+1:04d}',x=p.x,y=p.y,road_name=road['name'],road_width=float(road.widthM),road_class=roadclass(road.widthM),geometry=p))
pool=gpd.GeoDataFrame(pool,crs=5179)
ll=pool.to_crs(4326);pool['lon']=ll.geometry.x;pool['lat']=ll.geometry.y
station=geo(pd.read_csv(H/'enrichment/station_join.csv'));st=cKDTree(np.c_[station.geometry.x,station.geometry.y])
shops={}
for year in (2024,2025):
 with zipfile.ZipFile(R/f'추가 분석자료/소상공인시장진흥공단_상가(상권)정보_{year}0630.zip') as z:
  name=next(n for n in z.namelist() if '서울' in n and n.endswith('.csv'))
  with z.open(name) as f:s=pd.read_csv(f,usecols=['상가업소번호','경도','위도','상권업종대분류명'],dtype={'상가업소번호':str})
 s=s.drop_duplicates('상가업소번호').rename(columns={'경도':'lon','위도':'lat'}).dropna(subset=['lon','lat']);sg=geo(s);sg=sg[sg.intersects(boundary.buffer(200))]
 shops[year]=(sg,cKDTree(np.c_[sg.geometry.x,sg.geometry.y]))
def profile(p):
 row={}
 for rad in (50,100):
  b=p.buffer(rad);bl=clipped_features(build,b)
  row[f'building_cover_{rad}']=bl.geometry.intersection(b).area.sum()/b.area*100
  for year,(sg,tree) in shops.items():
   ix=tree.query_ball_point([p.x,p.y],rad);s=sg.iloc[ix]
   row[f'shops_{year}_{rad}']=len(s);row[f'food_share_{year}_{rad}']=(s['상권업종대분류명']=='음식').mean() if len(s) else np.nan
 row['nearest_station']=st.query([p.x,p.y])[0]
 return row
pool=pd.concat([pool,pd.DataFrame([profile(p) for p in pool.geometry])],axis=1)
cp=pd.DataFrame([profile(p) for p in c.geometry]);cp['id']=c.cluster_id;cp['label']=[f'H{int(r):02d}' for r in c['rank']]
cp['road_class']=[roadclass(roads.loc[roads.geometry.distance(p).idxmin(),'widthM']) for p in c.geometry]
cp['road_name']=[roads.loc[roads.geometry.distance(p).idxmin(),'name'] for p in c.geometry]
keys=['shops_2025_100','food_share_2025_100','building_cover_100','nearest_station']
def design(df):
 a=df[keys].to_numpy(float).copy();a[:,0]=np.log1p(a[:,0]);return a
A=design(cp);B=design(pool)
sd=np.nanstd(A,axis=0,ddof=1);sd=np.where(sd>0,sd,1)
diff=np.abs((A[:,None,:]-B[None,:,:])/sd)
dist=np.sqrt(np.mean(diff**2,axis=2))
# Predefined exploratory tolerances: each background <=1 SD, RMS <=0.75 SD, same broad road class.
valid=(diff<=1.0).all(axis=2)&(dist<=.75)&(cp.road_class.to_numpy()[:,None]==pool.road_class.to_numpy()[None,:])
edges=np.argwhere(valid);cost=np.array([dist[i,j] for i,j in edges]);n=len(edges)
conflicts=cKDTree(pool[['x','y']]).query_pairs(100)
constraints=[]
for i in range(len(c)):constraints.append(np.where(edges[:,0]==i)[0])
for j in range(len(pool)):constraints.append(np.where(edges[:,1]==j)[0])
for j,k in sorted(conflicts):
 ix=np.where((edges[:,1]==j)|(edges[:,1]==k))[0]
 if len(ix):constraints.append(ix)
M=lil_matrix((len(constraints),n))
for ri,ix in enumerate(constraints):M[ri,ix]=1
res=milp(cost-10000,integrality=np.ones(n),bounds=Bounds(0,1),constraints=LinearConstraint(M.tocsr(),0,1),options={'time_limit':120,'mip_rel_gap':0})
if res.x is None:raise RuntimeError(str(res.message))
chosen=edges[res.x>.5];chosen=chosen[np.argsort(chosen[:,0])]
pairs=[]
for i,j in chosen:
 p=pool.iloc[j];r={'id':f'M{int(c.iloc[i]['rank']):02d}','candidate_id':cp.iloc[i].id,'candidate_label':cp.iloc[i].label,'pool_id':p.pool_id,'lon':p.lon,'lat':p.lat,'x':p.x,'y':p.y,'road_name':p.road_name,'road_class':p.road_class,'match_rms_sd':dist[i,j],'nearest_excluded_point_m':ex.geometry.distance(p.geometry).min(),'nearest_candidate_m':c.geometry.distance(p.geometry).min()}
 for key in keys:r['candidate_'+key]=cp.iloc[i][key];r['control_'+key]=p[key]
 pairs.append(r)
pairs=pd.DataFrame(pairs)
pool.drop(columns='geometry').to_csv(O/'environment_only_pool.csv',index=False,encoding='utf-8-sig')
cp.to_csv(O/'candidate_backgrounds.csv',index=False,encoding='utf-8-sig')
# Outcomes only accessed after selection is frozen. They do not enter design(), edges, constraints, or cost.
coords=np.array([p for v in embedded_geojson(page,'yearCoords').values() for p in v]);rg=gpd.GeoSeries(gpd.points_from_xy(coords[:,1],coords[:,0]),crs=4326).to_crs(5179);rt=cKDTree(np.c_[rg.x,rg.y])
profiles=[]
for i,j in chosen:
 for group,p,vals in [('후보',c.iloc[i].geometry,cp.iloc[i]),('유사 비교지',pool.iloc[j].geometry,pool.iloc[j])]:
  row={'group':group,'pair':cp.iloc[i].label,'id':cp.iloc[i].id if group=='후보' else f'M{int(c.iloc[i]["rank"]):02d}',**{k:vals[k] for k in cp.columns if k not in ('id','label','road_class','road_name')}}
  for rad in (50,100):row[f'reports_{rad}']=len(rt.query_ball_point([p.x,p.y],rad))
  profiles.append(row)
profiles=pd.DataFrame(profiles);profiles.to_csv(O/'matched_profiles.csv',index=False,encoding='utf-8-sig')
for ix,(i,j) in enumerate(chosen):
 pairs.loc[ix,'candidate_reports100']=len(rt.query_ball_point([c.iloc[i].geometry.x,c.iloc[i].geometry.y],100))
 pairs.loc[ix,'control_reports100']=len(rt.query_ball_point([pool.iloc[j].x,pool.iloc[j].y],100))
pairs.to_csv(O/'selected_matched_controls.csv',index=False,encoding='utf-8-sig')
unmatched=cp[~cp.index.isin(chosen[:,0])].copy();unmatched['eligible_matches']=valid.sum(axis=1)[unmatched.index];unmatched.to_csv(O/'unmatched_candidates.csv',index=False,encoding='utf-8-sig')
oldp=pd.read_csv(H/'enrichment/environment_comparison_integrated.csv');oldp=oldp[(oldp.group=='비후보')&(oldp.radius==100)].copy()
oldp['food_share_2025_100']=oldp.food_2025/oldp.shops_2025;oldp['shops_2025_100']=oldp.shops_2025;oldp['building_cover_100']=oldp.building_cover
oldD=design(oldp);balance=[]
for k,key in enumerate(keys):
 balance.append({'metric':key,'old_abs_smd':abs((np.nanmean(A[:,k])-np.nanmean(oldD[:,k]))/sd[k]),'new_abs_smd':abs((A[chosen[:,0],k].mean()-B[chosen[:,1],k].mean())/sd[k]),'candidate_median':cp.iloc[chosen[:,0]][key].median(),'control_median':pool.iloc[chosen[:,1]][key].median()})
pd.DataFrame(balance).to_csv(O/'balance.csv',index=False,encoding='utf-8-sig')
audit={'date':'2026-11-30','excluded_old_ids':EXCLUDED,'exclusion_rule':'150m radius around each flagged point plus intersecting connected components of multifamily buildings >=250m2 buffered40m; conservative proxy, not verified parcel boundaries','sampling':'50m steps on named road centerlines; inset100m; outside buildings; candidate centers >=200m','pool_n':len(pool),'matching_keys':keys,'shop_transform':'log1p','scale':'SD of all25 candidate backgrounds','per_variable_caliper_sd':1.0,'rms_caliper_sd':.75,'road_class':'nearest road width >=20m versus <20m; proxy, not legal class','minimum_control_spacing_m':100,'report_used_for_selection':False,'candidate_member_exclusion_used':False,'matched_pairs':len(pairs),'unmatched':unmatched.label.tolist(),'solver_success':bool(res.success),'solver_message':str(res.message),'eligible_edges':len(edges),'candidate_centers_unchanged':True,'limitations':['not causal matching on an intervention; hotspots preselected by reports','100m circles partly overlap; spatial dependence remains','apartment exclusion proxy may exclude surrounding streets and miss other compounds','road centerline presence does not prove public access','2026 building/road data vs2023-2025 reports; station representative not entrance','no streetscape variables scored yet']}
(O/'selection_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),'utf8')
assert not any(exclusion.covers(Point(r.x,r.y)) for r in pairs.itertuples())
assert (pairs.nearest_excluded_point_m>=150-1e-6).all()
assert len(pairs)==pairs.pool_id.nunique()
if len(pairs)>1:assert not cKDTree(pairs[['x','y']]).query_pairs(100-1e-6)
print(json.dumps(audit,ensure_ascii=False),flush=True)
print(pd.DataFrame(balance).to_string(index=False),flush=True)
