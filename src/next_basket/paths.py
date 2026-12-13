"""Repository-local inputs, outputs and experiment configuration."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports" / "experiment_results"
ART = ROOT / "artifacts"
DB = ROOT / "data" / "processed" / "retail.sqlite"
CONFIG = ROOT / "configs" / "experiment.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
K = CFG["k"]
SEED = CFG["seed"]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, obj):
    def convert(v):
        if isinstance(v, np.generic):
            return v.item()
        raise TypeError(type(v).__name__)

    encoded = json.dumps(obj, indent=2, default=convert, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=path.parent, delete=False, mode="w", encoding="utf-8"
    ) as f:
        f.write(encoded)
    os.replace(f.name, path)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))
