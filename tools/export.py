#!/usr/bin/env python3
"""Build the static Pages edition from a local Amon source tree, leaving dist/ untouched."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import unquote

if __package__:
    from .check import check_file_size
else:
    from check import check_file_size

TOOLS = Path(__file__).resolve().parent
MACRO = r'{{([\w.-]+)}}'


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def once(src, old, new):
    if src.count(old) != 1:
        raise ValueError(f'Source has changed near {old[:66]!r}. Review this adapter before publishing.')
    return src.replace(old, new)


def table_file(name):
    return name not in ('post-sites.js', 'flock-sites.js', 'jade-ink.js', 'chancel-survey.js') and (
        name.endswith(('-ink.js', '-sites.js', '-atlas.js', '-survey.js'))
        or name in ('province.js', 'bays.js', 'sky-routes.js', 'porch.js', 'pitch-cels.js', 'takes.js'))


class Build:
    def __init__(self, source, dest):
        self.source = source
        self.dest = dest
        self.files = {}
        self.manifest = {'schema': 1, 'files': self.files, 'banks': {}}
        self.html = (source / 'src/game.html').read_text('utf-8')
        self.modules = {name: (source / 'modules' / name).read_text('utf-8').rstrip()
                        for name in re.findall(MACRO, self.html)}
        self.manifest['version'] = re.search(r'(\d+\.\d+\.\d+)</title>', self.html)[1]

    def write(self, key, filename, data):
        if isinstance(data, str):
            data = data.encode()
        check_file_size(filename, len(data))
        if not data or key in self.files:
            raise ValueError(key)
        target = self.dest / filename
        target.parent.mkdir(exist_ok=True, parents=True)
        if target.exists():
            raise ValueError(filename)
        target.write_bytes(data)
        digest = sha(data)
        self.files[key] = {'path': filename, 'sha256': digest, 'bytes': len(data)}
        return './' + filename + '?v=' + digest[:16]

    def asset(self, kind, name, ext, data):
        if not re.fullmatch('[A-Za-z0-9_-]+', name):
            raise ValueError(name)
        return self.write(f'{kind}/{name}', f'assets/{kind}/{name}.{ext}', data)

    def pictures(self):
        original = json.loads((self.source / 'src/assets.json').read_bytes())
        for key, url in original.items():
            self.asset('paint', key, 'webp', base64.b64decode(url.split(',', 1)[1], validate=True))
        for path in sorted((self.source / 'extra').glob('*.webp')):
            self.asset('paint', path.stem, 'webp', path.read_bytes())

    def geography(self, game):
        # Keep the bindings in their original initialization order. All world logic
        # and the dynamic alterations for quests, platforms and gates stay in JS.
        tables = {n: t for n, t in self.modules.items() if table_file(n)}
        for key in ('towns', 'regions'):
            code = re.search(r'const '+key+r'\s*=.+?;', game, re.S)[0]
            tables['base-' + key + '.js'] = code
            game = once(game, code, 'const ' + key + '=AmonWeb.tables.' + key + ';')
        ground = re.search(r'\bG=(\d+),rooms=', game)[1]
        result = subprocess.run(['node', str(TOOLS/'maps.cjs'), ground],
                                input=dump(tables).encode(), stdout=subprocess.PIPE, check=True)
        groups = {}
        for filename, obj in json.loads(result.stdout).items():
            if filename in ('pitch-cels.js', 'takes.js'):
                group = 'replays'
            else:
                group = filename.split('.')[0].split('-')[0]
                if group in ('base', 'province', 'bays', 'sky', 'porch', 'belfry', 'fair'):
                    group = 'crossroads'
            groups.setdefault(group, {}).update(obj)
            if filename in self.modules:
                self.modules[filename] = 'const {' + ','.join(obj) + '}=AmonWeb.tables;'
        for group, obj in sorted(groups.items()):
            self.asset('data' if group == 'replays' else 'maps', group, 'json', dump(obj))
        return game

    def sound(self):
        # Banks are concatenations of untouched encoded samples, with an index.
        # Take subarrays in the browser, then use the original sample decoders.
        banks = {}
        def add(bank, sample, kind, name, *meta):
            payload = banks.setdefault(bank, bytearray())
            data = base64.b64decode(sample, validate=True)
            index = self.manifest['banks'].setdefault('sound/'+bank, [])
            index.append([len(payload), len(data), kind, name, *meta])
            payload.extend(data)

        mods = self.modules
        def extract(name):
            text = mods[name]
            idx = text.index('{')
            obj, end = json.JSONDecoder().raw_decode(text, idx)
            return obj, text[idx:end]

        field, raw = extract('foley.js')
        contact, impacts = extract('contact.js')
        assert not field['foley'].keys() & contact.keys()
        field['foley'].update(contact)
        sets = {
            'steps': 'slate plank grate rime wet sand moss velvet brass ice grind leaves hoof'.split(),
            'flight': 'cape fray sweep whoosh wake glints dust scarf paperwing leafturn wren'.split(),
            'impact': 'thwack cross rock grit growl blade bastion quill rivet hide chips pinion'.split(),
            'water': 'into out spray drop glug pearl'.split()
        }
        for name, takes in field['foley'].items():
            bank = next((k for k, vals in sets.items() if name in vals), 'objects')
            for data in takes:
                add(bank, data, 'foley', name)
        for name, (rate, bed) in field['places'].items():
            add('ambience', bed, 'places', name, rate)
        for name, takes in json.loads((self.source/'src/bank.json').read_bytes()).items():
            for midi, loop, sample in takes:
                add('instruments', sample, 'tapes', name, midi, loop)
        for bank, payload in banks.items():
            self.asset('sound', bank, 'bin', payload)

        mods['contact.js'] = once(mods['contact.js'], 'Object.assign(fieldSamples,'+impacts+');', '')
        text = once(mods['foley.js'], raw, 'AmonWeb.field')
        text = once(text, 'const raw=atob(bed?bed[1]:fieldSamples[key][index]);',
                    'const raw=bed?bed[1]:fieldSamples[key][index];')
        mods['foley.js'] = re.sub(r'raw\.charCodeAt\((i\+\+|0|1)\)', r'raw[\1]', text)
        text = once(mods['studio.js'], '__TAPES__', 'AmonWeb.tapes')
        text = text[:text.index('function unpackTape(')] + text[text.index('function tapeBuffer('):]
        mods['studio.js'] = once(text, 'unpackTape(v[2])', 'v[2]')

        score = json.loads((self.source/'src/concert.json').read_bytes())
        for track, clip in score.items():
            data = (self.source / f'src/concert/{track}.mp3').read_bytes()
            assert sha(data) == clip[3]
            self.asset('music', track, 'mp3', data)
        self.manifest['score'] = {k: v[:3] for k, v in score.items()}
        text = once(mods['concert.js'], '__CONCERT__', 'AmonWeb.score')
        text = once(text, '!!spoolTracks[24]', '!!ensembleClips[24]')
        text = once(text, 'spoolTracks[key].slice().buffer', 'AmonWeb.musicBytes(key).slice().buffer')
        # Native decoding is asynchronous and can easily exceed five seconds on
        # a busy phone. Keep the original instrumental score playing while the
        # recording arrives. A timeout must never blacklist this key all session.
        text = once(text, 'if(acoustic===a)concertMiss.add(key)', 'if(acoustic===a)a.decodeTimeout=true')
        text = once(text, '},5500);', '},30000);')
        text = once(text, 'if(!clip||a.classic)return false;', """if(!clip||a.decodeTimeout)return false;
 if(a.take&&a.classic){
  // Route the finished recording through the native crossfade, even after a
  // pause, a network interruption or a slow decode. No two running scores.
  const take=a.take;
  a=openScore(a.key,t);
  a.take=take
 }""")
        a = text.index(' if(!spoolTracks[a.key])')
        b = text.index(' if(!concertReading)', a)
        text = text[:a] + """ if(!AmonWeb.musicBytes(a.key)){
  if(!a.fetching&&(!a.retryAt||navigator.onLine&&(a.offline||t>=a.retryAt))){
   a.fetching=true;
   AmonWeb.music(a.key).then(ready=>{
    a.fetching=false;
    if(a!==acoustic||!concertCue(a.key))return;
    if(!ready){
     a.offline=!navigator.onLine;
     a.retryDelay=Math.min(120,(a.retryDelay||5)*2);
     a.retryAt=ac.currentTime+a.retryDelay;
     return
    }
    if(!a.hold&&!document.hidden)musicStep()
   })
  }
  if(t-(a.awaitInk??=t)<.65&&!a.classic)return true;
  a.classic=true;
  return false
 }
