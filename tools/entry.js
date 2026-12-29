// This small guard is in index.html itself. Even a cached entry checks the live
// pointer before requesting a version-specific script or starting a save.
(() => {
  'use strict';
  const entry = document.currentScript;
  const root = new URL('./', document.baseURI);
  const address = new URL(location.href);
  const param = '__amon_update';
  const attempt = Math.max(0, Number(address.searchParams.get(param)?.split('.')[0]) || 0);
  const fresh = () => Date.now() + '-' + crypto.getRandomValues(new Uint32Array(1))[0].toString(36);
  const label = document.getElementById('dawnNote');
  const next = new URL(address);
  next.searchParams.delete(param);
  const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
  function refreshEntry(n = 0) {
    const u = new URL(next);
    u.searchParams.set(param, n + '.' + fresh());
    location.replace(u.href);
  }
  function showError() {
    label.textContent = location.protocol === 'file:' ? '请从游戏网址打开网页版' :
      !globalThis.crypto?.subtle ? '请使用 HTTPS 或本机地址打开游戏' : '暂时无法核对版本，请检查网络后重试';
    label.setAttribute('role', 'alert');
    const retry = document.createElement('button');
    retry.type = 'button';
    retry.textContent = '重新检查';
    retry.onclick = () => globalThis.crypto?.subtle ? refreshEntry() : location.reload();
    label.after(retry);
  }
  async function current() {
    // Only this tiny pointer uses a fresh URL on every visit. A normal reload
    // can still get a cached index from a Pages edge, even with no-cache.
    const request = new URL('release.json', root);
    request.searchParams.set('check', fresh());
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 12000);
    try {
      const r = await fetch(request, {cache: 'no-store', mode: 'same-origin',
        redirect: 'error', signal: controller.signal});
      if (r.status !== 200) throw Error('Release unavailable');
      const release = await r.json();
      if (release.schema !== 1 || !/^[a-f0-9]{64}$/.test(release.manifest) ||
          !/^[a-f0-9]{64}$/.test(release.index) || !/^\d+\.\d+\.\d+$/.test(release.version))
        throw Error('Invalid release');
      return release;
    } finally { clearTimeout(timer); }
  }
  async function check() {
    const release = await current();
    if (release.manifest !== entry.dataset.sha || release.version !== entry.dataset.version) {
      label.textContent = '正在同步新版本';
      if (attempt >= 2) throw Error('Pages rollout still in progress');
      // No game has run at this point. Never reload a playing tab on its own.
      refreshEntry(attempt + 1);
      return;
    }
    if (address.searchParams.has(param)) history.replaceState(history.state, '', next.href);
    label.textContent = '展开邮图';
    const launch = retry => {
      const load = document.createElement('script');
      load.src = entry.dataset.loader + (retry ? '&retry=' + fresh() : '');
      load.integrity = entry.dataset.integrity;
      load.dataset.index = entry.dataset.index;
      load.dataset.sha = entry.dataset.sha;
      load.dataset.version = release.version;
      load.currentRelease = current;
      load.refreshEntry = refreshEntry;
      load.attempt = attempt;
      load.onerror = () => {
        load.remove();
        if (retry) showError();
        else current().then(latest => {
          if (latest.manifest !== release.manifest && attempt < 2) refreshEntry(attempt + 1);
          else launch(true);
        }).catch(showError);
      };
      document.body.append(load);
    };
    launch(false);
  }
  async function begin() {
    if (!globalThis.crypto?.subtle || location.protocol === 'file:') return showError();
    for (let i = 0; i < 3; i++) {
      try { return await check(); }
      catch (err) {
        if (i === 2 || !navigator.onLine) return showError();
        await delay(400 * (i + 1));
      }
    }
  }
  begin();
})();
