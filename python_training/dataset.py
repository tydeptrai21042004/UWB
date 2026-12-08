"""Download and validate the documented eWINE DWM1000 localization CSV recordings.
No synthetic fallback. Cached recordings are reused after parsing/validation.
"""
from __future__ import annotations

import csv
import hashlib
from http.client import HTTPException
import os
import time
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np

SOURCE = 'https://raw.githubusercontent.com/ewine-project/UWB-localization/master/data/localization/'
RECORDINGS = {
    'train': ('dataset1/tag_room0.csv', 4800),
    'val': ('dataset1/tag_room1.csv', 5100),
    'test': ('dataset2/tag_room0.csv', 3500),
}


def sha256(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest() if hasattr(hashlib, 'file_digest') else _hash(stream)


def _hash(stream) -> str:
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b''):
        h.update(block)
    return h.hexdigest()


def parse_recording(path: Path, expected: int) -> tuple[np.ndarray, dict]:
    """Columns: tag x/y, anchor x/y, measured range (m), NLOS; remaining CIR ignored.
    Coordinates are used in metres, as required by the geometry/measurement consistency check.
    Returns columns [tx, ty, ax, ay, measured, truth, nlos].
    """
    records, total, skipped = [], 0, 0
    with path.open('r', encoding='utf-8-sig', newline='') as stream:
        reader = csv.reader(stream)
        header = next(reader, [])
        if len(header) < 24:
            raise ValueError(f'{path}: expected eWINE CSV header with at least 24 columns')
        for row in reader:
            if not row or not any(row):
                continue
            total += 1
            if len(row) != len(header):
                raise ValueError(f'{path}: malformed row {total + 1} (column count)')
            try:
                tx, ty, ax, ay, measured, nlos = map(float, row[:6])
            except ValueError as exc:
                raise ValueError(f'{path}: malformed measurement at row {total + 1}') from exc
            truth = float(np.hypot(tx - ax, ty - ay))
            if not np.isfinite([tx, ty, ax, ay, measured, truth, nlos]).all() or not .03 < measured < 100 or not .03 < truth < 100 or nlos not in (0, 1):
                skipped += 1
                continue
            records.append((tx, ty, ax, ay, measured, truth, nlos))
    if total != expected:
        raise ValueError(f'{path}: expected {expected} rows from publisher, found {total}; incomplete or changed dataset')
    data = np.asarray(records, dtype=float)
    if len(data) < max(20, expected * .8):
        raise ValueError(f'{path}: too few valid measurements ({len(data)}/{expected})')
    ratio = float(np.median(data[:, 4] / data[:, 5]))
    if not .5 <= ratio <= 2:
        raise ValueError(f'{path}: range/geometry unit mismatch (median ratio={ratio:.3f})')
    return data, {'rows': total, 'valid': len(data), 'excluded': skipped,
                  'locations': len(np.unique(data[:, :4], axis=0)),
                  'los': int(np.sum(data[:, 6] == 0)), 'nlos': int(np.sum(data[:, 6] == 1)),
                  'sha256': sha256(path)}


def fetch_recording(cache: Path, relative: str, expected: int, *, offline: bool = False) -> tuple[np.ndarray, dict]:
    path = cache / relative
    if path.exists():
        try:
            data, info = parse_recording(path, expected)
            print(f'Using cached {relative}: {len(data)} valid measurements', flush=True)
            return data, {**info, 'url': SOURCE + relative}
        except (OSError, ValueError, HTTPException, csv.Error) as exc:
            if offline:
                raise RuntimeError(f'Invalid offline cache: {exc}') from exc
            print(f'Invalid cache; downloading again: {exc}', flush=True)
    elif offline:
        raise RuntimeError(f'Missing offline dataset: {path}. Run once without --offline.')
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix('.csv.part')
    last_error = None
    for attempt in range(3):
        try:
            print(f'Downloading {relative} (attempt {attempt + 1}/3)', flush=True)
            request = Request(SOURCE + relative, headers={'User-Agent': 'UWB-TagTrack-training/4.0'})
            with urlopen(request, timeout=60) as response, partial.open('wb') as stream:
                size = 0
                for block in iter(lambda: response.read(1024 * 1024), b''):
                    size += len(block)
                    if size > 160 * 1024 * 1024:
                        raise ValueError('Unexpectedly large dataset recording')
                    stream.write(block)
                length = response.headers.get('Content-Length')
                if length and int(length) != size:
                    raise ValueError('Incomplete HTTP response')
            data, info = parse_recording(partial, expected)
            os.replace(partial, path)
            return data, {**info, 'url': SOURCE + relative}
        except (OSError, ValueError, HTTPException, csv.Error) as exc:
            last_error = exc
            partial.unlink(missing_ok=True)
            if attempt < 2:
                time.sleep(2 ** attempt)
    raise RuntimeError(f'Cannot download/validate {SOURCE + relative}: {last_error}. '
                       f'Check internet access or place the original CSV at {path}. No weights were exported.')


def load_public(cache: Path, offline: bool = False) -> tuple[dict, dict]:
    data, manifest = {}, {}
    for split, (relative, count) in RECORDINGS.items():
        data[split], manifest[split] = fetch_recording(cache, relative, count, offline=offline)
    return data, manifest
