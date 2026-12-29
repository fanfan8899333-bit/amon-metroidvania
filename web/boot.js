// Browser-only adapter. The game owns all progress, controls and save slots.
// Only versioned, verified static files go into this path-scoped resource cache.
const AmonWeb = (() => {
  'use strict';
  const boot = document.currentScript;
  const root = new URL('./', document.baseURI);
  const cacheName = 'amon.resources.v1:' + root.pathname;
  const files = Object.create(null);
  const tables = Object.create(null);
  const field = {foley: {}, places: {}};
  const tapes = {};
  const stream = new Map(), bytesRead = new Map(), encodedMusic = new Map();
  const backlog = [], text = new TextDecoder(), delay = ms => new Promise(r => setTimeout(r, ms));
  const networkSlots = 6;
  let inFlight = 0, index, cache, alertJob;
  const buffer = new Map(), maxBuffered = 26 * 1024 * 1024;
  let buffered = 0, first = [], core = [], parsed = false, finished = false;
  let last = -1, decoded = 0, frame = 0;

  function url(key) {
    const item = files[key];
    return new URL(item.path + '?v=' + item.sha256.slice(0, 16), root).href;
  }
  function remember(key, data) {
    // Limit compressed bytes kept in JS. Decoded art follows the game's own
    // room / adjacent room lifetime, recordings its existing WebAudio clock.
    if (buffer.has(key)) {
      buffered -= buffer.get(key).length;
      buffer.delete(key);
    }
    buffer.set(key, data);
    buffered += data.length;
    while (buffered > maxBuffered && buffer.size > 1) {
      const oldest = buffer.keys().next().value;
      buffered -= buffer.get(oldest).length;
      buffer.delete(oldest);
    }
    return data;
  }
  function fraction(key) {
    return Math.min(1, (bytesRead.get(key) || 0) / (files[key]?.bytes || 1));
  }
  function drawProgress() {
    frame = 0;
    if (finished) return;
    const bar = document.getElementById('awakening');
    if (!bar) return;
    const batch = [...core, ...first];
    const total = batch.reduce((v, k) => v + files[k].bytes, 0);
    const read = batch.reduce((v, k) => v + (bytesRead.get(k) || 0), 0);
    const current = 2 + (total ? 76 * Math.min(1, read / total) : 0) +
      (parsed ? 6 : 0) + 15 * Math.min(1, decoded / (first.length || 1));
    const pct = Math.max(last, Math.floor(current));
    if (pct === last) return;
    last = pct;
    bar.setAttribute('aria-valuenow', pct);
    bar.firstElementChild.style.width = pct + '%';
    document.getElementById('webPercent').textContent = pct + '%';
    const label = pct < 23 ? '展开邮图' : pct < 80 ? '绘入风景' : '唤醒钟声';
    const note = document.getElementById('dawnNote');
    if (note.textContent !== label) note.textContent = label;
  }
  function progress(n = decoded) {
    decoded = n;
    if (!finished && !frame) frame = requestAnimationFrame(drawProgress);
  }
  function plan(art) {
    first = Array.from(art, k => 'paint/' + k);
    parsed = true;
    progress();
  }
  function ready() {
    finished = true;
    const bar = document.getElementById('awakening');
    if (bar) {
      bar.setAttribute('aria-valuenow', '100');
      bar.firstElementChild.style.width = '100%';
      document.getElementById('webPercent').textContent = '100%';
    }
  }
  async function valid(data, item) {
    if (!data.length || (item.bytes && data.length !== item.bytes)) return false;
    if (!globalThis.crypto?.subtle) return true; // private/local HTTP preview
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', data));
    return Array.from(hash, b => b.toString(16).padStart(2, '0')).join('') === item.sha256;
  }
  async function openCache() {
    try {
      if (!('caches' in window)) return;
      cache = await caches.open(cacheName);
      // In another tab an older release can still be in play. Its assets can
      // be read from that tab's memory or refetched and checked if necessary.
      const active = new Set(Object.keys(files).map(url));
      cache.keys().then(keys => {
        for (const req of keys) {
          if (req.url.startsWith(root.href + 'assets/') && !active.has(req.url))
            cache.delete(req).catch(() => {});
        }
      }).catch(() => {});
    } catch { cache = null; }
  }
  async function readCache(key) {
    if (!cache) return;
    try {
      const req = url(key), hit = await cache.match(req);
      if (!hit) return;
      const data = new Uint8Array(await hit.arrayBuffer());
      if (await valid(data, files[key])) return data;
      await cache.delete(req);
    } catch { /* A browser may disallow storage without blocking the game. */ }
  }
  async function download(req, item, key) {
    let error;
    for (let attempt = 0; attempt < 3; attempt++) {
      const controller = new AbortController();
      let timer;
      const reset = () => {
        clearTimeout(timer);
        timer = setTimeout(() => controller.abort(), 22000);
      };
      try {
        reset();
        const response = await fetch(req, {signal: controller.signal, cache: attempt ? 'reload' : 'default',
          mode: 'same-origin', credentials: 'same-origin'});
        if (!response.ok || response.status === 206) throw Error('HTTP ' + response.status);
        let data;
        if (item.bytes && response.body?.getReader) {
          const reader = response.body.getReader();
          data = new Uint8Array(item.bytes);
          let offset = 0;
          for (;;) {
            const {done, value} = await reader.read();
            if (done) break;
            reset();
            if (offset + value.length > item.bytes) throw Error('Wrong resource size');
            data.set(value, offset);
            offset += value.length;
            bytesRead.set(key, offset);
            progress();
          }
          if (offset !== item.bytes) throw Error('Incomplete resource');
        } else data = new Uint8Array(await response.arrayBuffer());
        if (!(await valid(data, item))) throw Error('Resource check failed');
        return data;
      } catch (e) {
        error = e;
        controller.abort();
        if (!navigator.onLine || attempt === 2) break;
        await delay(330 * 2 ** attempt);
      } finally { clearTimeout(timer); }
    }
    throw Error((key || 'manifest') + ' · ' + error.message);
  }
  function runQueue() {
    while (inFlight < networkSlots && backlog.length) {
      inFlight++;
      const task = backlog.shift();
      (async () => {
        const {key} = task;
        try {
          let data = await readCache(key);
          if (!data) {
            data = await download(url(key), files[key], key);
            if (cache) cache.put(url(key), new Response(data)).catch(() => {});
          }
          bytesRead.set(key, data.length);
          progress();
          if (key.startsWith('paint/')) remember(key, data);
          task.resolve(data);
        } catch (error) {
          bytesRead.delete(key);
          task.reject(error);
        } finally {
          inFlight--;
          stream.delete(key);
          runQueue();
        }
      })();
    }
  }
  function read(key, priority = 1) {
    if (!files[key]) return Promise.reject(Error('Unknown resource ' + key));
    if (buffer.has(key)) return Promise.resolve(remember(key, buffer.get(key)));
    let job = stream.get(key);
    if (job && job.priority <= priority) return job.promise;
    if (!job) {
      job = {key, priority};
      job.promise = new Promise((resolve, reject) => Object.assign(job, {resolve, reject}));
      backlog.push(job);
      stream.set(key, job);
    }
    job.priority = priority;
    backlog.sort((a, b) => a.priority - b.priority);
    runQueue();
    return job.promise;
  }
  async function paint(key) {
    return new Blob([await read('paint/' + key, 0)], {type: 'image/webp'});
  }
  async function illustrate(image, key) {
    try {
      const blob = await paint(key);
      if (!image.isConnected) return;
      const src = URL.createObjectURL(blob);
      const release = () => URL.revokeObjectURL(src);
      image.addEventListener('load', release, {once: true});
      image.addEventListener('error', release, {once: true});
      image.src = src;
    } catch {
      if (image.isConnected) image.src = url('paint/' + key);
    }
  }
  const tunes = new Map();
  function music(key) {
    key = String(key);
    if (!files['music/' + key]) return Promise.resolve(false);
    if (encodedMusic.has(key)) return Promise.resolve(true);
    if (tunes.has(key)) return tunes.get(key);
    const job = read('music/' + key, 2).then(data => {
      encodedMusic.set(key, data);
      if (encodedMusic.size > 4) encodedMusic.delete(encodedMusic.keys().next().value);
      return true;
    }).catch(() => false).finally(() => tunes.delete(key));
    tunes.set(key, job);
    return job;
  }
  async function prepare(key) {
    const data = await read(key);
    if (key.startsWith('sound/')) {
      for (const [offset, size, type, name, ...args] of index.banks[key]) {
        const raw = data.subarray(offset, offset + size);
        if (type === 'places') field.places[name] = [args[0], raw];
        else if (type === 'tapes') (tapes[name] ||= []).push([...args, raw]);
        else (field.foley[name] ||= []).push(raw);
      }
    } else Object.assign(tables, JSON.parse(text.decode(data)));
  }

  function failed(problem) {
    if (finished && !document.getElementById('awakening')) return;
    finished = true;
    console.error('[Amon] Unable to start', problem);
    const choices = document.getElementById('choices');
    const message = document.createElement('p');
    message.className = 'webFailure';
    message.setAttribute('role', 'alert');
    message.textContent = location.protocol === 'file:' ? '请从游戏网址打开网页版' : '载入中断，请检查网络后重试';
    const button = document.createElement('button');
    button.className = 'primary webRetry';
    button.setAttribute('data-do', 'reload');
    button.textContent = '重新载入';
    button.onclick = () => location.reload();
    choices.replaceChildren(message, button);
  }
  function retry(releaseInput) {
    // Only a visible, required room may pause the simulation. An atlas or
    // speculative neighbour failure must never block controls in this room.
    if (alertJob) return alertJob;
    // The modal consumes keyup and pointerup. Release inputs held through the
    // interruption before transferring focus, and again on reconnect.
    releaseInput();
    alertJob = new Promise(resolve => {
      const dialog = document.createElement('dialog');
      dialog.className = 'webReconnect';
      const msg = document.createElement('p');
      msg.textContent = '场景载入中断，游戏已暂停';
      const again = document.createElement('button');
      again.textContent = '重新连接';
      again.className = 'webRetry';
      dialog.append(msg, again);
      document.body.append(dialog);
      for (const evt of ['click','keydown','keyup','pointerdown','pointerup','touchstart','touchend'])
        dialog.addEventListener(evt, e => e.stopPropagation());
      const end = () => {
        window.removeEventListener('online', end);
        releaseInput();
        dialog.remove();
        alertJob = null;
        resolve();
      };
      window.addEventListener('online', end, {once:true});
      again.addEventListener('click', end, {once:true});
      dialog.addEventListener('cancel', e => {e.preventDefault(); end();});
      if (dialog.showModal) dialog.showModal();
      else dialog.setAttribute('open', '');
    });
    return alertJob;
  }
  async function init() {
    progress();
    const raw = await download(new URL(boot.dataset.index, root), {sha256: boot.dataset.sha}, '');
    index = JSON.parse(text.decode(raw));
    if (index.schema !== 1) throw Error('Incompatible resource index');
    Object.assign(files, index.files);
    core = Object.keys(files).filter(k => /^(maps|data|sound)\//.test(k));
    first = index.base.map(k => 'paint/' + k);
    await Promise.race([openCache(), delay(850)]);
    const readyData = Promise.all(core.map(prepare));
    // Overlap first-room media with parsing the world. Failure here is
    // retried by loadCel; these are the same URLs and the same promises.
    first.forEach(k => read(k, 2).catch(() => {}));
    await readyData;
    const tag = document.createElement('script');
    tag.src = url('game');
    tag.integrity = 'sha256-' + btoa(files.game.sha256.match(/../g).map(h => String.fromCharCode(parseInt(h,16))).join(''));
    tag.onerror = () => failed(Error('game.js'));
    tag.onload = () => { if (!parsed) failed(Error('Game initialization')); };
    document.body.append(tag);
  }
  init().catch(failed);
  return {
    get reconnecting() { return !!alertJob; },
    get base() { return index.base; },
    get score() { return index.score; },
    field, tables, tapes, progress, plan, ready, failed, fraction, paint, illustrate, music, retry,
    musicBytes: key => encodedMusic.get(String(key))
  };
})();

