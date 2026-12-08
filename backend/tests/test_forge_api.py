"""API integration tests for /api/v1/forge/* endpoints."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from httpx import AsyncClient

from app.config import settings as env_settings


async def _login(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_forge_auth_required(api_client: AsyncClient):
    resp = await api_client.get("/api/v1/forge/health")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_forge_settings_and_profiles_and_sync_run_lifecycle(
    api_client: AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(env_settings, "FORGE_DATA_DIR", str(tmp_path / "forge_data"))
    await _login(api_client)

    # 1. Health & Settings
    h = await api_client.get("/api/v1/forge/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    s = await api_client.get("/api/v1/forge/settings")
    assert s.status_code == 200
    assert "providers" in s.json()

    up = await api_client.post(
        "/api/v1/forge/settings/providers",
        json={
            "provider": "nvidia",
            "api_key": "nvapi-secret-1234567890",
            "add_model": "meta/llama-3.3-70b-instruct",
            "set_as_default": True,
            "auto_fetch_models": False,
        },
    )
    assert up.status_code == 200
    body = up.json()
    assert body["default_model"] == "meta/llama-3.3-70b-instruct"
    nv = next(p for p in body["providers"] if p["name"] == "nvidia")
    assert nv["has_api_key"] is True
    assert "nvapi-secret-1234567890" not in json.dumps(body)

    # 2. Import Verified Profile + Sync to AutoJobs matcher
    imp = await api_client.post(
        "/api/v1/forge/profiles/import",
        json={
            "candidate_name": "Priya Nair",
            "raw_content": (
                "Priya Nair\npriya@example.com\nSenior Backend Engineer\n"
                "Skills: Python, FastAPI, PostgreSQL, Redis, Docker, Kubernetes\n"
                "- Built high-throughput FastAPI services backed by PostgreSQL serving 25k RPS.\n"
                "- Reduced Redis cache miss rate by 35% across Kubernetes pods.\n"
            ),
            "auto_verify": True,
            "analyze_with_llm": False,
        },
    )
    assert imp.status_code == 200
    prof = imp.json()
    prof_id = prof["id"]
    assert prof["basics"]["name"] == "Priya Nair"

    sync_res = await api_client.post(f"/api/v1/forge/profiles/{prof_id}/sync-to-autojobs")
    assert sync_res.status_code == 200
    assert sync_res.json()["synced"] is True

    # 3. Preview eval (mock mode)
    jd_text = (
        "We are hiring a Senior Backend Engineer with strong Python, FastAPI, PostgreSQL, "
        "Redis, Docker, Kubernetes, and Kafka production experience."
    )
    prev = await api_client.post(
        "/api/v1/forge/runs/preview-eval",
        json={
            "profile_id": prof_id,
            "company": "NVIDIA",
            "title": "Senior Backend Engineer",
            "raw_jd": jd_text,
            "use_mock": True,
        },
    )
    assert prev.status_code == 200
    assert prev.json()["model_used"] == "mock-offline"

    # 4. Synchronous run creation (mock mode)
    created = await api_client.post(
        "/api/v1/forge/runs",
        json={
            "profile_id": prof_id,
            "company": "NVIDIA",
            "title": "Senior Backend Engineer",
            "raw_jd": jd_text,
            "use_mock": True,
        },
    )
    assert created.status_code == 200
    detail = created.json()
    run_id = detail["result"]["run_id"]
    assert detail["review_tex"]
    assert detail["clean_tex"]
    assert len(detail["revisions"]) >= 2

    # 5. List runs + patch status
    runs = await api_client.get("/api/v1/forge/runs", params={"q": "NVIDIA"})
    assert runs.status_code == 200
    assert any(r["run_id"] == run_id for r in runs.json()["runs"])

    patched = await api_client.patch(
        f"/api/v1/forge/runs/{run_id}/status",
        json={"status": "Applied", "notes": "Submitted via portal"},
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "Applied"

    # 6. Structured sync + Raw LaTeX sync + Sandbox rejection + Diff + Rollback
    tailored = detail["result"]["tailored_resume"]
    tailored["summary"] = "Updated backend engineering summary focusing on Python and PostgreSQL."
    s_sync = await api_client.post(
        f"/api/v1/forge/runs/{run_id}/sync-structured",
        json={"tailored_resume": tailored, "commit_message": "update summary"},
    )
    assert s_sync.status_code == 200
    revs_after = s_sync.json()["revisions"]
    assert len(revs_after) == len(detail["revisions"]) + 1

    bad_tex = await api_client.post(
        f"/api/v1/forge/runs/{run_id}/sync-latex",
        json={"review_tex": r"\documentclass{article}\write18{id}"},
    )
    assert bad_tex.status_code == 400

    diff_res = await api_client.get(f"/api/v1/forge/runs/{run_id}/diff")
    assert diff_res.status_code == 200
    assert "diff" in diff_res.json()

    oldest_hash = revs_after[-1]["hash"]
    rb = await api_client.post(
        f"/api/v1/forge/runs/{run_id}/rollback",
        json={"target_rev": oldest_hash},
    )
    assert rb.status_code == 200
    assert len(rb.json()["revisions"]) == len(revs_after) + 1

    # 7. Download .tex and delete run
    tex_resp = await api_client.get(f"/api/v1/forge/runs/{run_id}/tex", params={"mode": "clean"})
    assert tex_resp.status_code == 200
    assert r"\documentclass" in tex_resp.text

    del_resp = await api_client.delete(f"/api/v1/forge/runs/{run_id}")
    assert del_resp.status_code == 200


@pytest.mark.asyncio
async def test_provider_key_auto_fetches_chat_models_and_filters_non_chat(
    api_client: AsyncClient, respx_mock
):
    await _login(api_client)

    respx_mock.get("https://integrate.api.nvidia.com/v1/models").respond(
        200,
        json={
            "object": "list",
            "data": [
                {"id": "moonshotai/kimi-k3.1-pro", "supports_thinking": True},
                {"id": "z-ai/glm-5.3-flash"},
                {"id": "google/gemma-3-12b-it"},
                {"id": "nvidia/embed-qa-4"},
                {"id": "nvidia/nvclip"},
                {"id": "nvidia/llama-3.1-nemotron-safety-guard-8b-v3"},
                {"id": "nvidia/ai-synthetic-video-detector"},
                {"id": "bigcode/starcoder2-15b"},
            ],
        },
    )

    up = await api_client.post(
        "/api/v1/forge/settings/providers",
        json={
            "provider": "nvidia",
            "api_key": "nvapi-autofetch-test-key-9999",
        },
    )
    assert up.status_code == 200
    body = up.json()
    sync = body["model_sync"]
    assert sync["provider"] == "nvidia"
    assert sync["fetched_count"] == 3
    assert sync["added_count"] == 3
    assert sync["warning"] is None

    nv = next(p for p in body["providers"] if p["name"] == "nvidia")
    assert "moonshotai/kimi-k3.1-pro" in nv["models"]
    assert "z-ai/glm-5.3-flash" in nv["models"]
    assert "google/gemma-3-12b-it" in nv["models"]
    # Non-chat models must be excluded
    assert "nvidia/embed-qa-4" not in nv["models"]
    assert "nvidia/nvclip" not in nv["models"]
    assert "nvidia/llama-3.1-nemotron-safety-guard-8b-v3" not in nv["models"]
    assert "bigcode/starcoder2-15b" not in nv["models"]

    # Both /settings and /health (used by Settings, Resume Profile, and New Tailoring dropdowns)
    # must expose the newly fetched models
    h = await api_client.get("/api/v1/forge/health")
    assert h.status_code == 200
    h_body = h.json()
    assert "moonshotai/kimi-k3.1-pro" in h_body["available_models"]
    assert "z-ai/glm-5.3-flash" in h_body["available_models"]
    kimi_meta = next(m for m in h_body["models"] if m["model"] == "moonshotai/kimi-k3.1-pro")
    assert kimi_meta["provider"] == "nvidia"
    assert kimi_meta["has_api_key"] is True

    # Explicit refresh endpoint discovers newly added models on the provider
    respx_mock.get("https://integrate.api.nvidia.com/v1/models").respond(
        200,
        json={
            "data": [{"id": "stepfun-ai/step-5-preview"}, {"id": "nvidia/nemotron-3.5-embed-8b"}]
        },
    )
    ref = await api_client.post("/api/v1/forge/settings/providers/nvidia/refresh-models")
    assert ref.status_code == 200
    ref_body = ref.json()
    assert ref_body["model_sync"]["fetched_count"] == 1
    assert ref_body["model_sync"]["added_count"] == 1
    assert any(m["model"] == "stepfun-ai/step-5-preview" for m in ref_body["models"])


@pytest.mark.asyncio
async def test_llm_response_checking_and_error_handling(api_client: AsyncClient, respx_mock):
    await _login(api_client)

    respx_mock.get("https://integrate.api.nvidia.com/v1/models").respond(
        200,
        json={"data": [{"id": "moonshotai/kimi-k3.1-pro"}]},
    )
    await api_client.post(
        "/api/v1/forge/settings/providers",
        json={"provider": "nvidia", "api_key": "nvapi-llm-check-key-1234"},
    )

    # 1. Fenced JSON inside prose containing braces + reasoning_content
    respx_mock.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        200,
        json={
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "reasoning_content": "Verify schema before responding.",
                        "content": 'Note {internal}: here is the payload:\n```json\n{"ok": true, "status": "ready"}\n```',
                    },
                }
            ]
        },
    )
    t1 = await api_client.post(
        "/api/v1/forge/settings/test-llm",
        json={"model": "moonshotai/kimi-k3.1-pro"},
    )
    assert t1.status_code == 200
    r1 = t1.json()
    assert r1["ok"] is True
    assert r1["parsed"] == {"ok": True, "status": "ready"}
    assert "Verify schema" in r1["thinking_preview"]

    # 2. Non-retryable 401 fails fast in 1 attempt with clear error
    auth_route = respx_mock.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        401, text="Unauthorized invalid key"
    )
    calls_before = auth_route.call_count
    t2 = await api_client.post(
        "/api/v1/forge/settings/test-llm",
        json={"model": "moonshotai/kimi-k3.1-pro"},
    )
    assert t2.status_code == 200
    r2 = t2.json()
    assert r2["ok"] is False
    assert "HTTP 401" in (r2["error"] or "")
    assert auth_route.call_count - calls_before == 1

    # 3. Empty content with finish_reason=length surfaces diagnostic message
    respx_mock.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        200,
        json={
            "choices": [
                {
                    "finish_reason": "length",
                    "message": {
                        "role": "assistant",
                        "content": "",
                        "reasoning_content": "thinking ran out of tokens...",
                    },
                }
            ]
        },
    )
    t3 = await api_client.post(
        "/api/v1/forge/settings/test-llm",
        json={"model": "moonshotai/kimi-k3.1-pro"},
    )
    assert t3.status_code == 200
    r3 = t3.json()
    assert r3["ok"] is False
    assert "finish_reason=length" in (r3["error"] or "")


@pytest.mark.asyncio
async def test_import_pdf_with_ai_injects_schema_and_extracts_all_sections(
    api_client: AsyncClient, respx_mock
):
    await _login(api_client)

    respx_mock.get("https://integrate.api.nvidia.com/v1/models").respond(
        200,
        json={"data": [{"id": "nvidia/nemotron-3.5-bolt-e4b"}]},
    )
    await api_client.post(
        "/api/v1/forge/settings/providers",
        json={"provider": "nvidia", "api_key": "nvapi-pdf-parse-test-1234"},
    )

    captured_payloads: list[dict] = []

    def _handle_chat(request):
        import httpx

        body = json.loads(request.content.decode("utf-8"))
        captured_payloads.append(body)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "basics": {
                                        "name": "Koushik Chandra Saha",
                                        "headline": "Software Engineer | Backend Systems",
                                        "email": "thekoushikdurgas@gmail.com",
                                        "phone": "+91-9933454265",
                                        "location": "Bengaluru, India",
                                        "summary": "Backend and AI engineer.",
                                    },
                                    "work": [
                                        {
                                            "company": "Piamedialabs (Contact360)",
                                            "title": "Senior Software Engineer",
                                            "start_date": "Jan 2026",
                                            "end_date": "Present",
                                            "bullets": [
                                                "Built 24 modular API domains using FastAPI and GraphQL."
                                            ],
                                        }
                                    ],
                                    "projects": [],
                                    "skills": [
                                        {"category": "Languages", "items": ["Python", "Go"]}
                                    ],
                                    "education": [
                                        {
                                            "institution": "NIT Arunachal Pradesh",
                                            "degree": "B.Tech",
                                            "field": "CSE",
                                            "start_date": "Aug 2019",
                                            "end_date": "Jul 2023",
                                            "score": "8.00/10",
                                        }
                                    ],
                                    "certifications": ["Associate Cloud Engineer - Google"],
                                    "awards": ["Silver Award - Codility"],
                                }
                            ),
                        },
                    }
                ]
            },
        )

    respx_mock.post("https://integrate.api.nvidia.com/v1/chat/completions").mock(
        side_effect=_handle_chat
    )

    sample_txt = (
        "Koushik Chandra Saha\n"
        "thekoushikdurgas@gmail.com\n"
        "Extracted Links: https://www.linkedin.com/in/koushikchandrasaha/, https://github.com/thekoushikdurgas\n"
        "Senior Software Engineer at Piamedialabs\n"
    ).encode("utf-8")

    resp = await api_client.post(
        "/api/v1/forge/profiles/import-pdf",
        files={"file": ("Koushik_Chandra_Saha.txt", sample_txt, "text/plain")},
        data={
            "auto_verify": "true",
            "analyze_with_llm": "true",
            "model": "nvidia/nemotron-3.5-bolt-e4b",
        },
    )
    assert resp.status_code == 200
    prof = resp.json()
    assert prof["basics"]["name"] == "Koushik Chandra Saha"
    # Backfilled from Extracted Links even when omitted by LLM
    assert "linkedin.com/in/koushikchandrasaha" in prof["basics"]["linkedin"]
    assert "github.com/thekoushikdurgas" in prof["basics"]["github"]
    assert len(prof["work"]) == 1
    assert prof["work"][0]["company"] == "Piamedialabs (Contact360)"
    assert prof["education"][0]["score"] == "8.00/10"
    assert prof["certifications"] == ["Associate Cloud Engineer - Google"]
    assert prof["awards"] == ["Silver Award - Codility"]
    # Confirm JSON schema was injected into system prompt for structured_output='none'
    assert captured_payloads
    sys_msg = captured_payloads[0]["messages"][0]["content"]
    assert '"certifications"' in sys_msg and '"work"' in sys_msg


@pytest.mark.asyncio
async def test_run_detail_surfaces_compile_error_and_failed_reason():
    """Failed runs must include error_message in 409 detail, and completed runs must surface stored compile_error."""
    from types import SimpleNamespace

    from fastapi import HTTPException

    from app.api.forge import _build_run_detail_payload

    failed_row = SimpleNamespace(
        id="run-failed-1",
        result_json=None,
        run_status="failed",
        error_message="[Errno 13] Permission denied: 'data/forge/runs'",
    )
    with pytest.raises(HTTPException) as exc_info:
        _build_run_detail_payload(failed_row)  # type: ignore[arg-type]
    assert exc_info.value.status_code == 409
    assert "Permission denied" in str(exc_info.value.detail)

    completed_row = SimpleNamespace(
        id="run-completed-1",
        result_json={"run_id": "run-completed-1"},
        run_status="completed",
        application_status="Saved",
        notes="",
        updated_at=None,
        job_posting_id=None,
        compile_error="LaTeX compile failed (pdflatex): File `ulem.sty' not found.",
    )
    payload = _build_run_detail_payload(completed_row)  # type: ignore[arg-type]
    assert "ulem.sty" in payload["compile_error"]
