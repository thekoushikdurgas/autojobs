"""SQLAlchemy model registry."""

from app.mail.models import (
    CompanyDomain,
    EmailAccount,
    EmailAttachment,
    EmailJobAssociation,
    EmailMessage,
    EmailParticipant,
    EmailSyncState,
    EmailThread,
)
from app.models.auth import AdminUser, User
from app.models.base import Base, TimestampMixin, utcnow
from app.models.company import Company, CompanySource
from app.models.forge import TailoringRunModel, VerifiedCareerProfileModel
from app.models.job import JobEvent, JobPosting, JobSnapshot
from app.models.matching import JobMatch, ResumeProfile
from app.models.monitoring import AppSetting, MonitoringRun, UserSetting
from app.models.notification import NotificationLog, NotificationOutbox, TelegramCommandLog
from app.outreach.models import (
    Contact,
    ContactEmail,
    OutreachApproval,
    OutreachAuditLog,
    OutreachCampaign,
    OutreachCampaignCompany,
    OutreachCampaignRun,
    OutreachContactEvidence,
    OutreachFollowup,
    OutreachIdempotency,
    OutreachMessage,
    OutreachOutcome,
    OutreachRecipient,
    OutreachRelationshipEvent,
    OutreachSuppression,
    ReferralCampaignJobMatch,
)

__all__ = [
    "AdminUser",
    "AppSetting",
    "Base",
    "Company",
    "CompanyDomain",
    "CompanySource",
    "Contact",
    "ContactEmail",
    "EmailAccount",
    "EmailAttachment",
    "EmailJobAssociation",
    "EmailMessage",
    "EmailParticipant",
    "EmailSyncState",
    "EmailThread",
    "JobEvent",
    "JobMatch",
    "JobPosting",
    "JobSnapshot",
    "MonitoringRun",
    "NotificationLog",
    "NotificationOutbox",
    "OutreachApproval",
    "OutreachAuditLog",
    "OutreachCampaign",
    "OutreachCampaignCompany",
    "OutreachCampaignRun",
    "OutreachContactEvidence",
    "OutreachFollowup",
    "OutreachIdempotency",
    "OutreachMessage",
    "OutreachOutcome",
    "OutreachRecipient",
    "OutreachRelationshipEvent",
    "OutreachSuppression",
    "ReferralCampaignJobMatch",
    "ResumeProfile",
    "TailoringRunModel",
    "TelegramCommandLog",
    "TimestampMixin",
    "User",
    "UserSetting",
    "VerifiedCareerProfileModel",
    "utcnow",
]
