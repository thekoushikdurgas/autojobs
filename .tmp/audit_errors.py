import json
import re
from collections import Counter, defaultdict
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
    srcs = c.get("sources") or []
    return srcs[0] if srcs else {}


total = len(data)
active = sum(1 for c in data if c.get("is_enabled"))
paused = total - active
errors = [c for c in data if has_error(c)]
print(f"TOTAL={total} ACTIVE={active} PAUSED={paused} ERRORS={len(errors)}")

fs = 0
for c in data:
    if not c.get("is_enabled"):
        continue
    for s in c.get("sources") or []:
        if s.get("is_enabled") and (s.get("consecutive_failures") or 0) > 0:
            fs += 1
print(f"FAILING_SOURCES_METRIC={fs}")

err_active = sum(1 for c in errors if c.get("is_enabled"))
err_paused = len(errors) - err_active
print(f"ERROR_ACTIVE={err_active} ERROR_PAUSED={err_paused}")

adapter = Counter()
adapter_active = Counter()
for c in errors:
    s = primary(c)
    st = s.get("source_type") or "none"
    adapter[st] += 1
    if c.get("is_enabled"):
        adapter_active[st] += 1
print("ADAPTER_ERRORS=", dict(adapter.most_common()))
print("ADAPTER_ERRORS_ACTIVE=", dict(adapter_active.most_common()))


def classify(msg):
    if not msg:
        return "no_message_but_failures>0"
    m = msg.lower()
    if "429" in m or "too many requests" in m:
        return "HTTP_429_rate_limit"
    if "403" in m or "forbidden" in m:
        return "HTTP_403_forbidden"
    if "401" in m or "unauthorized" in m:
        return "HTTP_401"
    if "404" in m or "not found" in m:
        return "HTTP_404"
    if "422" in m or "unprocessable" in m:
        return "HTTP_422"
    if "400" in m or "bad request" in m:
        return "HTTP_400"
    if "406" in m or "not acceptable" in m:
        return "HTTP_406"
    if "410" in m or "gone" in m:
        return "HTTP_410"
    if re.search(r"\b(500|502|503|504)\b", m):
        return "HTTP_5xx"
    if "522" in m or "526" in m:
        return "cloudflare_origin_down"
    if "readtimeout" in m or ("timeout" in m and "connecttimeout" not in m):
        return "timeout"
    if (
        "connecttimeout" in m
        or "connecterror" in m
        or "all connection attempts failed" in m
    ):
        return "connect_error"
    if "remoteprotocolerror" in m or "server disconn" in m:
        return "remote_disconnect"
    if "readerror" in m:
        return "read_error"
    if "ssl" in m or "certificate" in m or "tls" in m:
        return "ssl_tls"
    if (
        "getaddrinfo" in m
        or "name or service not known" in m
        or "errno -5" in m
        or "nodename" in m
    ):
        return "dns_failure"
    if "toomanyredirects" in m or "too many redirects" in m:
        return "redirect_loop"
    if "unsafeurl" in m:
        return "unsafe_url"
    if "cloudflare" in m or "just a moment" in m or "attention required" in m:
        return "waf_cloudflare_challenge"
    return "other"


err_class = Counter()
err_class_active = Counter()
never_succeeded = 0
never_succeeded_429 = 0
samples = defaultdict(list)

for c in errors:
    s = primary(c)
    msg = s.get("last_error")
    cls = classify(msg)
    err_class[cls] += 1
    if c.get("is_enabled"):
        err_class_active[cls] += 1
    if not s.get("last_success_at"):
        never_succeeded += 1
        if cls == "HTTP_429_rate_limit":
            never_succeeded_429 += 1
    if len(samples[cls]) < 8:
        samples[cls].append(
            {
                "name": c.get("name"),
                "adapter": s.get("source_type"),
                "enabled": c.get("is_enabled"),
                "failures": s.get("consecutive_failures"),
                "last_success": s.get("last_success_at"),
                "url": (s.get("source_url") or "")[:140],
                "error": (msg or "")[:180],
            }
        )

