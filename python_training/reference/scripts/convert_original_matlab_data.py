#!/usr/bin/env python3
"""Convert the official MATLAB repository files into this project's standard MAT format.

Expected inputs from CLongLi/UWB-Radar-Pedestrian-Tracking:
  - Bg_CIR_VAR.mat
  - Dyn_CIR_VAR.mat
  - AnchorPos.mat

The official dynamic file is not bundled in the GitHub repository. Obtain it from
its author-provided link, then run this script locally.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from scipy.io import loadmat, savemat, whosmat
import re

LINKS = ("01", "02", "04", "12", "14", "24")
PAIRS = np.array([[0, 1], [0, 2], [0, 3], [1, 2], [1, 3], [2, 3]], dtype=np.int64)


class MatInputs:
    """Index MAT v5 metadata and load only the requested variable."""
    def __init__(self, *paths):
        self.index = {}
        for path in paths:
            print(f"Reading metadata: {path}", flush=True)
            for name, shape, kind in whosmat(path):
                self.index.setdefault(name, (path, shape))
                print(f"  {name}: {shape} ({kind})", flush=True)

    def get(self, candidates):
        norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
        for candidate in candidates:
            matches = [k for k in self.index if norm(k) == norm(candidate)]
            if len(matches) > 1:
                raise ValueError(f"Ambiguous variable {candidate}: {matches}")
            if matches:
                key = matches[0]
                path, shape = self.index[key]
                return np.asarray(loadmat(path, variable_names=[key], squeeze_me=True)[key])
        raise KeyError(f"Missing {candidates}; available variables: {list(self.index)}")


def variance_names(prefix, link):
    # The official measured MAT files use Dyn_var_CIRxx / Bg_var_CIRxx.
    return [f"{prefix}_var_CIR{link}"] + [
        f"{prefix}_re_{kind}{link}" for kind in
        ("VAR", "Var", "CIRVar", "CIR_VAR", "Variance", "CIRVariance", "CIR_Variance", "CIR_Var", "Var_CIR")
    ]


def rows(values, n, label):
    values = np.asarray(values)
    if values.ndim == 1 and values.size == n:
        return values.reshape(n, 1)
    if values.ndim != 2:
        raise ValueError(f"{label}: expected matrix, got {values.shape}")
    if values.shape[0] == n:
        return values
    if values.shape[1] == n:
        return values.T
    raise ValueError(f"{label}: shape {values.shape} incompatible with {n} timestamps")


def interp_rows(time_old, values, time_new, *, magnitude=False):
    values = rows(values, time_old.size, "profile")
    result = np.empty((time_new.size, values.shape[1]), dtype=np.float32)
    order = np.argsort(time_old, kind="stable")
    sorted_time = time_old[order]
    unique_time, first = np.unique(sorted_time, return_index=True)
    order = order[first]
    for col in range(values.shape[1]):
        v = values[order, col]
        if magnitude:
            v = np.abs(v)
        elif np.iscomplexobj(v):
            raise ValueError("Unexpected complex-valued variance/position")
        if not np.isfinite(v).all():
            raise ValueError(f"Nonfinite input column {col}")
        result[:, col] = np.interp(time_new, unique_time, v)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--background", required=True, type=Path)
    parser.add_argument("--dynamic", required=True, type=Path)
    parser.add_argument("--anchors", required=True, type=Path)
    parser.add_argument("--output", default=Path("data/uwb_original_standard.mat"), type=Path)
    args = parser.parse_args()

    raw = MatInputs(args.background, args.dynamic, args.anchors)
    get = raw.get
    anchors = get(["AnchorPos", "anchors"]).astype(float)
    if anchors.ndim != 2:
        raise ValueError(f"Invalid anchor shape {anchors.shape}")
    if anchors.shape[0] != 4 and anchors.shape[1] == 4:
        anchors = anchors.T
    if anchors.shape[0] != 4 or anchors.shape[1] not in (2, 3):
        raise ValueError(f"Expected four 2D/3D anchors, got {anchors.shape}")
    anchors = anchors[:, :2]
    delay_grid = get(["re_SampTime", "delay_grid_ns"]).reshape(-1).astype(float)
    if not np.isfinite(delay_grid).all() or not np.all(np.diff(delay_grid) > 0):
        raise ValueError("Delay grid must be finite and strictly increasing")

    times = [get([f"Dyn_re_tUWB{link}"]).reshape(-1).astype(float) for link in LINKS]
    if any(t.size < 2 or not np.isfinite(t).all() for t in times):
        raise ValueError("Invalid link timestamps")
    start = max(t.min() for t in times)
    end = min(t.max() for t in times)
    steps = np.concatenate([np.diff(np.unique(t)) for t in times])
    if steps.size == 0 or end <= start:
        raise ValueError("No shared time interval")
    dt = float(np.median(steps))
    common_time = start + np.arange(int(np.floor((end-start)/dt))+1)*dt
    t_count, l_count, b_count = common_time.size, len(LINKS), delay_grid.size
    if t_count < 3:
        raise ValueError("Too few shared timestamps")
    cir_dynamic = np.empty((t_count, l_count, b_count), dtype=np.float32)
    var_dynamic = np.empty_like(cir_dynamic)
    tof_total = np.empty((t_count, l_count), dtype=np.float64)
    cir_bg, var_bg, los, xy_per_link = [], [], [], []
    for l, link in enumerate(LINKS):
        print(f"Converting link {link}", flush=True)
        time = times[l]
        for names, dest, magnitude in [([f"Dyn_re_CIR{link}"], cir_dynamic, True),
                                        (variance_names("Dyn", link), var_dynamic, False)]:
            v = get(names)
            dest[:, l] = interp_rows(time, v, common_time, magnitude=magnitude)
            del v
        mu = rows(get([f"Dyn_re_MU{link}"]), time.size, "trajectory")
        if mu.shape[1] < 2:
            raise ValueError(f"Missing XY coordinates for {link}")
        xy_per_link.append(interp_rows(time, mu[:, :2], common_time))
        tof = get([f"Dyn_real_ToF{link}"]).reshape(-1)
        if tof.size != time.size:
            raise ValueError(f"ToF length mismatch for {link}")
        order = np.argsort(time, kind="stable")
        unique, first = np.unique(time[order], return_index=True)
        tof_total[:, l] = np.interp(common_time, unique, tof[order[first]])
        cir_bg.append(np.abs(get([f"Bg_re_CIR{link}"]).reshape(-1)))
        var_bg.append(get(variance_names("Bg", link)).reshape(-1))
        los.append(float(get([f"ToF_TRx{link}"]).reshape(-1)[0]))
    trajectory_xy = np.mean(np.stack(xy_per_link), axis=0)
    for name, array in [("anchors", anchors), ("ToF", tof_total), ("LOS", los), ("CIR background", cir_bg), ("variance background", var_bg)]:
        if not np.isfinite(array).all():
            raise ValueError(f"Nonfinite {name}")
    if np.shape(cir_bg) != (l_count, b_count) or np.shape(var_bg) != (l_count, b_count):
        raise ValueError("Background profile length differs from delay grid")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name(args.output.name + ".tmp")
    savemat(
        temporary,
        {
            "anchors": anchors,
            "link_pairs": PAIRS + 1,
            "time_s": common_time,
            "delay_grid_ns": delay_grid,
            "trajectory_xy": trajectory_xy,
            "tof_total_ns": tof_total,
            "tof_los_ns": np.asarray(los),
            "cir_background": np.stack(cir_bg).astype(np.float32),
            "var_background": np.stack(var_bg).astype(np.float32),
            "cir_dynamic": cir_dynamic,
            "var_dynamic": var_dynamic,
            "description": "Converted from the official UWB Radar Pedestrian Tracking MATLAB dataset.",
        },
        do_compression=False,
        appendmat=False,
    )
    temporary.replace(args.output)
    print(f"Wrote {args.output} with T={t_count}, L={l_count}, B={b_count}")


if __name__ == "__main__":
    main()
