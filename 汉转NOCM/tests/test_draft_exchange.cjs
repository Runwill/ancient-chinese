// Tests real menu, browser downloads, file drop and input without personal data.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const http=require('node:http');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const root=path.resolve(__dirname,'../web');
const documentFixture={schema_version:5,name:'分享文稿',buffer:[['甲','甲']],cell_info:[[
  {phonetic:'tuk',manual_phonetic:'dɻʰja˨˦',is_poly:true,selected:'none',manual_hl:true},
  {phonetic:'tu',manual_phonetic:'',is_poly:true,selected:'manual',manual_hl:false},
]],dialect_options:{dialect_xitu:true},dialect_options_mode:'masters'};
let source=fs.readFileSync(path.join(root,'app.js'),'utf8');
source=source.replace(/\}\)\(\);\s*$/, `
  window.__exchangeTest={
    setup(){
      let imported=0;
      api.open_source_url=async url=>{window.__openedExternal=url;return {ok:true};};
      api.get_cell_details=async(line,column)=>({...clone(editor.lines[line][column]),line,column,draft_id:editor.current_draft,options:[],same_char_count:2});
      api.export_draft_file=async(filename,author)=>({ok:true,download:true,filename:'分享文稿.pboc.json',content:JSON.stringify({format:'pboc-draft',version:1,author,document:window.__documentFixture})});
      api.import_draft_file=async text=>{
        const value=JSON.parse(text);if(value.format!=='pboc-draft')throw new Error('不是 PBOC 文稿文件');
        const id='imported_'+(++imported)+'.json', doc=value.document, result=clone(state);
        result.editor={...clone(editor),current_draft:id,current_name:doc.name,raw:doc.buffer.map(l=>l.join('')).join('\\n'),cursor:[0,0],selection:null,
          lines:doc.buffer.map((line,li)=>line.map((char,ci)=>({char,...doc.cell_info[li][ci],in_bracket:false})))};
        const entry={filename:id,name:doc.name,preview:doc.buffer.flat().join(''),source_author:value.author};
        result.drafts.unshift(entry);result.recent_drafts.unshift(entry);return result;
      };
    },
    snapshot:()=>clone(state),idle:()=>actionQueue,
    about:()=>openMaintenance('about'),
    inspect(){inspectorCell={line:0,column:0};renderInspector();},
  };
})();`);
const server=http.createServer((req,res)=>{
 const file=path.resolve(root,'.'+new URL(req.url,'http://localhost').pathname);
 if(!file.startsWith(root+path.sep))return res.writeHead(403).end();
 try{res.setHeader('Content-Type',{'.html':'text/html; charset=utf-8','.js':'application/javascript; charset=utf-8','.css':'text/css; charset=utf-8'}[path.extname(file)]||'application/octet-stream');res.end(file===path.join(root,'app.js')?source:fs.readFileSync(file));}catch{res.writeHead(404).end();}
});
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));let browser;
 try{
  browser=await chromium.launch({headless:true,...(process.env.EDGE_PATH?{executablePath:process.env.EDGE_PATH}:{})});
  const page=await browser.newPage({viewport:{width:1280,height:850},acceptDownloads:true});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(d=>window.__documentFixture=d,documentFixture);
  await page.goto('http://127.0.0.1:'+server.address().port+'/index.html');
  await page.locator('#app').waitFor({state:'visible'});
  await page.evaluate(()=>window.__exchangeTest.setup());
  const before=await page.evaluate(()=>window.__exchangeTest.snapshot());
  async function exportViaMenu(author){
    await page.locator('.draft-row[data-id="demo.json"] .tree-menu').first().click();
    await page.locator('[data-action="export-file"]').click();
    await page.locator('#prompt-input').fill(author);
    const downloading=page.waitForEvent('download');
    await page.locator('#prompt-confirm').click();
    const download=await downloading;
    assert(download.suggestedFilename().endsWith('.pboc.json'));
    const text=fs.readFileSync(await download.path(),'utf8');
    assert.equal(JSON.parse(text).author,author);
    return text;
  }
  const content=await exportViaMenu('原作者 <甲>');
  assert.deepEqual((await page.evaluate(()=>window.__exchangeTest.snapshot())).editor,before.editor,'export is non-mutating');
  const packageFile={name:'分享文稿.pboc.json',mimeType:'application/json',buffer:Buffer.from(content)};
  await page.evaluate(text=>{
    const transfer=new DataTransfer();transfer.items.add(new File([text],'分享文稿.pboc.json',{type:'application/json'}));
    document.querySelector('#editor').dispatchEvent(new DragEvent('dragover',{bubbles:true,cancelable:true,dataTransfer:transfer}));
  },content);
  assert(await page.locator('body').evaluate(n=>n.classList.contains('draft-file-drop')));
  await page.evaluate(text=>{
    const transfer=new DataTransfer();transfer.items.add(new File([text],'分享文稿.pboc.json',{type:'application/json'}));
    document.querySelector('#editor').dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:transfer}));
  },content);
  await page.evaluate(()=>window.__exchangeTest.idle());
  assert.equal(await page.locator('body').evaluate(n=>n.classList.contains('draft-file-drop')),false);
  let imported=await page.evaluate(()=>window.__exchangeTest.snapshot());
  assert.equal(imported.editor.raw,'甲甲');
  assert.equal(imported.editor.lines[0][0].manual_phonetic,'dɻʰja˨˦');
  assert.equal(imported.drafts.length,before.drafts.length+1);
  assert.equal(await page.locator('.draft-row[data-id="imported_1.json"] .draft-origin').first().textContent(),'来自 原作者 <甲>');
  assert.equal(await page.locator('.draft-origin img').count(),0,'author is escaped text');
  await page.locator('#import-draft-input').setInputFiles(packageFile);
  await page.evaluate(()=>window.__exchangeTest.idle());
  assert.equal((await page.evaluate(()=>window.__exchangeTest.snapshot())).drafts.length,before.drafts.length+2);
  await page.evaluate(()=>window.__exchangeTest.inspect());
  await page.locator('#apply-manual-phonetic-to-same').waitFor();
  assert.equal(await page.locator('.manual-reading-label').count(),0);
  assert(!(await page.locator('.inspector-reading-row').textContent()).includes('手动修改'));
  assert.equal(await page.locator('.manual-reading-actions button').count(),3);
  const labelFree=await page.locator('.inspector-reading-row').evaluate(n=>{
    const text=n.querySelector('.manual-reading').getBoundingClientRect(),buttons=n.querySelector('.manual-reading-actions').getBoundingClientRect();
    return buttons.top<text.bottom && buttons.bottom>text.top;
  });
  assert(labelFree,'normal IPA and three actions remain on one row');
  const stable=await page.evaluate(()=>window.__exchangeTest.snapshot());
  await page.locator('#import-draft-input').setInputFiles({name:'wrong.json',mimeType:'application/json',buffer:Buffer.from('{}')});
  await page.evaluate(()=>window.__exchangeTest.idle());
  assert.deepEqual(await page.evaluate(()=>window.__exchangeTest.snapshot()),stable);
  assert((await page.locator('.toast.error').allTextContents()).some(s=>s.includes('不是 PBOC')));
  // Internal tree drags have no Files type and must not trigger file imports.
  await page.evaluate(()=>{
    const transfer=new DataTransfer();transfer.setData('text/plain','demo.json');
    document.body.dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:transfer}));
  });
  assert.deepEqual(await page.evaluate(()=>window.__exchangeTest.snapshot()),stable);
  for(const width of [320,390,700,1280]){
    await page.setViewportSize({width,height:850});
    const overflow=await page.locator('.draft-main,.draft-row').evaluateAll(ns=>ns.filter(n=>n.getClientRects().length && n.scrollWidth>n.clientWidth+2).map(n=>n.className));
    assert.deepEqual(overflow,[],width+' origin layout');
  }
  await page.setViewportSize({width:1280,height:850});
  const out=path.resolve(__dirname,'../output/draft-exchange');fs.mkdirSync(out,{recursive:true});
  await page.locator('.workspace').screenshot({path:path.join(out,'imported-author.png')});
  // Blank signatures are supported and cancel never starts a download.
  await exportViaMenu('');
  await page.locator('.draft-row[data-id="demo.json"] .tree-menu').first().click();
  await page.locator('[data-action="export-file"]').click();
  await page.locator('#prompt-dialog button[value="cancel"]').first().click();
  await page.evaluate(()=>window.__exchangeTest.about());
  const tester=page.getByRole('link',{name:'Bilibili-@I_H_S_',exact:true});
  assert.equal(await tester.getAttribute('href'),'https://b23.tv/NT5725B');
  await tester.click();
  assert.equal(await page.evaluate(()=>window.__openedExternal),'https://b23.tv/NT5725B');
  assert.deepEqual(errors,[]);
  console.log('PASS: export menu and signature, actual JSON download, file drop and picker, author escaping, new copies, invalid files, internal drag guard, compact manual actions');
 }finally{if(browser)await browser.close();await new Promise(r=>server.close(r));}
})().catch(e=>{console.error(e);process.exitCode=1;});
