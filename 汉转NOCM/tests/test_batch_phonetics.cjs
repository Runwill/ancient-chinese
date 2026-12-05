// Headless UI regression; no personal draft or scheme files are loaded.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const { execFileSync } = require('node:child_process');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const root = path.resolve(__dirname, '../web');
const fixture = JSON.parse(execFileSync('python', ['-c',
  'import json; from tests.test_phonetic_import import POEM; from phonetic_import import parse_annotated_phonetics; print(json.dumps({"text":POEM,"items":parse_annotated_phonetics(POEM)}))'],
  {cwd:path.resolve(__dirname,'..'),encoding:'utf8',env:{...process.env,PYTHONIOENCODING:'utf-8'}}));
let source = fs.readFileSync(path.join(root,'app.js'),'utf8');
source = source.replace(/\}\)\(\);\s*$/, `
  window.__batchTest = {
    open: openBatchEditor,
    setup: () => {
      api.preview_manual_phonetics = async text => {
        if(text.includes('bad')) throw new Error('第 1 字不匹配：请核对文字');
        if(window.__batchDelay) await new Promise(r=>setTimeout(r,100));
        const items=text==='落(lɑk˦/lɔk˦)'?[{char:'落',candidates:['lɑk˦','lɔk˦']}]:window.__fixture.items;
        return {token:'fixture',count:items.length,multiple:items.filter(item=>item.candidates.length>1).length,
          items:items.map((item,index)=>({...item,index,line:Math.floor(index/16),column:index%16,before:index%2?'kˤro[n]':'old-long-reading',had_manual:index===0}))};
      };
      api.apply_manual_phonetics = async (text,token,choices) => {
        if(window.__failApply) throw new Error('文稿或读音已变化，请重新预览后应用');
        window.__batchApplied = {text,token,choices};
        return {count:choices.filter(Boolean).length,editor:await api.get_editor()};
      };
    },
  };
})();`);
const server=http.createServer((req,res)=>{
  const file=path.resolve(root,'.'+new URL(req.url,'http://localhost').pathname);
  if(!file.startsWith(root+path.sep))return res.writeHead(403).end();
  try{
    res.setHeader('Content-Type', {'.html':'text/html; charset=utf-8','.js':'application/javascript; charset=utf-8','.css':'text/css; charset=utf-8'}[path.extname(file)]||'application/octet-stream');
    res.end(file===path.join(root,'app.js')?source:fs.readFileSync(file));
  }catch{res.writeHead(404).end();}
});
(async()=>{
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  let browser;
  try{
    browser=await chromium.launch({headless:true,...(process.env.EDGE_PATH?{executablePath:process.env.EDGE_PATH}:{})});
    const page=await browser.newPage();
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    await page.addInitScript(f=>{window.__fixture=f;},fixture);
    await page.goto(`http://127.0.0.1:${server.address().port}/index.html`);
    await page.locator('#app').waitFor({state:'visible'});
    await page.evaluate(()=>window.__batchTest.setup());
    for(const width of [320,390,700,1280])for(const theme of ['light','dark']){
      console.log(`Checking batch preview ${width} ${theme}`);
      await page.setViewportSize({width,height:850});
      await page.evaluate(theme=>document.documentElement.dataset.theme=theme,theme);
      await page.evaluate(()=>window.__batchTest.open());
      await page.locator('[data-batch-tab="phonetics"]').click();
      assert(await page.locator('#batch-list').isHidden());
      await page.locator('#batch-phonetic-input').fill(fixture.text);
      await page.locator('#preview-batch-phonetics').click();
      await page.locator('.batch-phonetic-row').first().waitFor();
      assert.equal(await page.locator('.batch-phonetic-row').count(),fixture.items.length);
      assert(await page.locator('#apply-batch-phonetics').isEnabled());
      assert.equal(await page.locator('.batch-phonetic-choice').count(),0);
      const overflow=await page.locator('#batch-dialog, .batch-phonetics, .batch-phonetic-row, .batch-phonetic-actions').evaluateAll(nodes=>nodes.filter(n=>n.scrollWidth>n.clientWidth+2).map(n=>({class:n.className,width:n.clientWidth,scroll:n.scrollWidth})));
      assert.deepEqual(overflow,[],`layout ${width} ${theme}`);
      // Individual positions can be skipped without changing the displayed example.
      await page.locator('.batch-phonetic-row').first().locator('input').uncheck();
      assert(await page.locator('#apply-batch-phonetics').isEnabled());
      if(width===1280&&theme==='dark'){
        const out=path.resolve(__dirname,'../output/batch-phonetics');fs.mkdirSync(out,{recursive:true});
        await page.locator('#batch-phonetics').evaluate(n=>n.scrollTop=0);
        await page.locator('#batch-dialog').screenshot({path:path.join(out,'preview-dark.png')});
      }
      if(width===390&&theme==='light'){
        const out=path.resolve(__dirname,'../output/batch-phonetics');fs.mkdirSync(out,{recursive:true});
        await page.locator('#batch-phonetics').evaluate(n=>n.scrollTop=0);
        await page.locator('#batch-dialog').screenshot({path:path.join(out,'preview-mobile.png')});
      }
      await page.locator('#apply-batch-phonetics').click();
      await page.waitForFunction(()=>window.__batchApplied);
      assert(await page.locator('#batch-dialog').isHidden());
      const result=await page.evaluate(()=>window.__batchApplied);
      assert.equal(result.choices.filter(v=>v===null).length,1);
      assert(result.choices.includes('ɰɥu˥'));
      assert(result.choices.includes('ɻjɨ˨˩'));
      await page.evaluate(()=>delete window.__batchApplied);
    }
    // A separate synthetic case covers alternatives; the real poem has none.
    await page.evaluate(()=>window.__batchTest.open());
    await page.locator('[data-batch-tab="phonetics"]').click();
    await page.locator('#batch-phonetic-input').fill('落(lɑk˦/lɔk˦)');
    await page.locator('#preview-batch-phonetics').click();
    const row=page.locator('.batch-phonetic-row').first();
    await row.waitFor();
    assert(await page.locator('#apply-batch-phonetics').isDisabled());
    await row.locator('input').uncheck();
    assert.equal(await row.locator('.batch-phonetic-choice').inputValue(),'');
    await row.locator('input').check();
    await row.locator('.custom-select-trigger').scrollIntoViewIfNeeded();
    await page.waitForTimeout(80);
    await row.locator('.custom-select-trigger').click();
    await page.getByRole('option',{name:'lɔk˦',exact:true}).click();
    assert.equal(await row.locator('.batch-phonetic-choice').inputValue(),'lɔk˦');
    assert(await page.locator('#apply-batch-phonetics').isEnabled());
    await page.locator('#apply-batch-phonetics').click();
    await page.waitForFunction(()=>window.__batchApplied);
    assert.deepEqual(await page.evaluate(()=>window.__batchApplied.choices),['lɔk˦']);
    await page.evaluate(()=>delete window.__batchApplied);
    await page.evaluate(()=>window.__batchTest.open());
    await page.locator('[data-batch-tab="phonetics"]').click();
    await page.locator('#batch-phonetic-input').fill('bad');
    await page.locator('#preview-batch-phonetics').click();
    await page.waitForFunction(()=>document.querySelector('#batch-phonetic-status').textContent.includes('不匹配'));
    assert(await page.locator('#apply-batch-phonetics').isDisabled());
    // Edits and a delayed preview response must never re-enable stale choices.
    await page.evaluate(()=>window.__batchDelay=true);
    await page.locator('#batch-phonetic-input').fill(fixture.text);
    await page.locator('#preview-batch-phonetics').click();
    await page.locator('#batch-phonetic-input').fill('changed');
    await page.waitForTimeout(150);
    assert.equal(await page.locator('.batch-phonetic-row').count(),0);
    assert(await page.locator('#apply-batch-phonetics').isDisabled());
    await page.evaluate(()=>{window.__batchDelay=false;window.__failApply=true;});
    await page.locator('#batch-phonetic-input').fill(fixture.text);
    await page.locator('#preview-batch-phonetics').click();
    await page.locator('.batch-phonetic-row').first().waitFor();
    await page.locator('.batch-phonetic-row').evaluateAll(rows=>rows.forEach(row=>{
      if(row.querySelector('select')){const check=row.querySelector('input');check.checked=false;check.dispatchEvent(new Event('change',{bubbles:true}));}
    }));
    await page.locator('#apply-batch-phonetics').click();
    await page.waitForFunction(()=>document.querySelector('#batch-phonetic-status').textContent.includes('重新预览'));
    assert(await page.locator('#batch-dialog').isVisible());
    assert(await page.locator('#apply-batch-phonetics').isDisabled());
    assert.deepEqual(errors,[]);
    console.log('PASS: full poem, candidate selection and skip, atomic apply payload, 4 widths x 2 themes, input invalidation and delayed preview');
  }finally{if(browser)await browser.close();await new Promise(r=>server.close(r));}
})().catch(error=>{console.error(error);process.exitCode=1;});
