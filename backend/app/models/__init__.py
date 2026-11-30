"""SQLAlchemy model registry."""

from app.models.auth import AdminUser, User
from app.models.base import Base, TimestampMixin, utcnow
from app.models.company import Company, CompanySource
from app.models.forge import TailoringRunModel, VerifiedCareerProfileModel
from app.models.job import JobEvent, JobPosting, JobSnapshot
from app.models.matching import JobMatch, ResumeProfile
from app.models.monitoring import AppSetting, MonitoringRun, UserSetting
from app.models.notification import NotificationLog, NotificationOutbox, TelegramCommandLog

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
    "TelegramCommandLog",
    "TimestampMixin",
    "User",
    "UserSetting",
    "VerifiedCareerProfileModel",
    "utcnow",
]
