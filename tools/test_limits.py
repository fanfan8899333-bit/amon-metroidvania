"""Regression tests for the actual Pages directory limits. No network or large files."""
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

if __package__:
    from . import check, export
else:
    import check, export


class PagesLimits(unittest.TestCase):
    def test_24_mib_target_and_25_mib_limit(self):
        warnings = StringIO()
        with redirect_stderr(warnings):
            check.check_limits({'a.webp': 24 * 1024**2})
            self.assertEqual(warnings.getvalue(), '')
            for size in (24 * 1024**2 + 1, 25 * 1024**2):
                check.check_limits({'music.mp3': size})
                self.assertIn(f'web/music.mp3 ({size:,} bytes', warnings.getvalue())
        self.assertIn('24 MiB', warnings.getvalue())

    def test_reject_all_oversized_files_with_exact_sizes(self):
        with self.assertRaises(SystemExit) as failure:
            check.check_limits({'maps/area.json': 26_214_401, 'art.webp': 27_000_000})
        message = str(failure.exception)
        for part in ('web/maps/area.json (26,214,401 bytes', 'web/art.webp (27,000,000 bytes',
                     '25 MiB', '24 MiB'):
            self.assertIn(part, message)

    def test_20000_files_include_shell_and_unlisted_files(self):
        sizes = {'index.html': 10, 'manifest.json': 15}
        sizes.update({f'assets/{i}.bin': 1 for i in range(19_998)})
        check.check_limits(sizes)
        sizes['unexpected.bin'] = 72
        with self.assertRaises(SystemExit) as failure:
            check.check_limits(sizes)
        message = str(failure.exception)
        for part in ('20,001 files', '20,000', 'web/unexpected.bin (72 bytes'):
            self.assertIn(part, message)

    def test_decimal_total_is_strict_including_entry_and_index(self):
        sizes = {f'assets/{i}.bin': 25_000_000 for i in range(37)}
        sizes.update({'index.html': 100, 'manifest.json': 200, 'music.mp3': 24_999_699})
        self.assertEqual(sum(sizes.values()), 949_999_999)
        check.check_limits(sizes)
        for extra in (1, 2):
            with self.assertRaises(SystemExit) as failure:
                check.check_limits({**sizes, 'other.json': extra})
            message = str(failure.exception)
            self.assertIn(f'{949_999_999 + extra:,} bytes', message)
            self.assertIn('950 MB', message)
            self.assertIn(f'web/other.json ({extra} bytes', message)

    def test_file_count_excludes_directories_and_includes_hidden_files(self):
        with tempfile.TemporaryDirectory() as base:
            site = Path(base)
            (site/'assets/maps').mkdir(parents=True)
            for rel in ('index.html', 'manifest.json', '.hidden', 'assets/maps/field.json'):
                (site/rel).write_bytes(b'123')
            result = check.inventory(site)
            self.assertEqual(len(result), 4)
            self.assertEqual(sum(result.values()), 12)
            self.assertIn('assets/maps/field.json', result)
            self.assertIn('.hidden', result)

    def test_cli_checks_before_opening_an_invalid_manifest(self):
        with tempfile.TemporaryDirectory() as base:
            site = Path(base)
            (site/'index.html').write_bytes(b'1')
            (site/'manifest.json').write_bytes(b'invalid')
            with (site/'oversize.mp3').open('wb') as handle:
                handle.truncate(26_214_401)
            result = subprocess.run([sys.executable, check.__file__, str(site)],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('web/oversize.mp3 (26,214,401 bytes', result.stderr)
            self.assertNotIn('Traceback', result.stderr)

    def test_export_rejects_a_large_asset_before_writing_it(self):
        class Oversized:
            def __len__(self):
                return 26_214_401

        with self.assertRaisesRegex(SystemExit, r'web/assets/sound/test\.bin \(26,214,401 bytes'):
            export.Build.write(None, 'sound/test', 'assets/sound/test.bin', Oversized())


if __name__ == '__main__':
    unittest.main()
