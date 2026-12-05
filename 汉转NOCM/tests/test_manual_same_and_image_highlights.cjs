// Isolated browser fixtures: no desktop input, personal drafts, or schemes.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const root=path.resolve(__dirname,'../web');
let source=fs.readFileSync(path.join(root,'app.js'),'utf8');
source=source.replace(/\}\)\(\);\s*$/, `
  window.__featureTest = {
    async inspect(manual) {
      if (manual) await api.set_manual_phonetic(1,0,'dɻʰja˨˦');
      editor=(await api.get_state()).editor; editor.selection=null;
      inspectorCell={line:1,column:0}; renderEditor(); renderInspector();
    },
    snapshot:()=>clone(editor), idle:()=>actionQueue,
    openImage:async()=>{
      await openImageExport();
      imageExport.lines=[{source_line:0,blank:false,cells:[
        {char:'多',phonetic:'ta',is_poly:true},
        {char:'选',phonetic:'ta',selected:'manual'},
        {char:'全',phonetic:'ta',selected:'global_recent'},
        {char:'标',phonetic:'ta',manual_hl:true},
        {char:'更',phonetic:'ta',stale:true},
        {char:'缺',phonetic:'ta',missing_phonetic:true},
        {char:'改',phonetic:'manual',manual_phonetic:'manual',is_poly:true},
        {char:'变',phonetic:'changed',dialect_changed:true},
      ]}];
      renderImageLineList(); renderImageCanvas();
    },
    lines:()=>clone(imageExport.lines),
    settings:()=>clone(imageHighlights),
    keys:()=>IMAGE_HIGHLIGHT_OPTIONS.map(([key])=>key),
    restore:()=>applyPersistentUiPreferences(state.ui_preferences),
    repaint:()=>renderImageCanvas(),
    paint(cell) {
      const canvas=document.createElement('canvas');canvas.width=200;canvas.height=160;
      const ctx=canvas.getContext('2d');const draws=[];
      for(const method of ['fill','stroke','arc','fillText']){
        const original=ctx[method].bind(ctx);
        ctx[method]=(...args)=>{draws.push([method,ctx.fillStyle,ctx.strokeStyle,...args]);return original(...args);};
      }
      drawImageCell(ctx,cell,0,0,{cellWidth:100,cellHeight:112,radius:8,charSize:38,phonSize:22,charCenterY:31,phonCenterY:82},imageThemeColors());
      return draws;
    },
  };
})();`);
const server=http.createServer((req,res)=>{
 const file=path.resolve(root,'.'+new URL(req.url,'http://localhost').pathname);
 if(!file.startsWith(root+path.sep)) return res.writeHead(403).end();
 try {
   res.setHeader('Content-Type',{'.html':'text/html; charset=utf-8','.js':'application/javascript; charset=utf-8','.css':'text/css; charset=utf-8'}[path.extname(file)]||'application/octet-stream');
   res.end(file===path.join(root,'app.js')?source:fs.readFileSync(file));
 }catch{res.writeHead(404).end();}
});
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));let browser;
 try{
  browser=await chromium.launch({headless:true,...(process.env.EDGE_PATH?{executablePath:process.env.EDGE_PATH}:{})});
  const page=await browser.newPage({viewport:{width:1280,height:850}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://127.0.0.1:'+server.address().port+'/index.html');
  await page.locator('#app').waitFor({state:'visible'});
  await page.evaluate(()=>window.__featureTest.inspect(false));
  await page.locator('#edit-manual-phonetic').waitFor();
  assert.equal(await page.locator('#apply-manual-phonetic-to-same').count(),0);
  await page.evaluate(()=>window.__featureTest.inspect(true));
  await page.getByRole('button',{name:'应用到本文同字',exact:true}).click();
  await page.evaluate(()=>window.__featureTest.idle());
  const snapshot=await page.evaluate(()=>window.__featureTest.snapshot());
  assert.deepEqual(snapshot.lines[1].slice(0,2).map(c=>c.manual_phonetic),['dɻʰja˨˦','dɻʰja˨˦']);
  assert.equal(snapshot.lines[1][2].manual_phonetic||'','');
  assert(snapshot.raw.includes('关关'));
  assert(await page.locator('#reset-manual-phonetic').isVisible());
  await page.evaluate(()=>window.__featureTest.openImage());
  const raw=await page.evaluate(()=>window.__featureTest.lines());
  const keys=await page.evaluate(()=>window.__featureTest.keys());
  assert.equal(keys.length,8);
  await page.locator('.image-highlight-settings summary').click();
  const baseline=await page.locator('#image-export-canvas').evaluate(c=>c.toDataURL());
  const keyCells={
    polyphonic:{char:'字',phonetic:'ta',is_poly:true},
    local_reading:{char:'字',phonetic:'ta',selected:'manual'},
    global_reading:{char:'字',phonetic:'ta',selected:'global_recent'},
    manual_highlight:{char:'字',phonetic:'ta',manual_hl:true},
    reading_update:{char:'字',phonetic:'ta',stale:true},
    missing_phonetic:{char:'字',phonetic:'ta',missing_phonetic:true},
    manual_phonetic:{char:'字',phonetic:'ta',manual_phonetic:'ta',is_poly:true},
    sound_change:{char:'字',phonetic:'ta',dialect_changed:true},
  };
  const neutral={char:'字',phonetic:'ta'};
  for(const key of keys){
    const on=await page.evaluate(c=>window.__featureTest.paint(c),keyCells[key]);
    const plain=await page.evaluate(c=>window.__featureTest.paint(c),neutral);
    assert.notDeepEqual(on,plain,key+' initially highlighted');
    await page.locator('[data-image-highlight="'+key+'"]').uncheck();
    const off=await page.evaluate(c=>window.__featureTest.paint(c),keyCells[key]);
    assert.deepEqual(off,plain,key+' disabled removes fill, strokes, dots and color');
    assert.equal((await page.evaluate(()=>window.__featureTest.settings()))[key],false);
    assert.equal(await page.locator('#image-highlight-all').evaluate(n=>n.indeterminate),true);
    assert.notEqual(await page.locator('#image-export-canvas').evaluate(c=>c.toDataURL()),baseline);
    await page.locator('[data-image-highlight="'+key+'"]').check();
    assert.equal(await page.locator('#image-export-canvas').evaluate(c=>c.toDataURL()),baseline);
  }
  // Disabling just the manual-IPA color must not revive polyphonic orange.
  await page.locator('[data-image-highlight="manual_phonetic"]').uncheck();
  assert.deepEqual(await page.evaluate(c=>window.__featureTest.paint(c),keyCells.manual_phonetic),await page.evaluate(c=>window.__featureTest.paint(c),neutral));
  await page.locator('[data-image-highlight="manual_phonetic"]').check();
  await page.locator('#image-highlight-all').uncheck();
  assert((await page.evaluate(()=>window.__featureTest.settings())) && Object.values(await page.evaluate(()=>window.__featureTest.settings())).every(v=>v===false));
  assert.equal(await page.locator('#image-highlight-all').evaluate(n=>n.indeterminate),false);
  assert.equal(await page.locator('.image-line-mini-cell').evaluateAll(ns=>ns.some(n=>n.classList.length!==1)),false);
  assert.deepEqual(await page.evaluate(()=>window.__featureTest.lines()),raw,'export controls never modify source fields or phonetics');
  await page.evaluate(()=>window.__featureTest.idle());
  await page.locator('#close-image-export').click();
  await page.evaluate(()=>window.__featureTest.openImage());
  assert.equal(await page.locator('[data-image-highlight]:checked').count(),0,'reopening preserves preferences');
  await page.evaluate(()=>window.__featureTest.restore());
  assert.equal(await page.locator('[data-image-highlight]:checked').count(),0,'restoring persisted UI state preserves preferences');
  await page.locator('.image-highlight-settings summary').click();
  await page.locator('#image-highlight-all').check();
  for(const width of [320,390,700,1280])for(const theme of ['light','dark']){
    await page.setViewportSize({width,height:850});
    await page.evaluate(t=>{document.documentElement.dataset.theme=t;window.__featureTest.repaint();},theme);
    const failures=await page.locator('#image-export-dialog,.image-highlight-options,.image-highlight-options label,.manual-reading-actions').evaluateAll(ns=>ns.filter(n=>n.getClientRects().length && n.scrollWidth>n.clientWidth+2).map(n=>n.className));
    assert.deepEqual(failures,[],width+' '+theme);
    const placement=await page.evaluate(()=>{
      const panel=document.querySelector('#image-highlight-options').getBoundingClientRect();
      const toggle=document.querySelector('#image-highlight-settings').getBoundingClientRect();
      const copy=document.querySelector('#copy-image-export').getBoundingClientRect();
      return {left:panel.left,right:panel.right,width:window.innerWidth,beforeCopy:toggle.right<=copy.left};
    });
    assert(placement.left>=0 && placement.right<=placement.width && placement.beforeCopy,'footer popover fits '+JSON.stringify(placement));
    assert.equal(await page.locator('.image-line-panel .image-highlight-settings').count(),0);
    if(width<=700){
      const gap=await page.evaluate(()=>document.querySelector('.image-preview-panel').getBoundingClientRect().top-document.querySelector('.image-line-panel').getBoundingClientRect().bottom);
      assert(gap<2,'mobile preview follows controls without an empty grid row');
      assert((await page.locator('.image-line-list').boundingBox()).height>=54,'line list remains accessible with settings open');
    }
  }
  const out=path.resolve(__dirname,'../output/manual-same-and-image-highlights');fs.mkdirSync(out,{recursive:true});
  await page.locator('#image-export-dialog').screenshot({path:path.join(out,'image-highlights.png')});
  await page.setViewportSize({width:390,height:850});
  await page.locator('#image-export-dialog').screenshot({path:path.join(out,'image-highlights-mobile.png')});
  await page.locator('#image-highlight-settings-toggle').focus();
  await page.keyboard.press('Escape');
  assert.equal(await page.locator('#image-highlight-settings').evaluate(n=>n.open),false);
  assert(await page.locator('#image-export-dialog').isVisible(),'Escape dismisses highlight popup before dialog');
  await page.locator('#close-image-export').click();
  assert.deepEqual((await page.evaluate(()=>window.__featureTest.snapshot())).lines,snapshot.lines,'image controls never mutate editor');
  assert.deepEqual(errors,[]);
  console.log('PASS: same-character manual IPA button; 8 independent image highlight modes, master/mixed state, real canvas rendering, unchanged source, persistence, 4 widths x 2 themes');
 }finally{if(browser)await browser.close();await new Promise(r=>server.close(r));}
})().catch(e=>{console.error(e);process.exitCode=1;});
