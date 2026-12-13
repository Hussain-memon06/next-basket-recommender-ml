"""Load only the reviewed historical release. No fitting or report writes."""

import hashlib
import json
import sys
from functools import lru_cache
from importlib.metadata import version
from io import BytesIO
from pathlib import Path

import joblib
import pandas as pd

from .features import FEATURES
from .paths import ART, CFG, ROOT, read_json

REFERENCE = ROOT / "reports" / "verified"
PIN = ROOT / "configs" / "replay.json"


class ReleaseError(RuntimeError):
    """A serving prerequisite does not match the reviewed release."""


def require(condition, message):
    if not condition:
        raise ReleaseError(message)


def sha(data: bytes):
    return hashlib.sha256(data).hexdigest()


def fingerprint(files):
    hashes = {k: sha(files[k]) for k in sorted(files)}
    return sha(json.dumps(hashes).encode())


def reference(directory: Path, pin: dict):
    # Validate the same immutable bytes we later parse, including CRLF in selection.json.
    files = {p.name: p.read_bytes() for p in directory.iterdir() if p.suffix in {".json", ".csv"}}
    require(fingerprint(files) == pin["evidence_sha256"], "Evidence checksum mismatch")
    spec = json.loads(files["selection.json"])
    forecast = json.loads(files["forecast.json"])
    test = json.loads(files["test.json"])
    manifest = sha(files["selection.json"])
    require(
        forecast["selection_sha256"] == test["selection_sha256"] == manifest,
        "Inconsistent selection hashes",
    )
    require(
        spec["config"] == CFG and spec["features"] == FEATURES,
        "Feature order or experiment configuration changed",
    )
    require(
        spec["selected"] == test["chosen"]
        and forecast["cutoff"] == test["test_start"] == CFG["test"],
        "Model or cutoff mismatch",
    )
    versions = {**spec["environment"], "joblib": pin["joblib"]}
    require(all(version(name) == v for name, v in versions.items()), "Incompatible model runtime")
    require(
        sys.version_info[:2] == tuple(int(v) for v in spec["python"].split(".")[:2]),
        "Incompatible Python version",
    )
    scores = pd.read_csv(BytesIO(files["validation.csv"]))
    metrics = {
        "test": test,
        "validation": scores[
            ["cutoff", "model", "precision", "recall", "ndcg", "hit_rate"]
        ].to_dict("records"),
    }
    return dict(
        spec=spec,
        forecast=forecast,
        manifest=manifest,
        metrics=metrics,
        hashes={
            "predictor": forecast["predictor_sha256"],
            "predictions": forecast["predictions_sha256"],
            "outcomes": test["outcomes_sha256"],
        },
        release=pin["release"],
    )


@lru_cache(maxsize=1)
def approved():
    return reference(REFERENCE, read_json(PIN))


def trusted_object(name):
    """Joblib is executable. Resolve trust independently of the artifact directory."""
    expected = approved()["hashes"][name]
    path = ART / f"{name}.joblib"
    raw = path.read_bytes()
    require(sha(raw) == expected, f"{name} checksum mismatch")
    return joblib.load(BytesIO(raw))


def predictor():
    release = approved()
    bundle = trusted_object("predictor")
    require(
        bundle["manifest"] == release["manifest"] and bundle["spec"] == release["spec"],
        "Predictor belongs to a different run",
    )
    snap = bundle["snapshot"]
    require(
        str(snap.cutoff.date()) == release["forecast"]["cutoff"]
        and len(snap.customers) == release["forecast"]["eligible"]
        and snap.X.shape == (len(snap.customers) * snap.width, len(FEATURES)),
        "Incompatible snapshot",
    )
    require(
        all(stamp < snap.cutoff for h in snap.histories.values() for stamp, _ in h),
        "Unexpected history time",
    )
    return bundle


@lru_cache(maxsize=1)
def observed():
    replay = trusted_object("outcomes")
    require(replay["manifest"] == approved()["manifest"], "Outcomes belong to another run")
    return replay["targets"]


def verify():
    """Read-only release gate with exact, ordered, all-customer prediction parity."""
    from .inference import load_bundle
    from .models import predict
    from .selection import signature

    release = approved()
    require(signature() == release["spec"]["files"], "Frozen inputs have changed")
    bundle = load_bundle()
    snap = bundle["snapshot"]
    saved = trusted_object("predictions")
    rankings, _ = predict(bundle["model"], snap)
    require(
        {**snap.rules, bundle["spec"]["best_model"]: rankings} == saved,
        "Rankings differ from frozen predictions",
    )
    require(all(len(set(row)) == len(row) == CFG["k"] for row in rankings), "Invalid top five")
    targets = observed()
    report = release["metrics"]["test"]
    require(
        set(targets) <= set(snap.customers) and len(targets) == report["coverage"]["returners"],
        "Outcome population mismatch",
    )
    end = pd.Timestamp(report["end_exclusive"])
    require(
        all(snap.cutoff <= date < end and items for date, items in targets.values()),
        "Invalid target window",
    )
    return {
        "release": release["release"],
        "eligible": len(rankings),
        "matched_rankings": len(rankings),
        "returners": len(targets),
        "policies": len(saved),
        "manifest": release["manifest"],
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
