"""Offline grid inspection based on existing observed aggregates."""
from pathlib import Path
import json
import pandas as pd
import geopandas as gpd
from build_report import map_content
ROOT=Path(__file__).resolve().parents[1];P=ROOT/'data/processed'
CSS='''
.explorer{scroll-margin-top:20px}.explorelayout{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);gap:26px;align-items:start}.mapview{min-width:0}.mapview label{display:inline-block;font-size:14px;margin:4px 8px 6px 0}.mapview select,.gridsearch{max-width:100%;font:inherit;font-size:14px;padding:7px;border:1px solid #94a3b8;background:white;color:#17283e}.map{display:block;width:100%;background:#f4f8fc;touch-action:none;cursor:grab}.map>text,.map>path:not(.gridcell){pointer-events:none}.gridcell{cursor:pointer}.gridcell:hover{stroke:#ea580c;stroke-width:2}.gridcell.selected{stroke:#f97316!important;stroke-width:3!important;paint-order:stroke fill}.mapinfo{font-size:14px;line-height:1.6;padding:10px 0}.maplegend{display:flex;align-items:center;gap:7px;font-size:13px;flex-wrap:wrap}.mapview .caption{font-size:13px}.mapview #mapdetail{display:none}.maptools{display:flex;gap:6px;flex-wrap:wrap;margin:12px 0}.maptools button{font-size:14px;padding:5px 10px}.inspector{border-top:3px solid #2563eb;padding-top:12px;min-width:0}.inspector h3{margin:8px 0}.inspectmetrics{display:grid;grid-template-columns:1fr 1fr;gap:14px;border-top:1px solid #dce5ef;border-bottom:1px solid #dce5ef;padding:13px 0}.inspectmetrics strong{display:block;font-size:25px;color:#1d4ed8;line-height:1.5}.inspectmetrics span{font-size:13px}.scopehint{font-size:13px;background:#eff6ff;padding:9px 11px}.profiletitle{font-size:16px;font-weight:700;margin:20px 0 3px}.chartsvg{width:100%;height:auto;display:block}.profiletext{font-size:15px;padding:12px 0}.profiletext p{margin:5px 0}.ranklist{margin:10px 0;padding:0;list-style:none}.ranklist button{display:flex;justify-content:space-between;gap:10px;width:100%;border:0;border-bottom:1px solid #e2e8f0;text-align:left;padding:8px 4px;font-size:14px}.ranklist button:hover{background:#eff6ff}.ranklist b{white-space:nowrap}.explainer{font-size:14px;background:#fff7ed;border-left:3px solid #ea580c;padding:10px 13px}.gridsearch{width:100%;margin:5px 0}.tagrow span{display:inline-block;margin:5px 6px 5px 0;padding:3px 8px;background:#e0f2fe;color:#164e79;font-size:13px}.selectioncount{font-variant-numeric:tabular-nums}.chartcaption{font-size:12px;color:#526277}.inspectmetrics small{font-size:13px}.explorer .sectionno{color:#2563eb}@media(max-width:800px){.explorelayout{grid-template-columns:1fr}.inspector{margin-top:12px}.mapview select{font-size:16px}.maptools button{font-size:15px}.map{min-height:290px}}
'''
def build_explorer():
    g=gpd.read_file(P/'grid_500.geojson').to_crs(5179)
    points=g.copy();points.geometry=g.geometry.representative_point();points=points.to_crs(4326)
    gu=gpd.read_file(P/'districts.geojson');located=gpd.sjoin(points,gu[['gu','geometry']],how='left',predicate='intersects')
    located=located[~located.index.duplicated()].reindex(g.index)
    weeks=pd.read_csv(P/'grid_week_500.csv.gz',index_col=0).reindex(g.grid_id)
    stats={r.grid_id:{'gu':str(located.iloc[i].gu),'lat':round(points.iloc[i].geometry.y,5),'lon':round(points.iloc[i].geometry.x,5),'active':int((weeks.iloc[i]>0).sum()),'weeks':weeks.shape[1],'mean':round(float(weeks.iloc[i].mean()),3),'max':int(weeks.iloc[i].max())} for i,r in enumerate(g.itertuples())}
    maphtml=map_content()
    # Map's embedded initialization script must run after controls and inspector exist.
    mapbody,mapscript=maphtml.split('<script>',1)
    mapbody=mapbody.replace('<svg aria-label=', '<div class="maptools"><button id="zoomin" type="button">＋ 확대</button><button id="zoomout" type="button">－ 축소</button><button id="zoomreset" type="button">서울 전체</button><button id="zoomselected" type="button">선택 격자로 이동</button></div><p class="caption">지도를 드래그해 이동하고, 격자 또는 아래 상위 목록을 선택하세요. 주황 테두리가 선택한 격자입니다.</p><svg aria-label=')
    controls='''<aside class="inspector" aria-live="polite"><span class="label">선택한 500m 격자</span><h3 id="selectedtitle"></h3><label for="gridchoose" class="caption">격자 직접 선택 · 대표점 기준 자치구</label><select id="gridchoose" class="gridsearch"></select><p class="caption" id="selectedplace"></p><div class="scopehint" id="selectedscope"></div><div class="inspectmetrics"><div><strong id="selectedcount"></strong><span>현재 필터의 신고기록</span></div><div><strong id="selectedrank"></strong><span>현재 조건에서 기록 있는 격자 중</span></div></div><div id="selectedtags" class="tagrow"></div><p class="caption">‘집중 후보’는 현재 조건에서 기록 있는 격자 중 건수 순위 상위 10%라는 탐색 기준입니다. 통계적 핫스폿 판정이나 위반 위험도는 아닙니다.</p><div class="profiletitle">이 격자는 어떤 신고 패턴을 보이나?</div><div class="scopehint">아래 특성은 <b>2023.01~2025.09 전체 기간·격자 전체</b> 기준입니다. 위 월·요일·시간대·자치구 필터는 적용되지 않습니다.</div><div id="profiletext" class="profiletext"></div><div class="profiletitle">월별 신고기록</div><div id="monthchart"></div><p class="chartcaption">월별 합계 · 막대에 마우스를 올리면 날짜와 건수 표시</p><div class="profiletitle">요일별 신고기록</div><div id="weekdaychart"></div><div class="profiletitle">접수 시간대별 신고기록</div><div id="hourchart"></div><p class="chartcaption">합계 분포이며 요일 출현 횟수·휴일·수집 차이를 보정한 발생률이 아닙니다. 접수시각은 실제 위반 발생시각과 다를 수 있습니다.</p><div class="explainer"><b>주변 환경은 아직 미결합</b><br>이 화면은 신고의 집중·반복·시간 패턴을 보여줍니다. 상권 특성, 도로 폭, 주차장 부족 같은 원인·환경 특징은 현재 자료로 확인할 수 없습니다.</div></aside>'''
    script=r'''
<script>
const gridMeta=GRID_META;let selectedGrid=-1;
const fmt=n=>Number(n).toLocaleString('ko-KR');
const allMonths=[...new Set(cube.month.map(r=>r[2]))].sort();
const profiles=gridIds.map(()=>({month:Array(allMonths.length).fill(0),weekday:Array(7).fill(0),hour:Array(24).fill(0)}));
for(const kind of ['month','weekday','hour'])cube[kind].forEach(r=>{const k=kind==='month'?allMonths.indexOf(r[2]):+r[2];profiles[r[0]][kind][k]+=r[3]});
const choose=document.getElementById('gridchoose');
choose.innerHTML=gridIds.map((id,i)=>'<option value="'+i+'">'+gridMeta[id].gu+' · '+id+'</option>').join('');
function chart(target,values,labels,color){
const width=440,height=155,left=12,bottom=30,top=22,barW=(width-left*2)/values.length,max=Math.max(...values,1);
let s='<svg class="chartsvg" viewBox="0 0 '+width+' '+height+'" role="img" aria-label="'+target+'"><line x1="12" y1="125" x2="428" y2="125" stroke="#b8c9dc"/>';
values.forEach((n,k)=>{const h=n/max*(height-bottom-top),x=left+k*barW;let label=labels[k];let show=values.length<=7||(k% (values.length===24?4:6)===0&&k<values.length-3)||k===values.length-1;s+='<rect x="'+(x+1)+'" y="'+(height-bottom-h)+'" width="'+Math.max(1,barW-3)+'" height="'+h+'" fill="'+(n===max?'#ea580c':color)+'"><title>'+label+': '+fmt(n)+'건</title></rect>';if(show)s+='<text x="'+(x+barW/2)+'" y="145" text-anchor="middle" font-size="11" fill="#526277">'+label+'</text>'});
s+='<text x="12" y="14" font-size="12" fill="#526277">최대 '+fmt(Math.max(...values))+'건</text></svg>';document.getElementById(target).innerHTML=s;}
function selectGrid(i){
 if(selectedGrid>=0)document.getElementById('g'+selectedGrid).classList.remove('selected');selectedGrid=i;choose.value=String(i);document.getElementById('g'+i).classList.add('selected');
 let outline=document.getElementById('selection-outline');if(!outline){outline=document.createElementNS('http://www.w3.org/2000/svg','path');outline.id='selection-outline';outline.setAttribute('fill','none');outline.setAttribute('stroke','#f97316');outline.setAttribute('stroke-width','3');outline.style.pointerEvents='none';document.querySelector('.explorer svg.map').appendChild(outline)}outline.setAttribute('d',document.getElementById('g'+i).getAttribute('d'));
 const id=gridIds[i],meta=gridMeta[id],p=profiles[i],n=mapCounts[i],positive=mapCounts.filter(x=>x>0),rank=n?1+positive.filter(x=>x>n).length:0,concentrated=n>0&&rank<=Math.max(1,Math.ceil(positive.length*.1));
 document.getElementById('selectedtitle').textContent=meta.gu+' · '+id;
 document.getElementById('selectedplace').textContent='대표점 '+meta.lat+', '+meta.lon+' · 서울 경계 내 면적 '+gridArea[i].toFixed(3)+'㎢ (500m 경계 칸은 잘림)';
 document.getElementById('selectedscope').textContent='현재 필터: '+district.options[district.selectedIndex].text+' / '+mode.options[mode.selectedIndex].text+' / '+val.options[val.selectedIndex].text;
 document.getElementById('selectedcount').textContent=fmt(n)+'건';document.getElementById('selectedrank').textContent=n?fmt(rank)+' / '+fmt(positive.length)+'위':'관측 0건';
 document.getElementById('selectedtags').innerHTML='<span>'+(concentrated?'현재 조건의 상위 10% 집중 후보':n?'현재 조건에서 상위 10% 밖':'현재 조건에서 신고기록 없음')+'</span><span>'+(meta.active/meta.weeks>=.75?'전체기간 반복성 높음':'전체기간 반복성 75% 미만')+'</span>';
 const total=p.month.reduce((a,b)=>a+b,0),dow=['월','화','수','목','금','토','일'],weekdayMax=Math.max(...p.weekday),hourMax=Math.max(...p.hour),peakMonth=Math.max(...p.month),peakMonths=allMonths.filter((x,k)=>p.month[k]===peakMonth),peakDays=dow.filter((x,k)=>p.weekday[k]===weekdayMax),peakHours=p.hour.map((x,k)=>x===hourMax?k:null).filter(x=>x!==null);
 const weekend=p.weekday[5]+p.weekday[6];let desc='<p><b>전체기간 '+fmt(total)+'건</b> · 선별 '+meta.weeks+'주 중 '+meta.active+'주('+ (meta.active/meta.weeks*100).toFixed(1)+'%)에 신고기록이 있습니다.</p><p>선별 주 기준 주당 평균 <b>'+meta.mean.toFixed(1)+'건</b>, 한 주 최대 '+fmt(meta.max)+'건입니다.</p>';
 if(total)desc+='<p>최다 월: <b>'+peakMonths.join(', ')+'</b> ('+fmt(peakMonth)+'건). 최다 요일: <b>'+peakDays.join('·')+'요일</b>. 최다 접수시간: <b>'+peakHours.join('·')+'시</b>. 주말 기록 비중은 '+(weekend/total*100).toFixed(1)+'%입니다.</p>';else desc+='<p>전체기간 신고기록이 없어 시간대 특징을 계산하지 않았습니다.</p>';
 desc+='<p class="caption">반복성은 수집 의심일·불완전 주를 제외한 141주 중 관측 주 비율입니다. 75%는 탐색용 기준이며, 동일 신고의 중복 가능성을 배제하지 못합니다. 2024년 일부 날짜 의미도 확인 중입니다.</p>';document.getElementById('profiletext').innerHTML=desc;
 chart('monthchart',p.month,allMonths.map(x=>x.slice(2)),'#2563eb');chart('weekdaychart',p.weekday,dow,'#0d9488');chart('hourchart',p.hour,Array.from({length:24},(_,k)=>k+'시'),'#2563eb');
 window.gridInspection={id,count:n,rank,activeGrids:positive.length,total,activeWeeks:meta.active,validWeeks:meta.weeks,month:p.month,weekday:p.weekday,hour:p.hour};
}
function refreshInspector(){
 const top=mapCounts.map((n,i)=>({n,i})).filter(x=>x.n>0).sort((a,b)=>b.n-a.n||a.i-b.i).slice(0,5);
 document.getElementById('gridtop').innerHTML=top.map((v,k)=>'<li><button type="button" data-grid="'+v.i+'"><span>'+(k+1)+'. '+gridMeta[gridIds[v.i]].gu+' · '+gridIds[v.i]+'</span><b>'+fmt(v.n)+'건</b></button></li>').join('')||'<li>이 조건에 해당하는 신고기록이 없습니다.</li>';
 document.querySelectorAll('#gridtop button').forEach(b=>b.onclick=()=>selectGrid(+b.dataset.grid));
 selectGrid(selectedGrid<0?(top[0]?.i??0):selectedGrid);
}
document.querySelectorAll('.gridcell').forEach((e,i)=>{e.onclick=()=>selectGrid(i);e.setAttribute('aria-label','격자 '+gridIds[i])});choose.onchange=()=>selectGrid(+choose.value);
[mode,val,district].forEach(e=>e.addEventListener('change',refreshInspector));refreshInspector();
const mapSvg=document.querySelector('.explorer svg.map'),initial=mapSvg.getAttribute('viewBox').split(' ').map(Number);let box=[...initial],drag=null,moved=false;
const applyBox=()=>mapSvg.setAttribute('viewBox',box.join(' '));
function zoom(factor){let w=box[2]*factor,h=box[3]*factor;if(w<80||w>initial[2]*1.5)return;box=[box[0]+(box[2]-w)/2,box[1]+(box[3]-h)/2,w,h];applyBox()}
document.getElementById('zoomin').onclick=()=>zoom(.6);document.getElementById('zoomout').onclick=()=>zoom(1/.6);document.getElementById('zoomreset').onclick=()=>{box=[...initial];applyBox()};
document.getElementById('zoomselected').onclick=()=>{let b=document.getElementById('g'+selectedGrid).getBBox(),w=160,h=160*initial[3]/initial[2];box=[b.x+b.width/2-w/2,b.y+b.height/2-h/2,w,h];applyBox()};
mapSvg.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY,box:[...box]};moved=false});
mapSvg.addEventListener('pointermove',e=>{if(!drag)return;let dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(Math.abs(dx)+Math.abs(dy)>5){moved=true;mapSvg.setPointerCapture(e.pointerId)}if(moved){box=[drag.box[0]-dx/mapSvg.clientWidth*drag.box[2],drag.box[1]-dy/mapSvg.clientHeight*drag.box[3],drag.box[2],drag.box[3]];applyBox()}});
mapSvg.addEventListener('pointerup',()=>{drag=null});mapSvg.addEventListener('pointercancel',()=>{drag=null});mapSvg.addEventListener('click',e=>{if(moved){e.stopImmediatePropagation();moved=false}},true);
</script>
'''.replace('GRID_META',json.dumps(stats,ensure_ascii=False,separators=(',',':')))
    return '<section id="explore" class="explorer"><h2>직접 살펴보기 · 어느 격자에 신고가 모이나?</h2><p>지도의 칸을 선택하면 실제 집계된 신고기록 수와 반복성·시간 패턴을 확인할 수 있습니다. <b>500m 격자</b>이며, 실제 위반 발생 건수나 단속 건수는 아닙니다. 100m 결과는 아직 계산하지 않았습니다.</p><div class="explorelayout"><div class="mapview">'+mapbody+'<h3>현재 조건의 신고기록 상위 5개 격자</h3><ul id="gridtop" class="ranklist"></ul><p class="caption">순위는 동일 건수에 동일 순위를 적용합니다. 필터를 바꿔도 선택 격자는 유지됩니다. 자치구 경계에 걸친 격자의 이름은 대표점 위치 기준이고, 자치구 필터는 각 신고점의 실제 자치구 기준입니다.</p></div>'+controls+'</div></section><script>'+mapscript+script
