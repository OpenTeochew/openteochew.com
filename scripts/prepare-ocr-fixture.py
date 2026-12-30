#!/usr/bin/env python3
"""Build a disposable six-page OCR fixture from previously downloaded public files."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PAGES = ((27, 15), (27, 60), (27, 179), (6, 61), (6, 121), (6, 241))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--metadata-27', type=Path, required=True)
    parser.add_argument('--images-27', type=Path, required=True)
    parser.add_argument('--preflight-6', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='new output directory')
    parser.add_argument('--flat-images-27', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        raise ValueError('output already exists')
    with (ROOT / 'scripts/sources.csv').open(encoding='utf-8', newline='') as f:
        slugs = {int(row['id']): row['slug'] for row in csv.DictReader(f)}
    rows = []
    ids = set()
    for sid, page in PAGES:
        slug = slugs[sid]
        directory = args.metadata_27 if sid == 27 else args.preflight_6
        data = json.loads((directory / f'{sid}-{page}.json').read_text(encoding='utf-8'))
        if data.get('success') is not True or not isinstance(data.get('data'), list) or len(data['data']) != 1:
            raise ValueError(f'{sid}:{page}: expected exactly one API page')
        row = data['data'][0]
        url = f'https://static.openteochew.com/{slug}/{page:04d}.webp'
        if (type(row.get('id')) is not int or row['id'] <= 0 or row['id'] in ids or
            type(row.get('source_id')) is not int or row['source_id'] != sid or
            type(row.get('page_num')) is not int or row['page_num'] != page or row.get('image_url') != url):
            raise ValueError(f'{sid}:{page}: API identity or image URL mismatch')
        ids.add(row['id'])
        image = (args.images_27 / (f'{sid}-{page}.webp' if args.flat_images_27 else f'{page:04d}.webp')) if sid == 27 else args.preflight_6 / f'{sid}-{page}.webp'
        blob = image.read_bytes()
        if len(blob) < 12 or blob[:4] != b'RIFF' or blob[8:12] != b'WEBP':
            raise ValueError(f'{sid}:{page}: invalid WebP header')
        rows.append((row, slug, blob))
    stage = Path(tempfile.mkdtemp(prefix='.ocr-fixture-', dir=args.output.parent))
    try:
        con = sqlite3.connect(stage / 'source.sqlite')
        try:
            con.executescript((ROOT / 'scripts/001_initial_schema.sql').read_text())
            with con:
                con.executemany('INSERT INTO sources (id, name) VALUES (?, ?)', [(sid, slugs[sid]) for sid in (6, 27)])
                con.executemany('INSERT INTO pages (id, source_id, page_num, image_url, ocr_text, sort_order, content_hash) VALUES (:id,:source_id,:page_num,:image_url,:ocr_text,:sort_order,:content_hash)', [r for r, _, _ in rows])
        finally:
            con.close()
        candidates = []
        for row, slug, blob in rows:
            directory = stage / 'images' / slug
            directory.mkdir(parents=True, exist_ok=True)
            (directory / f"{row['page_num']:04d}.webp").write_bytes(blob)
            candidates.append(dict(schema_version=1, source_id=row['source_id'], slug=slug, page_num=row['page_num'], image_sha256=hashlib.sha256(blob).hexdigest(), ocr_text=f"SYNTHETIC TEST ONLY {row['source_id']}:{row['page_num']}\n", run_id='synthetic-fixture', engine='synthetic', status='candidate'))
        (stage / 'synthetic.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False)+'\n' for x in candidates), encoding='utf-8')
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('output already exists')
        os.rename(stage, args.output)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    print(f'created {args.output}: public metadata fixture and synthetic candidates; not approved')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        print(f'error: {exc}', file=sys.stderr)
        sys.exit(1)
