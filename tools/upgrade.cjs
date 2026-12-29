'use strict';
// Reproduce a stale, but coherent, older build in memory. Chrome's HTTP cache
// stays enabled. No intercepted requests, manipulated game state or public URLs.
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const { once } = require('node:events');
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const sri = hex => 'sha256-' + Buffer.from(hex,'hex').toString('base64');
const mime = {'.html':'text/html; charset=utf-8', '.js':'application/javascript', '.json':'application/json',
  '.css':'text/css', '.woff2':'font/woff2', '.webp':'image/webp', '.mp3':'audio/mpeg', '.svg':'image/svg+xml'};

function previous(web) {
  const read = file => fs.readFileSync(path.join(web, file));
  const raw = read('manifest.json');
  const before = JSON.parse(raw);
  const overrides = new Map();
  const oldVersion = '0.0.1';
  let template = read('index.html').toString().replaceAll(before.version, oldVersion)
    .replace(sha(raw), '@@digest@@').replace(sha(raw).slice(0,16), '@@short@@');
  before.version = oldVersion;
  // Change the bytes of code, one mandatory map and the loading wrapper,
  // while leaving the same gameplay and all original media intact.
  for (const key of ['game','loader','maps/crossroads']) {
    const item = before.files[key];
    const bytes = Buffer.concat([read(item.path), Buffer.from('\n ')]);
    const digest = sha(bytes);
    overrides.set(item.path, bytes);
    template = template.replaceAll(sri(item.sha256),sri(digest))
      .replaceAll(item.sha256.slice(0,16),digest.slice(0,16));
    Object.assign(item,{bytes:bytes.length,sha256:digest});
  }
  before.entry = sha(template);
  const packed = Buffer.from(JSON.stringify(before)+'\n');
  const id = sha(packed);
  const index = Buffer.from(template.replace('@@digest@@',id).replace('@@short@@',id.slice(0,16)));
  overrides.set('index.html',index);
  overrides.set('manifest.json',packed);
  overrides.set('release.json',Buffer.from(JSON.stringify({schema:1,version:oldVersion,manifest:id,index:sha(index)})));
  return { overrides, id, oldVersion };
}

