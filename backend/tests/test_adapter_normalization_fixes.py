from app.adapters.base import NormalizedJob
from app.adapters.generic import GenericHtmlAdapter


def test_finalize_strips_empty_location_segments():
    job = NormalizedJob(
        source_job_id="1",
        title="Software Engineer",
        locations=[
            "BENGALURU, , INDIA",
            "PUNE, , INDIA",
            ", HYDERABAD, INDIA,",
            " , , ",
        ],
    ).finalize("acme")

    assert job.locations == [
        "BENGALURU, INDIA",
        "PUNE, INDIA",
        "HYDERABAD, INDIA",
    ]


def test_finalize_collapses_multiline_and_excess_title_whitespace():
    job = NormalizedJob(
        source_job_id="2",
        title="  Senior   Backend\n\tEngineer \r\n (Platform)  ",
        locations=["Remote"],
    ).finalize("acme")

    assert job.title == "Senior Backend Engineer (Platform)"


def test_generic_html_filters_noisy_junk_titles():
    html = """
    <html>
      <body>
        <a href="/jobs/get-details">Get Details</a>
        <a href="/jobs/advt">Advt.</a>
        <a href="/jobs/advt-short">Advt</a>
        <a href="/jobs/tenneco-way">The Tenneco Way</a>
        <a href="/jobs/get-details-ws"> Get\n  Details </a>
        <a href="/jobs/senior-backend-engineer">Senior Backend Engineer</a>
      </body>
    </html>
    """
    adapter = GenericHtmlAdapter(source_url="https://example.com/careers")
    extracted = adapter.extract_jobs(html)

    assert [item["title"] for item in extracted] == ["Senior Backend Engineer"]
