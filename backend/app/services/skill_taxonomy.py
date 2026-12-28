"""Unified skill taxonomy shared by AutoJobs matching_service and ResumeForge matcher."""

from __future__ import annotations

# Canonical skill -> accepted aliases/synonyms
SKILL_SYNONYMS: dict[str, set[str]] = {
    "python": {"python", "python3", "py"},
    "fastapi": {"fastapi", "fast api"},
    "django": {"django"},
    "flask": {"flask"},
    "go": {"go", "golang", "go/gin", "gin"},
    "java": {"java", "jvm", "spring boot", "spring"},
    "typescript": {"typescript", "ts"},
    "javascript": {"javascript", "js", "ecmascript"},
    "node.js": {"node.js", "nodejs", "node", "express.js", "expressjs"},
    "react": {"react", "reactjs", "react.js"},
    "next.js": {"next.js", "nextjs"},
    "html5": {"html", "html5"},
    "css3": {"css", "css3", "scss", "sass", "tailwind", "tailwindcss"},
    "c++": {"c++", "cpp"},
    "c": {"c language", "embedded c"},
    "rust": {"rust", "rustlang"},
    "cuda": {"cuda", "tensorrt", "gpu programming"},
    "postgresql": {"postgresql", "postgres", "psql"},
    "mysql": {"mysql"},
    "mongodb": {"mongodb", "mongo"},
    "sqlite": {"sqlite", "sqlite3"},
    "opensearch": {"opensearch", "elasticsearch"},
    "supabase": {"supabase"},
    "firebase": {"firebase"},
    "dynamodb": {"dynamodb"},
    "snowflake": {"snowflake"},
    "redis": {"redis"},
    "sql": {"sql", "rdbms"},
    "rest apis": {"rest", "rest api", "rest apis", "restful", "http apis", "api design"},
    "graphql": {"graphql", "apollo"},
    "grpc": {"grpc", "protobuf"},
    "docker": {"docker", "containers", "containerization"},
    "kubernetes": {"kubernetes", "k8s"},
    "aws": {"aws", "amazon web services", "amazon s3", "aws lambda", "ec2", "s3", "eks", "lambda"},
    "gcp": {"gcp", "google cloud", "google cloud platform", "google bigquery", "bigquery"},
    "azure": {"azure", "microsoft azure"},
    "terraform": {"terraform", "iac", "infrastructure as code"},
    "linux": {"linux", "unix"},
    "bash": {"bash", "shell scripting", "shell"},
    "git": {"git", "github", "gitlab"},
    "ci/cd": {
        "ci/cd",
        "cicd",
        "github actions",
        "gitlab ci",
        "jenkins",
        "bamboo",
        "atlassian bamboo",
        "build automation",
    },
    "nginx": {"nginx"},
    "prometheus": {"prometheus"},
    "grafana": {"grafana"},
    "microservices": {"microservices", "microservice", "service-oriented"},
    "distributed systems": {
        "distributed systems",
        "distributed architecture",
        "high availability",
    },
    "kafka": {"kafka", "apache kafka"},
    "rabbitmq": {"rabbitmq"},
    "celery": {"celery"},
    "sqlalchemy": {"sqlalchemy"},
    "spark": {"spark", "apache spark", "pyspark"},
    "airflow": {"airflow", "apache airflow"},
    "dbt": {"dbt"},
    "pandas": {"pandas"},
    "numpy": {"numpy"},
    "googletest": {"googletest", "gtest"},
    "unit testing": {"unit testing", "pytest", "jest", "vitest", "automated testing"},
    "llm integration": {
        "llm",
        "llms",
        "large language model",
        "large language models",
        "llm integration",
        "llm integrations",
        "llm api integration",
        "generative ai",
        "genai",
        "openai",
        "langchain",
        "langgraph",
        "ai workflows",
        "prompt orchestration",
        "function calling",
        "model context protocol",
        "model context protocol (mcp)",
        "mcp",
        "transformer models",
    },
    "rag": {"rag", "retrieval augmented generation", "vector database"},
    "pytorch": {"pytorch"},
    "huggingface": {"huggingface", "hugging face", "transformers"},
    "machine learning": {"machine learning", "ml"},
    "system design": {"system design", "backend architecture"},
}

# List-of-lists form used by ResumeForge's deterministic term expander
SYNONYM_GROUPS: list[list[str]] = [
    sorted({canon, *aliases}) for canon, aliases in SKILL_SYNONYMS.items()
]


# O(1) alias -> canonical skill map built once at import time
ALIAS_TO_CANON: dict[str, str] = {}
for _canon, _aliases in SKILL_SYNONYMS.items():
    ALIAS_TO_CANON[_canon] = _canon
    for _alias in _aliases:
        ALIAS_TO_CANON[_alias.lower()] = _canon


def canonical_skill(raw: str) -> str:
    """Resolve a raw skill string to its canonical key with plural/singular fallback."""
    low = raw.strip().lower()
    if not low:
        return ""
    hit = ALIAS_TO_CANON.get(low)
    if hit:
        return hit
    # Conservative plural/singular normalization ported from ResumeForge matcher.go
    if len(low) > 4 and low.endswith("s") and not low.endswith("ss"):
        hit = ALIAS_TO_CANON.get(low[:-1])
        if hit:
            return hit
    elif len(low) >= 4 and not low.endswith(("s", "+", "#")):
        hit = ALIAS_TO_CANON.get(low + "s")
        if hit:
            return hit
    return low


def expand_resume_skills(skills: list[str]) -> frozenset[str]:
    """Canonicalize resume skills, splitting compound slash/space phrases like 'Go/Gin' or 'Python Backend Services'."""
    out: set[str] = set()
    for raw in skills or []:
        if not raw or not raw.strip():
            continue
        low = raw.strip().lower()
        c = canonical_skill(raw)
        if c:
            out.add(c)
        if low not in ALIAS_TO_CANON:
            if "/" in raw:
                for part in raw.split("/"):
                    pc = canonical_skill(part)
                    if pc:
                        out.add(pc)
            # Also extract known canonical skills embedded in descriptive phrases
            # (e.g., "Python Backend Services" -> "python", "LLM API Integration" -> "llm integration")
            for alias, canon in ALIAS_TO_CANON.items():
                if len(alias) >= 3 and alias in low:
                    if alias in ("c++", "c#") or f" {alias} " in f" {low} " or low.startswith(alias + " ") or low.endswith(" " + alias):
                        out.add(canon)
    if out & {"postgresql", "mysql", "sqlite", "snowflake"}:
        out.add("sql")
    return frozenset(out)
