"""Active scalar-range adaptation of U-FusePF. No CIR or passive ToF claims."""
import numpy as np
from scipy.optimize import least_squares
from scipy.stats import t

NU = 4
OUTLIER_PRIOR = .05
BROAD_M = 7 * .299792458


def _design(x):
    return np.column_stack((np.ones(len(x)), x / 10))


def _scale(e):
    return max(.025, float(np.median(np.abs(e)) / t.ppf(.75, NU)))


def _experts(x, model):
    means = np.maximum(.01, x[:, None] - _design(x) @ np.asarray(model['expert_bias']).T)
    scales = np.column_stack([np.interp(x, model['knots_m'], row) for row in model['expert_scale_m']])
    w = np.asarray(model['prior']) / scales
    w /= w.sum(axis=1, keepdims=True)
    return means, scales, w


def predict(x, model):
    x = np.asarray(x, dtype=float).reshape(-1)
    means, scales, w = _experts(x, model)
    mean = (means * w).sum(axis=1)
    local = (scales * w).sum(axis=1) * model['scale_multiplier']
    s = np.hypot(local, .25 * (means[:, 0] - means[:, 1]))
    s *= 1 + np.maximum.reduce([np.zeros(len(x)), model['range_min_m'] - x, x - model['range_max_m']])
    q = (1-OUTLIER_PRIOR)*(2*t.cdf(.25/s, 4)-1) + OUTLIER_PRIOR*(2*t.cdf(.25/BROAD_M, 3)-1)
    return mean, s, q


def _fit(train, val, f_scale, n_knots):
    for a in (train, val):
        if a.ndim != 2 or a.shape[1] != 2 or len(a) < 20 or not np.isfinite(a).all() or np.any(a <= .03) or np.any(a >= 100):
            raise ValueError('Need >=20 valid range/ground-truth measurements per split')
    x, y = train.T
    offset = np.array([np.median(x-y), 0.])
    affine = offset.copy()
    if np.ptp(x) >= .5:
        result = least_squares(lambda b: _design(x) @ b - (x-y), [0.,0.], bounds=(-5.,5.), loss='soft_l1', f_scale=f_scale)
        if result.success:
            affine = result.x
    biases = np.stack([offset, affine])
    train_means = np.maximum(.01, x[:,None] - _design(x) @ biases.T)
    # Distance-conditioned uncertainty, fitted only on train. Quantile knots with
    # a nearest-sample neighborhood avoid empty bins and sparse-distance instability.
    knots = np.unique(np.quantile(x, np.linspace(0,1,n_knots)))
    scales = []
    for k in range(2):
        residual = train_means[:,k]-y
        scales.append([_scale(residual[np.argsort(abs(x-z), kind='stable')[:max(20,len(x)//4)]]) for z in knots])
    vx, vy = val.T
    vm = np.maximum(.01, vx[:,None] - _design(vx) @ biases.T)
    mae = np.mean(abs(vm-vy[:,None]),axis=0)
    prior = 1/(mae**2+1e-4); prior /= prior.sum()
    model = dict(expert_bias=biases.tolist(), knots_m=knots.tolist(), expert_scale_m=scales, prior=prior.tolist(),
                 range_min_m=float(x.min()), range_max_m=float(x.max()), scale_multiplier=1.)
    means, ss, w = _experts(vx, model)
    # Validation-only calibration of local aleatoric scale, keeping the
    # reference disagreement coefficient exactly 0.25.
    local = (ss*w).sum(axis=1)
    err = (means*w).sum(axis=1)-vy
    model['scale_multiplier'] = float(np.clip(np.median(abs(err)/local)/t.ppf(.75,4), .25, 20))
    return model, {'experts':['constant-offset','robust-affine'], 'validation_mae_m':mae.tolist(), 'prior':prior.tolist()}


def fit(train, val):
    """Select robust fit and uncertainty resolution on validation only."""
    best = None
    candidates = []
    for f_scale in (.07, .15, .30):
        for n_knots in (5, 3, 7):
            model, report = _fit(train, val, f_scale, n_knots)
            d, _, q = predict(val[:, 0], model)
            error = abs(d-val[:, 1])
            mae = float(error.mean())
            brier = float(np.mean((q-(error <= .25))**2))
            score = mae + .05*brier
            candidates.append(dict(f_scale=f_scale, knots=n_knots, mae_m=mae, brier=brier, score=score))
            if best is None or score < best[0]:
                best = (score, model, report, f_scale, n_knots)
    _, model, report, f_scale, n_knots = best
    report.update(f_scale=f_scale, requested_knots=n_knots, validation_candidates=candidates)
    return model, report
