"""Exercise only the local release, using the independent saved rankings as oracle."""

import json
from concurrent.futures import ThreadPoolExecutor
from time import monotonic

import requests

from .release import approved, observed, require, trusted_object
from .service import API, UI


def check(key):
    start = monotonic()
    saved = trusted_object("predictions")
    truth = observed()
    spec = approved()["spec"]
    with requests.Session() as client:
        client.trust_env = False

        def request(path, body=None, expected=200):
            r = client.request(
                "POST" if body is not None else "GET",
                API + path,
                json=body,
                timeout=(3, 25),
                allow_redirects=False,
            )
            require(r.status_code == expected, f"HTTP {r.status_code}, expected {expected}")
            return r.json()

        require(
            client.get(UI + "/_stcore/health", timeout=8, allow_redirects=False).status_code == 200,
            "Dashboard process unavailable",
        )
        request("/customers", expected=401)
        require(request("/health")["version"] == approved()["manifest"][:12], "Wrong API selection")
        client.headers.update({"Authorization": f"Bearer {key}"})
        require(request("/models/metrics") == approved()["metrics"], "Metrics differ")
        request("/recommendations", {"customer_id": 0}, 422)
        users = request("/customers")["customers"]
        require(users == trusted_object("predictor")["snapshot"].customers, "Customer IDs differ")
        sampled = set()
        for j, user in enumerate(users):
            data = request("/recommendations", {"customer_id": user})
            require(
                data["customer_id"] == user and data["method"] == spec["selected"], "Wrong response"
            )
            picks = [i["code"] for i in data["items"]]
            require(picks == saved[spec["selected"]][j], "Ordered predictions changed")
            returned = user in truth
            if returned not in sampled:
                sampled.add(returned)
                baseline = request("/recommendations", {"customer_id": user, "policy": "baseline"})
                require(
                    [i["code"] for i in baseline["items"]] == saved[spec["best_rule"]][j],
                    "Baseline differs",
                )
                evaluation = request(f"/evaluation/{user}")
                require(evaluation["returned"] == returned, "Return status differs")
                if returned:
                    require(evaluation["items"] == list(truth[user][1]), "Outcome differs")
                else:
                    require(evaluation["metrics"] is None, "Non-return incorrectly scored")

        def concurrent(j):
            with requests.Session() as worker:
                worker.trust_env = False
                r = worker.post(
                    API + "/recommendations",
                    json={"customer_id": users[j]},
                    headers={"Authorization": f"Bearer {key}"},
                    timeout=(3, 20),
                    allow_redirects=False,
                )
                require(
                    r.status_code == 200
                    and [i["code"] for i in r.json()["items"]] == saved[spec["selected"]][j],
                    "Parallel response mismatch",
                )

        n = min(len(users), 32)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(concurrent, range(n)))
        require(len(sampled) == 2, "Expected both observed and absent returns")
        status = request("/monitor")
        require(status["prediction_p95_ms"] is not None, "No latency sample")
        print(
            json.dumps(
                dict(
                    http_rankings=len(users),
                    parallel_checks=n,
                    workers=4,
                    sample_types=len(sampled),
                    seconds=round(monotonic() - start, 2),
                    monitor=status,
                )
            ),
            flush=True,
        )
