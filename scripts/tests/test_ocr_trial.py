import pathlib
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class TrialCLI(unittest.TestCase):
    def test_help_offers_read_only_preview_and_explicit_trial(self):
        result = subprocess.run(['python3', str(ROOT / 'scripts/ocr-trial.py'), '--help'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('--apply', result.stdout)
        self.assertIn('--pages', result.stdout)


if __name__ == '__main__':
    unittest.main()

class TrialSafety(unittest.TestCase):
    def setUp(self):
        import tempfile, sqlite3, json, hashlib
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.db = self.root / 'source.sqlite'
        self.out = self.root / 'copy.sqlite'
        self.slug = 'Tie_Siann_Tsap_Ngou_Im'
        self.img = self.root / 'images' / self.slug
        self.img.mkdir(parents=True)
        (self.img / '0060.webp').write_bytes(b'image')
        con = sqlite3.connect(self.db)
        con.executescript('CREATE TABLE pages (source_id INTEGER, page_num INTEGER, image_url TEXT, ocr_text TEXT, content_hash TEXT); CREATE TABLE entries (value TEXT); INSERT INTO entries VALUES ("sentinel");')
        con.executemany('INSERT INTO pages VALUES (?,?,?,?,?)', [(27,60,'https://static.openteochew.com/'+self.slug+'/0060.webp',None,None),(27,61,'other','untouched','hash'),(6,60,'other','untouched','hash')])
        con.commit(); con.close()
        self.record = dict(schema_version=1, source_id=27, slug=self.slug, page_num=60, image_sha256=hashlib.sha256(b'image').hexdigest(), ocr_text='candidate text', run_id='r', engine='test', status='candidate')
        self.input = self.root / 'candidate.jsonl'
        self.write([self.record])

    def write(self, rows):
        import json
        self.input.write_text(''.join(json.dumps(row)+'\n' for row in rows))

    def cli(self, *extra, db=None):
        return subprocess.run(['python3', str(ROOT/'scripts/ocr-trial.py'), '--db', str(db or self.db), '--images', str(self.root/'images'), '--candidates', str(self.input), '--pages', '27:60', *map(str, extra)], capture_output=True, text=True)

    def test_preview_apply_and_reentry_preserve_other_data(self):
        import sqlite3
        self.assertEqual(self.cli().returncode, 0)
        self.assertFalse(self.out.exists())
        result = self.cli('--apply', self.out)
        self.assertEqual(result.returncode, 0, result.stderr)
        for path, expected in [(self.db, None), (self.out, 'candidate text')]:
            with sqlite3.connect(path) as con:
                self.assertEqual(con.execute('SELECT ocr_text FROM pages WHERE source_id=27 AND page_num=60').fetchone()[0], expected)
                self.assertEqual(con.execute('SELECT ocr_text FROM pages WHERE page_num=61').fetchone()[0], 'untouched')
                self.assertEqual(con.execute('SELECT ocr_text FROM pages WHERE source_id=6').fetchone()[0], 'untouched')
                self.assertEqual(con.execute('SELECT value FROM entries').fetchone()[0], 'sentinel')
        second = self.cli('--apply', self.root/'copy2.sqlite', db=self.out)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn('same', second.stdout)
        self.assertNotEqual(self.cli('--apply', self.out).returncode, 0)

    def test_bad_inputs_never_create_output(self):
        import sqlite3
        for changes in [dict(slug='First_Lessons_in_the_Swatow_Dialect'), dict(image_sha256='0'*64), dict(ocr_text=' '), dict(status='approved')]:
            self.write([dict(self.record, **changes)])
            self.assertNotEqual(self.cli('--apply', self.out).returncode, 0)
            self.assertFalse(self.out.exists())
        self.write([self.record, self.record])
        self.assertNotEqual(self.cli('--apply', self.out).returncode, 0)
        self.write([self.record])
        with sqlite3.connect(self.db) as con:
            con.execute('UPDATE pages SET ocr_text="existing" WHERE source_id=27 AND page_num=60')
        self.assertNotEqual(self.cli('--apply', self.out).returncode, 0)
        self.assertFalse(self.out.exists())

    def test_failed_update_leaves_no_output(self):
        import sqlite3
        with sqlite3.connect(self.db) as con:
            con.execute("CREATE TRIGGER fail_update BEFORE UPDATE ON pages BEGIN SELECT RAISE(ABORT, 'interrupted'); END")
        result = self.cli('--apply', self.out)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.out.exists())
        with sqlite3.connect(self.db) as con:
            self.assertIsNone(con.execute('SELECT ocr_text FROM pages WHERE source_id=27 AND page_num=60').fetchone()[0])

    def test_wrong_page_missing_image_and_multi_page_failure(self):
        import hashlib, sqlite3
        wrong = dict(self.record, page_num=61)
        self.write([wrong])
        self.assertNotEqual(self.cli('--apply', self.out).returncode, 0)
        self.assertFalse(self.out.exists())
        (self.img / '0060.webp').unlink()
        self.write([self.record])
        self.assertNotEqual(self.cli('--apply', self.out).returncode, 0)
        self.assertFalse(self.out.exists())
        (self.img / '0060.webp').write_bytes(b'image')
        (self.img / '0061.webp').write_bytes(b'next')
        second = dict(self.record, page_num=61, image_sha256=hashlib.sha256(b'next').hexdigest(), ocr_text='second')
        self.write([self.record, second])
        with sqlite3.connect(self.db) as con:
            con.execute('UPDATE pages SET image_url=?, ocr_text=NULL WHERE source_id=27 AND page_num=61', ('https://static.openteochew.com/'+self.slug+'/0061.webp',))
            con.execute("CREATE TRIGGER fail_second BEFORE UPDATE ON pages WHEN NEW.page_num=61 BEGIN SELECT RAISE(ABORT, 'interrupted'); END")
        cmd = ['python3', str(ROOT/'scripts/ocr-trial.py'), '--db', str(self.db), '--images', str(self.root/'images'), '--candidates', str(self.input), '--pages', '27:60,27:61', '--apply', str(self.out)]
        self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
        self.assertFalse(self.out.exists())
        with sqlite3.connect(self.db) as con:
            self.assertEqual(con.execute('SELECT ocr_text FROM pages WHERE source_id=27 AND page_num=60').fetchone()[0], None)
