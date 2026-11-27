"""NVIDIA career-page adapter (Workday CXS JSON API + detail enrichment)."""

from __future__ import annotations

from app.adapters.workday import WorkdayCareerAdapter

DEFAULT_NVIDIA_WORKDAY_API = (
    "https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/NVIDIAExternalCareerSite/jobs"
)
DEFAULT_NVIDIA_PORTAL_BASE = "https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite"


class NvidiaCareerAdapter(WorkdayCareerAdapter):
    """Fetches structured job listings and full descriptions from NVIDIA's Workday endpoint."""

    source_type = "nvidia"
    default_api_url = DEFAULT_NVIDIA_WORKDAY_API
    default_portal_base = DEFAULT_NVIDIA_PORTAL_BASE
