import json
from collections import Counter
from pathlib import Path

data = json.loads(
    Path(r"e:\durgas\durgas_ai\Autojobs\.tmp\companies.json").read_text(
        encoding="utf-8"
    )
)


def has_error(c):
    return any(
        bool(s.get("last_error")) or (s.get("consecutive_failures") or 0) > 0
        for s in c.get("sources") or []
    )


def primary(c):
    return (c.get("sources") or [{}])[0]


active_errs = []
for c in data:
    if has_error(c) and c.get("is_enabled"):
        s = primary(c)
        active_errs.append(
            {
                "name": c["name"],
                "adapter": s.get("source_type"),
                "failures": s.get("consecutive_failures"),
                "last_success": s.get("last_success_at"),
                "url": (s.get("source_url") or "")[:110],
                "error": (s.get("last_error") or "")[:160],
            }
        )
active_errs.sort(key=lambda x: (-(x["failures"] or 0), x["name"]))
print("ACTIVE_ERROR_COUNT", len(active_errs))
for row in active_errs:
    print("---")
    print(row["name"])
    print(
        "adapter=",
        row["adapter"],
        "fail=",
        row["failures"],
        "last_success=",
        row["last_success"],
    )
    print("url=", row["url"])
    print("error=", row["error"])

paused = [c for c in data if has_error(c) and not c.get("is_enabled")]
print("PAUSED_ERROR_COUNT", len(paused))
cls = Counter()
dns = 0
ssl = 0
for c in paused:
    msg = primary(c).get("last_error") or ""
    ml = msg.lower()
    if "403" in ml or "forbidden" in ml:
        k = "403"
    elif "404" in ml or "not found" in ml:
        k = "404"
    elif "429" in ml:
        k = "429"
    elif "timeout" in ml:
        k = "timeout"
    elif "errno -5" in ml or "no address" in ml or "getaddrinfo" in ml:
        k = "dns"
        dns += 1
    elif "ssl" in ml or "certificate" in ml or "tls" in ml:
        k = "ssl"
        ssl += 1
    elif "connect" in ml:
        k = "connect_other"
    else:
        k = "other"
    cls[k] += 1
print("PAUSED_BUCKETS", dict(cls.most_common()))

# never succeeded among paused
never = sum(1 for c in paused if primary(c).get("last_success_at") is None)
print("PAUSED_NEVER_SUCCEEDED", never, "of", len(paused))

# active never succeeded
active_never = sum(1 for r in active_errs if r["last_success"] is None)
print("ACTIVE_NEVER_SUCCEEDED", active_never, "of", len(active_errs))
