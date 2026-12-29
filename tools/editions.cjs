'use strict';
// Run locally for a real release. Only disposable browser contexts are used.
// No request interception, cache bypass, production writes, or player profiles.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright-core');
const { createInterface } = require('node:readline/promises');

const lock = require('./release-lock.json');
const manifest = require('../web/manifest.json');
const sites = {
  GitHub: 'https://fanfan8899333-bit.github.io/amon-metroidvania/',
  Cloudflare: 'https://amon-metroidvania.pages.dev/'
};
const expected = lock.pages['manifest.json'];
const problems = [];
const sha = data => createHash('sha256').update(data).digest('hex');
const click = (page,name) => page.locator('button[data-do="'+name+'"]:visible').first().click();
const ready = page => page.waitForFunction(() => typeof artReady !== 'undefined' &&
  artReady && document.querySelector('button[data-do=start]') && document.readyState === 'complete');
const build = page => page.evaluate(() => document.querySelector('script[data-index]')?.dataset.sha);
const version = page => page.locator('#edition').textContent().then(text => text.trim());
const progressKeys = [
  'v','revision','time','style','deaths','gold','level','hearts','equip','kills','ending','daybook',
  'power','items','seen','loot','lit','placed','open','walked','echo','solved','firstBoss','times',
  'stamps','arts','charms','perks','chords','craft','tasks','sent','dispatched','mat','feathers',
  'dye','crown','ruins'
];

async function load(browser, url, holdClock = false) {
  const offline = url.startsWith('file:');
  const ctx = await browser.newContext({viewport:{width:1280,height:720},locale:'zh-CN',
    acceptDownloads:true, offline});
  const page = await ctx.newPage();
  page.setDefaultTimeout(160000);
  page.on('pageerror',error => problems.push(error.message.slice(0,160)));
  page.on('request',req => {
    if (/^https?:/.test(req.url()) && (offline || !req.url().startsWith(url)))
      problems.push('Unexpected network request '+new URL(req.url()).origin);
  });
  if (holdClock) {
    // A live simulation normally advances the clock and can accept damage
    // between import and export. Hold only that loop for exact comparisons.
    await page.addInitScript(() => {
      const run = requestAnimationFrame.bind(window);
      window.requestAnimationFrame = callback => callback.name === 'animate' ? 0 : run(callback);
    });
  }
  await page.goto(url,{waitUntil:'commit'});
  await ready(page);
  if (offline) await page.waitForFunction(() => typeof panelsDone !== 'undefined' && panelsDone);
  assert(await page.evaluate(() => !started && !canContinue() && [0,1,2].every(i => !read(slotKey(i)))));
  return page;
}

async function start(page) {
  await click(page,'mute');
  await click(page,'settings');
  await click(page,'option.guide');
  await click(page,'close');
  await click(page,'start');
  await page.waitForFunction(() => started && menu === 'opening');
  await page.keyboard.press('Escape');
  await page.waitForFunction(() => started && !menu && p.on && s.time > .25 && !firstSheets);
  await page.keyboard.press('Escape');
  await page.waitForFunction(() => menu === 'pause');
}

async function snapshot(page) {
  await page.waitForFunction(() => !started && !menu && canContinue() && checkSave(story));
  await page.waitForLoadState('networkidle');
  const result = await page.evaluate(async () => {
    const bucket = await caches.open('amon.resources.v1:'+new URL('./',document.baseURI).pathname);
    return {id:story.id, time:story.time, slot:activeSlot, guide:options.guide,
      disk:Object.keys(localStorage).sort().map(k => [k,localStorage.getItem(k)]),
      cache:(await bucket.keys()).map(r=>r.url)};
  });
  result.disk = sha(JSON.stringify(result.disk));
  return result;
}

async function hold(browser) {
  const tabs = [];
  for (const [site,url] of Object.entries(sites)) {
    const page = await load(browser,url);
    const id = await build(page);
    assert(id && id !== expected,site+' must still serve the previous deployment');
    await start(page);
    await click(page,'title');
    const before = await snapshot(page);
    assert(before.cache.length > 20 && before.time > 0);
    console.log(site,await version(page),id.slice(0,16),'ready with',before.cache.length,'cached files');
    tabs.push({page,site,url,before});
  }
  const prompt = createInterface({input:process.stdin,output:process.stdout});
  try {
    await prompt.question('Keep these tabs open. After both deployments pass --online shell, press Enter. ');
  } finally { prompt.close(); }
  for (const {page,site,url,before} of tabs) {
    const requested = new Set();
    page.on('request',req=>requested.add(req.url().split('&retry=')[0]));
    await page.reload({waitUntil:'commit'});
    await ready(page);
    assert.equal(page.url(),url);
    assert.equal(await build(page),expected,site+' did not reach the new release');
    assert.equal(await version(page),'V '+lock.version);
    const after = await snapshot(page);
    const {cache:cached,...save} = before;
    const {cache:current,...now} = after;
    assert.deepEqual(now,save,site+' save or preference changed on reload');
    const reusable = new Set(Object.values(manifest.files).map(f =>
      new URL(f.path+'?v='+f.sha256.slice(0,16),url).href));
    const unchanged = cached.filter(u=>reusable.has(u));
    assert(unchanged.length,site+' has no unchanged files to test');
    for (const resource of unchanged) {
      assert(current.includes(resource),'Lost cached resource '+resource);
      assert(!requested.has(resource),'Re-fetched cached resource '+resource);
    }
    await click(page,'start');
    await page.waitForFunction(id=> started && !menu && !firstSheets && r.id === id && checkSave(s),save.id);
    console.log('PASS',site,'ordinary reload',lock.version,expected.slice(0,16),
      'save resumed, unchanged cached resources:',unchanged.length);
    await page.context().close();
  }
}

