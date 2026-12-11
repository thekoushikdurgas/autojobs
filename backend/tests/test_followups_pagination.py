"""Follow-ups list returns total + paginated items (not a silent 100-row cap)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.models.base import utcnow
from app.outreach.api import list_followups
from app.outreach.campaign_service import activate_campaign, create_campaign
from app.outreach.contact_service import upsert_contact
from app.outreach.models import OutreachFollowup, OutreachMessage, OutreachRecipient
from app.services.auth_service import ensure_admin_user
from app.services.resume_service import ensure_default_resume


@pytest.mark.asyncio
async def test_list_followups_returns_total_and_pages(db_session):
    user, _ = await ensure_admin_user(db_session, "fupageuser", "StrongPass123!")
    resume = await ensure_default_resume(db_session, owner_id=user.id)
    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="FuPageCamp",
        resume_profile_id=resume.id,
    )
    await activate_campaign(db_session, camp, actor_user_id=user.id)
    now = utcnow()

    for i in range(12):
        contact, _ = await upsert_contact(
            db_session,
            owner_id=user.id,
            email=f"fupage{i}@example.com",
            full_name=f"Fu Page {i}",
        )
        rec = OutreachRecipient(
            owner_id=user.id,
            campaign_id=camp.id,
            contact_id=contact.id,
            normalized_email=f"fupage{i}@example.com",
        )
        db_session.add(rec)
        await db_session.flush()
        parent = OutreachMessage(
            owner_id=user.id,
            campaign_id=camp.id,
            recipient_id=rec.id,
            sequence_step=0,
            message_kind="initial",
            execution_mode="manual_approval",
            status="sent",
            subject="Hi",
            body_text="Hello",
            sent_at=now,
            idempotency_key=f"fu-page-parent-{i}",
        )
        db_session.add(parent)
        await db_session.flush()
        db_session.add(
            OutreachFollowup(
                owner_id=user.id,
                campaign_id=camp.id,
                recipient_id=rec.id,
                parent_outreach_message_id=parent.id,
                sequence_step=1,
                due_at=now + timedelta(days=i + 1),
                status="planned",
                approval_required=False,
                idempotency_key=f"fu-page-step1-{i}",
            )
        )
    await db_session.flush()

    page0 = await list_followups(
        campaign_id=None,
        status="planned",
        limit=5,
        offset=0,
        user=user,
        db=db_session,
    )
    assert page0.total == 12
    assert page0.limit == 5
    assert page0.offset == 0
    assert len(page0.items) == 5
    assert page0.status_counts.get("planned") == 12

    page2 = await list_followups(
        campaign_id=None,
        status="planned",
        limit=5,
        offset=10,
        user=user,
        db=db_session,
    )
    assert page2.total == 12
    assert len(page2.items) == 2
    assert {row.id for row in page0.items}.isdisjoint({row.id for row in page2.items})
