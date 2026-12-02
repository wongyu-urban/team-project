/* Local image inference; remote requests are for runtime/model assets only. */
(()=>{
'use strict';
const MODEL='Xenova/segformer-b0-finetuned-cityscapes-1024-1024';
const CLASSES=[['road','도로',[128,64,128]],['sidewalk','보도',[244,35,232]],['building','건물',[70,70,70]],['wall','벽',[102,102,156]],['fence','울타리',[190,153,153]],['pole','기둥',[153,153,153]],['traffic light','신호등',[250,170,30]],['traffic sign','교통표지',[220,220,0]],['vegetation','식생',[107,142,35]],['terrain','지형',[152,251,152]],['sky','하늘',[70,130,180]],['person','사람',[220,20,60]],['rider','탑승자',[255,0,0]],['car','승용차',[0,0,142]],['truck','트럭',[0,0,70]],['bus','버스',[0,60,100]],['train','기차',[0,80,100]],['motorcycle','오토바이',[0,0,230]],['bicycle','자전거',[119,11,32]]];
const $=id=>document.getElementById(id), original=$('demo-original'), overlay=$('demo-overlay');
let worker=null,source=null,result=null,active=-1,busy=false,token=0,timeout=null;
const status=(text,error=false)=>{$('demo-status').textContent=text;$('demo-status').dataset.error=String(error)};
function controls(){ $('demo-run').disabled=busy||!source;$('demo-sample').disabled=busy;$('demo-file').disabled=busy;$('demo-reset').disabled=!source&&!busy; }
function resetResult(){result=null;active=-1;$('demo-results').hidden=true;$('demo-placeholder').hidden=false;$('demo-output-caption').textContent='분석 결과 · 아직 실행 전';$('demo-bars').replaceChildren();$('demo-inspect').textContent='오른쪽 사진을 클릭하면 해당 픽셀의 예측 항목을 확인할 수 있습니다. 아래 항목을 선택하면 해당 영역만 강조합니다.';}
async function loadImage(url,name,sample=false){
const current=++token;resetResult();source=null;controls();status('사진을 읽고 있습니다…');
try{const img=new Image();img.src=url;await img.decode();if(current!==token)return;
if(!img.naturalWidth||!img.naturalHeight||img.naturalWidth*img.naturalHeight>80000000)throw Error('사진 크기가 너무 큽니다. 해상도를 줄인 뒤 선택해 주세요.');
const scale=Math.min(1,1024/Math.max(img.naturalWidth,img.naturalHeight)),w=Math.max(1,Math.round(img.naturalWidth*scale)),h=Math.max(1,Math.round(img.naturalHeight*scale));
original.width=overlay.width=w;original.height=overlay.height=h;
original.getContext('2d').drawImage(img,0,0,w,h);overlay.getContext('2d').clearRect(0,0,w,h);
source={data:original.toDataURL('image/png'),name,sample,width:w,height:h,originalWidth:img.naturalWidth,originalHeight:img.naturalHeight};
$('demo-workspace').hidden=false;$('demo-image-info').textContent=`${name} · 원본 ${img.naturalWidth}×${img.naturalHeight}px · 분석·비율 집계 ${w}×${h}px${sample?' · 해외 연습 사진, 연구 대상 아님':''}`;
status('사진을 불러왔습니다. “사진 분석하기”를 누르면 실제 SegFormer 모델을 실행합니다.');
}catch(e){source=null;$('demo-workspace').hidden=true;status('사진을 읽을 수 없습니다. JPG·PNG·WebP 파일을 확인해 주세요. '+e.message,true)}finally{controls()}
}
$('demo-sample').addEventListener('click',()=>loadImage(window.STREET_DEMO_SAMPLE,'Cityscapes 공식 모델 예제',true));
window.addEventListener('street-photo-selected',e=>{if(busy){status('현재 분석 중입니다. 완료 후 수집함 사진을 다시 선택해 주세요.');return}loadImage(e.detail.url,e.detail.name);});
$('demo-file').addEventListener('change',async e=>{const f=e.target.files[0];if(!f)return;if(!/^image\/(jpeg|png|webp)$/.test(f.type)||f.size>15*1024*1024){status('JPG·PNG·WebP 형식의 15MB 이하 사진을 선택해 주세요.',true);e.target.value='';return}const reader=new FileReader();reader.onload=()=>loadImage(reader.result,f.name);reader.onerror=()=>status('파일을 읽지 못했습니다. 다시 선택해 주세요.',true);reader.readAsDataURL(f);});
function workerMain(scope=self){
let segmenter=null;
scope.onmessage=async({data})=>{
try{
if(!segmenter){scope.postMessage({type:'status',message:'실행 도구와 모델을 내려받고 있습니다. 첫 실행은 시간이 걸릴 수 있습니다.'});
const {pipeline,env}=await import('https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1/dist/transformers.min.js');
env.allowLocalModels=false;env.backends.onnx.wasm.numThreads=1;env.backends.onnx.wasm.proxy=false;
segmenter=await pipeline('image-segmentation',data.model,{device:'wasm',dtype:'fp32',progress_callback:p=>{if(p.status==='progress')scope.postMessage({type:'status',message:`모델 준비 중 · ${p.file||'파일'} ${Math.round(p.progress||0)}%`})}});
segmenter.processor.image_processor.size={height:512,width:512};
}
scope.postMessage({type:'status',message:'사진의 도로·보도·건물 등을 분류하고 있습니다…'});
const start=performance.now(),segments=await segmenter(data.image),ids=new Uint8Array(data.width*data.height);ids.fill(255);
for(const seg of segments){const id=data.labels.indexOf(seg.label);if(id<0)throw Error('알 수 없는 모델 클래스: '+seg.label);if(seg.mask.width!==data.width||seg.mask.height!==data.height)throw Error('분할 결과 크기가 입력 사진과 다릅니다.');for(let i=0;i<ids.length;i++)if(seg.mask.data[i])ids[i]=id;}
const counts=new Array(data.labels.length).fill(0);for(const id of ids){if(id===255)throw Error('일부 픽셀의 분류가 누락되었습니다.');counts[id]++;}
scope.postMessage({type:'result',ids,counts,width:data.width,height:data.height,seconds:(performance.now()-start)/1000},[ids.buffer]);
}catch(e){segmenter=null;scope.postMessage({type:'error',message:e.message||String(e)})}
};
}
function finishError(message){busy=false;clearTimeout(timeout);worker?.terminate();worker=null;resetResult();controls();status('분석을 완료하지 못했습니다. 인터넷 연결 또는 브라우저의 모델 다운로드 차단 여부를 확인한 뒤 다시 시도해 주세요. '+message,true);}
function getWorker(){if(worker)return worker;const blob=new Blob([`(${workerMain.toString()})();`],{type:'text/javascript'}),url=URL.createObjectURL(blob);if(location.protocol==='file:'){ let cancelled=false; const endpoint={postMessage:message=>{if(!cancelled)queueMicrotask(()=>worker?.onmessage?.({data:message}))}}; workerMain(endpoint); worker={postMessage:data=>endpoint.onmessage({data}),terminate:()=>{cancelled=true}}; }else{worker=new Worker(url,{type:'module'});}URL.revokeObjectURL(url);
worker.onerror=e=>finishError(e.message||'브라우저 실행 오류');
worker.onmessage=({data})=>{if(data.type==='status')status(data.message);else if(data.type==='error')finishError(data.message);else if(data.type==='result'){
clearTimeout(timeout);busy=false;result=data;active=-1;controls();$('demo-results').hidden=false;$('demo-placeholder').hidden=true;$('demo-output-caption').textContent='실제 모델 결과 · 픽셀별 분류';
status(`분석 완료 · ${data.width}×${data.height}px · 19개 클래스 · 추론 ${data.seconds.toFixed(1)}초 (모델 준비 시간 제외)`);buildBars();draw();}};return worker;}
$('demo-run').addEventListener('click',()=>{if(!source||busy)return;busy=true;resetResult();controls();status('모델을 준비하고 있습니다…');try{getWorker().postMessage({image:source.data,width:source.width,height:source.height,model:MODEL,labels:CLASSES.map(c=>c[0])});timeout=setTimeout(()=>finishError('5분 동안 응답이 없어 중단했습니다.'),300000)}catch(e){finishError(e.message)}});
$('demo-reset').addEventListener('click',()=>{token++;clearTimeout(timeout);worker?.terminate();worker=null;busy=false;source=null;resetResult();$('demo-workspace').hidden=true;$('demo-file').value='';controls();status('초기화했습니다. 사진을 선택해 다시 분석할 수 있습니다.');});
function ratio(id){return result.counts[id]/result.ids.length*100}
function buildBars(){const rows=CLASSES.map((c,id)=>({c,id,count:result.counts[id]})).sort((a,b)=>b.count-a.count);$('demo-bars').replaceChildren();for(const {c,id} of rows){const b=document.createElement('button');b.type='button';b.className='demo-bar';b.dataset.id=id;b.setAttribute('aria-pressed','false');b.setAttribute('aria-label',`${c[1]} ${ratio(id).toFixed(2)}퍼센트, 영역 강조`);
const sw=document.createElement('span');sw.className='demo-swatch';sw.style.background=`rgb(${c[2]})`;const label=document.createElement('span');label.textContent=c[1];const track=document.createElement('span');track.className='demo-track';const fill=document.createElement('i');fill.style.width=ratio(id)+'%';fill.style.background=`rgb(${c[2]})`;track.append(fill);const value=document.createElement('span');value.className='demo-percent';value.textContent=ratio(id).toFixed(2)+'%';b.append(sw,label,track,value);b.addEventListener('click',()=>{active=active===id?-1:id;draw()});$('demo-bars').append(b);}
$('demo-summary').textContent=`이 사진에서 도로는 ${ratio(0).toFixed(2)}%, 보도는 ${ratio(1).toFixed(2)}%, 식생은 ${ratio(8).toFixed(2)}%로 분류됐습니다. 각 항목을 눌러 실제로 해당 위치가 맞는지 확인해 보세요.`;
}
function draw(){if(!result)return;const ctx=overlay.getContext('2d'),mode=$('demo-mode').value;ctx.clearRect(0,0,overlay.width,overlay.height);if(mode!=='mask')ctx.drawImage(original,0,0);else{ctx.fillStyle='#edf1f5';ctx.fillRect(0,0,overlay.width,overlay.height)}
if(mode!=='original'){const mask=new ImageData(result.width,result.height),alpha=mode==='mask'?255:Math.round(+$('demo-opacity').value*2.55);for(let i=0;i<result.ids.length;i++){const id=result.ids[i];if(active>=0&&id!==active)continue;mask.data.set([...CLASSES[id][2],alpha],i*4)}const tmp=document.createElement('canvas');tmp.width=result.width;tmp.height=result.height;tmp.getContext('2d').putImageData(mask,0,0);ctx.drawImage(tmp,0,0);}
$('demo-opacity-value').value=$('demo-opacity').value+'%';$('demo-opacity').disabled=mode!=='overlay';$('demo-selected').textContent=active<0?'전체 항목 표시 중':`${CLASSES[active][1]} 영역 선택 · ${ratio(active).toFixed(2)}% (분모: 사진 전체)`;
document.querySelectorAll('.demo-bar').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.id===active)));}
$('demo-mode').addEventListener('change',draw);$('demo-opacity').addEventListener('input',draw);$('demo-all').addEventListener('click',()=>{active=-1;draw()});
overlay.addEventListener('click',e=>{if(!result)return;const rect=overlay.getBoundingClientRect(),x=Math.min(result.width-1,Math.max(0,Math.floor((e.clientX-rect.left)/rect.width*result.width))),y=Math.min(result.height-1,Math.max(0,Math.floor((e.clientY-rect.top)/rect.height*result.height))),id=result.ids[y*result.width+x];$('demo-inspect').textContent=`선택한 픽셀 (${x}, ${y})의 모델 예측: ${CLASSES[id][1]} (${CLASSES[id][0]}). 사람이 확인한 정답이 아니라 모델의 분류입니다.`;});
function download(blob,name){const a=document.createElement('a'),url=URL.createObjectURL(blob);a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),10000)}
$('demo-png').addEventListener('click',()=>{if(result)overlay.toBlob(b=>download(b,'segformer-view.png'),'image/png')});
const csvCell=value=>'"'+String(value).replace(/^[=+@-]/,"'$&").replace(/"/g,'""')+'"';
$('demo-csv').addEventListener('click',()=>{if(!result)return;const rows=[['file','example_only','model','model_input','analysis_width','analysis_height','class_id','class_en','class_ko','pixels','percent']];CLASSES.forEach((c,id)=>rows.push([source.name,source.sample,MODEL,'512x512',result.width,result.height,id,c[0],c[1],result.counts[id],ratio(id).toFixed(6)]));download(new Blob(['\ufeff'+rows.map(r=>r.map(csvCell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}),'segformer-ratios.csv');});
})();
