"""Tests for NVIDIA/Google adapters, single-admin auth, rate limiting, and CSV/JSON import."""

import pytest

from app.adapters.google import GoogleCareerAdapter
from app.adapters.nvidia import NvidiaCareerAdapter


def test_nvidia_adapter_normalization():
    adapter = NvidiaCareerAdapter(
        "https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite"
    )
    raw_payload = {
        "jobPostings": [
            {
                "title": "Software Engineer - Backend",
                "locationsText": "Bengaluru, India",
                "externalPath": "/job/Bengaluru-India/Software-Engineer_JR1981234",
                "bulletFields": ["JR1981234"],
                "postedOn": "Posted Today",
            }
        ]
    }
    raw_jobs = adapter.extract_jobs(raw_payload)
    assert len(raw_jobs) == 1
    norm = adapter.normalize_job(raw_jobs[0], "nvidia").finalize("nvidia")
    assert norm.source_job_id == "JR1981234"
    assert norm.locations == ["Bengaluru, India"]
    assert "JR1981234" in (norm.apply_url or "")


def test_google_adapter_jsonld_normalization():
    adapter = GoogleCareerAdapter("https://www.google.com/about/careers/applications/jobs/results/")
    html = """
    <html><head>
    <script type="application/ld+json">
    {
      "@type": "JobPosting",
      "identifier": {"value": "123456789"},
      "title": "Software Engineer, Cloud",
      "description": "<p>Build distributed systems in Python and Go.</p>",
      "jobLocation": {"address": {"addressLocality": "Hyderabad", "addressCountry": "India"}},
      "url": "https://www.google.com/about/careers/applications/jobs/results/123456789"
    }
    </script>
    </head><body></body></html>
    """
    raw_jobs = adapter.extract_jobs(html)
    assert len(raw_jobs) == 1
    norm = adapter.normalize_job(raw_jobs[0], "google").finalize("google")
    assert norm.source_job_id == "123456789"
    assert norm.locations == ["Hyderabad, India"]
    assert "distributed systems" in (norm.description or "")


@pytest.mark.asyncio
async def test_auth_login_cookie_and_company_csv_import(api_client):
    # Unauthenticated access is rejected
    unauth = await api_client.get("/api/v1/companies")
    assert unauth.status_code == 401

    # Login sets HttpOnly cookie
    login = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert login.status_code == 200
    assert "autojobs_session" in login.cookies

    # CSV import with valid row, duplicate row, and SSRF private-IP invalid row
    csv_body = (
        "name,careers_url,source_type\n"
        "NVIDIA,https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite,nvidia\n"
        "NVIDIA,https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite,nvidia\n"
        "EvilInternal,http://127.0.0.1:8080/admin,generic_html\n"
        "Google,https://www.google.com/about/careers/applications/jobs/results/,google\n"
    )
    resp = await api_client.post(
        "/api/v1/companies/import",
        files={"file": ("companies.csv", csv_body.encode("utf-8"), "text/csv")},
    )
    assert resp.status_code == 200
    report = resp.json()
    assert report["imported_count"] == 2
    assert report["duplicate_count"] == 1
    assert report["invalid_count"] == 1
    assert (
        "127.0.0.1" in report["invalid_rows"][0]["reason"]
        or "non-public" in report["invalid_rows"][0]["reason"].lower()
    )

    # Telegram token is never exposed by config-status
    tg_status = await api_client.get("/api/v1/notifications/config-status")
    assert tg_status.status_code == 200
    tg_data = tg_status.json()
    assert {"telegram_token_configured", "telegram_chat_id_configured"}.issubset(tg_data.keys())
    assert "telegram_bot_token" not in tg_data


@pytest.mark.asyncio
async def test_smartrecruiters_detail_fetch_and_skill_extraction():
    import httpx
    import respx

    from app.adapters.ats import SmartRecruitersAdapter

    adapter = SmartRecruitersAdapter("https://careers.smartrecruiters.com/ServiceNow")
    list_url = "https://api.smartrecruiters.com/v1/companies/ServiceNow/postings?limit=100"
    detail_url = "https://api.smartrecruiters.com/v1/companies/ServiceNow/postings/7440001"
    with respx.mock:
        respx.get(list_url).mock(
            return_value=httpx.Response(
                200,
                json={
                    "content": [
                        {
                            "id": "7440001",
                            "name": "Senior Backend Engineer",
                            "ref": detail_url,
                            "company": {"identifier": "ServiceNow"},
                            "location": {"city": "Hyderabad", "country": "in", "remote": False},
                        }
                    ]
                },
            )
        )
        respx.get(detail_url).mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "7440001",
                    "applyUrl": "https://jobs.smartrecruiters.com/ServiceNow/7440001/apply",
                    "jobAd": {
                        "sections": {
                            "jobDescription": {
                                "text": "<p>Build distributed systems in Python, FastAPI, PostgreSQL, and Kubernetes.</p>"
                            },
                            "qualifications": {
                                "text": "<p>3+ years of experience with AWS and Docker.</p>"
                            },
                        }
                    },
                },
            )
        )
        jobs, _ = await adapter.run("servicenow")

    assert len(jobs) == 1
    job = jobs[0]
    assert "FastAPI" in (job.description or "")
    assert job.experience_min_years == 3.0
    assert {"Python", "FastAPI", "PostgreSQL", "Kubernetes", "AWS", "Docker"}.issubset(
        set(job.required_skills)
    )


