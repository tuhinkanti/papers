/* Offline browser check. PLAYWRIGHT_CORE and CHROME_BIN may point at locally installed copies. */
const { chromium }=require(process.env.PLAYWRIGHT_CORE||'playwright-core');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
(async()=>{
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'tracecr-closeout-form-'));
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_BIN||undefined});
try{
const context=await browser.newContext({acceptDownloads:true});const page=await context.newPage();const errors=[],external=[];
page.on('pageerror',x=>errors.push(x.message));page.on('request',x=>{if(/^https?:/.test(x.url()))external.push(x.url())});
await page.goto(pathToFileURL(path.join(__dirname,'Rater-A.html')).href);
assert((await page.locator('#case option').count())>0);assert.match(await page.locator('#progress').innerText(),/^0 rated/);
await page.getByRole('button',{name:'Inspect source',exact:true}).first().click();assert((await page.locator('#code .code').count())>0);
if(!(await page.locator('#next').isDisabled()))await page.locator('#next').click();
await page.close();
// Use only synthetic code and claims for actual ratings, edits, and the export/download checks.
const packet={schema:'tracecr-paper1-human-v1',version:'synthetic-offline-test',cases:{Pdemo:{id:'Pdemo',
comments:[{id:'C1',path:'demo.py',side:'right',start_line:1,end_line:1,comment:'A synthetic test comment mentions the returned constant.'},{id:'C2',path:'demo.py',side:'right',start_line:1,end_line:1,comment:'A second synthetic comment describes the same constant.'}],diff:'-return 1\n+return 0\n',lines:{'demo.py':{'HEAD:1':'return 0','BASE:1':'return 1'}},excerpts:true,clipped:false,binary_files:0}}};
const file=path.join(dir,'test.html');fs.writeFileSync(file,fs.readFileSync(path.join(__dirname,'rater-template.html'),'utf8').replace('__PAYLOAD__',JSON.stringify(packet)));
const p=await context.newPage();p.on('pageerror',x=>errors.push(x.message));await p.goto(pathToFileURL(file).href);
await p.getByRole('button',{name:'Assess claim',exact:true}).first().click();
await p.locator('.rating fieldset input').nth(1).check();
await p.getByLabel('Verdict',{exact:true}).selectOption('supported');await p.getByLabel('Priority',{exact:true}).selectOption('P1');
await p.locator('.rating textarea').fill('Synthetic fixture only. The call returns zero.');
await p.locator('#code .code').first().click();assert.match(await p.locator('#progress').innerText(),/2 rated/);
await p.getByRole('button',{name:'Assess another claim'}).first().click();await p.locator('.rating').last().getByLabel('Verdict',{exact:true}).selectOption('insufficient');
await p.locator('.rating').last().locator('textarea').fill('Second synthetic allegation has an unknown caller.');
const download=p.waitForEvent('download');await p.locator('#download').click();const result=await download;
const output=path.join(dir,'fixture.export.json');await result.saveAs(output);const data=JSON.parse(fs.readFileSync(output));assert.equal(data.cases.Pdemo.groups.length,2);assert.equal(data.cases.Pdemo.groups[0].members.length,2);
await p.reload();assert.match(await p.locator('#progress').innerText(),/2 rated/);assert.equal(await p.locator('.rating').count(),2);
const second=await browser.newContext();const q=await second.newPage();await q.goto(pathToFileURL(file).href);
await q.locator('#resume').setInputFiles(output);await q.waitForFunction(()=>document.getElementById('progress').textContent.startsWith('2 rated'));
assert.equal(await q.locator('.rating').count(),2);assert.equal(errors.length,0,errors.join('\n'));assert.equal(external.length,0);
console.log('Real blinded evidence page rendered and navigated offline. Synthetic support, linked comments, split claim, citation, export, reload and fresh-profile import passed.');
await second.close();
}finally{await browser.close();fs.rmSync(dir,{recursive:true,force:true})}
})().catch(err=>{console.error(err);process.exit(1)});
