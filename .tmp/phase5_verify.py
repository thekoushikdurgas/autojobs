import json
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

BASE = "https://api.184-196-137-240.sslip.io"
OUT = Path(r"e:\durgas\durgas_ai\Autojobs\.tmp")


def main() -> None:
    cj = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

    def req(method: str, path: str, body: dict | None = None):
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        r = urllib.request.Request(
            f"{BASE}{path}", data=data, headers=headers, method=method
        )
        with opener.open(r, timeout=120) as resp:
            return json.loads(resp.read().decode())

    req("POST", "/api/v1/auth/login", {"username": "admin", "password": "admin123"})
    overview = req("GET", "/api/v1/monitoring/overview")
    companies = req("GET", "/api/v1/companies")

    def sticky_error(c):
        return any(
            bool(s.get("last_error")) or (s.get("consecutive_failures") or 0) > 0
            for s in c.get("sources") or []
        )

    def live_error(c):
        if not c.get("is_enabled"):
            return False
        return any(
            s.get("is_enabled")
            and (bool(s.get("last_error")) or (s.get("consecutive_failures") or 0) > 0)
            for s in c.get("sources") or []
        )

    total = len(companies)
    active = sum(1 for c in companies if c.get("is_enabled"))
    paused = total - active
    sticky = sum(1 for c in companies if sticky_error(c))
    live = sum(1 for c in companies if live_error(c))
    remapped = [
        c["name"]
        for c in companies
        if (c.get("sources") or [{}])[0].get("source_type")
        not in (None, "generic_html")
        and sticky_error(c) is False
        and c.get("notes")
        and (
            "remediate" in (c.get("notes") or "").lower()
            or "ats" in (c.get("notes") or "").lower()
            or "workday" in ((c.get("sources") or [{}])[0].get("source_type") or "")
        )
    ]

    live_rows = []
    for c in companies:
        if not live_error(c):
            continue
        s = (c.get("sources") or [{}])[0]
        live_rows.append(
            {
                "name": c["name"],
                "adapter": s.get("source_type"),
                "error": (s.get("last_error") or "")[:100],
                "last_success": s.get("last_success_at"),
            }
        )

    summary = {
        "before_audit": {"errors_sticky": 439, "failing_sources": 22, "active": 606},
        "after": {
            "total": total,
            "active": active,
            "paused": paused,
            "errors_sticky_old_metric": sticky,
            "errors_live_new_metric": live,
            "failing_sources_overview": overview.get("failing_sources"),
            "worker_heartbeat": overview.get("worker_heartbeat"),
        },
        "live_failing_companies": live_rows,
    }
    OUT.joinpath("phase5_verify.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    assert (
        live == overview.get("failing_sources")
    ), f"live metric {live} != overview failing_sources {overview.get('failing_sources')}"
    assert overview.get("worker_heartbeat", {}).get("alive") is True
    print("VERIFY_OK live_errors==failing_sources and monitor worker alive")


if __name__ == "__main__":
    main()