async function exported(page) {
  await click(page,'settings');
  await click(page,'storage');
  const download = page.waitForEvent('download');
  await click(page,'export');
  const file = await download;
  assert.equal(await file.failure(),null);
  return JSON.parse(fs.readFileSync(await file.path(),'utf8'));
}

function compare(before, after, label) {
  // Very old revisions can migrate a room to its lamp. Supply a supported
  // previous-release QA save at a safe checkpoint for strict round trips.
  const fields = before.hp > 0 ? [...progressKeys,'id','hp'] : progressKeys;
  for (const k of fields) assert.deepEqual(after[k],before[k],label+' changed '+k);
}

async function exchange(browser, url, name, input) {
  const page = await load(browser,url,true);
  try {
    assert.equal(await version(page),'V '+lock.version);
    if (!url.startsWith('file:')) assert.equal(await build(page),expected);
    await click(page,'mute');
    await click(page,'settings');
    await click(page,'storage');
    const chooser = page.waitForEvent('filechooser');
    await click(page,'import');
    await (await chooser).setFiles({name:'check.json',mimeType:'application/json',
      buffer:Buffer.from(JSON.stringify(input))});
    await page.waitForFunction(()=> menu === 'restore');
    assert.deepEqual(await page.evaluate(()=>restored),input,name+' import preview');
    await click(page,'parcel.1');
    await page.waitForFunction(()=> menu === 'restore' && transferSlot === 1);
    await click(page,'restoreNow');
    await page.waitForFunction(()=> started && story && activeSlot === 1 && !menu &&
      r.id === story.id && !stillBinding() && !!imgs[plateOf(r)]?.width);
    assert(await page.evaluate(()=>checkSave(s) && checkSave(story) && storageOK &&
      !read(slotKey(0)) && !read(slotKey(2)) && checkSave(read(slotKey(1)))));
    compare(input,await page.evaluate(()=>s),name+' resume');
    await page.keyboard.press('Escape');
    await page.waitForFunction(()=>menu === 'pause');
    const output = await exported(page);
    compare(input,output,name+' export');
    assert.deepEqual(output,await page.evaluate(()=>read(slotKey(1))),name+' persisted data');
    console.log('PASS',name,'import, resume and export,',Object.keys(output.seen).length,
      'rooms,',Object.keys(output.loot).length,'collected,',progressKeys.length,'progress fields');
    return output;
  } finally { await page.context().close(); }
}

async function roundtrip(browser, offline, fixture) {
  assert.equal(fs.statSync(offline).size,lock.offline.bytes);
  const hash = createHash('sha256');
  for await (const part of fs.createReadStream(offline)) hash.update(part);
  assert.equal(hash.digest('hex'),lock.offline.sha256,'Wrong full offline build');
  const local = pathToFileURL(path.resolve(offline)).href;
  let input;
  if (fixture) {
    input = JSON.parse(fs.readFileSync(fixture,'utf8'));
  } else {
    const page = await load(browser,local);
    await start(page);
    input = await exported(page);
    await page.context().close();
  }
  for (const [name,url] of [['offline',local],...Object.entries(sites),['offline return',local]])
    input = await exchange(browser,url,name,input);
}

async function main() {
  const [mode,offline,fixture] = process.argv.slice(2);
  if (mode !== 'hold' && !(mode === 'roundtrip' && offline))
    throw Error('Use node tools/editions.cjs hold | roundtrip /path/to/full.html [prior-test-save.json]');
  assert.equal(manifest.version,lock.version);
  assert.equal(sha(fs.readFileSync(path.join(__dirname,'../web/manifest.json'))),expected);
  const executablePath = process.env.CHROME_BIN ||
    ['/usr/bin/google-chrome','/usr/bin/google-chrome-stable','/usr/bin/chromium'].find(f=>fs.existsSync(f));
  assert(executablePath,'Set CHROME_BIN to Chrome or Chromium');
  const browser = await chromium.launch({executablePath,headless:true});
  try {
    if (mode === 'hold') await hold(browser);
    else await roundtrip(browser,offline,fixture);
    assert.deepEqual(problems,[]);
  } finally { await browser.close(); }
}

main().catch(error=>{console.error(error);process.exitCode=1;});
