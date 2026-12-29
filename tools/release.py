#!/usr/bin/env python3
"""Prove the full offline HTML and web/ originate from the same game, then verify both sites.

Run with a trusted, private game source tree. Its build is executed in a disposable
copy. Never reads a browser profile or stages the source, test saves or HTML.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import urljoin
from urllib.request import Request, urlopen

if __package__:
    from . import check
    from .export import Build
else:
    import check
    from export import Build

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'web'
LOCK = ROOT / 'tools/release-lock.json'
SITES = ('https://fanfan8899333-bit.github.io/amon-metroidvania/',
         'https://amon-metroidvania.pages.dev/')


def digest(file):
    with file.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fingerprint(file):
    return {'bytes': file.stat().st_size, 'sha256': digest(file)}


def copy_source(source, temp):
    # Do not let build.py replace the published dist/game.html or touch the
    # original mipmaps, caches or sources. Preserve the source timestamps.
    for name in ['modules', 'src/concert', 'art', 'extra', 'dist', 'quill/build']:
        (temp / name).mkdir(parents=True, exist_ok=True)
    names = ['build.py','mips.sh','fonts.py','letterpack.py','tapes.py',
             'src/game.html','src/concert.json','src/assets.json','src/bank.json','src/fonts.css']
    for name in ('src/mips.sha','quill/build/art.log','quill/build/heritage.json'):
        if (source / name).is_file():
            names.append(name)
    for folder, pattern in [('modules','*'), ('src/concert','*.mp3'), ('art','*.webp'), ('extra','*.webp')]:
        names.extend(str(f.relative_to(source)) for f in (source/folder).glob(pattern) if f.is_file())
    for name in names:
        shutil.copy2(source / name, temp / name)


def compare(site, generated):
    left = check.inventory(site)
    right = check.inventory(generated)
    check.check(set(left) == set(right), 'web/ file set differs from export: ' + str(set(left) ^ set(right)))
    for name in left:
        check.check(left[name] == right[name] and digest(site/name) == digest(generated/name),
                    'web/'+name+' differs from the same-source export')
    return len(left)


def prove_media(project, site):
    # The offline packer's output positions and hashes refer to the original
    # bytes before the self-contained HTML encoding, independent of export.py.
    blocks = json.loads((project/'dist/panels.json').read_bytes())['blocks']
    manifest = json.loads((site/'manifest.json').read_bytes())
    seen = set()
    for name, item in manifest['files'].items():
        group, _, short = name.partition('/')
        if group not in ('paint', 'music'):
            continue
        key = ('art-' if group == 'paint' else 'song-') + short
        check.check(key in blocks and blocks[key][2:] == [item['bytes'], item['sha256']],
                    'offline artwork or recording differs from web/'+item['path'])
        seen.add(key)
    check.check(set(blocks) == seen | {'script'}, 'unexpected or missing single-file media')
    check.check('song-24' in seen, 'use the original-quality edition including the recordings')
    print('Offline artwork and recordings match:', len(seen))


def check_version(previous, new):
    # A loader-only release has its own manifest hash. A new game, including
    # assets or audio, must have a new visible version in all three editions.
    check.check(previous['version'] != new['version'] or previous['offline'] == new['offline'],
                'game changed without a version bump. Update both src/game.html and modules/ui-title.html')


def prove(source, offline, record):
    source = source.resolve()
    offline = offline.resolve()
    check.check(offline.is_file() and not offline.is_relative_to(ROOT), 'keep the full offline HTML outside Git')
    check.verify(WEB)
    original = fingerprint(offline)
    with tempfile.TemporaryDirectory(prefix='amon-editions-') as td:
        scratch = Path(td)
        project = scratch/'source'
        copy_source(source, project)
        env = dict(os.environ, LC_ALL='C.UTF-8', LANG='C.UTF-8', PYTHONDONTWRITEBYTECODE='1')
        for key in ('BINARY','RAW','PYTHONPATH','PYTHONOPTIMIZE'):
            env.pop(key, None)
        subprocess.run([sys.executable, 'build.py'], cwd=project, env=env, check=True)
        single = project/'dist/game.html'
        check.check(fingerprint(single) == original,
                    'full offline HTML differs from this build. Check source, quality, music and version')
        print('Full offline rebuild matches', original, flush=True)
        generated = scratch/'site'
        Build(project, generated).run()
        count = compare(WEB, generated)
        prove_media(project, WEB)
        check.check(fingerprint(offline) == original, 'offline HTML changed during verification')
        version = json.loads((WEB/'manifest.json').read_bytes())['version']
        with single.open('rb') as f:
            front = f.read(4_000_000)
        check.check(f' {version}</title>'.encode() in front and
                    f'id="edition"><i></i> V {version}</span>'.encode() in front,
                    'offline version does not match the web title')
        print('PASS', version, count, 'web files match the same source, including program, maps, fonts and sound')
    lock = check.release_record(WEB, original)
    if record:
        if LOCK.exists():
            check_version(json.loads(LOCK.read_bytes()), lock)
        data = (json.dumps(lock, indent=2, ensure_ascii=False) + '\n').encode()
        with tempfile.NamedTemporaryFile(dir=LOCK.parent, delete=False) as out:
            out.write(data)
        Path(out.name).replace(LOCK)
        print('Recorded exact build in tools/release-lock.json. Stage this file with web/.')
    else:
        check.check(LOCK.is_file() and json.loads(LOCK.read_bytes()) == lock, 'run --record for this release')


def online(url, full):
    manifest = json.loads((WEB/'manifest.json').read_bytes())
    token = str(time.time_ns())
    prefix = hashlib.sha256((WEB/'manifest.json').read_bytes()).hexdigest()[:16]
    # Match user-facing URLs, including a normal (unmodified) site entry URL.
    files = [('release.json', 'release.json?check='+token), ('index.html', ''),
             ('manifest.json', 'manifest.json?v='+prefix)]
    for key, rec in manifest['files'].items():
        if full or key in ('game','style','loader','icon','paint/longnight','fonts/song','fonts/text'):
            files.append((rec['path'], rec['path']+'?v='+rec['sha256'][:16]))

    def fetch(item):
        path, remote = item
        expected = fingerprint(WEB/path)
        for attempt in range(3):
            try:
                req = Request(urljoin(url, remote), headers={
                    'User-Agent': 'AmonReleaseVerification/1.0 (+https://github.com/fanfan8899333-bit/amon-metroidvania)',
                    'Accept-Encoding': 'identity', 'Cache-Control': 'no-cache'})
                with urlopen(req, timeout=90) as response:
                    if response.status != 200 or not response.url.startswith(url):
                        raise ValueError(f'HTTP {response.status} or redirect')
                    body = response.read(expected['bytes'] + 1)
                    if len(body) != expected['bytes'] or check.sha(body) != expected['sha256']:
                        raise ValueError(f'content mismatch, received {len(body)} bytes')
                    return len(body)
            except (OSError, ValueError) as error:
                if attempt == 2:
                    raise SystemExit(f'Unable to verify {url}{remote}: {error}') from error
                time.sleep(1 + attempt)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        sizes = list(pool.map(fetch, files))
    print('PASS', url, manifest['version'], len(files), 'files,', sum(sizes), 'bytes, SHA-256 verified', flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--source', type=Path, help='Trusted original private source tree (requires Node.js 24)')
    cli.add_argument('--offline', type=Path, help='Matching original-quality single HTML with recordings')
    cli.add_argument('--record', action='store_true', help='Update the small Git lock after both rebuilds match')
    cli.add_argument('--online', choices=['shell','all'], help='Verify both production sites after deployment')
    args = cli.parse_args()
    if sys.version_info < (3, 11) or not __debug__:
        cli.error('Use Python 3.11 or later without -O')
    if args.source or args.record:
        if not args.source or not args.offline:
            cli.error('--source and --offline are both required')
        prove(args.source, args.offline, args.record)
    elif args.offline:
        check.check_record(WEB)
        check.check(fingerprint(args.offline) == json.loads(LOCK.read_bytes())['offline'],
                    'offline file does not match the approved build')
        print('PASS full offline HTML matches release lock')
    elif not args.online:
        cli.error('Use --source and --offline, --offline, or --online')
    if args.online:
        check.verify(WEB, check_repo=True)
        for site in SITES:
            online(site, args.online == 'all')


if __name__ == '__main__':
    main()
