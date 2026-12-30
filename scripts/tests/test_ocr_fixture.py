import hashlib
import json
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
PAGES = [(27, 15, 'Tie_Siann_Tsap_Ngou_Im'), (27, 60, 'Tie_Siann_Tsap_Ngou_Im'), (27, 179, 'Tie_Siann_Tsap_Ngou_Im'), (6, 61, 'First_Lessons_in_the_Swatow_Dialect'), (6, 121, 'First_Lessons_in_the_Swatow_Dialect'), (6, 241, 'First_Lessons_in_the_Swatow_Dialect')]

class FixtureTest(unittest.TestCase):
    def test_prepare_and_fail_atomically(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for sid, page, slug in PAGES:
                meta = root / f'{sid}-{page}.json'
                meta.write_text(json.dumps({'success': True, 'data': [{'id': sid * 1000 + page, 'source_id': sid, 'page_num': page, 'image_url': f'https://static.openteochew.com/{slug}/{page:04}.webp', 'ocr_text': None, 'sort_order': page, 'content_hash': None}]}))
                (root / f'{sid}-{page}.webp').write_bytes(b'RIFF'+b'1234'+b'WEBP'+bytes([page]))
            def run():
                return subprocess.run(['python3', str(ROOT/'scripts/prepare-ocr-fixture.py'), '--metadata-27', str(root), '--images-27', str(root), '--preflight-6', str(root), '--output', str(root/'out'), '--flat-images-27'], capture_output=True, text=True)
            (root/'6-241.webp').unlink()
            self.assertNotEqual(run().returncode, 0)
            self.assertFalse((root/'out').exists())
            (root/'6-241.webp').write_bytes(b'RIFF1234WEBP'+bytes([241]))
            meta = root/'6-61.json'
            old = meta.read_text()
            meta.write_text(old.replace('0061.webp', '0060.webp'))
            self.assertNotEqual(run().returncode, 0)
            self.assertFalse((root/'out').exists())
            meta.write_text(old)
            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            lines = [json.loads(x) for x in (root/'out/synthetic.jsonl').read_text().splitlines()]
            self.assertEqual({(x['source_id'], x['page_num']) for x in lines}, {(s,p) for s,p,_ in PAGES})
            self.assertTrue(all(x['status'] == 'candidate' and 'SYNTHETIC' in x['ocr_text'] for x in lines))
            self.assertEqual(lines[0]['image_sha256'], hashlib.sha256((root/f'{PAGES[0][0]}-{PAGES[0][1]}.webp').read_bytes()).hexdigest())
            self.assertNotEqual(run().returncode, 0)