async function exercise(browser, web, prefix, stale) {
  const read = name => fs.readFileSync(path.join(web,name));
  const catalog = JSON.parse(read('manifest.json'));
  const expected = sha(read('manifest.json'));
  const allowed = new Set(['index.html','manifest.json','release.json',...Object.values(catalog.files).map(f => f.path)]);
  const access = [], problems = [];
  let updated = false, firstEntry = true, mixedMap = false, replaced = false;
  const server = http.createServer((req,res) => {
    const u = new URL(req.url,'http://localhost');
    const name = u.pathname.slice(prefix.length) || 'index.html';
    if (req.method!=='GET' || !u.pathname.startsWith(prefix) || !allowed.has(name)) {
      problems.push('unexpected request '+u.pathname);
      return res.writeHead(404).end();
    }
    // The CDN returns stale HTML even on the first normal, top-level reload.
    // Only the small pointer tells the client that it must request a fresh copy.
    const staleEntry = updated && firstEntry && name==='index.html';
    if (staleEntry) firstEntry = false;
    const version = !updated || staleEntry || (replaced && name === 'release.json') ? 'older' : 'current';
    let body = (version==='older' && stale.overrides.get(name)) || read(name);
    // A stale edge gives the current URL an incorrect body once. Verify the
    // integrity failure is recovered before the game runs or updates a save.
    if (updated && name===catalog.files['maps/crossroads'].path && !mixedMap) {
      mixedMap = true;
      body = Buffer.from(body);
      body[0] ^= 1;
    }
    access.push({name,version,query:u.search});
    res.writeHead(200, {'Content-Type':mime[path.extname(name)]||'application/octet-stream',
      'Content-Length':body.length,'Cache-Control':name==='index.html'?'no-cache':'public, max-age=600'});
    res.end(body);
  });
  server.listen(0,'127.0.0.1');
  await once(server,'listening');
  const context = await browser.newContext({locale:'zh-CN',viewport:{width:1152,height:648}});
  const page = await context.newPage();
  page.setDefaultTimeout(100000);
  page.on('pageerror',err=>problems.push(String(err)));
  page.on('request',req=>{
    if (/^https?:/.test(req.url()) && !req.url().startsWith(base)) problems.push('outside site '+req.url());
  });
  const base = 'http://127.0.0.1:'+server.address().port+prefix;
  const address = base + '?source=returning#volumes';
  const ready = id => page.waitForFunction(d => typeof artReady !== 'undefined' && artReady &&
    document.querySelector('button[data-do=start]') && document.querySelector('script[src][data-index]')?.dataset.sha===d,id);
  const press = name => page.locator('button[data-do="'+name+'"]:visible').first().click();
  const progress = () => page.evaluate(() => [story.id,story.time,options.guide,activeSlot,
    Object.keys(localStorage).sort().map(key => [key,localStorage.getItem(key)])]);
  const keys = () => page.evaluate(async () => {
    const c = await caches.open('amon.resources.v1:'+new URL('./',document.baseURI).pathname);
    return (await c.keys()).map(r=>r.url);
  });
  try {
    await page.goto(address, {waitUntil:'commit'});
    await ready(stale.id);
    await press('mute');
    await press('settings');
    await press('option.guide');
    await press('close');
    await press('start');
    await page.waitForFunction(()=>started && menu==='opening');
    await page.keyboard.press('Escape');
    await page.waitForFunction(()=>started && !menu && p.on && s.time>.1);
    await page.keyboard.press('Escape');
    await page.waitForFunction(()=>menu==='pause');
    await press('title');
    await page.waitForFunction(()=>!started && !menu && canContinue());
    await page.waitForLoadState('networkidle');
    const oldState = await progress();
    const cache = await keys();
    assert(cache.length>25);
    const pos = access.length;
    updated = true;
    await page.reload({waitUntil:'commit'});
    // The verified entry replaces itself once. Waiting on the final document
    // also catches a stuck redirect loop or an old title screen.
    await page.waitForSelector('button[data-do=start]',{state:'visible'});
    await ready(expected);
    await page.waitForLoadState('networkidle');
    assert.equal(page.url(),address);
    assert.equal(await page.evaluate(()=>document.querySelector('#edition').innerText.trim()),'V '+catalog.version);
    assert.deepEqual(await progress(),oldState,'Update changed a save or a preference');
    const after = access.slice(pos);
    const entries = after.filter(a=>a.name==='index.html');
    assert.deepEqual(entries.map(a=>a.version),['older','current']);
    assert(!entries[0].query.includes('__amon_update') && entries[1].query.includes('__amon_update'));
    assert.equal(after[1]?.name,'release.json');
    assert.equal(after[2]?.name,'index.html','A stale shell loaded game resources before the update');
    const checks = after.filter(a=>a.name==='release.json');
    assert(checks.length>=2 && new Set(checks.map(a=>a.query)).size===checks.length);
    assert(mixedMap);
    const repairs = after.filter(a=>a.name===catalog.files['maps/crossroads'].path);
    assert.equal(repairs.length,2);
    assert(repairs[1].query.includes('retry='));
    const stable = cache.filter(u=>!['manifest.json','game.js',catalog.files['maps/crossroads'].path].includes(
      new URL(u).pathname.slice(prefix.length)));
    assert(stable.length>25);
    const retained = new Set(await keys());
    assert(stable.every(u=>retained.has(u)), 'Unchanged cached asset was removed');
    for (const u of stable) {
      assert(!after.some(a=>a.name===new URL(u).pathname.slice(prefix.length)), 'Redownloaded '+u);
    }
    assert(after.some(a=>a.name==='game.js'));
    await press('start');
    await page.waitForFunction(id=>started && !menu && !firstSheets && r.id===id,oldState[0]);
    // Exercise an in-progress tab separately from the normal reload. The
    // reconnect dialog may only navigate after an explicit, verified save.
    if (prefix === '/') {
      await page.keyboard.press('Escape');
      await page.waitForFunction(()=>menu === 'pause');
      const checkpoint = await page.evaluate(()=>[r.id,s.time,activeSlot]);
      replaced = true;
      await page.evaluate(()=>{ AmonWeb.retry(clearKeys); });
      const update = page.getByRole('button',{name:'保存并更新'});
      await update.waitFor();
      assert.equal(await page.evaluate(()=> AmonWeb.reconnecting),true);
      replaced = false;
      const navigation = page.waitForEvent('framenavigated',{predicate:frame=>frame===page.mainFrame()});
      await update.click();
      await navigation;
      await ready(expected);
      assert.deepEqual(await page.evaluate(()=>[story.id,story.time,activeSlot]),checkpoint);
      assert(await page.evaluate(()=>canContinue() && checkSave(story)));
      console.log('PASS explicit save and update on an interrupted session');
    }
    assert.deepEqual(problems,[]);
    console.log('PASS normal refresh',prefix,stale.oldVersion,'->',catalog.version,'cached:',stable.length,
      'stale HTML and corrupt map recovered, save resumed');
  } catch (error) {
    console.error(problems.slice(0,5), access.slice(-6),
      await page.locator('#choices').innerText({timeout:2500}).catch(()=>'no title'));
    throw error;
  } finally {
    await context.close();
    server.close();
  }
}

module.exports = async (browser, web) => {
  const old = previous(web);
  for (const prefix of ['/amon-metroidvania/','/']) await exercise(browser, web, prefix, old);
};
