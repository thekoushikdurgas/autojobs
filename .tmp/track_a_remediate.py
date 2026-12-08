"""Track A: check-now live failing actives; pause never-succeeded still failing."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

BASE = "https://api.184-196-137-240.sslip.io"
OUT = Path(r"e:\durgas\durgas_ai\Autojobs\.tmp")


class Api:
    def __init__(self) -> None:
        self.cj = CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj)
        )

    def request(self, method: str, path: str, body: dict | None = None) -> object:
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(
            f"{BASE}{path}", data=data, headers=headers, method=method
        )
        with self.opener.open(req, timeout=120) as resp:
            raw = resp.read().decode()
            return json.loads(raw) if raw else None

    def login(self) -> None:
        self.request(
            "POST", "/api/v1/auth/login", {"username": "admin", "password": "admin123"}
        )


def has_live_error(c: dict) -> bool:
    if not c.get("is_enabled"):
        return False
    for s in c.get("sources") or []:
        if not s.get("is_enabled"):
            continue
        if s.get("last_error") or (s.get("consecutive_failures") or 0) > 0:
            return True
    return False


def primary(c: dict) -> dict:
    return (c.get("sources") or [{}])[0]


def main() -> None:
    api = Api()
    api.login()
    companies = api.request("GET", "/api/v1/companies")
    assert isinstance(companies, list)
    live = [c for c in companies if has_live_error(c)]
    live.sort(key=lambda c: c["name"])
    print(f"LIVE_FAILING={len(live)}")

    results: list[dict] = []
    for i, c in enumerate(live):
        cid = c["id"]
        s0 = primary(c)
        before = {
            "id": cid,
            "name": c["name"],
            "error": (s0.get("last_error") or "")[:120],
            "last_success": s0.get("last_success_at"),
            "failures": s0.get("consecutive_failures"),
        }
        print(f"\n[{i+1}/{len(live)}] CHECK-NOW {c['name']} id={cid}")
        try:
            queued = api.request("POST", f"/api/v1/companies/{cid}/check-now")
            print("  queued=", queued)
        except urllib.error.HTTPError as exc:
            print("  check-now FAILED", exc.code, exc.read()[:200])
            results.append({**before, "outcome": "check_now_failed"})
            continue
        # Stagger to avoid hammering rate limits
        time.sleep(8)

    print("\nWaiting 90s for workers...")
    time.sleep(90)

    companies2 = api.request("GET", "/api/v1/companies")
    assert isinstance(companies2, list)
    by_id = {c["id"]: c for c in companies2}

    paused = 0
    recovered = 0
    still_failing = 0
    for c in live:
        cid = c["id"]
        now = by_id.get(cid)
        if not now:
            continue
        s = primary(now)
        err = s.get("last_error")
        fails = s.get("consecutive_failures") or 0
        never = s.get("last_success_at") is None
        live_err = bool(err) or fails > 0
        outcome = "ok"
        if not live_err:
            recovered += 1
            outcome = "recovered"
            print(f"RECOVERED {now['name']}")
        elif never and now.get("is_enabled"):
            # Plan: pause never-succeeded still failing after one retry
            try:
                api.request("PATCH", f"/api/v1/companies/{cid}", {"is_enabled": False})
                paused += 1
                outcome = "paused_never_succeeded"
                print(f"PAUSED never-succeeded {now['name']} err={(err or '')[:80]}")
            except urllib.error.HTTPError as exc:
                outcome = f"pause_failed:{exc.code}"
                still_failing += 1
                print(f"PAUSE FAILED {now['name']}", exc.code)
        else:
            still_failing += 1
            outcome = "still_failing_keep"
            print(
                f"KEEP enabled (had success before) {now['name']} err={(err or '')[:80]}"
            )
        results.append(
            {
                "id": cid,
                "name": now["name"],
                "outcome": outcome,
                "error": (err or "")[:160],
                "last_success": s.get("last_success_at"),
                "failures": fails,
                "enabled": now.get("is_enabled"),
            }
        )
        time.sleep(0.3)

    overview = api.request("GET", "/api/v1/monitoring/overview")
    summary = {
        "recovered": recovered,
        "paused": paused,
        "still_failing": still_failing,
        "overview": overview,
        "results": results,
    }
    OUT.joinpath("track_a_results.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(
        "\nSUMMARY",
        json.dumps(
            {
                k: summary[k]
                for k in ("recovered", "paused", "still_failing", "overview")
            },
            indent=2,
        ),
    )


if __name__ == "__main__":
    main()
