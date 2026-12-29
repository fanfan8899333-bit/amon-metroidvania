'use strict';
// The Pages deployment contains only web/. These checks run in a fresh,
// disposable Chrome profile with no user data or network dependencies.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const { once } = require('node:events');
const { chromium } = require('playwright-core');

const web = path.resolve(__dirname, '../web');
const manifest = JSON.parse(fs.readFileSync(path.join(web, 'manifest.json')));
const prefix = '/amon-metroidvania/';
const files = new Set(['index.html', 'manifest.json', 'release.json', ...Object.values(manifest.files).map(f => f.path)]);
const mime = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.json': 'application/json', '.webp': 'image/webp',
  '.woff2': 'font/woff2', '.mp3': 'audio/mpeg', '.svg': 'image/svg+xml'
};
const requests = [];
const problems = [];

const server = http.createServer((req, res) => {
  const pathname = new URL(req.url, 'http://localhost').pathname;
  const name = pathname.slice(prefix.length) || 'index.html';
  const file = path.resolve(web, name);
  if (req.method !== 'GET' || !pathname.startsWith(prefix) || !files.has(name) ||
      !file.startsWith(web + path.sep) || fs.realpathSync(file) !== file) {
    problems.push('Unexpected path ' + pathname);
    res.writeHead(404).end();
    return;
  }
  requests.push(name);
  fs.readFile(file, (err, bytes) => {
    if (err) {
      problems.push(String(err));
      res.writeHead(500).end();
      return;
    }
    // Force the on-disk Cache Storage path to do its own work during reload.
    res.writeHead(200, {
      'Content-Type': mime[path.extname(name)] || 'application/octet-stream',
      'Content-Length': bytes.length, 'Cache-Control': 'no-store'
    });
    res.end(bytes);
  });
});

async function play(page) {
  page.setDefaultTimeout(75000);
  page.on('pageerror', error => problems.push(String(error)));
  page.on('response', r => { if (r.status() >= 400) problems.push(r.status() + ' ' + r.url()); });
  const url = 'http://127.0.0.1:' + server.address().port + prefix;
  await page.route('**/*', route => {
    const u = route.request().url();
    if (u.startsWith(url) || /^(data|blob):/.test(u)) return route.continue();
    problems.push('Non-local game request ' + u);
    return route.abort();
  });
  const title = () => page.waitForFunction(() =>
    typeof artReady !== 'undefined' && artReady && document.querySelector('button[data-do="start"]'));
  const start = () => page.locator('button[data-do="start"]').click();
  const kb = page.keyboard;
  await page.goto(url, {waitUntil: 'commit'});
  await title();
  assert.equal(await page.evaluate(() => document.getElementById('edition').textContent.trim()), 'V ' + manifest.version);
  assert.equal(requests[1], 'release.json', 'A game asset was fetched before the live release check');
  const totalArt = [...files].filter(name => name.startsWith('assets/paint/')).length;
  const firstArt = new Set(requests.filter(name => name.startsWith('assets/paint/'))).size;
  assert(firstArt > 0 && firstArt < totalArt / 3, 'Art is no longer loaded on demand');
  const roomsCount = await page.evaluate(() => Object.keys(rooms).length);
  console.log('Startup:', roomsCount, 'rooms,', firstArt, 'of', totalArt, 'illustrations requested');
  assert(roomsCount > 0);
  await start();
  await page.waitForFunction(() => started && menu === 'opening');
  await kb.press('Escape');
  await page.waitForFunction(() => started && !menu && !firstSheets && p.on && s.time > .15);
  const x = await page.evaluate(() => p.x);
  await kb.down('d');
  await page.waitForFunction(x => p.x > x + 48, x);
  await kb.down('k');
  await page.waitForFunction(() => p.y < G - 30);
  await kb.down('j');
  await page.waitForFunction(() => p.atk > 0 || held.atk);
  await kb.up('j');
  await kb.up('k');
  await kb.up('d');
  await page.waitForFunction(() => p.on);
  await kb.press('m');
  await page.waitForFunction(() => menu === 'map' && document.getElementById('mapview')?.width > 0);
  await kb.press('m');
  await page.waitForFunction(() => !menu);
  await kb.press('Escape');
  await page.waitForFunction(() => menu === 'pause' && checkSave(read(key)));
  // pagehide writes the paused game, which can be one physics step newer
  // than the last autosave. Compare against that exact state after reload.
  const saved = await page.evaluate(() => [r.id, s.time, activeSlot]);
  assert(saved[1] > 0, 'No play time saved');
  const cached = new Set(await page.evaluate(async () => {
    const bucket = await caches.open('amon.resources.v1:' + location.pathname);
    return (await bucket.keys()).map(r => new URL(r.url).pathname.slice(location.pathname.length));
  }));
  assert(cached.size > 0, 'Empty media cache');
  console.log('Movement, jump, attack, map and save OK.', cached.size, 'cached resources.');
  const before = requests.length;
  await page.reload({waitUntil: 'commit'});
  await title();
  assert(requests.slice(before).includes('release.json'), 'Every reload must check the live release');
  assert(await page.evaluate(() => !started && canContinue() && checkSave(story)));
  assert.deepEqual(await page.evaluate(() => [story.id, story.time, activeSlot]), saved, 'Save changed on reload');
  await start();
  await page.waitForFunction(id => started && !menu && !firstSheets && r.id === id, saved[0]);
  assert.deepEqual(requests.slice(before).filter(name => cached.has(name)), [], 'Cached asset fetched again');
  assert.deepEqual(problems, []);
  console.log('Reload, cache reuse and resume OK.');
}

(async () => {
  const executablePath = process.env.CHROME_BIN ||
    ['/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium'].find(f => fs.existsSync(f));
  assert(executablePath, 'Set CHROME_BIN to a local Chrome or Chromium executable');
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  let browser;
  try {
    browser = await chromium.launch({executablePath, headless: true});
    const page = await browser.newPage({viewport: {width: 1152, height: 648}, locale: 'zh-CN'});
    await play(page);
    await page.context().close();
    await require('./upgrade.cjs')(browser, web);
  } catch (error) {
    console.error(problems.slice(0, 8), requests.slice(-5));
    throw error;
  } finally {
    await browser?.close();
    server.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