""" + text[b:]
        mods['concert.js'] = once(text, ' if(!concertReading)concertRead(a,clip);\n return true',
                                   """ if(!concertReading)concertRead(a,clip);
 if(t-(a.decodeSince??=t)>4.5)a.classic=true;
 return !a.classic""")

    def game(self, program):
        mods = self.modules
        preface = mods['preface.js']
        fixed = re.search(r'const fixedPaint=(\[.+?\]);', preface)[1]
        self.manifest['base'] = json.loads(fixed.replace("'", '"'))
        helpers = preface[preface.index('const artQueue='):preface.index('async function snapPaint')]
        image = preface[preface.index(' let im=await new Promise'):]
        # The URL lives only for the duration of decode. This particularly matters
        # for WebKit and Gecko, where many visits can outlive an old scene.
        painters = """
const fixedPaint=AmonWeb.base;
let imgs={},loaded=0,artReady=false,firstCount=0;
""" + helpers + """
async function snapPaint(n){
 const payload=await AmonWeb.paint(n);
 if(typeof createImageBitmap==='function'&&!/Firefox/.test(navigator.userAgent)){
  const bitmap=await bitmapOrImage(payload);
  if(bitmap?.width)return bitmap
 }
 const url=URL.createObjectURL(payload);
 try{
""" + image[:image.rindex('}')] + """
 }finally{URL.revokeObjectURL(url)}
}
async function webCel(n,essential){
 for(;;){
  try{return await snapPaint(n)}
  catch(err){
   if(essential)throw err;
   if(!firstSheets||firstSheets.z!==r||firstSheets.hero!==p||!firstSheets.missing.includes(n))throw err;
   await AmonWeb.retry(clearKeys)
  }
 }
}
"""
        for name, key, tag in [('underfire.js', 'gifts', 'sheet'), ('thorns-art.js', 'nectarine', 'pane')]:
            mods[name], count = re.subn(r" let apply=async\(\)=>\{\s*const img=embeddedPaint\."+key+
                    r";.+?then\(apply\)", f" AmonWeb.illustrate({tag},'{key}')", mods[name], flags=re.S)
            assert count == 1
        code = mods['decode.js']
        code = once(code, '(earlyInk.get(n)||snapPaint(n))', 'webCel(n,essential)')
        code = once(code, 'if(age<194)return;', 'if(AmonWeb.reconnecting||age<194)return;')
        code = once(code, 'readProgress();', 'AmonWeb.progress(loaded);')
        code = once(code, '  a.received=!a.missing.some(k=>!embeddedPaint[k]);', '')
        code = once(code, 'const rate=a.received ? .65+.35*ready/n : .65*panelsRead/(__SHEETS__-1);',
                    "const rate=a.missing.reduce((v,k)=>v+(imgs[k]?.width?1:.91*AmonWeb.fraction('paint/'+k)),0)/n;")
        code = once(code, 'const n=a.missing.length,ready=a.missing.filter(k=>imgs[k]?.width).length;',
                    'const n=a.missing.length;')
        begin = code.index(' for(const [key,task]of earlyInk)')
        end = code.index(' prepareInk();', begin)
        code = code[:begin] + """ AmonWeb.plan(early);
 await Promise.all([...early].map(n=>loadCel(n,true)));
