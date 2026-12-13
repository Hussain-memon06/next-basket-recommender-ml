"""Run offline stages or either local service with the current Python interpreter."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = ("data", "explore", "selection", "retrieval", "holdout", "report")


def run(task):
    # A completed local experiment is immutable. Permit its first verification report.
    results = ROOT / "reports" / "experiment_results"
    if task in (*STEPS, "all") and (results / "test.json").exists():
        if task != "report" or (results / "verification.json").exists():
            raise SystemExit("Final evaluation exists. Reproduce in a fresh checkout.")
    env = dict(
        os.environ,
        PYTHONPATH=os.pathsep.join([str(ROOT / "src"), str(ROOT)]),
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        MPLCONFIGDIR=str(ROOT / "artifacts" / "matplotlib"),
    )
    if task in {"serve", "compose", "smoke", "release", "compose-release"}:
        os.environ.update(env)
        sys.path.insert(0, str(ROOT / "src"))
        from next_basket.service import launch

        launch(task)
        return
    commands = {
        "verify": ["next_basket.release"],
        "api": [
            "uvicorn",
            "api.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8765",
            "--no-access-log",
            "--no-proxy-headers",
            "--limit-concurrency",
            "32",
        ],
        "app": [
            "streamlit",
            "run",
            "app/streamlit_app.py",
            "--server.address=127.0.0.1",
            "--server.port=8501",
            "--server.fileWatcherType=none",
        ],
        "test": ["pytest", "-p", "no:cacheprovider", "-q"],
    }
    for stage in STEPS if task == "all" else [task]:
        args = commands.get(stage, ["next_basket." + stage])
        print(f"Running {stage}", flush=True)
        subprocess.run([sys.executable, "-B", "-u", "-m", *args], cwd=ROOT, env=env, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage",
        choices=[
            *STEPS,
            "all",
            "api",
            "app",
            "test",
            "serve",
            "compose",
            "smoke",
            "release",
            "compose-release",
            "verify",
        ],
    )
    run(parser.parse_args().stage)
