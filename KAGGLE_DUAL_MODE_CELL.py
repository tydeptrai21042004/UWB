# ============================================================
# UWB — COMPLETE DUAL-MODE REAL DATASET TRAINING (KAGGLE)
# Fresh GitHub clone -> Download real datasets
# -> Active CNN -> Passive CNN -> Benchmark
# -> JavaScript weights -> ZIP export
# ============================================================

import os
import sys
import json
import shutil
import hashlib
import subprocess
import tempfile
import threading
import time
import zipfile
import traceback
from collections import deque

from datetime import datetime
from pathlib import Path
from IPython.display import display, FileLink

# ============================================================
# 1. CONFIGURATION
# ============================================================

GITHUB = "https://github.com/tydeptrai21042004/UWB.git"

TRAIN_ACTIVE = True
TRAIN_PASSIVE = True
TRAIN_LI2022 = False  # author-processed ETH dataset; independent stage, no pretrained weights
LI2022_REPOSITORY_PROTOCOL = False  # True: paper-style sample validation and indexing

# Set True for private repository.
# In Kaggle: Add-ons -> Secrets -> GITHUB_TOKEN -> enable notebook access.
USE_GITHUB_SECRET = False

# ZIP files are saved to Kaggle Output; no browser auto-download needed.
# Set TRAIN_PASSIVE=False above to retry only Active training.
PROGRESS_INTERVAL_SECONDS = 10

EPOCHS = 50
BATCH_SIZE = 128

ACTIVE_SEEDS = [11]
ACTIVE_MAX_WINDOWS = 1000

CASES = [1, 2, 3]
SEEDS = [11, 22, 33]

# ============================================================
# 2. INITIALIZATION
# ============================================================

WORK = Path("/kaggle/working")

assert WORK.is_dir(), "Run on Kaggle"
assert TRAIN_ACTIVE or TRAIN_PASSIVE or TRAIN_LI2022

os.chdir(WORK)

REPO = WORK / "UWB"
PT = REPO / "python_training"
REF = PT / "reference"

ACTIVE_CACHE = WORK / "UWB_VALENCIA_DATA"
PASSIVE_CACHE = WORK / "UWB_ETH_REAL_DATA"

STAMP = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

OUT = WORK / "UWB_DUAL_RESULTS" / STAMP
LOG = OUT / "logs"
PUB = OUT / "publish"

for p in (ACTIVE_CACHE, PASSIVE_CACHE, LOG, PUB):
    p.mkdir(parents=True, exist_ok=True)

os.environ.update({
    "PYTHONUNBUFFERED": "1",
    "MPLBACKEND": "Agg",
    "OMP_NUM_THREADS": "2",
    "MKL_NUM_THREADS": "2",
    "OPENBLAS_NUM_THREADS": "2",
    "NUMEXPR_NUM_THREADS": "2",
    "GIT_TERMINAL_PROMPT": "0",
})

os.environ.pop("ALLOW_SYNTHETIC", None)

PY = sys.executable

status = {
    "status": "running",
    "active": "pending" if TRAIN_ACTIVE else "skipped",
    "passive": "pending" if TRAIN_PASSIVE else "skipped",
    "li2022": "pending" if TRAIN_LI2022 else "skipped",
    "epochs": EPOCHS,
    "active_seeds": ACTIVE_SEEDS,
    "active_max_windows": ACTIVE_MAX_WINDOWS,
    "active_dataset": "Valencia DW1000 (10.5281/zenodo.22690295)",
    "passive_dataset": "ETH Zurich + Bristol bounded chronological subset",
    "raw_payload_cap_bytes": 1_000_000_000,
    "cases": CASES,
    "seeds": SEEDS,
    "live_esp_compatibility_verified": False,
    "stage_seconds": {},
}

# ============================================================
# 3. EXECUTION UTILITIES
# ============================================================

def save():
    (OUT / "execution_status.json").write_text(
        json.dumps(status, indent=2)
    )