""" + code[end:]
        code = once(code, ' artReady=true;repaint=true;', """ AmonWeb.ready();
 artReady=true;repaint=true;
 if(options.music&&options.concert){
  AmonWeb.music(24);
  AmonWeb.music(first.district)
 }""")
        code = once(code, ' if(approach&&!options.lite)readyNeighbour(approach,wanted,reserve);', """
 if(approach&&!options.lite)readyNeighbour(approach,wanted,reserve);
 if(options.music&&options.concert){
  if(newFrame)AmonWeb.music(z.district);
  if(approach&&priority&&!options.lite&&!navigator.connection?.saveData){
   const t=approach.boss;
   AmonWeb.music(t>=12&&t<=15&&!s.kills[t]?t+15:approach.district)
  }
 }""")
        mods['decode.js'] = code
        program = once(program, 'readMap=true;', painters)
        old = re.search(r'fit\(\);sync\(\);preload\(\).+?;\nrequestAnimationFrame\(animate\);', program)[0]
        program = once(program, old, """fit();sync();preload().then(titleUI).catch(AmonWeb.failed);
requestAnimationFrame(animate);""")
        program = re.sub(MACRO, lambda x: mods[x[1]], program)
        # Use the same whitespace policy as the offline build.
        if chr(96) in program or re.search(r'\\\r?\n', program):
            raise ValueError('Review multi-line string literals in this version')
        program = re.sub(r'^[ \t]+', '', program, flags=re.M)
        program = re.sub(r'^//(?![!#@]|.*(?:copyright|license)).*$', '', program, flags=re.M | re.I)
        assert not re.search(MACRO, program)
        return self.write('game', 'game.js', program)

    def page(self, shell, game_url):
        shell = re.sub(MACRO, lambda x: self.modules[x[1]], shell)
        names = iter(('song', 'text'))
        def font(match):
            return self.asset('fonts', next(names), 'woff2', base64.b64decode(match[0].split(',')[1], validate=True))

        fonts = re.sub(r'data:font/woff2;base64,[\w+/=]+', font, (self.source / 'src/fonts.css').read_text('utf-8'))
        shell = once(shell, '__FONTS__', fonts)
        icon = re.search(r'<link rel="icon" href="data:image/svg\+xml,([^"]+)">', shell)
        self.write('icon', 'icon.svg', unquote(icon[1]))
        shell = once(shell, icon[0], '<link rel="icon" href="data:,">')
        styles = re.findall(r'<style>(.*?)</style>', shell, re.S)
        shell = re.sub(r'<style>.*?</style>\s*', '', shell, flags=re.S)
        title = self.files['paint/longnight']
        cover = './' + title['path'] + '?v=' + title['sha256'][:16]
        css = '\n'.join(styles) + '\n#cover{background-image:url("' + cover + '")}\n'
        css += (TOOLS/'loading.css').read_text('utf-8')
        self.write('style', 'style.css', css)
        boot = (TOOLS/'boot.js').read_text('utf-8')
        boot_url = self.write('loader', 'boot.js', boot)
        start = (TOOLS/'entry.js').read_text('utf-8')
        splash = (TOOLS/'entry.css').read_text('utf-8')
        shell = once(shell, '</head>', '<style id="checking">'+splash+'</style>\n</head>')
        shell = once(shell, '<span id="dawnNote">展开邮图</span>',
                     '<span id="dawnNote">核对版本</span><output id="webPercent" aria-hidden="true">0%</output>')
        version = self.manifest['version']
        if f'id="edition"><i></i> V {version}</span>' not in shell:
            raise ValueError('Version mismatch: src/game.html and modules/ui-title.html')
        def sri(key):
            return 'sha256-' + base64.b64encode(bytes.fromhex(self.files[key]['sha256'])).decode()
        shell += f"""<noscript>请开启 JavaScript，再载入游戏。</noscript>
