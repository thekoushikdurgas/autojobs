"""SQLAlchemy model registry."""

from app.models.auth import AdminUser
from app.models.base import Base, TimestampMixin, utcnow
from app.models.company import Company, CompanySource
from app.models.forge import TailoringRunModel, VerifiedCareerProfileModel
from app.models.job import JobEvent, JobPosting, JobSnapshot
from app.models.matching import JobMatch, ResumeProfile
from app.models.monitoring import AppSetting, MonitoringRun
from app.models.notification import NotificationLog, NotificationOutbox

__all__ = [
    "AdminUser",
    "AppSetting",
    "Base",
    "Company",
    "CompanySource",
    "JobEvent",
    "JobMatch",
    "JobPosting",
    "JobSnapshot",
    "MonitoringRun",
    "NotificationLog",
    "NotificationOutbox",
    "ResumeProfile",
    "TailoringRunModel",
    "TimestampMixin",
    "VerifiedCareerProfileModel",
    "utcnow",
]