def run(name, *args, cwd=None, env=None):
    cmd = [str(x) for x in args]
    print("\n" + "=" * 70)
    print(name)
    print("=" * 70, flush=True)
    log_path = LOG / f"{name}.log"
    started = time.monotonic()
    tail = deque(maxlen=35)
    latest_download = None
    last_print = 0.0
    code = None
    try:
        with log_path.open("w") as f, subprocess.Popen(
            cmd, cwd=cwd, env=env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, errors="replace", bufsize=1,
        ) as p:
            stop = threading.Event()
            def heartbeat():
                while not stop.wait(20):
                    elapsed = int(time.monotonic() - started)
                    print(f"[{name}] running | {elapsed//60}m {elapsed%60:02d}s", flush=True)
            monitor = threading.Thread(target=heartbeat, daemon=True)
            monitor.start()
            try:
                for line in p.stdout:
                    f.write(line)
                    f.flush()
                    # Thousands of tiny HTTP chunks flooded the previous Colab output.
                    # Keep all original lines in logs, but throttle them in the notebook.
                    is_download = (line.startswith("Valencia download:") or
                                   (".pkl:" in line and "MB downloaded" in line))
                    if is_download:
                        latest_download = line
                        now = time.monotonic()
                        if now-last_print >= PROGRESS_INTERVAL_SECONDS:
                            print(line, end="", flush=True)
                            last_print = now
                    else:
                        tail.append(line.rstrip())
                        if latest_download is not None:
                            print(latest_download, end="", flush=True)
                            latest_download = None
                        print(line, end="", flush=True)
                if latest_download is not None:
                    print(latest_download, end="", flush=True)
                code = p.wait()
            except BaseException:
                p.terminate()
                try:
                    p.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
                raise
            finally:
                stop.set()
                monitor.join(timeout=1)
    finally:
        status["stage_seconds"][name] = round(time.monotonic()-started, 2)
        save()
        print(f"[{name}] elapsed: {status['stage_seconds'][name]:.1f}s", flush=True)
    if code:
        error_tail = "\n".join(tail)
        status.setdefault("failed_stages", {})[name] = {
            "exit_code": code, "log": str(log_path), "error_tail": error_tail,
        }
        save()
        raise RuntimeError(f"{name} exited {code}. See {log_path}\n{error_tail}")


def active_archive_diagnostics():
    archive = ACTIVE_CACHE / "valencia_data.zip"
    if not archive.is_file():
        return
    report = {"archive_bytes": archive.stat().st_size}
    try:
        with zipfile.ZipFile(archive) as z:
            entries = z.namelist()
            report["entries"] = len(entries)
            report["paths"] = entries[:200]
            report["csv_headers"] = {}
            for name in entries:
                if name.lower().endswith(".csv"):
                    with z.open(name) as f:
                        report["csv_headers"][name] = f.readline(8192).decode("utf-8-sig", errors="replace").strip()
    except Exception as e:
        report["inspection_error"] = str(e)
    (OUT / "active_archive_diagnostics.json").write_text(json.dumps(report, indent=2))
    print("Active archive diagnostics saved:", OUT / "active_archive_diagnostics.json", flush=True)


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def publish(src, dst, fmt, provenance):

    model = json.loads(
        (src / "model.json").read_text()
    )

    manifest = json.loads(
        (src / "manifest.json").read_text()
    )

    assert model["format"] == manifest["format"] == fmt

    assert (
        model["provenance"]
        == manifest["provenance"]
        == provenance
    )

    assert len(model["networks"]) == 3

    assert (
        sha(src / "model.json")
        == manifest["sha256"]
    )

    dst.mkdir(parents=True, exist_ok=True)

    for name in ("model.json", "manifest.json"):
        shutil.copy2(src / name, dst / name)

    print("Weight format: PASS")
    print("Measured provenance: PASS")
    print("Three networks: PASS")
    print("SHA256 integrity: PASS")


