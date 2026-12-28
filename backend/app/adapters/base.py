"""Shared CareerPageAdapter interface, normalized DTOs, and extraction helpers."""

from __future__ import annotations

import hashlib
import html
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

from app.services.url_safety import canonicalize_url

_HTML_TAG_RE = re.compile(r"<[a-zA-Z/][^>]*>")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


def clean_html_text(val: str | None) -> str | None:
    """Decode single/double-escaped HTML entities and convert HTML to clean readable text."""
    if not val:
        return None
    text = str(val)
    # Unescape iteratively to handle double-encoded ATS payloads (e.g. Greenhouse &lt;p&gt;, &amp;nbsp;)
    for _ in range(3):
        unescaped = html.unescape(text)
        if unescaped == text:
            break
        text = unescaped

    if _HTML_TAG_RE.search(text):
        soup = BeautifulSoup(text, "lxml")
        for noisy in soup(["script", "style", "noscript"]):
            noisy.decompose()
        for br in soup.find_all("br"):
            br.replace_with("\n")
        for li in soup.find_all("li"):
            li.insert_before("\n- ")
            li.append("\n")
        for block in soup.find_all(
            ["p", "div", "section", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "tr"]
        ):
            block.insert_before("\n")
            block.append("\n")
        text = html.unescape(soup.get_text())

    text = text.replace("\xa0", " ").replace("\r\n", "\n").replace("\r", "\n")
    lines = [_MULTI_SPACE_RE.sub(" ", line).strip() for line in text.split("\n")]
    cleaned = _MULTI_NEWLINE_RE.sub("\n\n", "\n".join(lines)).strip()
    return cleaned or None


_EXP_RANGE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:-|to|–|—)\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)",
    re.IGNORECASE,
)
_EXP_MIN_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience|exp)?",
    re.IGNORECASE,
)


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value.strip().lower())


