// Headless layout contracts; uses browser preview fixtures, never personal files.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const root = path.resolve(__dirname, '../web');
let script = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
script = script.replace('compare_scheme: async () => ({', `compare_scheme: async () => ({differences:[
  {category:'基础映射',key:'coda.j',before:'й',after:'y'},
  {category:'附加替换',key:'pharyngeal_relax',before:[],after:[['kh','h']]},
  {category:'附加替换',key:'post_replace',before:[[{type:'map_concat',parts:[['onset','w'],['glide','r']]},'ws']],after:[['kh','h']]},
]}), unused_compare_scheme: async () => ({`);
script = script.replace(/\}\)\(\);\s*$/, `
  window.__layoutTest = {
    open: async tab => {
      await openSchemeEditor('current_suno');
      schemeDraft.options.dialect_xitu = true;
      schemeDraft.options.dialect_xitu_jizhi = true;
      schemeDraft.options.dialect_xitu_ruiliu_wen = true;
      schemeDraft.maps.onset.long = 'abcdefghijklmnopqrstuvwxyz';
      schemeDraft.maps.onset['abcdefghijklmnopqrstuvwxyzabcdefghijklmnopqrstuvwxyz'] = 'abcdefghijklmnopqrstuvwxyzabcdefghijklmnopqrstuvwxyz';
      schemeDraft.labels.onset = {long: '很长的中文说明，用于检查输入列不挤压操作。'};
      schemeDraft.rules.post_replace = [['abcdefghijklmnopqrstuvwxyzabcdefghijklmnopqrstuvwxyz', 'abcdefghijklmnopqrstuvwxyzabcdefghijklmnopqrstuvwxyz', '长查找和长替换'], ...schemeDraft.rules.pre_normalize];
      schemeTab = tab; renderSchemeEditor();
    },
    draft: async () => {
      await openDraftDialect('demo.json');
      draftDialectDraft = {options: clone(schemeDraft.options), definitions: clone(schemeDraft.option_definitions), mode:'all'};
      renderDraftDialectOptions();
    },
    batch: openBatchEditor, maintenance: openMaintenance,
    image: async () => {
      await openImageExport();
      imageExport.lines = [{source_line:0, blank:false, cells: Array.from({length:40}, (_,i)=>({char:'音',phonetic:i%2 ? 'kˤro[n]s' : 'tɕʰwɑŋʔsuperlong',selected:'none'}))}];
      window.__canvasDraws = [];
      renderImageCanvas();
      return imageExport.ready;
    },
    sizing: schemeTableSizing,
  };
})();`);
const server = http.createServer((req,res) => {
  const file = path.resolve(root, '.' + new URL(req.url,'http://localhost').pathname);
  if (!file.startsWith(root + path.sep)) return res.writeHead(403).end();
  try {
    res.setHeader('Content-Type', {'.html':'text/html; charset=utf-8','.js':'application/javascript; charset=utf-8','.css':'text/css; charset=utf-8'}[path.extname(file)] || 'application/octet-stream');
    res.end(file === path.join(root,'app.js') ? script : fs.readFileSync(file));
  } catch {res.writeHead(404).end();}
});
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 let browser;
 try {
  browser = await chromium.launch({headless:true,...(process.env.EDGE_PATH ? {executablePath:process.env.EDGE_PATH} : {})});
  const page = await browser.newPage({viewport:{width:1440,height:900}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
    const draw=CanvasRenderingContext2D.prototype.fillText;
    CanvasRenderingContext2D.prototype.fillText=function(text,x,y,maxWidth){
      if(window.__canvasDraws && this.canvas.id==='image-export-canvas') window.__canvasDraws.push({text,x,y,maxWidth,measured:this.measureText(text).width});
      return maxWidth === undefined ? draw.call(this,text,x,y) : draw.call(this,text,x,y,maxWidth);
    };
  });
  await page.goto(`http://127.0.0.1:${server.address().port}/index.html`);
  await page.locator('#app').waitFor({state:'visible'});
  const close=()=>page.evaluate(()=>document.querySelectorAll('dialog[open]').forEach(d=>d.close()));
  async function fits(selector, label) {
    const failures = await page.locator(selector).evaluateAll(nodes=>nodes.filter(n=>n.getClientRects().length && n.scrollWidth>n.clientWidth+2).map(n=>({class:n.className,width:n.clientWidth,scroll:n.scrollWidth})));
    assert.deepEqual(failures,[],label);
  }
  for(const width of [320,360,390,540,620,700,701,720,740,820,960,1280,1440]){
    await close(); await page.setViewportSize({width,height:900});
    if(width>700) await fits('.workspace',`workspace ${width}`);
    for(const tab of ['maps','rules','phonology','tools']){
      await close();await page.evaluate(tab=>window.__layoutTest.open(tab),tab);
      await page.waitForTimeout(40);
      await fits('#scheme-dialog, .scheme-layout, .scheme-meta, #scheme-content, .data-table, .rule-list, .option-groups, .option-row, .diff-entry',`${tab} ${width}`);
      if (width >= 960) {
        const dialogSizing = await page.locator('#scheme-dialog').evaluate(dialog => {
          const content = dialog.querySelector('#scheme-content');
          const root = content?.firstElementChild;
          const selectors = ['.scheme-options-intro', '.option-groups', '.scheme-map-sections', '.scheme-rule-sections', '.diff-controls', '.diff-group'];
          const contentWidth = Math.max(0, ...selectors.flatMap(selector => [...(root?.querySelectorAll(selector) || [])].map(node => node.getBoundingClientRect().width)));
          const expected = Math.min(window.innerWidth - 34, Math.max(680, Math.ceil(contentWidth + 36)));
          return { actual: dialog.getBoundingClientRect().width, expected, contentWidth };
        });
        assert(Math.abs(dialogSizing.actual - dialogSizing.expected) < 3, `${tab} auto window width: ${JSON.stringify(dialogSizing)}`);
      }
      if(tab==='phonology'){
        const rows=await page.locator('.option-row').evaluateAll(nodes=>nodes.map(n=>({width:n.querySelector('.option-copy').getBoundingClientRect().width,height:n.getBoundingClientRect().height})));
        assert(rows.every(r=>r.width>=130 && r.height<180),`readable phonology ${width}: ${JSON.stringify(rows)}`);
      }
      if(tab==='tools' && width>=960){
        const ruleGroup = page.locator('.diff-group').last();
        const values=await ruleGroup.locator('.diff-value').evaluateAll(nodes=>nodes.map(n=>n.getBoundingClientRect().width));
        assert(values.every(w=>w>=200),`long rule comparison readable at ${width}: ${values}`);
        const topAligned=await ruleGroup.locator('.diff-entry').evaluateAll(rows=>rows.every(r=>{
          const h=r.querySelector('header'),label=h.querySelector('strong');
          return label.getBoundingClientRect().top-h.getBoundingClientRect().top<10;
        }));
        assert(topAligned,`comparison titles top aligned ${width}`);
      }
    }
    await close();await page.evaluate(()=>window.__layoutTest.draft());
    await fits('.draft-dialect-content, .draft-dialect-group, .draft-dialect-child',`draft ${width}`);
    const clipped = await page.locator('#draft-dialect-content .switch').evaluateAll(nodes=>nodes.some(n=>n.getBoundingClientRect().right>document.querySelector('#draft-dialect-content').getBoundingClientRect().right+1));
    assert(!clipped,`draft switches ${width}`);
    await close();await page.evaluate(()=>window.__layoutTest.batch());
    await fits('#batch-list, .batch-row',`batch ${width}`);
    const infoWidth=await page.locator('.batch-row > div').first().evaluate(n=>n.getBoundingClientRect().width);
    assert(infoWidth>=100,`batch info ${width}: ${infoWidth}`);
    await close();await page.evaluate(()=>window.__layoutTest.maintenance('shortcuts'));
    await fits('#maintenance-content, .shortcut-grid',`shortcuts ${width}`);
  }
  await close();await page.setViewportSize({width:390,height:844});await page.evaluate(()=>window.__layoutTest.open('maps'));
  await page.locator('#scheme-more-button').click();assert.equal(await page.locator('#scheme-more-button').getAttribute('aria-expanded'),'true');
  await page.locator('#export-scheme-button').focus();await page.keyboard.press('Escape');
  assert.equal(await page.locator('#scheme-more-button').getAttribute('aria-expanded'),'false');assert(await page.locator('#scheme-dialog').evaluate(n=>n.open));
  await page.locator('#scheme-more-button').click();await page.locator('#scheme-dialog h2').click();assert.equal(await page.locator('#scheme-more-button').getAttribute('aria-expanded'),'false');
  await close();await page.setViewportSize({width:1440,height:900});
  assert(await page.evaluate(()=>window.__layoutTest.image()));
  const draws=await page.evaluate(()=>window.__canvasDraws.filter(d=>d.maxWidth!==undefined));
  assert.equal(draws.length,40);assert(draws.every(d=>!d.text.includes('…') && d.maxWidth>=d.measured-.1),'full IPA fits allocated cell');
  assert(new Set(draws.map(d=>d.y)).size>1,'variable cells wrap by actual width');
  await close();await page.evaluate(()=>window.__layoutTest.open('rules'));
  const shortSizing=await page.evaluate(()=>window.__layoutTest.sizing(['x'],['y'],[''],true));
  assert(shortSizing.includes('--table-width:578px'),'short rules do not stretch notes to fill dialog');
  assert.deepEqual(errors,[]);
  console.log('PASS: 13 widths, four scheme tabs, draft switches, batch info, shortcuts, menu dismissal, complete image IPA and variable-width wrapping');
 }finally{if(browser)await browser.close();await new Promise(r=>server.close(r));}
})().catch(e=>{console.error(e);process.exitCode=1;});
