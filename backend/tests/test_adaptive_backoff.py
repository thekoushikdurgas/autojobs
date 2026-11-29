"""Tests for per-company adaptive scrape interval backoff and auto-pause policy."""

from __future__ import annotations

from app.adapters.workday import _derive_workday_urls
from app.schemas import CompanySourceResponse
from app.services.maintenance_service import (
    MAX_EFFECTIVE_INTERVAL_SEC,
    compute_effective_interval_seconds,
    get_source_base_interval_seconds,
    reset_adaptive_backoff,
    should_auto_pause_source,
    update_adaptive_backoff,
)


def test_adaptive_backoff_doubles_every_5_unproductive_runs_and_resets_on_jobs():
    base = 300
    cfg: dict = {}

    # Runs 1..4 with 0 jobs -> stays at 1x (300s)
    for i in range(1, 5):
        cfg = update_adaptive_backoff(cfg, jobs_discovered=0, failed=False, base_interval_sec=base)
        assert cfg["_adaptive_backoff"]["unproductive_streak"] == i
        assert cfg["_adaptive_backoff"]["multiplier"] == 1
        assert compute_effective_interval_seconds(base, cfg) == 300

    # Run 5 (e.g. failed / 429) -> doubles to 2x (600s)
    cfg = update_adaptive_backoff(
        cfg, jobs_discovered=0, failed=True, rate_limited=True, base_interval_sec=base
    )
    assert cfg["_adaptive_backoff"]["unproductive_streak"] == 5
    assert cfg["_adaptive_backoff"]["multiplier"] == 2
    assert cfg["_adaptive_backoff"]["reason"] == "rate_limited_429"
    assert compute_effective_interval_seconds(base, cfg) == 600

    # Runs 6..10 -> doubles again at 10 to 4x (1200s)
    for _ in range(5):
        cfg = update_adaptive_backoff(cfg, jobs_discovered=0, failed=False, base_interval_sec=base)
    assert cfg["_adaptive_backoff"]["unproductive_streak"] == 10
    assert cfg["_adaptive_backoff"]["multiplier"] == 4
    assert compute_effective_interval_seconds(base, cfg) == 1200

    # Runs 11..15 -> doubles again at 15 to 8x (2400s)
    for _ in range(5):
        cfg = update_adaptive_backoff(cfg, jobs_discovered=0, failed=True, base_interval_sec=base)
    assert cfg["_adaptive_backoff"]["unproductive_streak"] == 15
    assert cfg["_adaptive_backoff"]["multiplier"] == 8
    assert compute_effective_interval_seconds(base, cfg) == 2400

    # Extremely long streak is capped at MAX_EFFECTIVE_INTERVAL_SEC (24h)
    for _ in range(50):
        cfg = update_adaptive_backoff(cfg, jobs_discovered=0, failed=False, base_interval_sec=3600)
    assert compute_effective_interval_seconds(3600, cfg) <= MAX_EFFECTIVE_INTERVAL_SEC

    # The moment ANY jobs are discovered (> 0), interval immediately resets to init state (1x)
    cfg = update_adaptive_backoff(cfg, jobs_discovered=3, failed=False, base_interval_sec=base)
    assert cfg["_adaptive_backoff"]["unproductive_streak"] == 0
    assert cfg["_adaptive_backoff"]["multiplier"] == 1
    assert cfg["_adaptive_backoff"]["reason"] == "reset_jobs_found"
    assert compute_effective_interval_seconds(base, cfg) == base