def archive(folder, name):

    path = Path(
        shutil.make_archive(
            str(WORK / f"{name}_{STAMP}"),
            "zip",
            root_dir=folder,
        )
    )

    print("\nZIP:", path)
    print("Size:", round(path.stat().st_size / 1024**2, 2), "MB")

    print("Available in Kaggle Output:", path)
    display(FileLink(path.name))

    return str(path)


# ============================================================
# 4. ACTIVE UWB TRAINING
# ============================================================

def active():

    print("\nACTIVE UWB — 3 ANCHORS + 1 TAG")
    print("Real Valencia DW1000 dataset")
    print("https://doi.org/10.5281/zenodo.22690295")

    # Run regression tests before downloading/training.

    run(
        "active_parser_tests",
        PY,
        "-m", "unittest",
        "-v", "test_prepare_active_valencia",
        cwd=PT,
    )

    # Automatically download and prepare real measurements.

    data = ACTIVE_CACHE / "active_valencia.jsonl"

    run(
        "active_data",
        PY, "-u",
        PT / "prepare_active_valencia.py",
        "--cache", ACTIVE_CACHE,
        "--output", data,
        "--max-windows", ACTIVE_MAX_WINDOWS,
    )

    audit = data.with_suffix(".audit.json")

    assert json.loads(audit.read_text())["doi"] == (
        "10.5281/zenodo.22690295"
    )

    shutil.copy2(
        audit,
        OUT / "active_dataset_audit.json",
    )

    # Train CIR expert, variance expert and fusion CNN.

    for seed in ACTIVE_SEEDS:

        dest = OUT / "active_results" / f"seed{seed}"

        run(
            f"active_seed{seed}",
            PY, "-u",
            PT / "train_active_cnn.py",
            "--data", data,
            "--output", dest,
            "--epochs", EPOCHS,
            "--batch-size", BATCH_SIZE,
            "--seed", seed,
            "--source", "valencia",
            "--augment", 0,
        )

        assert (dest / "checkpoint.pt").is_file()

        report = json.loads(
            (dest / "report.json").read_text()
        )

        assert report["source"] == "valencia"
        assert not report["smoke"]

        print("\nACTIVE TEST RESULTS")
        print(json.dumps(report["test"], indent=2))

    # Export selected Active CNN weights.

    publish(
        OUT / "active_results" / f"seed{ACTIVE_SEEDS[0]}",
        PUB / "web/weights/active_cnn",
        "active-ufusepf-residual-v2",
        "measured-public-valencia",
    )


# ============================================================
# 5. PASSIVE UWB TRAINING AND BENCHMARK
# ============================================================

def li2022():
    # The author-processed download is tracked separately from the raw ETH/Valencia cap.
    run("li2022_dependency", PY, "-m", "pip", "install", "-q", "gdown>=5.2")
    dest=OUT / "li2022_results"
    run("li2022_benchmark", PY, "-u", REF / "scripts/run_li2022_measured.py",
        "--cache", WORK / "UWB_LI2022_DATA", "--output", dest,
        "--epochs", EPOCHS, "--batch-size", BATCH_SIZE, "--cases", *CASES, "--seeds", *SEEDS,
        *(["--repository-protocol"] if LI2022_REPOSITORY_PROTOCOL else []), cwd=REF)
    import pandas as pd
    raw=pd.read_csv(dest / "results_raw.csv")
    assert len(raw)==4*len(CASES)*len(SEEDS) and raw.method.nunique()==4
    status["li2022_actual_rows"]=len(raw)