print("ERROR_CLASS_ALL=", dict(err_class.most_common()))
print("ERROR_CLASS_ACTIVE=", dict(err_class_active.most_common()))
print(f"NEVER_SUCCEEDED={never_succeeded} NEVER_SUCCEEDED_429={never_succeeded_429}")

streak = Counter()
for c in errors:
    f = primary(c).get("consecutive_failures") or 0
    if f <= 0:
        bucket = "0"
    elif f == 1:
        bucket = "1"
    elif f <= 3:
        bucket = "2-3"
    elif f <= 10:
        bucket = "4-10"
    elif f <= 50:
        bucket = "11-50"
    else:
        bucket = "51+"
    streak[bucket] += 1
print("STREAK=", dict(streak))

cross = Counter()
for c in errors:
    s = primary(c)
    cross[f"{s.get('source_type')}|{classify(s.get('last_error'))}"] += 1
print("TOP_CROSS=")
for k, v in cross.most_common(25):
    print(f"  {v:4d}  {k}")

hosts_429 = Counter()
for c in errors:
    s = primary(c)
    if classify(s.get("last_error")) != "HTTP_429_rate_limit":
        continue
    url = s.get("source_url") or ""
    m = re.search(r"https?://([^/]+)", url)
    hosts_429[m.group(1).lower() if m else "unknown"] += 1
print("TOP_429_HOSTS=")
for h, v in hosts_429.most_common(20):
    print(f"  {v:4d}  {h}")

ats_hint = Counter()
for c in errors:
    s = primary(c)
    if s.get("source_type") != "generic_html":
        continue
    url = (s.get("source_url") or "").lower()
    if "myworkdayjobs" in url or "/wday/" in url:
        ats_hint["looks_workday"] += 1
    elif "greenhouse" in url:
        ats_hint["looks_greenhouse"] += 1
    elif "lever.co" in url:
        ats_hint["looks_lever"] += 1
    elif "ashbyhq" in url:
        ats_hint["looks_ashby"] += 1
    elif "icims" in url:
        ats_hint["looks_icims"] += 1
    elif "successfactors" in url or "taleo" in url:
        ats_hint["looks_oracle_sf_taleo"] += 1
    else:
        ats_hint["plain_generic"] += 1
print("GENERIC_HTML_ATS_HINTS=", dict(ats_hint))

# Active errors that should likely auto-pause but didn't
should_pauseish = Counter()
for c in errors:
    if not c.get("is_enabled"):
        continue
    s = primary(c)
    cls = classify(s.get("last_error"))
    fails = s.get("consecutive_failures") or 0
    never = s.get("last_success_at") is None
    if cls in {
        "HTTP_403_forbidden",
        "HTTP_404",
        "HTTP_400",
        "HTTP_422",
        "dns_failure",
        "ssl_tls",
        "redirect_loop",
    }:
        should_pauseish["hard_error_still_active"] += 1
    elif (
        cls == "HTTP_429_rate_limit"
        and never
        and fails >= 3
        and s.get("source_type") == "generic_html"
    ):
        should_pauseish["unverified_generic_429_still_active"] += 1
    elif (
        never
        and cls
        in {"timeout", "connect_error", "remote_disconnect", "read_error", "HTTP_5xx"}
        and s.get("source_type") == "generic_html"
    ):
        should_pauseish["unverified_generic_transient_still_active"] += 1
    elif fails >= 3:
        should_pauseish["transient_threshold_still_active"] += 1
print("AUTO_PAUSE_GAPS=", dict(should_pauseish))

Path(r"e:\durgas\durgas_ai\Autojobs\.tmp\error_samples.json").write_text(
    json.dumps({k: samples[k] for k, _ in err_class.most_common()}, indent=2),
    encoding="utf-8",
)
print("WROTE_SAMPLES")