def test_unverified_generic_html_timeouts_auto_pause_immediately():
    pause, reason = should_auto_pause_source(
        "ReadTimeout: ",
        1,
        source_type="generic_html",
        never_succeeded=True,
    )
    assert pause is True
    assert reason == "unverified_generic_html_error"

    # Structured ATS transient error on attempt #1 should NOT immediately auto-pause
    pause_wd, _ = should_auto_pause_source(
        "ReadTimeout: ",
        1,
        source_type="workday",
        never_succeeded=False,
    )
    assert pause_wd is False

    # HTTP 429 rate-limit on structured ATS should NEVER permanently auto-pause; let adaptive backoff slow it down
    pause_429, _ = should_auto_pause_source(
        "HTTPStatusError: Client error '429 Too Many Requests'",
        5,
        source_type="workday",
        never_succeeded=False,
    )
    assert pause_429 is False

    # Hard DNS Errno -5, 400 Bad Request, 422 Unprocessable Entity, and 307 redirect auto-pause immediately
    for hard_err in (
        "ConnectError: [Errno -5] No address associated with hostname",
        "HTTPStatusError: Client error '400 Bad Request'",
        "HTTPStatusError: Client error '422 Unprocessable Entity'",
        "HTTPStatusError: Client error '307 Temporary Redirect'",
    ):
        paused, why = should_auto_pause_source(
            hard_err,
            1,
            source_type="generic_html",
            never_succeeded=True,
        )
        assert paused is True
        assert why == "hard_error"

    # Unverified generic_html stuck on WAF 429 auto-pauses after threshold
    pause_waf, waf_reason = should_auto_pause_source(
        "TransientHTTPError: HTTP 429 from https://example.com/careers",
        3,
        source_type="generic_html",
        never_succeeded=True,
    )
    assert pause_waf is True
    assert waf_reason == "unverified_generic_html_waf_429"


def test_individual_company_poll_interval_override_and_reset():
    # Company A has its own individual 180s interval, overriding a 60s global default
    cfg: dict = {"poll_interval_seconds": 180}
    assert get_source_base_interval_seconds(cfg, global_default_sec=60) == 180
    assert compute_effective_interval_seconds(60, cfg) == 180

    # After 5 unproductive runs, doubles from its OWN 180s base -> 360s (not 120s)
    for _ in range(5):
        cfg = update_adaptive_backoff(cfg, jobs_discovered=0, failed=False, base_interval_sec=60)
    assert cfg["_adaptive_backoff"]["base_interval_seconds"] == 180
    assert cfg["_adaptive_backoff"]["multiplier"] == 2
    assert cfg["_adaptive_backoff"]["effective_interval_seconds"] == 360
    assert compute_effective_interval_seconds(60, cfg) == 360

    # Jobs found -> resets back to its OWN 180s base interval
    cfg = update_adaptive_backoff(cfg, jobs_discovered=5, failed=False, base_interval_sec=60)
    assert cfg["_adaptive_backoff"]["multiplier"] == 1
    assert cfg["_adaptive_backoff"]["effective_interval_seconds"] == 180
    assert compute_effective_interval_seconds(60, cfg) == 180

    # Manual reset restores 1x of individual base interval
    cfg = reset_adaptive_backoff(cfg, base_interval_sec=60, reason="reset_reenabled")
    assert cfg["_adaptive_backoff"]["multiplier"] == 1
    assert cfg["_adaptive_backoff"]["unproductive_streak"] == 0
    assert cfg["_adaptive_backoff"]["effective_interval_seconds"] == 180

    # CompanySourceResponse exposes computed individual interval telemetry + next_run_at
    from datetime import datetime, timezone

    attempt_dt = datetime(2026, 11, 28, 10, 0, 0, tzinfo=timezone.utc)
    resp = CompanySourceResponse(
        id=1,
        company_id=1,
        source_type="workday",
        source_url="https://example.wd5.myworkdayjobs.com/External",
        config_json=cfg,
        is_enabled=True,
        last_attempt_at=attempt_dt,
        consecutive_failures=0,
    )
    assert resp.poll_interval_seconds == 180
    assert resp.base_interval_seconds == 180
    assert resp.effective_interval_seconds == 180
    assert resp.backoff_multiplier == 1
    assert resp.unproductive_streak == 0
    assert resp.next_run_at == datetime(2026, 11, 28, 10, 3, 0, tzinfo=timezone.utc)

    # Paused source has next_run_at = None
    paused_resp = CompanySourceResponse(
        id=2,
        company_id=1,
        source_type="workday",
        source_url="https://example.wd5.myworkdayjobs.com/External",
        config_json=cfg,
        is_enabled=False,
        last_attempt_at=attempt_dt,
        consecutive_failures=0,
    )
    assert paused_resp.next_run_at is None


def test_workday_myworkdaysite_recruiting_url_derivation():
    jobs_api, detail_base, _ = _derive_workday_urls(
        "https://wd1.myworkdaysite.com/recruiting/wf/WellsFargoJobs", {}
    )
    assert jobs_api == "https://wd1.myworkdaysite.com/wday/cxs/wf/WellsFargoJobs/jobs"
    assert detail_base == "https://wd1.myworkdaysite.com/wday/cxs/wf/WellsFargoJobs"
