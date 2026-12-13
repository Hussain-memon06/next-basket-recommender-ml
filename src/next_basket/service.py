"""Foreground supervisor for the two loopback-only services. No installs or system changes."""

import json
import os
import runpy
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST = "127.0.0.1"
API = f"http://{HOST}:8765"
UI = f"http://{HOST}:8501"


def key_for_launch():
    supplied = os.environ.get("BASKET_TOKEN")
    if supplied:
        if (
            not 32 <= len(supplied) <= 256
            or not supplied.isascii()
            or not supplied.isprintable()
            or any(c.isspace() for c in supplied)
        ):
            raise RuntimeError(
                "Use a random session key of 32 to 256 printable ASCII characters without spaces."
            )
        return supplied
    if not sys.stdout.isatty():
        raise RuntimeError("Use an interactive terminal or supply BASKET_TOKEN securely.")
    key = secrets.token_urlsafe(24)
    print("Private session key (copy into the dashboard, never share or save it):", flush=True)
    print(key, flush=True)
    return key


def check_ports():
    for port in (8765, 8501):
        with socket.socket() as probe:
            try:
                probe.bind((HOST, port))
            except OSError as e:
                raise RuntimeError(
                    f"Port {port} is occupied. Stop the earlier service first."
                ) from e


def child(role):
    # A dedicated pipe closes even when the console or parent is lost unexpectedly.
    # Give the watchdog a dedicated descriptor. Server libraries may check stdin
    # for a terminal, which blocks on Windows if that descriptor is already reading.
    control = os.dup(sys.stdin.fileno())
    with open(os.devnull, "rb") as null:
        os.dup2(null.fileno(), sys.stdin.fileno())

    def watch_parent():
        try:
            os.read(control, 1)
        finally:
            os._exit(0)

    print(f"Starting {role}...", flush=True)
    threading.Thread(target=watch_parent, daemon=True).start()
    if role == "api":
        import uvicorn

        uvicorn.run(
            "api.main:app",
            host=HOST,
            port=8765,
            access_log=False,
            proxy_headers=False,
            limit_concurrency=32,
            timeout_keep_alive=5,
        )
    else:
        sys.argv = [
            "streamlit",
            "run",
            "app/streamlit_app.py",
            "--server.address=127.0.0.1",
            "--server.port=8501",
            "--server.fileWatcherType=none",
            "--server.headless=true",
        ]
        runpy.run_module("streamlit", run_name="__main__")


def wait_ready(proc, url, timeout=90):
    import requests

    deadline = time.monotonic() + timeout
    with requests.Session() as client:
        client.trust_env = False
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"Service exited before readiness at {url}.")
            try:
                response = client.get(url, timeout=(1, 10), allow_redirects=False)
                if response.status_code == 200:
                    return
                if response.status_code == 503:
                    raise RuntimeError(
                        "Release or configuration rejected. Run the verification check."
                    )
            except requests.RequestException:
                pass
            time.sleep(0.35)
    raise RuntimeError(f"Timed out waiting for {url}.")


@contextmanager
def services(key):
    import requests

    check_ports()
    children = []
    try:
        for role, url in (("api", API + "/health"), ("dashboard", UI + "/_stcore/health")):
            env = dict(os.environ, BASKET_API=API)
            env.pop("BASKET_TOKEN_FILE", None)
            env.pop("BASKET_TOKEN", None)
            if role == "api":
                env["BASKET_TOKEN"] = key
            proc = subprocess.Popen(
                [sys.executable, "-B", "-m", "next_basket.service", role],
                stdin=subprocess.PIPE,
                env=env,
                cwd=ROOT,
            )
            children.append(proc)
            wait_ready(proc, url)
        with requests.Session() as client:
            client.trust_env = False
            r = client.get(
                API + "/monitor",
                headers={"Authorization": "Bearer " + key},
                timeout=5,
                allow_redirects=False,
            )
            if r.status_code != 200:
                raise RuntimeError("API credential check failed")
        yield children
    finally:
        for proc in reversed(children):
            proc.stdin.close()
            try:
                proc.wait(timeout=6)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=6)


def local_docker():
    """Reject remote contexts before submitting a build or passing any secret."""
    if (
        os.environ.get("DOCKER_HOST")
        or os.environ.get("BUILDX_BUILDER")
        or os.environ.get("BUILDKIT_HOST")
    ):
        raise RuntimeError("Use a local Docker context without host or builder overrides.")

    def docker(*args):
        return subprocess.check_output(["docker", *args], text=True, timeout=20).strip()

    name = docker("context", "show")
    try:
        endpoint = json.loads(docker("context", "inspect", name))[0]["Endpoints"]["docker"]["Host"]
    except (IndexError, KeyError, ValueError, TypeError) as exc:
        raise RuntimeError("Cannot confirm a local Docker context.") from exc
    if not endpoint.startswith(("unix:///", "npipe://")):
        raise RuntimeError("Only a local Docker socket or named pipe is supported.")
    if docker("info", "--format", "{{.OSType}}") != "linux":
        raise RuntimeError("Switch to a local Linux container engine.")
    docker("compose", "version")


