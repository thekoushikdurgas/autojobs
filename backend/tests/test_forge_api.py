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