def test_generic_html_filters_junk_and_extracts_jsonld_and_url_location():
    from app.adapters.generic import GenericHtmlAdapter

    adapter = GenericHtmlAdapter("https://example.com/careers")

    # 1. CSS fallback filters CTA/nav/department links and extracts location from URL
    html_fallback = """
    <html><body>
      <a href="/careers">Careers</a>
      <a href="/job/1">View Details</a>
      <a href="https://foo.wd1.myworkdayjobs.com/Search?jobFamilyGroup=123">Marketing</a>
      <div class="job-card">
        <a href="/en/job/bengaluru/backend-software-engineer/42/999">Backend Software Engineer</a>
        <span>Build REST APIs with Python and Redis</span>
      </div>
    </body></html>
    """
    raw = adapter.extract_jobs(html_fallback)
    jobs = [adapter.normalize_job(r, "example").finalize("example") for r in raw]
    assert len(jobs) == 1
    assert jobs[0].title == "Backend Software Engineer"
    assert jobs[0].locations == ["Bengaluru"]
    assert {"Python", "Redis", "REST APIs"}.issubset(set(jobs[0].required_skills))

    # 2. JSON-LD JobPosting schema is preferred when present
    html_jsonld = """
    <html><head><script type="application/ld+json">
    {
      "@context": "https://schema.org",
      "@type": "JobPosting",
      "title": "Staff ML Engineer",
      "description": "<p>Work on PyTorch, LLM integration, and RAG pipelines.</p>",
      "jobLocation": {"@type": "Place", "address": {"addressLocality": "Hyderabad", "addressCountry": "India"}},
      "url": "https://example.com/jobs/ml-1"
    }
    </script></head><body><a href="/careers">Careers</a></body></html>
    """
    raw_ld = adapter.extract_jobs(html_jsonld)
    jobs_ld = [adapter.normalize_job(r, "example").finalize("example") for r in raw_ld]
    assert len(jobs_ld) == 1
    assert jobs_ld[0].title == "Staff ML Engineer"
    assert jobs_ld[0].locations == ["Hyderabad, India"]
    assert {"PyTorch", "LLM Integration", "RAG"}.issubset(set(jobs_ld[0].required_skills))


@pytest.mark.asyncio
async def test_eightfold_adapter_search_and_position_details():
    import httpx
    import respx

    from app.adapters.eightfold import EightfoldCareerAdapter

    adapter = EightfoldCareerAdapter(
        "https://paypal.eightfold.ai/careers",
        {"max_pages": 1, "max_detail_fetches": 5, "enrich_details": True},
    )
    search_url = "https://paypal.eightfold.ai/api/pcsx/search?domain=paypal.com&query=&location=&start=0&sort_by=relevance"
    detail_url = "https://paypal.eightfold.ai/api/pcsx/position_details?position_id=274923300117&domain=paypal.com&hl=en"

    with respx.mock:
        respx.get(search_url).mock(
            return_value=httpx.Response(
                200,
                json={
                    "status": 200,
                    "data": {
                        "count": 1,
                        "positions": [
                            {
                                "id": 274923300117,
                                "displayJobId": "R0137123",
                                "name": "Sr Software Engineer",
                                "locations": ["Bengaluru, Karnataka, India"],
                                "standardizedLocations": ["Bengaluru, India"],
                                "positionUrl": "/careers/job/274923300117",
                                "workLocationOption": "hybrid",
                                "postedTs": 1793923200,
                                "department": "Software Engineering",
                            }
                        ],
                    },
                },
            )
        )
        respx.get(detail_url).mock(
            return_value=httpx.Response(
                200,
                json={
                    "status": 200,
                    "data": {
                        "id": 274923300117,
                        "displayJobId": "R0137123",
                        "name": "Sr Software Engineer",
                        "publicUrl": "https://paypal.eightfold.ai/careers/job/274923300117",
                        "jobDescription": "<p>5+ years experience with Python, Java, Kafka, and Microservices.</p>",
                        "workLocationOption": "hybrid",
                        "efcustomTextTimeType": "Full time",
                    },
                },
            )
        )
        jobs, _ = await adapter.run("paypal")

    assert len(jobs) == 1
    job = jobs[0]
    assert job.source_job_id == "R0137123"
    assert job.title == "Sr Software Engineer"
    assert job.locations == ["Bengaluru, India"]
    assert job.work_mode == "hybrid"
    assert job.employment_type == "Full time"
    assert job.experience_min_years == 5.0
    assert {"Python", "Java", "Kafka", "Microservices"}.issubset(set(job.required_skills))
    assert job.job_url == "https://paypal.eightfold.ai/careers/job/274923300117"
