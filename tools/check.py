#!/usr/bin/env python3
"""Verify the exact static artifact locally or on a clean Actions runner."""
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from html.parser import HTMLParser

# Per-file limits use binary MiB. Keep the original decimal Pages budget.
MIB = 1024 * 1024
RECOMMENDED_SIZE = 24 * MIB
MAX_FILE_SIZE = 25 * MIB
MAX_FILE_COUNT = 20_000
MAX_SITE_SIZE = 950_000_000
GIT_FILE_LIMIT = 100_000_000
ROOT = Path(__file__).resolve().parents[1]


def check(ok, message):
    if not ok:
        raise SystemExit('Invalid web build: ' + message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Entry(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.external = []

    def handle_starttag(self, tag, attrs):
        if tag == 'script':
            self.scripts.append(dict(attrs))
        for name, value in attrs:
            if name in ('href', 'src', 'srcset') and value and not value.startswith(('#', 'data:,')):
                self.external.append(value)


def check_storage(content):
    check(not re.search(r'localStorage|sessionStorage|indexedDB|caches\s*\.\s*delete\s*\(', content),
          'resource updates must not touch save storage or clear cache buckets')


def check_entry(site, html, manifest, digest, url, css, check_repo):
    release = json.loads((site/'release.json').read_bytes())
    version = manifest['version']
    check(isinstance(version, str) and re.fullmatch(r'\d+\.\d+\.\d+', version), 'game version')
    check(release == {'schema': 1, 'version': version, 'index': sha((site/'index.html').read_bytes()),
                      'manifest': digest}, 'release.json does not match index.html / manifest.json')
    check(f' {version}</title>' in html and f'id="edition"><i></i> V {version}</span>' in html,
          'version mismatch between the title, game and release')
    template = html.replace('data-sha="'+digest+'"', 'data-sha="@@digest@@"').replace(
        './manifest.json?v='+digest[:16], './manifest.json?v=@@short@@')
    check(sha(template.encode('utf-8')) == manifest.get('entry'), 'entry template changed after export')
    check(not re.search(r'@@\w+@@', html), 'unfinished entry template')
    parser = Entry()
    parser.feed(html)
    check(not parser.external and len(parser.scripts) == 1, 'entry must check release before loading assets')
    script = parser.scripts[0]
    check(script.get('id') == 'check-release' and script.get('data-version') == version
          and script.get('data-index') == './manifest.json?v='+digest[:16]
          and script.get('data-sha') == digest, 'manifest binding')
    for key, name in [('game', 'game-'), ('loader', '')]:
        integrity = base64.b64encode(bytes.fromhex(manifest['files'][key]['sha256'])).decode()
        check(script.get('data-'+key) == url(key)
              and script.get('data-'+name+'integrity') == 'sha256-'+integrity, key+' SRI binding')
    probe = re.search(r'<script id="check-release"[^>]*>\n(.*?)</script>', html, re.S)
    check(probe and 'release.json' in probe[1] and "cache: 'no-store'" in probe[1], 'uncached release probe')
    check_storage(probe[1])
    subprocess.run(['node', '--check', '-'], input=probe[1].encode(), check=True)
    expected = {url(k) for k in ('paint/longnight', 'fonts/song', 'fonts/text')}
    refs = set(re.findall(r"""url\(['"]?([^)'"]+)['"]?\)""", css))
    check(refs == expected and '@import ' not in css, 'unexpected or missing CSS asset '+str(refs ^ expected))
    if check_repo:
        check(probe[1] == (ROOT/'tools/entry.js').read_text('utf-8'), 're-export tools/entry.js')
        check('<style id="checking">'+(ROOT/'tools/entry.css').read_text('utf-8')+'</style>' in html,
              're-export tools/entry.css')


def release_record(site, offline):
    return {
        'version': json.loads((site/'manifest.json').read_bytes())['version'],
        'offline': offline,
        'pages': {name: sha((site/name).read_bytes()) for name in ('index.html','manifest.json','release.json')}
    }


def check_record(site):
    lockfile = ROOT/'tools/release-lock.json'
    check(lockfile.is_file(), 'missing three-edition verification. Run tools/release.py with --record')
    lock = json.loads(lockfile.read_bytes())
    full = lock.get('offline', {})
    check(isinstance(full.get('bytes'), int) and full['bytes'] > 0 and
          re.fullmatch('[0-9a-f]{64}', full.get('sha256', '')), 'missing full offline SHA-256')
    check(lock == release_record(site, full),
          'web/ changed since the three-edition check. Rebuild and run tools/release.py --record')


def validname(p):
    return re.fullmatch(r'[a-zA-Z0-9_/.-]+', p) and all(x not in {'', '.', '..'} for x in p.split('/'))


def describe(path, size):
    # Six decimals distinguish the limit from limit + 1 byte.
    mib = f'{size / MIB:.6f}'.rstrip('0').rstrip('.')
    return f'web/{path} ({size:,} bytes, {mib} MiB)'


def size_error(path, size):
    return (f'{describe(path, size)} exceeds the Cloudflare Pages limit of '
            f'{MAX_FILE_SIZE // MIB} MiB ({MAX_FILE_SIZE:,} bytes). Split the resource into '
            f'files of at most {RECOMMENDED_SIZE // MIB} MiB, preserving image and audio quality.')


def check_file_size(path, size):
    # Reuse the same limit in the exporter before writing a new asset.
    if size > MAX_FILE_SIZE:
        raise SystemExit('Invalid web build: ' + size_error(path, size))


def check_limits(sizes):
    # Count the exact publication directory, including index.html, manifest.json,
    # and any unregistered files. Do this before reading even one asset into RAM.
    total = 0
    errors = []
    count_overflow = size_overflow = None
    for count, (path, size) in enumerate(sizes.items(), 1):
        if size > MAX_FILE_SIZE:
            errors.append(size_error(path, size))
        elif size > RECOMMENDED_SIZE:
            print(f'Warning: {describe(path, size)} exceeds the {RECOMMENDED_SIZE // MIB} MiB target. '
                  'Prefer lossless splitting before adding more data.', file=sys.stderr)
        total += size
        if count == MAX_FILE_COUNT + 1:
            count_overflow = describe(path, size)
        if total >= MAX_SITE_SIZE and size_overflow is None:
            size_overflow = describe(path, size)

    if count_overflow:
        errors.append(f'web/ has {len(sizes):,} files (Cloudflare Pages limit {MAX_FILE_COUNT:,}). '
                      f'File #{MAX_FILE_COUNT + 1:,}: {count_overflow}')
    if size_overflow:
        largest = max(sizes, key=sizes.get)
        errors.append(f'web/ totals {total:,} bytes. Keep the site below 950 MB '
                      f'({MAX_SITE_SIZE:,} bytes). Limit reached at {size_overflow}. '
                      f'Largest file: {describe(largest, sizes[largest])}')
    if errors:
        raise SystemExit('Invalid web build: ' + '\n'.join(errors))


def inventory(site):
    check(site.is_dir() and not site.is_symlink(), 'web directory')
    sizes = {}
    for path in sorted(site.rglob('*')):
        rel = path.relative_to(site).as_posix()
        check(not path.is_symlink(), rel)
        if path.is_dir():
            check(validname(rel), rel)
            continue
        check(path.is_file(), rel)
        sizes[rel] = path.stat().st_size
    check_limits(sizes)
    for rel, size in sizes.items():
        check(validname(rel), describe(rel, size))
        check(size > 0, f'empty file: web/{rel} (0 bytes)')
    return sizes


def verify(site, check_repo=False):
    sizes = inventory(site)
    paths = set(sizes)
    check({'index.html', 'manifest.json'} <= paths, 'missing entry point')
    raw = (site/'manifest.json').read_bytes()
    manifest = json.loads(raw)
    files = manifest['files']
    check(manifest['schema'] == 1, 'schema')
    check({'game','loader','icon','style'} <= files.keys(), 'shell')

    def url(key):
        item = files[key]
        return './' + item['path'] + '?v=' + item['sha256'][:16]

    def entry(k):
        return site/files[k]['path']

    check('release.json' in paths and 'index' not in files, 'missing release.json or reserved resource name')
    expected = {'index.html', 'manifest.json', 'release.json'}
    groups = Counter()
    variables = set()
    total = 0
    for key, record in files.items():
        filename = record['path']
        check(filename in paths and filename not in expected, filename)
        check(re.fullmatch(r'[0-9a-f]{64}', record['sha256']), 'invalid digest '+filename)
        expected.add(filename)
        group = key.partition('/')[0]
        groups[group] += 1
        if '/' in key:
            check(filename.startswith('assets/'+key+'.'), key)
        data = entry(key).read_bytes()
        total += len(data)
        check(len(data) == record['bytes'] and sha(data) == record['sha256'], filename)
        check(not data.startswith(b'version https://git-lfs.'), 'LFS pointer '+key)
        if group in {'data', 'maps'}:
            obj = json.loads(data)
            check(isinstance(obj, dict) and not variables.intersection(obj), key)
            variables.update(obj)
        elif group == 'paint':
            check(data.startswith(b'RIFF') and data[8:12] == b'WEBP', key)
        elif group == 'fonts':
            check(data.startswith(b'wOF2'), key)
        elif group == 'music':
            check(data.startswith(b'ID3') or data[0] == 255, key)
        elif group == 'sound':
            pos = 0
            for offset, length, kind, name, *meta in manifest['banks'][key]:
                check(kind in ('foley','places','tapes') and offset == pos and length > 0, key + '/' + name)
                pos += length
            check(pos == len(data), key + ' bank length')
    check(paths == expected, 'unregistered files ' + str(paths ^ expected))
    check(all('paint/'+k in files for k in manifest['base']+['longnight']), 'startup art')
    check(set('music/'+k for k in manifest['score']) == {k for k in files if k.startswith('music/')}, 'score')
    check('24' in manifest['score'] and groups['fonts'] >= 2, 'title')
    check(set(manifest['banks']) == {k for k in files if k.startswith('sound/')}, 'sound banks')
    check({'regions','towns','fableSites','fableRooms','tutorialReels','staffReel'} <= variables, 'data tables')
    check(groups['maps'] and groups['sound'], 'distribution')
    html = (site/'index.html').read_text('utf-8')
    css = entry('style').read_text('utf-8')
    check(sizes['index.html'] < 500_000,
          f'web/index.html ({sizes["index.html"]:,} bytes) must be smaller than 500,000 bytes. '
          'Keep the offline HTML outside web/')
    check_entry(site, html, manifest, sha(raw), url, css, check_repo)
    check('id="awakening"' in html and 'id="webPercent"' in html, 'status')
    check(not re.search(r'\b(?:src|href)\s*=\s*["\'](?:/|https?:)',html,re.I), 'root or third-party URL')
    for key in ('game','loader'):
        subprocess.run(['node','--check',str(entry(key))], check=True)
        content = entry(key).read_text('utf-8')
        check(not re.search(r'{{[\w.-]+}}|__(?:SHEETS|PANELS|TAPES|CONCERT)__', content), 'template token in '+key)
        check(not re.search(r'data:[^,\n]{1,70};base64,[A-Za-z0-9+/=]{128,}',content), 'embedded media in '+key)
        if key == 'loader':
            check_storage(content)
        if key == 'game':
            check(not re.search(r'(?:localStorage|sessionStorage)\s*\.\s*clear\s*\(', content),
                  'save storage must never be cleared on update')
            used = set()
            for decl in re.findall(r'const \{([\w,]+)\}=AmonWeb\.tables;',content):
                used.update(decl.split(','))
            used.update(re.findall(r'const \w+=AmonWeb\.tables\.(\w+);',content))
            check(used == variables, 'map/replay bindings ' + str(used ^ variables))
    if check_repo:
        check_record(site)
    if check_repo and (ROOT/'.git').exists():
        check((ROOT/'tools/boot.js').read_bytes() == entry('loader').read_bytes(), 're-export changes in tools/boot.js')
        check(css.endswith((ROOT/'tools/loading.css').read_text('utf-8')), 're-export changes in tools/loading.css')
        tracked = subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
        tracked = set(filter(bool, tracked))
        check({'web/'+path for path in paths} <= tracked, 'untracked files in web/ (stage the export first)')
        for rel in sorted(tracked):
            p = ROOT/rel
            check(not p.is_symlink() and p.is_file(), rel)
            size = p.stat().st_size
            check(size < GIT_FILE_LIMIT, f'{rel} ({size:,} bytes) must be smaller than 100 MB in Git')
            check(not rel.lower().endswith(('.html','.htm')) or rel=='web/index.html','unexpected HTML '+rel)
    largest = max(sizes, key=sizes.get)
    print(f'Amon {manifest["version"]} | {len(paths):,}/{MAX_FILE_COUNT:,} web files | '
          f'{sum(sizes.values()):,} bytes in web/ (must be < {MAX_SITE_SIZE:,}) | '
          f'{total:,} indexed bytes | largest: {describe(largest, sizes[largest])} | {dict(groups)}')


if __name__ == '__main__':
    verify(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT/'web', check_repo=len(sys.argv) == 1)
