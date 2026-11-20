"""Offline audit; retain all reports, distinguish missing coverage from observed zeros."""
from pathlib import Path
import json, math
import pandas as pd
import numpy as np
import geopandas as gpd
from shapely.geometry import box
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error,mean_squared_error
ROOT=Path(__file__).resolve().parents[1]; WORK=ROOT.parent
RAW=ROOT/'data/raw'; OUT=ROOT/'data/processed'; OUT.mkdir(exist_ok=True,parents=True)
def savej(name,data): (OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2,default=str),encoding='utf8')
def csv(name,d): d.to_csv(OUT/name,index=False,encoding='utf-8-sig')
def run():
    files=[];frames=[];schemas=[]
    for p in sorted(RAW.glob('reports_*.csv')):
        b=p.read_bytes();text=b.decode('cp949',errors='replace');repl=text.count('\ufffd')
        if b.count(b'\x00')>1000:
            import hashlib
            repeat=RAW/'q4_repeat.csv'
            savej('quarantined_file.json',{'file':p.name,'bytes':len(b),'null_bytes':b.count(b'\x00'),'decode_replacements':repl,'same_hash_on_redownload':repeat.exists() and hashlib.sha256(repeat.read_bytes()).hexdigest()==hashlib.sha256(b).hexdigest(),'reason':'NUL bytes, malformed CSV and invalid date tokens; entire file excluded, not interpreted as zero','api_latest_total':364865})
            print('quarantine',p.name,flush=True)
            continue
        del b,text
        repairs=[]
        def repair(row):
            if len(row)>5:
                repairs.append(len(row));return row[:2]+[','.join(row[2:-2])]+row[-2:]
            raise ValueError('Unrecoverable CSV row')
        d=pd.read_csv(p,encoding='cp949',encoding_errors='replace',dtype=str,**({'engine':'python','on_bad_lines':repair} if p.name=='reports_8.csv' else {}))
        schema=list(d.columns);schemas.append({'file':p.name,'columns':schema,'types':'original strings; date/time parsed; lon/lat numeric'})
        d.columns=['date_raw','time_raw','address','lon','lat']
        d['hash']=pd.util.hash_pandas_object(d,index=False).to_numpy()
        d['date']=pd.to_datetime(d.date_raw,format='%Y%m%d',errors='coerce')
        td=pd.to_timedelta(d.time_raw,errors='coerce');d['hour']=(td.dt.total_seconds()//3600).where(td.dt.total_seconds().between(0,86399))
        d['lon']=pd.to_numeric(d.lon,errors='coerce');d['lat']=pd.to_numeric(d.lat,errors='coerce')
        files.append({'file':p.name,'rows':len(d),'columns':len(schema),'date_field':schema[0],'min_date':str(d.date.min().date()),'max_date':str(d.date.max().date()),'invalid_date':int(d.date.isna().sum()),'replacement_characters':repl,'comma_repaired_rows':len(repairs),'exact_duplicate_rows':int(d.hash.duplicated().sum())})
        d=d[d.date.between('2023-01-01','2025-12-31')].copy();d['file']=p.name;frames.append(d)
        print(p.name,len(d),flush=True)
    d=pd.concat(frames,ignore_index=True);del frames
    boundary=WORK/'20260907_1주차/code-main/code-main/lecture09_machine_learning_models/data/서울구경계.geojson'
    gu=gpd.read_file(boundary).to_crs(5179);gu['gu']=gu.SIG_KOR_NM;gu['area_km2']=gu.area/1e6
    gu[['gu','area_km2','geometry']].to_crs(4326).to_file(OUT/'districts.geojson',driver='GeoJSON')
    union=gu.geometry.union_all();valid=d.lon.between(124,132)&d.lat.between(33,39)
    pts=gpd.GeoDataFrame(d.loc[valid,['lon','lat']],geometry=gpd.points_from_xy(d.loc[valid,'lon'],d.loc[valid,'lat']),crs=4326).to_crs(5179)
    joined=gpd.sjoin(pts,gu[['gu','geometry']],how='left',predicate='intersects');joined=joined[~joined.index.duplicated()]
    d['gu']=joined.gu.reindex(d.index);d['x']=pts.geometry.x.reindex(d.index);d['y']=pts.geometry.y.reindex(d.index)
    address_gu=d.address.str.extract(r'(종로구|중구|용산구|성동구|광진구|동대문구|중랑구|성북구|강북구|도봉구|노원구|은평구|서대문구|마포구|양천구|강서구|구로구|금천구|영등포구|동작구|관악구|서초구|강남구|송파구|강동구)',expand=False)
    eligible=d[d.gu.notna()].copy();eligible['week']=eligible.date.dt.to_period('W-SUN').dt.start_time
    d['weekday']=d.date.dt.dayofweek;eligible['weekday']=eligible.date.dt.dayofweek
    mismatch=address_gu.notna()&d.gu.notna()&address_gu.ne(d.gu)
    sample=d[d.gu.notna()&address_gu.notna()].sample(n=min(200,int((d.gu.notna()&address_gu.notna()).sum())),random_state=42)
    csv('address_district_sample.csv',pd.DataFrame({'row_index':sample.index,'address_gu':address_gu.loc[sample.index].values,'coordinate_gu':sample.gu.values,'match':address_gu.loc[sample.index].eq(sample.gu).values}))
    daily=d.groupby('date').size().reindex(pd.date_range('2023-01-01','2025-09-30'),fill_value=0).rename('count').rename_axis('date').reset_index()
    # No date is silently interpreted as verified zero: no-row days remain unverified.
    daily['coverage_status']=np.where(daily['count']>0,'observed_file_day','unverified_no_rows')
    med=daily['count'].rolling(28,min_periods=7).median().shift(1);daily['ratio_to_local_median']=daily['count']/med
    daily['suspect']=((daily.ratio_to_local_median<.2)|(daily.ratio_to_local_median>3)|daily['count'].eq(0))
    csv('daily.csv',daily);csv('weekly.csv',d.groupby(d.date.dt.to_period('W-SUN').dt.start_time).size().rename('count').reset_index());csv('monthly.csv',d.groupby(d.date.dt.strftime('%Y-%m')).size().rename('count').reset_index())
    csv('weekday_hour.csv',d.groupby(['weekday','hour']).size().rename('count').reset_index())
    csv('year_weekday_hour.csv',d.groupby([d.date.dt.year.rename('year'),'weekday','hour']).size().rename('count').reset_index())
    counts=eligible.groupby('gu').size().rename('count');gstats=gu[['gu','area_km2']].merge(counts,on='gu',how='left').fillna({'count':0});gstats['count_per_km2']=gstats['count']/gstats.area_km2;csv('district_counts.csv',gstats.sort_values('count',ascending=False))
    coord=d.groupby(['lon','lat']).size().sort_values(ascending=False)
    q={'analysis_rows':len(d),'download_rows':sum(x['rows'] for x in files),'raw_columns':5,'start':str(d.date.min().date()),'end':str(d.date.max().date()),'date_missing_in_files':sum(x['invalid_date'] for x in files),'hour_missing':int(d.hour.isna().sum()),'address_present':int(d.address.notna().sum()),'coordinate_missing':int((d.lon.isna()|d.lat.isna()).sum()),'coordinate_invalid_range':int((~valid & d.lon.notna()&d.lat.notna()).sum()),'outside_seoul_valid_range':int((valid & d.gu.isna()).sum()),'spatial_rows':len(eligible),'exact_duplicate_rows':int(d.hash.duplicated().sum()),'same_datetime_coordinate_extra':int(d.duplicated(['date_raw','time_raw','lon','lat']).sum()),'retained_rows':len(d),'removed_duplicates':0,'unique_coordinates':len(coord),'max_same_coordinate':int(coord.iloc[0]),'top10_coordinate_share':float(coord.head(10).sum()/len(d)),'address_gu_comparable':int((address_gu.notna()&d.gu.notna()).sum()),'address_gu_mismatch':int(mismatch.sum()),'sample_size':len(sample),'sample_mismatch':int(address_gu.loc[sample.index].ne(sample.gu).sum()),'days_without_rows':int(daily['count'].eq(0).sum()),'suspect_days':int(daily.suspect.sum()),'boundary_source':str(boundary.relative_to(WORK)),'boundary_vintage':'unknown in existing GeoJSON; use as current analysis mask, not historical boundary verification','source_crs':'longitude/latitude interpreted as EPSG:4326; official datum not specified','analysis_crs':'EPSG:5179','display_crs':'EPSG:4326','id_available':False,'type_available':False}
    savej('quality.json',q);csv('file_inventory.csv',pd.DataFrame(files));savej('schema.json',schemas)
    gridstats=[];metrics=[]
    # Require full weeks inside files and all seven days present; flag extreme gaps conservatively.
    normal=daily.set_index('date').assign(week=lambda x:x.index.to_period('W-SUN').start_time).groupby('week').agg(days=('count','size'),has_rows=('count',lambda x: bool((x>0).all())),suspect=('suspect','any'))
    weeks=normal.index[(normal.days==7)&normal.has_rows&~normal.suspect]
    savej('coverage.json',{'eligible_weeks':[str(x.date()) for x in weeks],'rule':'7 observed dates and no day below 20% or above 300% of preceding 28-day median (shifted by one day); retrospective coverage screening, no future values; collection completeness not independently certified','excluded_weeks':[str(x.date()) for x in normal.index.difference(weeks)]})
    xmin,ymin,xmax,ymax=union.bounds
    for size in [250,500,1000]:
        cells=[];ids=[]
        for x in range(int(xmin//size)*size,int(xmax)+size,size):
            for y in range(int(ymin//size)*size,int(ymax)+size,size):
                b=box(x,y,x+size,y+size)
                if b.intersects(union):cells.append(b.intersection(union));ids.append(f'{x//size}_{y//size}')
        grid=gpd.GeoDataFrame({'grid_id':ids},geometry=cells,crs=5179);grid['area_km2']=grid.area/1e6
        gid=(eligible.x//size).astype(int).astype(str)+'_'+(eligible.y//size).astype(int).astype(str);eligible[f'g{size}']=gid
        obs=eligible.groupby([gid.rename('grid_id'),'week']).size().unstack(fill_value=0).reindex(index=ids,columns=weeks,fill_value=0)
        a=obs.to_numpy();gridstats.append({'size_m':size,'grids':len(ids),'weeks':len(weeks),'combinations':a.size,'zero_share':float((a==0).mean()),'mean':float(a.mean()),'median':float(np.median(a)),'p90':float(np.quantile(a,.9)),'p95':float(np.quantile(a,.95)),'p99':float(np.quantile(a,.99)),'max':int(a.max()),'persistent_share_ge_75pct_weeks':float(((a>0).mean(axis=1)>=.75).mean())})
        grid['count']=eligible.groupby(gid).size().reindex(ids,fill_value=0).values
        grid.to_crs(4326).to_file(OUT/f'grid_{size}.geojson',driver='GeoJSON')
        obs.rename_axis('grid_id').to_csv(OUT/f'grid_week_{size}.csv.gz',compression='gzip')
        print('grid',size,len(ids),len(weeks),flush=True)
        if size==500:
            # Train only 2025: 2024 files label date as enforcement date, a semantic break.
            # Generate lags on the unbroken calendar before selecting complete target windows.
            w2025=pd.date_range('2025-01-06','2025-09-22',freq='W-MON')
            mat=eligible.groupby([gid.rename('grid_id'),'week']).size().unstack(fill_value=0).reindex(index=ids,columns=w2025,fill_value=0).to_numpy(dtype=float)
            feats=[];targets=[];dates=[]
            for i in range(4,len(w2025)):
                if not all(w in weeks for w in w2025[i-4:i+1]):continue
                lag=mat[:,i-4:i];w=w2025[i]
                feat=np.column_stack([lag[:,-1],lag.mean(axis=1),lag.std(axis=1),lag[:,-1]-lag[:,-2],(lag>0).sum(axis=1),np.full(len(ids),w.month),np.full(len(ids),np.sin(2*np.pi*w.isocalendar().week/52)),np.full(len(ids),np.cos(2*np.pi*w.isocalendar().week/52))])
                feats.append(feat);targets.append(mat[:,i]);dates.extend([w]*len(ids))
            X=np.vstack(feats);y=np.concatenate(targets);dates=pd.DatetimeIndex(dates)
            tr=dates<'2025-05-01';va=(dates>='2025-05-01')&(dates<'2025-07-01');te=dates>='2025-07-01'
            rf=RandomForestRegressor(n_estimators=80,max_depth=14,min_samples_leaf=15,n_jobs=1,random_state=42)
            rf.fit(X[tr],y[tr]);vp=rf.predict(X[va]);metrics.append({'split':'validation','model':'random_forest','n':int(va.sum()),'MAE':mean_absolute_error(y[va],vp),'RMSE':math.sqrt(mean_squared_error(y[va],vp))})
            rf.fit(X[tr|va],y[tr|va]);pred=rf.predict(X[te])
            for name,prediction in [('last_week',X[te,0]),('last4_mean',X[te,1]),('random_forest',pred)]:
                metrics.append({'split':'test','model':name,'n':int(te.sum()),'MAE':mean_absolute_error(y[te],prediction),'RMSE':math.sqrt(mean_squared_error(y[te],prediction))})
            savej('model_design.json',{'features':['lag1','previous4_mean','previous4_std','lag1_minus_lag2','previous4_nonzero','target_month','target_week_sin','target_week_cos'],'train_weeks':[str(x.date()) for x in dates[tr].unique()],'validation_weeks':[str(x.date()) for x in dates[va].unique()],'test_weeks':[str(x.date()) for x in dates[te].unique()],'protocol':'Frozen model refit through 2025-07-06; each evaluation week uses actual observations only through previous Sunday. No test-label fitting. Same locations, not spatial transfer. Holidays omitted; collection completeness conditional. Operational reporting delay unavailable.','parameters':{'n_estimators':80,'max_depth':14,'min_samples_leaf':15,'random_state':42}})
            csv('test_weekly_totals.csv',pd.DataFrame({'week':dates[te],'actual':y[te],'rf':pred,'lag1':X[te,0],'mean4':X[te,1]}).groupby('week').sum().reset_index())
    csv('grid_comparison.csv',pd.DataFrame(gridstats));csv('model_metrics.csv',pd.DataFrame(metrics))
    # Public map cube: spatial aggregate only; no addresses, exact times, or point identifiers.
    eligible['month']=eligible.date.dt.strftime('%Y-%m')
    for mode,cols in [('month',['month']),('weekday',['weekday']),('hour',['hour'])]:
        cube=eligible.groupby(['g500','gu']+cols).size().rename('count').reset_index()
        csv('map_'+mode+'.csv',cube)
    # Privacy-safe deterministic point sample: no fields other than coordinates.
    samplepts=eligible[['lon','lat']].sample(n=min(2000,len(eligible)),random_state=42)
    csv('map_point_sample.csv',samplepts)
    print(json.dumps(q,ensure_ascii=False),flush=True)
if __name__=='__main__': run()
