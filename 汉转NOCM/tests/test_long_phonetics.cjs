// Headless regression against real renderers; never loads personal data.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const root = path.resolve(__dirname, '../web');
let script = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
script = script.replace(/\}\)\(\);\s*$/, `
  window.__longPhonetics = {
    setup() {
      const samples = ['tuŋ', 'dɻʰwɥjɑwŋ˦˨', 'tʂʰɻɥɑwŋ˨˦'.repeat(10)];
      const original = clone(editor.lines[1][0]);
      editor.lines = [samples.flatMap((phonetic, i) => [
        {...original,char:'音',phonetic,manual_phonetic:'',dialect_phonetic:phonetic,in_bracket:false},
        {...original,char:'改',phonetic:'old',manual_phonetic:phonetic,in_bracket:false},
        {...original,char:'变',phonetic:'old',manual_phonetic:'',dialect_phonetic:phonetic,in_bracket:false},
      ])];
      editor.cursor = [0,0]; editor.selection = null; editor.raw = '音改变'.repeat(3);
      renderEditor();
      return samples;
    },
    image: async () => {
      await openImageExport();
      imageExport.lines = [{source_line:0,blank:false,cells:editor.lines[0].map(cell=>({...cell,phonetic:cell.manual_phonetic || cell.dialect_phonetic || cell.phonetic}))}];
      renderImageLineList(); renderImageCanvas();
    },
    list() {
      const phonetic = 'dɻʰwɥjɑwŋ˦˨'.repeat(10);
      const node = document.createElement('div');
      node.id = 'long-reading-test'; node.style.width = '200px';
      node.innerHTML = readingOptionHtml({phonetic}, {is_poly:true,same_char_count:3,phonetic});
      const batch = document.createElement('div'); batch.className = 'batch-readings';
      batch.textContent = phonetic; node.append(batch);
      const select = document.createElement('select'); select.className = 'select batch-reading';
      const option = document.createElement('option'); option.value = phonetic; option.textContent = phonetic;
      select.append(option); node.append(select);
      document.body.append(node);
      enhanceSelects(node);
    },
  };
})();`);
const server = http.createServer((req,res)=>{
  const file = path.resolve(root, '.' + new URL(req.url,'http://localhost').pathname);
  if (!file.startsWith(root+path.sep)) return res.writeHead(403).end();
  try {
    res.setHeader('Content-Type', {'.html':'text/html; charset=utf-8','.js':'application/javascript; charset=utf-8','.css':'text/css; charset=utf-8'}[path.extname(file)] || 'application/octet-stream');
    res.end(file===path.join(root,'app.js')?script:fs.readFileSync(file));
  } catch {res.writeHead(404).end();}
});
(async()=>{
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  let browser;
  try {
    browser = await chromium.launch({headless:true,...(process.env.EDGE_PATH?{executablePath:process.env.EDGE_PATH}:{})});
    const page = await browser.newPage();
    const errors=[]; page.on('pageerror',e=>errors.push(e.message));
    await page.goto(`http://127.0.0.1:${server.address().port}/index.html`);
    await page.locator('#app').waitFor({state:'visible'});
    const samples=await page.evaluate(()=>window.__longPhonetics.setup());
    async function complete(selector,label) {
      const failures=await page.locator(selector).evaluateAll(nodes=>nodes.filter(n=>{
        const style=getComputedStyle(n);
        return style.textOverflow==='ellipsis' || n.scrollWidth>n.clientWidth+1 || n.scrollHeight>n.clientHeight+1;
      }).map(n=>({class:n.className,text:n.textContent,width:n.clientWidth,scroll:n.scrollWidth,height:n.clientHeight,scrollHeight:n.scrollHeight})));
      assert.deepEqual(failures,[],label);
    }
    for(const width of [320,390,700,1280]) for(const theme of ['light','dark']) {
      await page.setViewportSize({width,height:850});
      await page.evaluate(theme=>document.documentElement.dataset.theme=theme,theme);
      await complete('.cell, .cell-phon, .editor-line',`editor ${width} ${theme}`);
      const widths=await page.locator('.cell').evaluateAll(nodes=>nodes.map(n=>n.getBoundingClientRect().width));
      assert.equal(widths[0],38,'short IPA stays compact');
      assert(widths[3]>38,'long IPA expands its cell');
      assert.deepEqual(await page.locator('.cell-phon').allTextContents(),samples.flatMap(s=>[s,s,s]));
      await page.evaluate(()=>window.__longPhonetics.image());
      await complete('.image-line-mini-cell, .image-line-mini-cell > small, .image-line-text',`image line ${width} ${theme}`);
      assert.deepEqual(await page.locator('.image-line-mini-cell > small').allTextContents(),samples.flatMap(s=>[s,s,s]));
      await page.evaluate(()=>document.querySelector('#image-export-dialog').close());
    }
    await page.evaluate(()=>window.__longPhonetics.list());
    await complete('#long-reading-test, #long-reading-test .reading-option, #long-reading-test .reading-phon, #long-reading-test .batch-readings','reading lists');
    await complete('#long-reading-test .custom-select-trigger, #long-reading-test .custom-select-value','reading selector');
    await page.locator('#long-reading-test .custom-select-trigger').scrollIntoViewIfNeeded();
    await page.waitForTimeout(80);
    await page.locator('#long-reading-test .custom-select-trigger').click();
    await complete('.phonetic-select-menu .custom-select-option','reading menu');
    await page.keyboard.press('Escape');
    const out=path.resolve(__dirname,'../output/long-phonetics');fs.mkdirSync(out,{recursive:true});
    await page.locator('#editor-scroll').screenshot({path:path.join(out,'editor.png')});
    assert.deepEqual(errors,[]);
    console.log('PASS: complete normal/manual/dialect IPA, 4 widths x 2 themes, compact short cells, image line preview and reading lists');
  } finally {if(browser) await browser.close();await new Promise(r=>server.close(r));}
})().catch(e=>{console.error(e);process.exitCode=1;});