def compute_job_fingerprint(
    company_slug: str,
    title: str,
    locations: list[str],
    apply_url: str | None,
) -> str:
    loc_key = ",".join(sorted(normalize_text(loc) for loc in locations if loc))
    url_key = canonicalize_url(apply_url)
    payload = "|".join([normalize_text(company_slug), normalize_text(title), loc_key, url_key])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_content_hash(
    title: str,
    description: str | None,
    locations: list[str],
    work_mode: str,
    apply_url: str | None,
) -> str:
    loc_key = ",".join(sorted(normalize_text(loc) for loc in locations if loc))
    payload = "|".join(
        [
            normalize_text(title),
            normalize_text(description),
            loc_key,
            normalize_text(work_mode),
            canonicalize_url(apply_url),
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_listing_hash(jobs: list["NormalizedJob"]) -> str:
    lines = sorted(
        f"{j.source_job_id or j.fingerprint}|{normalize_text(j.title)}|{','.join(sorted(normalize_text(loc) for loc in j.locations))}"
        for j in jobs
    )
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def detect_work_mode(title: str, locations: list[str], description: str | None) -> str:
    combined = " ".join(
        [title or "", " ".join(locations or []), (description or "")[:1200]]
    ).lower()
    if any(k in combined for k in ("hybrid", "in-office and remote", "flexible hybrid")):
        return "hybrid"
    if any(k in combined for k in ("remote", "work from home", "wfh", "anywhere", "distributed")):
        return "remote"
    if any(k in combined for k in ("on-site", "onsite", "in-office", "in office")):
        return "onsite"
    if locations:
        return "onsite"
    return "unknown"


def extract_experience_bounds(text: str | None) -> tuple[str | None, float | None, float | None]:
    if not text:
        return None, None, None
    m_range = _EXP_RANGE_RE.search(text)
    if m_range:
        low, high = float(m_range.group(1)), float(m_range.group(2))
        return m_range.group(0), min(low, high), max(low, high)
    m_min = _EXP_MIN_RE.search(text)
    if m_min:
        low = float(m_min.group(1))
        return m_min.group(0), low, None
    return None, None, None


_SKILL_PATTERNS: dict[str, tuple[str, ...]] = {
    "Python": ("python", "python3"),
    "FastAPI": ("fastapi", "fast api"),
    "Django": ("django",),
    "Flask": ("flask",),
    "Go": ("golang",),
    "Java": ("java", "spring boot"),
    "TypeScript": ("typescript",),
    "JavaScript": ("javascript", "ecmascript"),
    "Node.js": ("node.js", "nodejs"),
    "React": ("react", "reactjs", "react.js"),
    "Next.js": ("next.js", "nextjs"),
    "C++": ("c++", "cpp"),
    "Rust": ("rust", "rustlang"),
    "CUDA": ("cuda", "tensorrt"),
    "PostgreSQL": ("postgresql", "postgres"),
    "MySQL": ("mysql",),
    "MongoDB": ("mongodb",),
    "Redis": ("redis",),
    "SQL": ("sql", "rdbms"),
    "REST APIs": ("rest api", "rest apis", "restful"),
    "GraphQL": ("graphql",),
    "gRPC": ("grpc", "protobuf"),
    "Docker": ("docker", "containerization"),
    "Kubernetes": ("kubernetes", "k8s"),
    "AWS": ("aws", "amazon web services"),
    "GCP": ("gcp", "google cloud"),
    "Azure": ("azure", "microsoft azure"),
    "Terraform": ("terraform",),
    "Linux": ("linux", "unix"),
    "CI/CD": ("ci/cd", "cicd", "github actions", "gitlab ci", "jenkins"),
    "Microservices": ("microservices", "microservice"),
    "Distributed Systems": ("distributed systems", "distributed architecture"),
    "Kafka": ("kafka", "apache kafka"),
    "Celery": ("celery",),
    "SQLAlchemy": ("sqlalchemy",),
    "LLM Integration": ("llm", "llms", "generative ai", "genai", "openai", "langchain"),
    "RAG": ("rag", "retrieval augmented generation", "vector database"),
    "PyTorch": ("pytorch",),
    "Machine Learning": ("machine learning",),
    "System Design": ("system design", "backend architecture"),
}
_SKILL_REGEX_CACHE: dict[str, re.Pattern[str]] = {}


def extract_skills_from_text(text: str | None) -> list[str]:
    """Deterministically extract canonical technical skills mentioned in a job title/description."""
    if not text:
        return []
    low = text.lower()
    found: list[str] = []
    for label, aliases in _SKILL_PATTERNS.items():
        for alias in aliases:
            pat = _SKILL_REGEX_CACHE.get(alias)
            if pat is None:
                pat = re.compile(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", re.IGNORECASE)
                _SKILL_REGEX_CACHE[alias] = pat
            if pat.search(low):
                found.append(label)
                break
    return found


@dataclass
class FetchResult:
    raw_content: str | dict[str, Any] | list[Any]
    raw_html_hash: str


class EmptyOrBlockedScrapeError(RuntimeError):
    """Raised when an HTML/SPA page returns 200 OK but yields 0 jobs due to SPA shell, block, or unmatched DOM."""

    def __init__(self, message: str, *, reason: str = "empty_extraction") -> None:
        super().__init__(message)
        self.reason = reason


def _clean_location(loc: str) -> str:
    parts = [" ".join(part.split()) for part in loc.split(",")]
    return ", ".join(part for part in parts if part)


@dataclass
class NormalizedJob:
    source_job_id: str | None
    title: str
    description: str | None = None
    locations: list[str] = field(default_factory=list)
    work_mode: str = "unknown"
    employment_type: str | None = None
    experience_text: str | None = None
    experience_min_years: float | None = None
    experience_max_years: float | None = None
    required_skills: list[str] = field(default_factory=list)
    preferred_skills: list[str] = field(default_factory=list)
    job_url: str | None = None
    apply_url: str | None = None
    source_published_at: datetime | None = None
    raw_metadata: dict[str, Any] = field(default_factory=dict)
    fingerprint: str = ""
    content_hash: str = ""

    def finalize(self, company_slug: str) -> "NormalizedJob":
        if self.title:
            self.title = " ".join(self.title.split())
        if self.locations:
            self.locations = [
                cleaned
                for loc in self.locations
                if loc and (cleaned := _clean_location(loc))
            ]
        if not self.work_mode or self.work_mode == "unknown":
            self.work_mode = detect_work_mode(self.title, self.locations, self.description)
        if self.experience_min_years is None and self.description:
            exp_txt, exp_min, exp_max = extract_experience_bounds(self.description)
            self.experience_text = self.experience_text or exp_txt
            self.experience_min_years = exp_min
            self.experience_max_years = exp_max
        if not self.required_skills and (self.description or self.title):
            self.required_skills = extract_skills_from_text(
                f"{self.title}\n{self.description or ''}"
            )
        self.job_url = canonicalize_url(self.job_url) if self.job_url else None
        self.apply_url = (
            canonicalize_url(self.apply_url or self.job_url)
            if (self.apply_url or self.job_url)
            else None
        )
        self.fingerprint = compute_job_fingerprint(
            company_slug, self.title, self.locations, self.apply_url or self.job_url
        )
        self.content_hash = compute_content_hash(
            self.title, self.description, self.locations, self.work_mode, self.apply_url
        )
        return self


class BaseCareerAdapter(ABC):
    """Modular adapter contract implemented per company or source type."""

    source_type: str = "generic_html"

    def __init__(self, source_url: str, config: dict[str, Any] | None = None) -> None:
        self.source_url = source_url
        self.config = config or {}

    @abstractmethod
    async def fetch_jobs(self) -> FetchResult:
        """Fetch raw payload(s) from the career source."""

    @abstractmethod
    def extract_jobs(self, raw_content: Any) -> list[dict[str, Any]]:
        """Extract raw job dictionaries from fetched content."""

    @abstractmethod
    def normalize_job(self, raw_job: dict[str, Any], company_slug: str) -> NormalizedJob:
        """Convert a raw job dict into a NormalizedJob."""

    def get_source_job_id(self, raw_job: dict[str, Any]) -> str | None:
        val = raw_job.get("source_job_id") or raw_job.get("id") or raw_job.get("job_id")
        return str(val).strip() if val is not None and str(val).strip() else None

    async def run(self, company_slug: str) -> tuple[list[NormalizedJob], str]:
        fetched = await self.fetch_jobs()
        raw_jobs = self.extract_jobs(fetched.raw_content)
        normalized = [
            self.normalize_job(item, company_slug).finalize(company_slug) for item in raw_jobs
        ]
        return normalized, fetched.raw_html_hash
