"""Validate and publish one U-FusePF training run for the local web gateway."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'web'))
from passive_model import PassiveModel, FILES


def publish(source, output, provenance, indexing=None, min_scale_fraction=None):
    source, output = Path(source), Path(output)
    checkpoints = [torch.load(source / name, map_location='cpu', weights_only=True) for name in FILES]
    modes = {c.get('paper_indexing_mode') for c in checkpoints} - {None}
    scales = {c.get('min_scale_fraction') for c in checkpoints} - {None}
    if len(modes) > 1 or len(scales) > 1:
        raise ValueError('Checkpoints disagree about training configuration')
    if indexing is not None and modes and indexing not in modes:
        raise ValueError('Indexing override conflicts with checkpoint metadata')
    if min_scale_fraction is not None and scales and min_scale_fraction not in scales:
        raise ValueError('Scale override conflicts with checkpoint metadata')
    indexing = indexing or next(iter(modes), None)
    min_scale_fraction = min_scale_fraction if min_scale_fraction is not None else next(iter(scales), None)
    if indexing is None or min_scale_fraction is None:
        raise ValueError('Old checkpoints require explicit --indexing and --min-scale-fraction from their training config')
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp)
        for name in FILES:
            shutil.copyfile(source / name, stage / name)
        manifest = {'format': 1, 'method': 'U-FusePF', 'provenance': provenance,
                    'indexing': indexing, 'min_scale_fraction': min_scale_fraction,
                    'sha256': {n: hashlib.sha256((stage / n).read_bytes()).hexdigest() for n in FILES}}
        (stage / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
        PassiveModel(stage, allow_synthetic=True)
        for name in (*FILES, 'manifest.json'):
            os.replace(stage / name, output / name)
    return output


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('checkpoint_dir', type=Path)
    p.add_argument('--provenance', choices=['synthetic', 'measured'], required=True)
    p.add_argument('--indexing', choices=['corrected', 'repository'])
    p.add_argument('--min-scale-fraction', type=float)
    p.add_argument('--output', type=Path, default=ROOT / 'web/weights/passive')
    a = p.parse_args()
    print(publish(a.checkpoint_dir, a.output, a.provenance, a.indexing, a.min_scale_fraction))
