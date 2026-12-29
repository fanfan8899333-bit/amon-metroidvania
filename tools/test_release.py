"""Offline regression tests for the three-edition gate. No network, user saves or rebuilds."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import check, release
else:
    import check
    import release


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.site = self.root/'web'
        self.site.mkdir()
        (self.root/'tools').mkdir()
        self.lock = self.root/'tools/release-lock.json'
        self.lock.write_bytes(release.LOCK.read_bytes())
        for name in ('index.html', 'manifest.json', 'release.json'):
            (self.site/name).write_bytes((release.WEB/name).read_bytes())
        self.html = (self.site/'index.html').read_text('utf-8')
        raw = (self.site/'manifest.json').read_bytes()
        self.digest = check.sha(raw)
        self.manifest = json.loads(raw)
        self.css = (release.WEB/self.manifest['files']['style']['path']).read_text('utf-8')

    def verify_entry(self):
        def url(key):
            item = self.manifest['files'][key]
            return './' + item['path'] + '?v=' + item['sha256'][:16]
        check.check_entry(self.site, self.html, self.manifest, self.digest, url, self.css, False)

    def test_published_entry_and_record(self):
        self.verify_entry()
        with patch.object(check, 'ROOT', self.root):
            check.check_record(self.site)

    def test_old_release_with_new_page(self):
        for name in ['manifest', 'index', 'version', 'schema']:
            with self.subTest(name=name):
                info = json.loads((release.WEB/'release.json').read_bytes())
                info[name] = '0'*64
                (self.site/'release.json').write_text(json.dumps(info))
                with self.assertRaisesRegex(SystemExit, 'release.json'):
                    self.verify_entry()

    def test_changed_entry_without_new_manifest(self):
        self.html += '\n'
        (self.site/'index.html').write_text(self.html, encoding='utf-8')
        info = json.loads((self.site/'release.json').read_bytes())
        info['index'] = check.sha(self.html.encode())
        (self.site/'release.json').write_text(json.dumps(info))
        with self.assertRaisesRegex(SystemExit, 'entry template'):
            self.verify_entry()

    def test_old_script_or_style(self):
        for name in ('loader', 'game', 'fonts/song', 'paint/longnight'):
            with self.subTest(name=name):
                item = self.manifest['files'][name]
                original = item['sha256']
                try:
                    item['sha256'] = '0'*64
                    with self.assertRaisesRegex(SystemExit, 'SRI|CSS'):
                        self.verify_entry()
                finally:
                    item['sha256'] = original

    def test_record_is_required_for_each_export(self):
        with patch.object(check, 'ROOT', self.root):
            for name in ['manifest.json', 'index.html', 'release.json']:
                with self.subTest(name=name):
                    original = (self.site/name).read_bytes()
                    (self.site/name).write_bytes(original+b' ')
                    with self.assertRaisesRegex(SystemExit, 'three-edition check'):
                        check.check_record(self.site)
                    (self.site/name).write_bytes(original)
            self.lock.unlink()
            with self.assertRaisesRegex(SystemExit, 'missing three-edition'):
                check.check_record(self.site)

    def test_new_game_needs_new_version(self):
        previous = json.loads(self.lock.read_bytes())
        new = copy.deepcopy(previous)
        new['pages']['manifest.json'] = 'b'*64
        release.check_version(previous, new)
        new['offline']['bytes'] += 1
        with self.assertRaisesRegex(SystemExit, 'version bump'):
            release.check_version(previous, new)
        new['version'] = '99.0.0'
        release.check_version(previous, new)

    def test_game_update_code_cannot_clear_storage(self):
        for code in ("localStorage.clear()", "sessionStorage.setItem('s','1')",
                     "indexedDB.deleteDatabase('db')", "caches . delete (name)"):
            with self.subTest(code=code), self.assertRaisesRegex(SystemExit, 'save storage'):
                check.check_storage(code)

    def test_diff_reports_extra_or_changed_file(self):
        with tempfile.TemporaryDirectory() as other:
            target = Path(other)
            for p in self.site.iterdir():
                (target/p.name).write_bytes(p.read_bytes())
            self.assertEqual(release.compare(self.site, target), 3)
            (target/'extra.webp').write_bytes(b'different')
            with self.assertRaisesRegex(SystemExit, 'extra.webp'):
                release.compare(self.site, target)
            (target/'extra.webp').unlink()
            index = target/'index.html'
            data = index.read_bytes()
            index.write_bytes(bytes([data[0] ^ 1]) + data[1:])
            with self.assertRaisesRegex(SystemExit, 'web/index.html'):
                release.compare(self.site, target)


if __name__ == '__main__':
    unittest.main()
