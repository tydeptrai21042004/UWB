"""Train and export lightweight active UWB calibration for 3 anchors + 1 tag.
Default: automatically download real eWINE DWM1000 measurements.
Optional: calibrate the six actual hardware links from an independent-session CSV.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.stats import t

from dataset import load_public, sha256
import fusion
from export import compact

ROOT = Path(__file__).resolve().parent
LINKS = ('0-1', '0-2', '1-2', '0-4', '1-4', '2-4')
SPLITS = ('train', 'val', 'test')
NU = 4


def atomic_json(path: Path, obj: dict, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, allow_nan=False, **({'separators': (',', ':')} if compact else {'indent': 2})) + '\n', encoding='utf-8')
    os.replace(tmp, path)


def design(x: np.ndarray) -> np.ndarray:
    return np.column_stack((np.ones(len(x)), x / 10))


def corrected(x: np.ndarray, model: dict) -> np.ndarray:
    if 'expert_bias' in model:
        return fusion.predict(x, model)[0]
    return np.maximum(.01, x - design(x) @ np.asarray(model['bias']))


def uncertainty(x, model):
    if 'expert_bias' in model:
        _, scale, q = fusion.predict(x, model)
        return scale, q
    scale = model['scale_m'] * (1 + np.maximum.reduce([np.zeros(len(x)), model['range_min_m'] - x, x - model['range_max_m']]))
    return scale, 2 * t.cdf(.25 / scale, NU) - 1


def evaluate(data: np.ndarray, model: dict) -> dict:
    x, y = data.T
    raw, err = x - y, corrected(x, model) - y
    scale, q = uncertainty(x, model)
    return {'n': len(x), 'raw_mae_m': float(np.mean(abs(raw))), 'corrected_mae_m': float(np.mean(abs(err))),
            'raw_rmse_m': float(np.sqrt(np.mean(raw ** 2))), 'corrected_rmse_m': float(np.sqrt(np.mean(err ** 2))),
            'raw_p90_m': float(np.quantile(abs(raw), .9)), 'corrected_p90_m': float(np.quantile(abs(err), .9)),
            'confidence_brier': float(np.mean((q - (abs(err) <= .25))**2)),
            'observed_within_25cm': float(np.mean(abs(err) <= .25)), 'mean_predicted_within_25cm': float(q.mean())}


def fit_model(train: np.ndarray, val: np.ndarray) -> tuple[dict, dict]:
    """Select identity, offset or robust affine on validation MAE only.
    Fit the heavy-tailed likelihood scale on validation residuals.
    No test observations participate in fitting or selection.
    """
    for a in (train, val):
        if a.ndim != 2 or a.shape[1] != 2 or len(a) < 20 or not np.isfinite(a).all() or np.any(a <= .03) or np.any(a >= 100):
            raise ValueError('Need >=20 valid range/ground-truth measurements per split')
    x, y = train.T
    candidates = {'identity': np.zeros(2), 'offset': np.array([np.median(x - y), 0.])}
    if np.ptp(x) >= .5:
        fit = least_squares(lambda b: design(x) @ b - (x - y), [0., 0.],
                            bounds=([-5., -5.], [5., 5.]), loss='soft_l1', f_scale=.07)
        if fit.success:
            candidates['affine'] = fit.x
    vx, vy = val.T
    scores = {name: float(np.mean(abs(np.maximum(.01, vx - design(vx) @ bias) - vy))) for name, bias in candidates.items()}
    name = min(scores, key=scores.get)
    bias = candidates[name]
    errors = vx - design(vx) @ bias - vy
    scale = max(.025, float(np.median(abs(errors)) / t.ppf(.75, NU)))
    if not scale < 10:
        raise ValueError('Invalid fitted uncertainty scale; inspect dataset units')
    model = {'bias': bias.tolist(), 'scale_m': scale, 'range_min_m': float(x.min()), 'range_max_m': float(x.max())}
    return model, {'selected': name, 'validation_mae_m': scores}


def bundle(models: dict, provenance: str) -> dict:
    fused = 'expert_bias' in next(iter(models.values()))
    return {'format': 2 if fused else 1, 'method': 'U-FusePF active scalar-range adaptation' if fused else 'three-anchor direct-range robust calibration', 'provenance': provenance,
            'node_ids': [0, 1, 2, 4], 'anchor_ids': [0, 1, 2], 'tag_id': 4, 'student_nu': NU,
            'models': models, 'validation_confidence_threshold_m': .25}


def static_triplets(data: np.ndarray, model: dict, seed: int, count: int = 300) -> dict:
    """Held-out static localization using 3 distinct noncollinear recorded anchor positions.
    These are assembled from sequential measurements, not synchronized trajectories.
    """
    rng = np.random.default_rng(seed)
    groups = []
    for tag in np.unique(data[:, :2], axis=0):
        rows = data[np.all(data[:, :2] == tag, axis=1)]
        positions = np.unique(rows[:, 2:4], axis=0)
        if len(positions) >= 3:
            groups.append((tag, positions, [rows[np.all(rows[:, 2:4] == a, axis=1)] for a in positions]))
    if not groups:
        raise ValueError('No held-out tag location with three distinct anchor positions')
    errors = {'raw': [], 'calibrated': []}
    matched = {'raw': [], 'calibrated': []}
    accepted = 0
    for _ in range(count * 20):
        if accepted == count:
            break
        truth, positions, samples = groups[int(rng.integers(len(groups)))]
        ids = rng.choice(len(positions), 3, replace=False)
        a = positions[ids]
        if abs(np.linalg.det(a[1:] - a[0])) < .15:
            continue
        x = np.array([samples[i][rng.integers(len(samples[i])), 4] for i in ids])
        accepted += 1
        result = {}
        for method, distances, scale in [('raw', x, np.ones(3)), ('calibrated', corrected(x, model),
                uncertainty(x, model)[0])]:
            # Same soft-L1 range fitting objective as the web solver, without temporal PF.
            fit = least_squares(lambda p: (np.linalg.norm(a - p, axis=1) - distances) / scale,
                                a.mean(axis=0), loss='soft_l1', f_scale=2.)
            residual = np.sqrt(np.mean((np.linalg.norm(a - fit.x, axis=1) - distances) ** 2))
            if fit.success and residual <= .65 and np.isfinite(fit.x).all():
                e = float(np.linalg.norm(fit.x - truth))
                errors[method].append(e)
                result[method] = e
        if len(result) == 2:
            for method, e in result.items():
                matched[method].append(e)
    if accepted < count:
        raise ValueError(f'Only {accepted}/{count} noncollinear held-out triplets available')
    def summary(e):
        return {'n': len(e), 'coverage': len(e) / count, 'mae_m': float(np.mean(e)) if e else None,
                'rmse_m': float(np.sqrt(np.mean(np.square(e)))) if e else None}
    return {'kind': 'static assembled real measurements; not synchronized trajectory or PF benchmark',
            'triplets': count, 'accepted': {k: summary(v) for k, v in errors.items()},
            'matched': {k: summary(v) for k, v in matched.items()}}


def train_public(data: dict, manifest: dict, seed: int, *, fused=False) -> tuple[dict, dict]:
    model, selection = (fusion.fit if fused else fit_model)(data['train'][:, 4:6], data['val'][:, 4:6])
    # A pairwise recording cannot identify individual ESP hardware bias. Share this measured
    # prior across all 3 tag links and 3 optional anchor links, without duplicating training rows.
    models = {link: dict(model) for link in LINKS}
    test = data['test']
    report = {'dataset': 'eWINE UWB-localization (DWM1000)', 'source': 'https://github.com/ewine-project/UWB-localization',
              'citation_doi': '10.1109/ACCESS.2018.2817800', 'recordings': manifest,
              'split': 'train/validation: separate fixed-tag recordings in environment 1; test: environment 2',
              'calibration': 'shared pairwise prior across six links; no board-specific labels',
              'selection': selection, 'test': evaluate(test[:, 4:6], model),
              'test_by_condition': {name: evaluate(test[test[:, 6] == code, 4:6], model)
                                    for name, code in [('LOS', 0), ('NLOS', 1)] if np.any(test[:, 6] == code)},
              'static_three_anchor_test': static_triplets(test, model, seed)}
    return bundle(models, 'measured-public-ewine'), report


def train_local(path: Path, *, fused=False, geometry="all") -> tuple[dict, dict]:
    required = LINKS if geometry == "all" else LINKS[3:]
    rows = {link: {split: [] for split in SPLITS} for link in required}
    conditions = {link: [] for link in required}
    sessions = {}
    with path.open(newline='', encoding='utf-8-sig') as stream:
        reader = csv.DictReader(stream)
        if not {'split', 'session', 'link', 'measured_m', 'true_m'} <= set(reader.fieldnames or []):
            raise ValueError('CSV needs split,session,link,measured_m,true_m')
        for r in reader:
            split, session, link = r['split'], r['session'], r['link']
            if split not in SPLITS or link not in LINKS or not session.strip():
                raise ValueError('Invalid split, session or link')
            if session in sessions and sessions[session] != split:
                raise ValueError(f'Session leakage: {session} occurs in multiple splits')
            sessions[session] = split
            x, y = float(r['measured_m']), float(r['true_m'])
            if not np.isfinite([x, y]).all() or not .03 < min(x, y) <= max(x, y) < 100:
                raise ValueError('Invalid range in user CSV')
            if link in rows:
                rows[link][split].append((x, y))
                if split == "test": conditions[link].append(r.get("condition", ""))
    models, metrics = {}, {}
    for link in required:
        tr, va, te = (np.asarray(rows[link][s], dtype=float) for s in SPLITS)
        if len(te) < 20:
            raise ValueError(f'{link}: at least 20 test measurements required')
        models[link], selection = (fusion.fit if fused else fit_model)(tr, va)
        metrics[link] = {'selection': selection, 'test': evaluate(te, models[link]),
                         'test_by_condition': {c: evaluate(te[np.array(conditions[link]) == c], models[link]) for c in ('LOS','NLOS') if c in conditions[link]}}
    return bundle(models, 'measured-user-supplied'), {'dataset': str(path), 'sha256': sha256(path), 'sessions': sessions, 'links': metrics}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', type=Path, default=ROOT / 'data')
    p.add_argument('--offline', action='store_true', help='Reuse previously downloaded CSV files; no network')
    p.add_argument('--csv', type=Path, help='Optional measured hardware calibration CSV')
    p.add_argument('--legacy', action='store_true', help='Use the previous single-calibrator format 1')
    p.add_argument('--geometry', choices=['fixed','all'], default='all', help='Required links for hardware CSV')
    p.add_argument('--export-format', type=int, choices=[2,3], default=3)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--output', type=Path, default=ROOT.parent / 'web/weights/active.json')
    p.add_argument('--report', type=Path, default=ROOT / 'results/training_report.json')
    args = p.parse_args()
    try:
        if args.csv:
            model, report = train_local(args.csv, fused=not args.legacy, geometry=args.geometry)
        else:
            data, manifest = load_public(args.cache, args.offline)
            model, report = train_public(data, manifest, args.seed, fused=not args.legacy)
        if args.csv and args.geometry == "fixed" and (args.legacy or args.export_format == 2):
            raise ValueError("Fixed-only CSV requires format 3")
        if not args.legacy and args.export_format == 3:
            model, compression = compact(model)
            report["compression"] = compression
        report.update(provenance=model['provenance'], seed=args.seed,
                      weight_bytes=len((json.dumps(model, separators=(',', ':'), allow_nan=False) + '\n').encode()),
                      output=str(args.output))
        atomic_json(args.report, report)
        atomic_json(args.output, model, compact=True)
        print(json.dumps(report, indent=2, allow_nan=False))
        print(f'Exported {args.output}; restart the Node gateway to load it.')
    except (OSError, ValueError, RuntimeError) as exc:
        p.exit(1, f'Training failed: {exc}\n')


if __name__ == '__main__':
    main()