@contextmanager
def compose_env(key):
    """A read-only service needs a file secret. Never send it in the build context."""
    with tempfile.TemporaryDirectory(prefix="basket-session-") as directory:
        path = Path(directory) / "api_key"
        path.write_text(key, encoding="ascii")
        if os.name == "posix":
            # Private directory (0700) on host. Only the mounted file is visible to UID 10001.
            path.chmod(0o444)
        env = dict(os.environ, BASKET_KEY_PATH=str(path), COMPOSE_DISABLE_ENV_FILE="1")
        env.pop("BASKET_TOKEN", None)
        env.pop("BASKET_TOKEN_FILE", None)
        yield env


@contextmanager
def compose_check(root, key, *, synthetic=False):
    """Build and test a uniquely named stack, never remove an operator's project."""
    check_ports()
    local_docker()
    project = "basket-check-" + secrets.token_hex(6)
    command = ["docker", "compose", "-f", "compose.yaml", "--project-name", project]

    with compose_env(key) as env:

        def compose(*args, **kwargs):
            subprocess.run(
                [*command, *args],
                env=env,
                cwd=root,
                check=True,
                **kwargs,
            )

        compose("config", "--quiet")
        try:
            compose("up", "-d", "--build", "--wait", "--wait-timeout", "150")
            yield
            # Test service discovery from the actual dashboard container, not host DNS.
            flags = ["--synthetic"] if synthetic else []
            compose(
                "exec",
                "-T",
                "dashboard",
                "python",
                "-m",
                "next_basket.dashboard_check",
                *flags,
                input=key,
                text=True,
            )
        finally:
            compose("down", "--timeout", "10")


def supervise(children):
    import requests

    failures = 0
    with requests.Session() as client:
        client.trust_env = False
        while True:
            if any(p.poll() is not None for p in children):
                raise RuntimeError("A service stopped. Relaunch after checking the console.")
            try:
                ok = all(
                    client.get(url, timeout=5, allow_redirects=False).status_code == 200
                    for url in (API + "/health", UI + "/_stcore/health")
                )
            except requests.RequestException:
                ok = False
            failures = 0 if ok else failures + 1
            if failures >= 3:
                raise RuntimeError("Three consecutive readiness checks failed.")
            time.sleep(5)


def shutdown(*_):
    raise KeyboardInterrupt


def launch(mode):
    signal.signal(signal.SIGTERM, shutdown)
    try:
        if mode == "compose":
            check_ports()
            local_docker()
            key = key_for_launch()
            with compose_env(key) as env:
                subprocess.run(
                    [
                        "docker",
                        "compose",
                        "-f",
                        "compose.yaml",
                        "up",
                        "--build",
                        "--abort-on-container-exit",
                    ],
                    env=env,
                    cwd=ROOT,
                    check=True,
                )
            return
        if mode == "smoke":
            from .smoke import check

            if not os.getenv("BASKET_TOKEN"):
                raise RuntimeError("Provide the running API's BASKET_TOKEN in the environment.")
            check(key_for_launch())
            return
        testing = mode in {"release", "compose-release"}
        if testing:
            from .release import verify

            print(verify(), flush=True)
        key = secrets.token_urlsafe(24) if testing else key_for_launch()
        if mode == "compose-release":
            from .smoke import check

            with compose_check(ROOT, key):
                check(key)
            return
        with services(key) as children:
            if testing:
                from .dashboard_check import exercise_ui
                from .smoke import check

                check(key)
                os.environ["BASKET_API"] = API
                exercise_ui(key)
            else:
                print(
                    f"Basket Lab is ready at {UI}. Keep this window open. Ctrl+C stops both services.",
                    flush=True,
                )
                if os.environ.get("BASKET_OPEN_BROWSER") == "1":
                    webbrowser.open(UI, new=2)
                supervise(children)
    except KeyboardInterrupt:
        print("Stopping Basket Lab.", flush=True)
        if mode in {"release", "smoke", "compose-release"}:
            raise SystemExit(130) from None
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Basket Lab failed: {exc}") from None


if __name__ == "__main__":
    if sys.argv[1] in {"api", "dashboard"}:
        child(sys.argv[1])
    else:
        launch(sys.argv[1])
