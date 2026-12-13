"""Disposable end-to-end stack check. No customer files are read or copied."""

import argparse
import json
import os
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

SOURCE = Path(__file__).resolve().parents[1]


def stage(root):
    from next_basket.features import FEATURES, snapshot
    from next_basket.models import estimator, predict
    from next_basket.paths import CFG, digest, write_json
    from next_basket.release import fingerprint

    if root.resolve() == SOURCE or any(root.iterdir()):
        raise ValueError("Use an empty scratch directory")
    for pattern in (
        "src/next_basket/*.py",
        "api/*.py",
        "app/streamlit_app.py",
        "configs/experiment.json",
        ".streamlit/config.toml",
        "run.py",
        ".dockerignore",
        "Dockerfile",
        "compose.yaml",
        "pyproject.toml",
        "uv.lock",
    ):
        for path in SOURCE.glob(pattern):
            dest = root / path.relative_to(SOURCE)
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(path, dest)
    art = root / "artifacts"
    art.mkdir()
    ref = root / "reports" / "verified"
    ref.mkdir(parents=True)
    rows = [
        (u, f"2011-0{month}-01", code, "Test item " + code)
        for u in [1, 2]
        for month in [2, 4]
        for code in ("ABCDE" if u == 1 else "ABCFG")
    ]
    items = pd.DataFrame(rows, columns=["customer", "event_at", "sku", "description"])
    items["event_at"] = pd.to_datetime(items.event_at)
    snap = snapshot(items, CFG["test"])
    model = estimator("logit").fit(snap.X, np.arange(len(snap.X)) % 2)
    spec = dict(
        config=CFG,
        features=FEATURES,
        selected="logit",
        best_model="logit",
        best_rule="frequency",
        environment={n: version(n) for n in ("numpy", "pandas", "scikit-learn", "scipy")},
        python=platform.python_version(),
    )
    write_json(ref / "selection.json", spec)
    manifest = digest(ref / "selection.json")
    joblib.dump(
        dict(snapshot=snap, model=model, spec=spec, manifest=manifest), art / "predictor.joblib"
    )
    forecasts = {**snap.rules, "logit": predict(model, snap)[0]}
    joblib.dump(forecasts, art / "predictions.joblib")
    joblib.dump(
        dict(manifest=manifest, targets={1: (pd.Timestamp("2011-10-02"), ("A", "B"))}),
        art / "outcomes.joblib",
    )
    write_json(
        ref / "forecast.json",
        dict(
            selection_sha256=manifest,
            cutoff=CFG["test"],
            eligible=2,
            predictor_sha256=digest(art / "predictor.joblib"),
            predictions_sha256=digest(art / "predictions.joblib"),
        ),
    )
    write_json(
        ref / "test.json",
        dict(
            selection_sha256=manifest,
            chosen="logit",
            test_start=CFG["test"],
            outcomes_sha256=digest(art / "outcomes.joblib"),
        ),
    )
    (ref / "validation.csv").write_text(
        "cutoff,model,precision,recall,ndcg,hit_rate\n", encoding="utf8"
    )
    write_json(
        root / "configs" / "replay.json",
        dict(
            release="synthetic",
            joblib=version("joblib"),
            evidence_sha256=fingerprint({p.name: p.read_bytes() for p in ref.iterdir()}),
        ),
    )
    # Atomic JSON writes are owner-only on Linux. The container uses UID 10001.
    # Apply readable modes exclusively to scratch fixtures behind the private temp root.
    if os.name == "posix":
        for item in root.rglob("*"):
            item.chmod(0o755 if item.is_dir() else 0o644)
    return forecasts["logit"][0]


def exercise_api(key, expected):
    import requests

    with requests.Session() as client:
        client.trust_env = False
        assert client.get("http://127.0.0.1:8501/_stcore/health", timeout=10).ok
        url = "http://127.0.0.1:8765/recommendations"
        assert client.post(url, json={"customer_id": 1}, timeout=10).status_code == 401
        client.headers["Authorization"] = "Bearer " + key
        response = client.post(url, json={"customer_id": 1}, timeout=10)
        assert response.ok and [p["code"] for p in response.json()["items"]] == expected
    print("Private API matches synthetic rankings")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docker", action="store_true")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        sys.path.insert(0, str(Path.cwd() / "src"))
        from next_basket.dashboard_check import exercise_ui
        from next_basket.service import services, supervise

        key = os.environ["BASKET_TOKEN"]
        with services(key) as workers:
            exercise_api(key, json.loads(os.environ["EXPECTED_CODES"]))
            exercise_ui(key, synthetic=True)
            # Simulate losing the API in this throwaway stack only.
            workers[0].stdin.close()
            workers[0].wait(timeout=10)
            try:
                supervise(workers)
            except RuntimeError as exc:
                assert "service stopped" in str(exc)
            else:
                raise AssertionError("Supervisor missed a failed service")
        assert all(worker.poll() is not None for worker in workers)
        print("API failure detected and dashboard closed")
        return
    sys.path.insert(0, str(SOURCE / "src"))
    with tempfile.TemporaryDirectory(prefix="basket-stack-") as tmp:
        root = Path(tmp)
        expected = stage(root)
        key = secrets.token_urlsafe(32)
        env = dict(
            os.environ,
            BASKET_TOKEN=key,
            PYTHONPATH=os.pathsep.join([str(root / "src"), str(root)]),
            OPENBLAS_NUM_THREADS="1",
            MKL_NUM_THREADS="1",
            OMP_NUM_THREADS="1",
            PYTHONDONTWRITEBYTECODE="1",
            BASKET_API="http://127.0.0.1:8765",
        )
        if args.docker:
            from next_basket.service import compose_check

            with compose_check(root, key, synthetic=True):
                exercise_api(key, expected)
        else:
            # Reimport the service from the scratch tree, never from the private release.
            env["EXPECTED_CODES"] = json.dumps(expected)
            subprocess.run(
                [sys.executable, "-B", str(Path(__file__).resolve()), "--child"],
                cwd=root,
                env=env,
                check=True,
            )


if __name__ == "__main__":
    main()