def passive():
    import pandas as pd
    paper_out = OUT / "passive_paper_results"
    run("passive_two_dataset_paper", PY, "-u", REF / "scripts/run_paper_passive.py",
        "--cache", PASSIVE_CACHE / "paper_v1", "--output", paper_out,
        "--epochs", EPOCHS, "--batch-size", BATCH_SIZE, "--cases", *CASES,
        "--seeds", *SEEDS, cwd=REF)
    raw = pd.read_csv(paper_out / "paper_results_raw.csv")
    assert len(raw)==8*len(CASES)*len(SEEDS) and set(raw.dataset)=={"eth","bristol"}
    assert raw.groupby(["dataset","case","seed"]).method.nunique().eq(4).all()
    status["passive_actual_rows"] = len(raw)
    # Only ETH weights are selected for existing four-node deployment.
    dest = paper_out / "eth"

    # Export selected Passive CNN weights.

    ckpt = (
        dest / "checkpoints"
        / f"case{CASES[0]}_seed{SEEDS[0]}"
    )

    weights = dest / "web_weights"

    run(
        "passive_export",
        PY, "-u",
        PT / "export_js.py",
        ckpt,
        "--provenance", "measured",
        "--indexing", "corrected",
        "--output", weights,
        cwd=REPO,
    )

    publish(
        weights,
        PUB / "web/weights/js",
        "ufusepf-js-f32-v1",
        "measured",
    )

    for name in (
        "results_summary.csv",
        "statistical_tests.csv",
    ):
        if (dest / name).is_file():

            print("\n", name)

            display(
                pd.read_csv(dest / name)
            )


# ============================================================
# 6. COMPLETE EXECUTION
# ============================================================

print("\n" + "=" * 70)
TOTAL_STARTED = time.monotonic()
print("START — UWB DUAL-MODE TRAINING (KAGGLE)")
print("Run ID:", STAMP)
print("Active:", TRAIN_ACTIVE, "| Passive:", TRAIN_PASSIVE)
print("=" * 70, flush=True)

save()

try:

    # Delete old repository, preserve datasets and old results.

    if REPO.is_symlink():
        REPO.unlink()

    elif REPO.exists():
        shutil.rmtree(REPO)

    # Clone latest GitHub repository.

    if USE_GITHUB_SECRET:

        try:
            from kaggle_secrets import UserSecretsClient
            token = UserSecretsClient().get_secret("GITHUB_TOKEN")
        except Exception:
            raise RuntimeError(
                "Add GITHUB_TOKEN in Kaggle Secrets and enable notebook access."
            ) from None

        if not token:
            raise RuntimeError("GITHUB_TOKEN is empty.")

        with tempfile.TemporaryDirectory() as d:

            ask = Path(d) / "askpass.sh"

            ask.write_text(
                '#!/bin/sh\n'
                'case "$1" in\n'
                '*Username*) echo x-access-token;;\n'
                '*) printf "%s\\n" "$UWB_GIT_TOKEN";;\n'
                'esac\n'
            )

            ask.chmod(0o700)

            env = dict(
                os.environ,
                GIT_ASKPASS=str(ask),
                UWB_GIT_TOKEN=token,
            )

            run(
                "clone",
                "git",
                "-c", "credential.helper=",
                "clone",
                "--depth", 1,
                GITHUB,
                REPO,
                env=env,
            )

        del token, env

    else:

        run(
            "clone",
            "git", "clone",
            "--depth", 1,
            GITHUB,
            REPO,
        )

    status["commit"] = subprocess.check_output(
        [
            "git", "-C", str(REPO),
            "rev-parse", "HEAD",
        ],
        text=True,
    ).strip()

    print("Latest Git commit:", status["commit"])
    if TRAIN_ACTIVE and not (PT / "prepare_active_valencia.py").is_file():
        raise RuntimeError("Upload the lightweight GitHub patch before running this cell.")

    # Install dependencies.

    run(
        "dependencies",
        PY, "-m", "pip",
        "install", "-q",
        "-r", REF / "requirements.txt",
        "requests",
    )

    # Verify GPU.

    run(
        "gpu",
        PY, "-c",
        """
import torch

print("PyTorch:", torch.__version__)
print("CUDA:", torch.version.cuda)

assert torch.cuda.is_available(), "Kaggle: Settings -> Accelerator -> GPU"

for i in range(torch.cuda.device_count()):
    print("GPU", i, torch.cuda.get_device_name(i))
""",
    )

    # Run both modes independently.
    # If one fails, the other will still execute.

    for name, enabled, task in [
        ("active", TRAIN_ACTIVE, active),
        ("passive", TRAIN_PASSIVE, passive),
        ("li2022", TRAIN_LI2022, li2022),
    ]:

        if not enabled:
            continue

        status[name] = "running"
        save()

        try:

            task()

            status[name] = "complete"

        except Exception as e:

            status[name] = "failed"
            status[name + "_error"] = str(e)

            (LOG / f"{name}_exception.log").write_text(traceback.format_exc())
            print(name, "FAILED:", e, flush=True)
            if name == "active":
                active_archive_diagnostics()
                for diagnostic in ('valencia_ground_truth.json', 'valencia_conversion_error.txt'):
                    source = ACTIVE_CACHE / diagnostic
                    if source.is_file():
                        shutil.copy2(source, OUT / diagnostic)
                original = LOG / 'active_data.log'
                if original.is_file():
                    print('ACTIVE DATA ORIGINAL LOG (tail):', flush=True)
                    print(original.read_text(errors='replace')[-12000:], flush=True)

        save()

    status["status"] = (
        "complete"
        if all(
            status[k] in ("complete", "skipped")
            for k in ("active", "passive", "li2022")
        )
        else "failed_or_partial"
    )