<script id="check-release" data-loader="{boot_url}" data-integrity="{sri('loader')}"
 data-game="{game_url}" data-game-integrity="{sri('game')}"
 data-index="./manifest.json?v=@@short@@" data-sha="@@digest@@" data-version="{version}">
{start}</script>
</body></html>
"""
        # Hash the entry template with the two substitutions withheld so a
        # change to *only* the title shell or inline probe also gets a new ID.
        self.manifest['entry'] = sha(shell.encode())
        doc = (dump(self.manifest) + '\n').encode()
        mid = sha(doc)
        html = once(once(shell, '@@short@@', mid[:16]), '@@digest@@', mid).encode()
        release = {'schema': 1, 'version': version, 'manifest': mid, 'index': sha(html)}
        for name, data in [('manifest.json', doc), ('index.html', html),
                           ('release.json', (dump(release) + '\n').encode())]:
            check_file_size(name, len(data))
            (self.dest / name).write_bytes(data)

    def run(self):
        self.pictures()
        self.sound()
        shell, _, script_tail = self.html.split('<script>')
        program = script_tail.split('</script>')[0]
        program = self.geography(program)
        self.page(shell, self.game(program))
        print(f'{self.manifest["version"]} | {len(self.files)} resources | '
              f'{sum(item["bytes"] for item in self.files.values()):,} bytes')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Local project containing src/, modules/ and extra/')
    parser.add_argument('--out', type=Path, default=TOOLS.parent/'web')
    opts = parser.parse_args()
    dest = opts.out.absolute()
    if dest.is_symlink():
        raise SystemExit('Destination must not be a symlink')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.web-', dir=dest.parent) as tmp:
        stage = Path(tmp)
        Build(opts.source.resolve(), stage).run()
        subprocess.run(['python3', str(TOOLS/'check.py'), str(stage)], check=True)
        # Refuse to remove unknown files, including hand edits. Only replace
        # a clean, verified prior export in this workflow.
        if dest.exists() and any(dest.iterdir()):
            subprocess.run(['python3', str(TOOLS/'check.py'), str(dest)], check=True)
        with tempfile.TemporaryDirectory(prefix='.previous-', dir=dest.parent) as prev:
            backup = Path(prev)/'web'
            if dest.exists():
                dest.rename(backup)
            try:
                stage.rename(dest)
            except BaseException:
                if backup.exists():
                    backup.rename(dest)
                raise


if __name__ == '__main__':
    main()

