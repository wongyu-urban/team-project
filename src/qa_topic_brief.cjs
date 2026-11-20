const {chromium}=require('C:/Users/당근/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const path=require('path'),fs=require('fs');const {pathToFileURL}=require('url');
(async()=>{
 const root=path.resolve(__dirname,'..'),out=path.join(root,'output');
 const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1100}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(pathToFileURL(path.join(out,'topic_brief.html')).href);
 await page.screenshot({path:path.join(out,'qa_topic_desktop.png'),fullPage:true});
 const content=await page.locator('main').innerText();for(const s of ['4,035,146','4,010,503','앞으로 할 일과 계획','100m','아직 미계산'])if(!content.includes(s))throw Error('Missing content '+s);
 await page.locator('#openmap').click();if(!await page.locator('#mapdialog').isVisible())throw Error('Map enlargement failed');await page.locator('#closemap').click();
 await page.setViewportSize({width:390,height:844});await page.goto(pathToFileURL(path.join(out,'topic_brief.html')).href);
 if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('Mobile overflow');
 await page.screenshot({path:path.join(out,'qa_topic_mobile.png'),fullPage:true});
 if(errors.length)throw Error(errors.join(';'));
 fs.writeFileSync(path.join(root,'data/processed/topic_brief_qa.json'),JSON.stringify({desktop_rendered:true,mobile_no_overflow:true,map_dialog_verified:true,page_errors:errors},null,2));await browser.close();console.log('Topic brief verified');
})().catch(e=>{console.error(e.message);process.exit(1)});
