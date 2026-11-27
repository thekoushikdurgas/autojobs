"""Registry mapping company_source.source_type to its adapter class."""

from __future__ import annotations

from typing import Any

from app.adapters.ats import (
    AshbyAdapter,
    GreenhouseAdapter,
    LeverAdapter,
    SmartRecruitersAdapter,
)
from app.adapters.base import BaseCareerAdapter
from app.adapters.eightfold import EightfoldCareerAdapter
from app.adapters.generic import GenericHtmlAdapter, GenericJsonAdapter
from app.adapters.google import GoogleCareerAdapter
from app.adapters.nvidia import NvidiaCareerAdapter
from app.adapters.playwright_adapter import PlaywrightHtmlAdapter
from app.adapters.workday import WorkdayCareerAdapter

ADAPTER_REGISTRY: dict[str, type[BaseCareerAdapter]] = {
    "nvidia": NvidiaCareerAdapter,
    "google": GoogleCareerAdapter,
    "workday": WorkdayCareerAdapter,
    "eightfold": EightfoldCareerAdapter,
    "greenhouse": GreenhouseAdapter,
    "lever": LeverAdapter,
    "ashby": AshbyAdapter,
    "smartrecruiters": SmartRecruitersAdapter,
    "generic_json": GenericJsonAdapter,
    "generic_html": GenericHtmlAdapter,
    "playwright": PlaywrightHtmlAdapter,
}


def get_adapter(
    source_type: str, source_url: str, config: dict[str, Any] | None = None
) -> BaseCareerAdapter:
    key = (source_type or "generic_html").strip().lower()
    adapter_cls = ADAPTER_REGISTRY.get(key)
    if adapter_cls is None:
        raise ValueError(f"Unsupported adapter source_type: {source_type!r}")
    return adapter_cls(source_url=source_url, config=config)
