#!/usr/bin/env python3
"""Preview candidate OCR or apply it to a new, isolated SQLite copy only."""
import argparse
import csv
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, type=Path, help='source SQLite, always read-only')
    parser.add_argument('--candidates', required=True, type=Path)
    parser.add_argument('--images', required=True, type=Path, help='directory containing <slug>/<page:04d>.webp')
    parser.add_argument('--pages', required=True, help='explicit source_id:page_num list, comma separated')
    parser.add_argument('--apply', type=Path, help='create a new isolated SQLite copy with unapproved candidates')
    args = parser.parse_args()
    selected = set()
    for part in args.pages.split(','):
        m = re.fullmatch(r'([1-9][0-9]*):([1-9][0-9]*)', part)
        if not m or (int(m[1]), int(m[2])) in selected:
            raise ValueError('invalid or duplicate page selection')
        selected.add((int(m[1]), int(m[2])))
    with (ROOT / 'scripts/sources.csv').open(encoding='utf-8', newline='') as f:
        slugs = {int(row['id']): row['slug'] for row in csv.DictReader(f)}
    records = {}
    with args.candidates.open(encoding='utf-8') as f:
        for line in f:
            obj = json.loads(line)
            if not isinstance(obj, dict):
                raise ValueError('each line must be an object')
            sid, pn = obj.get('source_id'), obj.get('page_num')
            if (type(obj.get('schema_version')) is not int or obj['schema_version'] != 1 or
                type(sid) is not int or sid <= 0 or type(pn) is not int or pn <= 0 or
                not isinstance(obj.get('slug'), str) or slugs.get(sid) != obj['slug'] or
                not isinstance(obj.get('image_sha256'), str) or not re.fullmatch(r'[0-9a-f]{64}', obj['image_sha256']) or
                any(not isinstance(obj.get(k), str) or not obj[k].strip() for k in ('ocr_text', 'run_id', 'engine')) or
                obj.get('status') not in ('candidate', 'approved')):
                raise ValueError('invalid v1 candidate or source mapping')
            key = (sid, pn)
            if key in records:
                raise ValueError('duplicate candidate page')
            records[key] = obj
    if not selected <= records.keys():
        raise ValueError('selected page missing from candidates')
    db_uri = args.db.resolve().as_uri() + '?mode=ro'
    source = sqlite3.connect(db_uri, uri=True)
    source.execute('BEGIN')  # Keep preview and backup on one read snapshot.
    actions = []
    errors = False
    for key in sorted(selected):
        obj = records[key]
        rows = source.execute('SELECT image_url, ocr_text FROM pages WHERE source_id=? AND page_num=?', key).fetchall()
        image = args.images / obj['slug'] / f'{key[1]:04d}.webp'
        expected_url = f'https://static.openteochew.com/{obj["slug"]}/{key[1]:04d}.webp'
        if obj['status'] != 'candidate':
            state = 'skipped: approved input is not a candidate trial'
            errors = True
        elif len(rows) != 1 or rows[0][0] != expected_url:
            state = 'conflict: page or image URL mismatch'
            errors = True
        elif not image.is_file():
            state = 'missing image'
            errors = True
        elif hashlib.sha256(image.read_bytes()).hexdigest() != obj['image_sha256']:
            state = 'conflict: image hash mismatch'
            errors = True
        elif rows[0][1] == obj['ocr_text']:
            state = 'same'
        elif rows[0][1] and rows[0][1].strip():
            state = 'conflict: existing OCR'
            errors = True
        else:
            state = 'add candidate'
        print(f'{key[0]}:{key[1]} {state} (unapproved)')
        if len(rows) == 1 and rows[0][1] != obj['ocr_text']:
            print(''.join(difflib.unified_diff((rows[0][1] or '').splitlines(keepends=True), obj['ocr_text'].splitlines(keepends=True), fromfile='existing', tofile='candidate')), end='\n')
        actions.append((key, obj, state))
    if errors:
        raise ValueError('preview contains errors; no changes applied')
    if args.apply:
        output = args.apply
        if output.exists() or output.is_symlink():
            raise ValueError('output already exists')
        fd, staged_name = tempfile.mkstemp(prefix='.ocr-trial-', suffix='.sqlite', dir=output.parent)
        os.close(fd)
        staged = Path(staged_name)
        try:
            target = sqlite3.connect(str(staged))
            try:
                source.backup(target)
                with target:
                    for key, obj, state in actions:
                        if state == 'add candidate':
                            digest = hashlib.sha256(obj['ocr_text'].encode('utf-8')).hexdigest()[:16]
                            target.execute('UPDATE pages SET ocr_text=?, content_hash=? WHERE source_id=? AND page_num=?', (obj['ocr_text'], digest, *key))
            finally:
                target.close()
            os.link(staged, output)  # Atomic creation; never replace an existing path.
        finally:
            staged.unlink(missing_ok=True)
        print(f'isolated copy: {output} (unapproved; not for sync)')
    source.close()


if __name__ == '__main__':
    try:
        run()
    except (ValueError, OSError, sqlite3.Error, json.JSONDecodeError) as exc:
        print(f'error: {exc}', file=sys.stderr)
        sys.exit(1)
