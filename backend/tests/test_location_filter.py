"""Unit tests for independent location filtering (PRD FR-05)."""

from app.services.location_filter_service import evaluate_location


def test_india_city_is_eligible():
    status, reason = evaluate_location(
        locations=["Bengaluru, India"], work_mode="onsite", title="Software Engineer"
    )
    assert status == "eligible"
    assert "india" in reason.lower() or "bengaluru" in reason.lower()


def test_worldwide_remote_is_eligible():
    status, _ = evaluate_location(
        locations=["Remote - Worldwide"], work_mode="remote", title="Backend Engineer"
    )
    assert status == "eligible"


def test_unrestricted_remote_is_eligible():
    status, _ = evaluate_location(
        locations=["Remote"], work_mode="remote", title="Python Developer"
    )
    assert status == "eligible"


def test_us_only_remote_is_ineligible():
    status, reason = evaluate_location(
        locations=["Remote - United States"], work_mode="remote", title="Backend Engineer"
    )
    assert status == "ineligible"
    assert "non-india" in reason.lower()


def test_non_india_onsite_is_ineligible():
    status, _ = evaluate_location(
        locations=["Santa Clara, California, USA"], work_mode="onsite", title="Software Engineer"
    )
    assert status == "ineligible"


def test_unknown_location_defaults_to_needs_review():
    status, _ = evaluate_location(locations=[], work_mode="unknown", title="Software Engineer")
    assert status == "needs_review"


def test_unknown_location_respects_policy_override():
    status, _ = evaluate_location(
        locations=[],
        work_mode="unknown",
        policy={"unknown_location_policy": "ineligible"},
    )
    assert status == "ineligible"


def test_long_location_reason_is_capped_to_255_chars():
    many_locations = [
        "Belgium; Croatia; Finland; Ireland; Israel; Norway; Portugal; "
        "Remote - Denmark; Remote - France; Remote - Germany; Remote - Italy; "
        "Remote - Netherlands; Remote - Spain; Remote - Sweden; Remote - United Kingdom; "
        "Saudi Arabia; Serbia; Sweden; Switzerland"
    ]
    status, reason = evaluate_location(
        locations=many_locations,
        work_mode="remote",
        title="Backend Engineer",
    )
    assert status == "ineligible"
    assert len(reason) <= 255
    assert reason.endswith("...")

