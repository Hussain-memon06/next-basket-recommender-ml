"""Privacy, release integrity and startup failure cases. No retail artifacts needed."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api import main
from next_basket import release, service


@pytest.fixture
def key(monkeypatch):
    token = "example-fixture-" * 3
    monkeypatch.setenv("BASKET_TOKEN", token)
    monkeypatch.delenv("BASKET_TOKEN_FILE", raising=False)
    return token


def test_closed_without_configuration(monkeypatch):
    monkeypatch.delenv("BASKET_TOKEN", raising=False)
    monkeypatch.delenv("BASKET_TOKEN_FILE", raising=False)
    monkeypatch.setattr(main, "load_bundle", lambda: pytest.fail("Model opened without a key"))
    with TestClient(main.app) as c:
        assert c.get("/livez").status_code == 200
        assert c.get("/health").status_code == 503
        assert c.get("/monitor").status_code == 503


def test_private_paths_and_redaction(monkeypatch, key):
    monkeypatch.setattr(main, "load_bundle", lambda: pytest.fail("Model opened before auth"))
    with TestClient(main.app) as c:
        for url in [
            "/customers",
            "/customers/1/history",
            "/evaluation/1",
            "/models/metrics",
            "/monitor",
        ]:
            assert c.get(url).status_code == 401
        assert c.post("/recommendations", json={"customer_id": 1}).status_code == 401
        assert c.get("/monitor", headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert c.get("/livez", headers={"Host": "outside.invalid"}).status_code == 400
        c.headers.update({"Authorization": "Bearer " + key})
        rejected = c.post("/recommendations", json={"customer_id": "private-value"})
        assert rejected.status_code == 422 and "private-value" not in rejected.text
        status = c.get("/monitor")
        assert status.status_code == 200 and status.headers["cache-control"] == "no-store"
        assert len(status.headers["x-request-id"]) == 16
        assert status.json()["requests"]["unauthorized"] >= 7
        assert all(
            x not in status.text for x in (key, "private-value", "/customers/", "customer_id")
        )


def test_file_secret_has_priority(monkeypatch, key, tmp_path):
    file = tmp_path / "secret"
    monkeypatch.setenv("BASKET_TOKEN_FILE", str(file))
    with pytest.raises(main.HTTPException):
        main.require_key()
    file.write_text("x" * 32 + "\n")
    assert main.require_key() == "x" * 32
    file.write_text("short")
    with pytest.raises(main.HTTPException):
        main.require_key()


def test_tamper_detection_before_deserialization(tmp_path, monkeypatch):
    (tmp_path / "predictor.joblib").write_bytes(b"modified")
    monkeypatch.setattr(release, "ART", tmp_path)
    monkeypatch.setattr(
        release, "approved", lambda: {"hashes": {"predictor": release.sha(b"intact")}}
    )
    monkeypatch.setattr(release.joblib, "load", lambda *_: pytest.fail("Read an unverified model"))
    with pytest.raises(release.ReleaseError, match="checksum mismatch"):
        release.trusted_object("predictor")


def test_reference_is_pinned_and_tamper_detected(tmp_path):
    pin = release.read_json(release.PIN)
    # The distribution omits individual cases. It cannot authenticate as the full release.
    with pytest.raises(release.ReleaseError, match="Evidence"):
        release.reference(release.REFERENCE, pin)
    pin = release.read_json(release.ROOT / "configs" / "review.json")
    ref = release.reference(release.REFERENCE, pin)
    assert ref["forecast"]["eligible"] == 3775
    (tmp_path / "selection.json").write_text("{}")
    with pytest.raises(release.ReleaseError, match="Evidence"):
        release.reference(tmp_path, pin)


def test_health_not_ready_on_bad_bundle(key, monkeypatch):
    def invalid():
        raise release.ReleaseError("file details should never reach the client")

    monkeypatch.setattr(main, "load_bundle", invalid)
    with TestClient(main.app) as client:
        assert client.get("/livez").status_code == 200
        bad = client.get("/health")
        assert bad.status_code == 503 and "file details" not in bad.text


def test_launcher_refuses_weak_key_or_redirected_console(monkeypatch, capsys):
    monkeypatch.setenv("BASKET_TOKEN", "weak")
    with pytest.raises(RuntimeError):
        service.key_for_launch()
    monkeypatch.delenv("BASKET_TOKEN")
    monkeypatch.setattr(sys.stdout, "isatty", lambda: False)
    with pytest.raises(RuntimeError):
        service.key_for_launch()
    assert not capsys.readouterr().out


def test_exit_and_failed_readiness_stop_both_services(monkeypatch, key):
    closed = []

    def fake_child(args, **kwargs):
        role = args[-1]
        assert key not in repr(args)
        assert ("BASKET_TOKEN" in kwargs["env"]) == (role == "api")
        return SimpleNamespace(
            stdin=SimpleNamespace(close=lambda: closed.append(role)), wait=lambda timeout: 0
        )

    def probe(proc, url):
        if "8501" in url:
            raise RuntimeError("dashboard failed")

    monkeypatch.setattr(service, "check_ports", lambda: None)
    monkeypatch.setattr(service.subprocess, "Popen", fake_child)
    monkeypatch.setattr(service, "wait_ready", probe)
    with pytest.raises(RuntimeError, match="dashboard failed"):
        with service.services(key):
            pytest.fail("Partial stack declared ready")
    assert closed == ["dashboard", "api"]


def test_completed_experiment_blocks_repeat_writes(monkeypatch, tmp_path):
    import run

    monkeypatch.setattr(run, "ROOT", tmp_path)
    results = tmp_path / "reports" / "experiment_results"
    results.mkdir(parents=True)
    for name in ("test.json", "verification.json"):
        (results / name).write_text("{}")
    monkeypatch.setattr(run.subprocess, "run", lambda *a, **k: pytest.fail("Attempted a rerun"))
    for step in (*run.STEPS, "all"):
        with pytest.raises(SystemExit, match="fresh checkout"):
            run.run(step)


def test_supervisor_resets_transient_failures_then_stops(monkeypatch):
    import requests

    probes = iter([503, 503, 200, 200, 503, 503, 503])
    monkeypatch.setattr(
        requests.Session, "get", lambda *a, **kw: SimpleNamespace(status_code=next(probes))
    )
    monkeypatch.setattr(service.time, "sleep", lambda _: None)
    with pytest.raises(RuntimeError, match="Three consecutive"):
        service.supervise([SimpleNamespace(poll=lambda: None)])
    assert list(probes) == []
    with pytest.raises(RuntimeError, match="service stopped"):
        service.supervise([SimpleNamespace(poll=lambda: 1)])


def test_compose_check_cleanup_on_failure(monkeypatch, key, tmp_path):
    calls = []
    paths = set()
    monkeypatch.setattr(service, "local_docker", lambda: None)
    monkeypatch.setattr(service, "check_ports", lambda: None)

    def record(args, **kwargs):
        env = kwargs["env"]
        assert key not in str(args) and "BASKET_TOKEN" not in env and "BASKET_TOKEN_FILE" not in env
        path = Path(env["BASKET_KEY_PATH"])
        assert path.read_text() == key and not path.is_relative_to(tmp_path)
        if os.name == "posix":
            assert path.stat().st_mode & 0o777 == 0o444
            assert path.parent.stat().st_mode & 0o777 == 0o700
        paths.add(path)
        assert kwargs["cwd"] == tmp_path and kwargs["check"]
        calls.append(args)

    monkeypatch.setattr(service.subprocess, "run", record)
    with pytest.raises(RuntimeError, match="smoke failed"):
        with service.compose_check(tmp_path, key):
            raise RuntimeError("smoke failed")
    assert len(paths) == 1 and not next(iter(paths)).exists()
    assert [args[6] for args in calls] == ["config", "up", "down"]
    assert calls[0][5].startswith("basket-check-") and len({args[5] for args in calls}) == 1


def test_unexpected_failure_redacts_server_details(monkeypatch, key, caplog):
    def broken():
        raise ArithmeticError("confidential-payload")

    monkeypatch.setattr(main, "load_bundle", broken)
    with TestClient(main.app) as client:
        response = client.get("/customers", headers={"Authorization": "Bearer " + key})
        assert response.status_code == 500
        assert "confidential-payload" not in (caplog.text + response.text)
        assert key not in (caplog.text + response.text)
        assert response.headers["cache-control"] == "no-store"


def test_docker_context_must_be_local(monkeypatch):
    for name in ["DOCKER_HOST", "BUILDX_BUILDER", "BUILDKIT_HOST"]:
        monkeypatch.delenv(name, raising=False)

    def probe(args, **kwargs):
        if args[1:3] == ["context", "show"]:
            return "remote"
        if args[1:3] == ["context", "inspect"]:
            return '[{"Endpoints":{"docker":{"Host":"ssh://outside.invalid"}}}]'
        pytest.fail("Contacted a remote daemon")

    monkeypatch.setattr(service.subprocess, "check_output", probe)
    with pytest.raises(RuntimeError, match="local Docker socket"):
        service.local_docker()
    monkeypatch.setenv("DOCKER_HOST", "tcp://outside.invalid")
    with pytest.raises(RuntimeError, match="overrides"):
        service.local_docker()


def test_compose_uses_a_file_secret_for_read_only_api():
    compose = (service.ROOT / "compose.yaml").read_text(encoding="utf8")
    assert "read_only: true" in compose and "BASKET_TOKEN_FILE: /run/secrets/api_key" in compose
    assert 'file: "${BASKET_KEY_PATH:?' in compose and "environment: BASKET_TOKEN" not in compose
