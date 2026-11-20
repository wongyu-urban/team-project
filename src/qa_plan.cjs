const {chromium}=require('C:/Users/당근/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const path=require('path'),{pathToFileURL}=require('url');
(async()=>{
const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
await page.goto(pathToFileURL(path.resolve(__dirname,'../output/topic_brief.html')).href);
const content=await page.locator('main').innerText();
for(const text of ['앞으로 할 일과 계획','지하철 출입구','버스정류장','건축물 용도','SHAP','예측 변화율'])if(!content.includes(text))throw Error('Missing '+text);
for(const text of ['팀에서 논의할 출발안','선택적 예측 실험','다음 주 신고량을'])if(content.includes(text))throw Error('Stale '+text);
await page.locator('#plan').screenshot({path:path.resolve(__dirname,'../output/qa_plan_desktop.png')});
await page.setViewportSize({width:390,height:844});
if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('Overflow');
await page.locator('#plan').screenshot({path:path.resolve(__dirname,'../output/qa_plan_mobile.png')});
if(errors.length)throw Error(errors.join(';'));await browser.close();console.log('Plan desktop/mobile verified');
})().catch(e=>{console.error(e);process.exit(1)});
