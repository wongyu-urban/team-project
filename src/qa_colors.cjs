const {chromium}=require('C:/Users/당근/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const path=require('path'),fs=require('fs');const {pathToFileURL}=require('url');
(async()=>{
 const root=path.resolve(__dirname,'..'),out=path.join(root,'output');
 const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(pathToFileURL(path.join(out,'report.html')).href);await page.waitForFunction(()=>window.auditMapTotal===4010503);
 await page.screenshot({path:path.join(out,'qa_color_desktop.png')});
 if(await page.locator('#basic').count()){
  const text=await page.locator('#basic').innerText();
  for(const expected of ['4,035,146','4,010,503','2024-02-09','2025-09-28','34,242','23,706','28,974'])if(!text.includes(expected))throw Error('Basic statistics missing: '+expected);
  await page.locator('#basic .tablewrap').nth(1).screenshot({path:path.join(out,'qa_basic_annual.png')});
  await page.locator('#basic .tablewrap').nth(4).screenshot({path:path.join(out,'qa_basic_model.png')});
 }
 await page.locator('svg.map').screenshot({path:path.join(out,'qa_color_map.png')});
 await page.locator('#value').selectOption('2025-01');if(await page.evaluate(()=>window.auditMapTotal)!==99510)throw Error('Filter changed totals');
 await page.setViewportSize({width:390,height:844});await page.goto(pathToFileURL(path.join(out,'report.html')).href);await page.waitForFunction(()=>window.auditMapTotal===4010503);
 const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth);if(overflow)throw Error('Mobile overflow');
 await page.screenshot({path:path.join(out,'qa_color_mobile.png')});
 if(errors.length)throw Error(errors.join(';'));
 fs.writeFileSync(path.join(root,'data/processed/color_qa.json'),JSON.stringify({map_total:4010503,january_total:99510,mobile_no_overflow:true,js_errors:errors,offline_render:true},null,2));
 await browser.close();console.log('Color report: desktop/mobile rendering and filter totals verified.');
})().catch(e=>{console.error(e.message);process.exit(1)});
