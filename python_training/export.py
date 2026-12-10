"""Compact, backwards-compatible deployment weights; verify before rounding."""
import json
import numpy as np
import fusion


def encoded(model):
    return (json.dumps(model, separators=(',', ':'), allow_nan=False) + '\n').encode()


def _round(obj, precision):
    if isinstance(obj, float):
        return round(obj, precision)
    if isinstance(obj, list):
        return [_round(v, precision) for v in obj]
    if isinstance(obj, dict):
        return {k: _round(v, precision) for k, v in obj.items()}
    return obj


def _valid(m):
    knots = np.array(m['knots_m'])
    return (len(knots) > 0 and np.all(np.diff(knots) > 0) and
            0 < m['range_min_m'] <= m['range_max_m'] and
            np.all(np.array(m['prior']) > 0) and
            np.all(np.array(m['expert_scale_m']) > 0) and m['scale_multiplier'] > 0)


def compact(model):
    """Deduplicate identical models and select safe rounding on a dense domain grid.
    The grid checks numerical changes, not physical error or a formal bound.
    """
    if model['format'] == 1:
        return model, {'precision': None, 'bytes': len(encoded(model))}
    models = model['models']
    maxima = {}
    chosen = None
    for precision in (6, 8, 10, 12, None):
        candidate = models if precision is None else _round(models, precision)
        errors = np.zeros(3)
        for link, original in models.items():
            m = candidate[link]
            if not _valid(m):
                errors[:] = np.inf
                break
            grid = np.unique(np.r_[np.linspace(.030001, 99.999, 20001),
                                   np.linspace(original['range_min_m'], original['range_max_m'], 10001),
                                   original['knots_m'], m['knots_m']])
            delta = np.max(np.abs(np.array(fusion.predict(grid, original)) - np.array(fusion.predict(grid, m))), axis=1)
            errors = np.maximum(errors, delta)
        if np.all(np.isfinite(errors)) and np.all(errors <= [1e-4, 1e-3, 1e-3]):
            chosen = candidate
            maxima = dict(zip(('distance_m', 'scale_m', 'confidence'), map(float, errors)))
            break
    if chosen is None:
        raise ValueError('No numerically valid compact model')
    # Store the most common model once. A fixed-only model never claims anchor links.
    canonical = {k: json.dumps(v, sort_keys=True, allow_nan=False) for k, v in chosen.items()}
    common = max(canonical.values(), key=lambda v: list(canonical.values()).count(v))
    shared = next(chosen[k] for k in chosen if canonical[k] == common)
    out = {k: v for k, v in model.items() if k != 'models'}
    out.update(format=3, supported_links=list(chosen), shared_model=shared,
               link_overrides={k:v for k,v in chosen.items() if canonical[k] != common})
    return out, {'precision': precision, 'bytes': len(encoded(out)), 'original_bytes': len(encoded(model)), 'max_sampled_difference': maxima}