except BaseException as e:

    status["status"] = "interrupted_or_failed"
    status["error"] = str(e)

    raise

finally:

    # ========================================================
    # 7. EXPORT WEBSITE WEIGHTS
    # ========================================================

    if list(PUB.rglob("model.json")):

        status["weights_zip"] = archive(
            PUB,
            "UWB_WEIGHTS_PATCH"
            if status["status"] == "complete" and TRAIN_ACTIVE and TRAIN_PASSIVE
            else "UWB_ACTIVE_WEIGHTS_PATCH"
            if status["status"] == "complete" and TRAIN_ACTIVE
            else "UWB_PASSIVE_WEIGHTS_PATCH"
            if status["status"] == "complete" and TRAIN_PASSIVE
            else "UWB_PARTIAL_WEIGHTS_PATCH",
        )

    # ========================================================
    # 8. EXPORT ALL EXPERIMENTAL RESULTS
    # ========================================================

    raw_files = [ACTIVE_CACHE / "valencia_data.zip", PASSIVE_CACHE / "paper_v1/eth/UWBDefaultCH4.pkl", PASSIVE_CACHE / "paper_v1/eth/ViconDefaultCH4.pkl", PASSIVE_CACHE / "paper_v1/bristol/background.csv", PASSIVE_CACHE / "paper_v1/bristol/target.csv"]
    status["raw_dataset_bytes_present"] = {p.name: p.stat().st_size for p in raw_files if p.is_file()}
    status["raw_dataset_total_bytes_present"] = sum(status["raw_dataset_bytes_present"].values())
    if status["raw_dataset_total_bytes_present"] > status["raw_payload_cap_bytes"]:
        status["status"] = "failed_or_partial"
        status["payload_error"] = "Combined raw data exceeds 1 GB cap"
    status["total_elapsed_seconds"] = round(time.monotonic() - TOTAL_STARTED, 2)
    save()

    results_zip = archive(
        OUT,
        "UWB_ALL_RESULTS",
    )

    print("\n" + "=" * 70)
    print("FINAL EXECUTION STATUS")
    print("=" * 70)

    print(json.dumps(status, indent=2))

    print("\nResults directory:", OUT)

    print("\nFILES TO UPLOAD TO GITHUB:")

    for p in sorted(PUB.rglob("*.json")):
        print(p.relative_to(PUB))

    print("\n" + "=" * 70)
    print("END —", status["status"].upper())
    print("=" * 70, flush=True)

    # Keep the first failing traceback visible at the end, after both modes finish.
    for name, failure in status.get("failed_stages", {}).items():
        print(f"\nFAILURE DETAILS — {name} (exit {failure['exit_code']})")
        print(failure["error_tail"], flush=True)
    print("\nDownload ZIP files from Kaggle Output or the links above.")

if status["status"] != "complete":
    print("PARTIAL RUN: inspect failure details above and the saved logs. Successful outputs are preserved.", flush=True)
