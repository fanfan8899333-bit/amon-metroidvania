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

LIMIT = 100_000_000
ROOT = Path(__file__).resolve().parents[1]
site = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT/'web'


def check(ok, message):
    if not ok:
        raise SystemExit('Invalid web build: ' + message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def url(key):
    item = files[key]
    return './' + item['path'] + '?v=' + item['sha256'][:16]


def entry(k):
    return site/files[k]['path']


def validname(p):
    return re.fullmatch(r'[a-zA-Z0-9_/.-]+', p) and all(x not in {'', '.', '..'} for x in p.split('/'))


check(site.is_dir() and not site.is_symlink(), 'web directory')
paths = set()
for path in site.rglob('*'):
    rel = path.relative_to(site).as_posix()
    check(not path.is_symlink() and validname(rel), rel)
    if path.is_dir():
        continue
    check(path.is_file() and 0 < path.stat().st_size < LIMIT, rel)
    paths.add(rel)
check({'index.html', 'manifest.json'} <= paths, 'missing entry point')
raw = (site/'manifest.json').read_bytes()
manifest = json.loads(raw)
files = manifest['files']
check(manifest['schema'] == 1, 'schema')
check({'game','loader','icon','style'} <= files.keys(), 'shell')
expected = {'index.html', 'manifest.json'}
groups = Counter()
variables = set()
total = 0
for key, record in files.items():
    filename = record['path']
    check(filename in paths and filename not in expected, filename)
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
check(total < 950_000_000, 'too large for Pages')
html = (site/'index.html').read_text('utf-8')
css = entry('style').read_text('utf-8')
check((site/'index.html').stat().st_size < 500_000, 'offline HTML must not be in web/')
check('data-sha="' + sha(raw) + '"' in html and './manifest.json?v='+sha(raw)[:16] in html, 'manifest binding')
check('sha256-'+base64.b64encode(bytes.fromhex(files['game']['sha256'])).decode() in html, 'game SRI')
check(manifest['version'] in html and 'id="awakening"' in html and 'id="webPercent"' in html, 'status')
check(all(url(k) in html for k in ('style','icon','game','loader','paint/longnight')), 'preload paths')
check(all(url(k) in css for k in ('paint/longnight','fonts/song','fonts/text')), 'style paths')
check(not re.search(r'\b(?:src|href)\s*=\s*["\'](?:/|https?:)',html,re.I), 'root or third-party URL')
for key in ('game','loader'):
    subprocess.run(['node','--check',str(entry(key))], check=True)
    content = entry(key).read_text('utf-8')
    check(not re.search(r'{{[\w.-]+}}|__(?:SHEETS|PANELS|TAPES|CONCERT)__', content), 'template token in '+key)
    check(not re.search(r'data:[^,\n]{1,70};base64,[A-Za-z0-9+/=]{128,}',content), 'embedded media in '+key)
    if key == 'game':
        used = set()
        for decl in re.findall(r'const \{([\w,]+)\}=AmonWeb\.tables;',content):
            used.update(decl.split(','))
        used.update(re.findall(r'const \w+=AmonWeb\.tables\.(\w+);',content))
        check(used == variables, 'map/replay bindings ' + str(used ^ variables))
if len(sys.argv) == 1 and (ROOT/'.git').exists():
    check((ROOT/'tools/boot.js').read_bytes() == entry('loader').read_bytes(), 're-export changes in tools/boot.js')
    check(css.endswith((ROOT/'tools/loading.css').read_text('utf-8')), 're-export changes in tools/loading.css')
    tracked = subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    tracked = set(filter(bool, tracked))
    check({'web/'+path for path in paths} <= tracked, 'untracked files in web/ (stage the export first)')
    for rel in sorted(tracked):
        p = ROOT/rel
        check(not p.is_symlink() and p.is_file() and p.stat().st_size < LIMIT, rel)
        check(not rel.lower().endswith(('.html','.htm')) or rel=='web/index.html','unexpected HTML '+rel)
print(f'Amon {manifest["version"]} | {len(paths)} files | {total:,} indexed bytes | '
      f'largest file {max(v["bytes"] for v in files.values()):,} bytes | {dict(groups)}')

