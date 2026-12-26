"""Canonical contact management, CSV import, pending-review promotion, and suppression rules."""

from __future__ import annotations

import csv
import io
import json
from datetime import timezone
from typing import Any

from sqlalchemy import desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.mail.models import CompanyDomain, EmailMessage, EmailParticipant
from app.mail.parser import normalize_domain, normalize_email
from app.models.base import ensure_utc, utcnow
from app.models.company import Company
from app.outreach.models import (
    Contact,
    ContactEmail,
    OutreachContactEvidence,
    OutreachRelationshipEvent,
    OutreachSuppression,
)


def _split_first_name(full_name: str, email_addr: str) -> str:
    clean = (full_name or "").strip()
    if clean:
        return clean.split()[0][:120]
    local = email_addr.split("@", 1)[0]
    token = local.replace(".", " ").replace("_", " ").replace("-", " ").split()
    return token[0].capitalize()[:120] if token else ""


async def is_email_suppressed(
    db: AsyncSession, *, owner_id: int, normalized_email: str
) -> OutreachSuppression | None:
    norm = normalize_email(normalized_email)
    if not norm:
        return None
    row = (
        await db.execute(
            select(OutreachSuppression).where(
                OutreachSuppression.owner_id == owner_id,
                OutreachSuppression.normalized_email == norm,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        return None
    if row.expires_at is not None and ensure_utc(row.expires_at) <= utcnow():
        return None
    return row


async def add_suppression(
    db: AsyncSession,
    *,
    owner_id: int,
    email: str,
    reason: str,
    source: str = "manual",
    contact_id: int | None = None,
    notes: str | None = None,
    created_by_id: int | None = None,
) -> OutreachSuppression:
    norm = normalize_email(email)
    if not norm:
        raise ValueError("Valid email address is required for suppression")

    reason_norm = reason.strip().lower()
    source_norm = source.strip().lower()

    matching_ces = (
        (
            await db.execute(
                select(ContactEmail).where(
                    ContactEmail.owner_id == owner_id,
                    ContactEmail.normalized_email == norm,
                )
            )
        )
        .scalars()
        .all()
    )
    if contact_id is None and matching_ces:
        contact_id = matching_ces[0].contact_id

    existing = (
        await db.execute(
            select(OutreachSuppression).where(
                OutreachSuppression.owner_id == owner_id,
                OutreachSuppression.normalized_email == norm,
            )
        )
    ).scalar_one_or_none()

    if existing is None:
        sup = OutreachSuppression(
            owner_id=owner_id,
            contact_id=contact_id,
            normalized_email=norm,
            reason=reason_norm,
            source=source_norm,
            notes=notes,
            created_by_id=created_by_id,
        )
        db.add(sup)
        await db.flush()
    else:
        existing.reason = reason_norm
        existing.source = source_norm
        if contact_id is not None:
            existing.contact_id = contact_id
        if notes:
            existing.notes = notes
        existing.expires_at = None
        sup = existing
        await db.flush()

    target_vstatus = "bounced" if reason_norm == "bounce" else "suppressed"
    for ce in matching_ces:
        ce.verification_status = target_vstatus

    if contact_id is not None:
        contact = await db.get(Contact, contact_id)
        if contact is not None and contact.owner_id == owner_id:
            contact_emails = (
                (
                    await db.execute(
                        select(ContactEmail).where(
                            ContactEmail.owner_id == owner_id,
                            ContactEmail.contact_id == contact.id,
                        )
                    )
                )
                .scalars()
                .all()
            )
            primary_matches = any(
                e.is_primary and e.normalized_email == norm for e in contact_emails
            )
            all_suppressed_or_bounced = bool(contact_emails) and all(
                e.verification_status in ("bounced", "suppressed") for e in contact_emails
            )
            if primary_matches or all_suppressed_or_bounced:
                contact.eligibility_status = "suppressed"

            if reason_norm in (
                "unsubscribe",
                "objection",
                "do_not_contact",
                "complaint",
                "bounce",
            ):
                contact.relationship_label = "do_not_contact"
                await record_relationship_event(
                    db,
                    owner_id=owner_id,
                    contact_id=contact.id,
                    event_type="suppression_added",
                    source=source,
                    related_company_id=contact.company_id,
                    summary=f"Marked suppressed ({reason})",
                )
    await db.flush()
    return sup


async def revoke_suppression(db: AsyncSession, suppression: OutreachSuppression) -> None:
    await db.delete(suppression)
    await db.flush()


async def record_relationship_event(
    db: AsyncSession,
    *,
    owner_id: int,
    contact_id: int,
    event_type: str,
    summary: str,
    source: str = "system",
    related_company_id: int | None = None,
    related_campaign_id: int | None = None,
) -> OutreachRelationshipEvent:
    ev = OutreachRelationshipEvent(
        owner_id=owner_id,
        contact_id=contact_id,
        event_type=event_type,
        occurred_at=utcnow(),
        source=source,
        related_company_id=related_company_id,
        related_campaign_id=related_campaign_id,
        summary=summary[:1000],
    )
    db.add(ev)
    await db.flush()
    return ev


async def _find_contact_email(
    db: AsyncSession, *, owner_id: int, normalized_email: str
) -> ContactEmail | None:
    return (
        await db.execute(
            select(ContactEmail)
            .options(selectinload(ContactEmail.contact))
            .where(
                ContactEmail.owner_id == owner_id,
                ContactEmail.normalized_email == normalized_email,
            )
        )
    ).scalar_one_or_none()


async def _merge_existing_contact(
    db: AsyncSession,
    *,
    existing_ce: ContactEmail,
    clean_name: str,
    company_id: int | None,
    job_title: str | None,
    department: str | None,
    linkedin_url: str | None,
    source: str,
    eligibility_status: str | None,
    relationship_label: str | None,
    notes: str | None,
    norm: str,
) -> Contact:
    contact = existing_ce.contact
    # Promote pending_review -> verified only when user explicitly supplies or confirms it.
    if source in ("user_supplied", "csv_import") or eligibility_status == "verified":
        if contact.eligibility_status == "pending_review":
            contact.eligibility_status = "verified"
            contact.source = source
            existing_ce.verification_status = "verified"
            existing_ce.verified_at = utcnow()
    if clean_name and not contact.full_name:
        contact.full_name = clean_name
        contact.first_name = _split_first_name(clean_name, norm)
    if company_id is not None and contact.company_id is None:
        contact.company_id = company_id
    if job_title and not contact.job_title:
        contact.job_title = job_title.strip()
    if department and not contact.department:
        contact.department = department.strip()
    if linkedin_url and not contact.linkedin_url:
        contact.linkedin_url = linkedin_url.strip()
    if notes and not contact.notes:
        contact.notes = notes
    if relationship_label and contact.relationship_label == "unknown":
        contact.relationship_label = relationship_label
    await db.flush()
    return contact


async def upsert_contact(
    db: AsyncSession,
    *,
    owner_id: int,
    email: str,
    full_name: str | None = None,
    company_id: int | None = None,
    job_title: str | None = None,
    department: str | None = None,
    linkedin_url: str | None = None,
    source: str = "user_supplied",
    eligibility_status: str | None = None,
    relationship_label: str | None = None,
    notes: str | None = None,
    evidence_summary: str | None = None,
    evidence_source_ref: str | None = None,
) -> tuple[Contact, bool]:
    """Create or merge a canonical Contact by `(owner_id, normalized_email)`."""
    norm = normalize_email(email)
    if not norm:
        raise ValueError(f"Invalid email address: {email!r}")

    default_elig = "pending_review" if source == "imap_discovered" else "verified"
    target_elig = eligibility_status or default_elig
    clean_name = (full_name or "").strip()

    existing_ce = await _find_contact_email(db, owner_id=owner_id, normalized_email=norm)
    if existing_ce is not None:
        contact = await _merge_existing_contact(
            db,
            existing_ce=existing_ce,
            clean_name=clean_name,
            company_id=company_id,
            job_title=job_title,
            department=department,
            linkedin_url=linkedin_url,
            source=source,
            eligibility_status=eligibility_status,
            relationship_label=relationship_label,
            notes=notes,
            norm=norm,
        )
        return contact, False

    async def _create_new() -> Contact:
        contact = Contact(
            owner_id=owner_id,
            company_id=company_id,
            full_name=clean_name,
            first_name=_split_first_name(clean_name, norm),
            job_title=(job_title or "").strip() or None,
            department=(department or "").strip() or None,
            linkedin_url=(linkedin_url or "").strip() or None,
            source=source,
            eligibility_status=target_elig,
            relationship_label=relationship_label or "unknown",
            notes=notes,
        )
        db.add(contact)
        await db.flush()

        ce = ContactEmail(
            owner_id=owner_id,
            contact_id=contact.id,
            email=norm,
            normalized_email=norm,
            is_primary=True,
            verification_status="verified" if target_elig == "verified" else "unverified",
            verified_at=utcnow() if target_elig == "verified" else None,
        )
        db.add(ce)
        if evidence_summary:
            db.add(
                OutreachContactEvidence(
                    owner_id=owner_id,
                    contact_id=contact.id,
                    evidence_type="source_import" if source != "imap_discovered" else "prior_email",
                    source_type=source,
                    source_reference=evidence_source_ref,
                    summary=evidence_summary,
                    confidence=1.0 if source != "imap_discovered" else 0.7,
                )
            )
        await db.flush()
        return contact

    used_nested = False
    try:
        # Savepoint isolates concurrent duplicate-email races (uq_owner_contact_email)
        # without poisoning the caller's outer transaction.
        if db.in_transaction():
            used_nested = True
            async with db.begin_nested():
                return await _create_new(), True
        return await _create_new(), True
    except IntegrityError:
        if not used_nested:
            await db.rollback()
        existing_ce = await _find_contact_email(db, owner_id=owner_id, normalized_email=norm)
        if existing_ce is None:
            raise
        contact = await _merge_existing_contact(
            db,
            existing_ce=existing_ce,
            clean_name=clean_name,
            company_id=company_id,
            job_title=job_title,
            department=department,
            linkedin_url=linkedin_url,
            source=source,
            eligibility_status=eligibility_status,
            relationship_label=relationship_label,
            notes=notes,
            norm=norm,
        )
        return contact, False


async def promote_contact(
    db: AsyncSession, contact: Contact, *, company_id: int | None = None
) -> Contact:
    """Confirm an IMAP-discovered or pending_review contact as campaign-eligible."""
    contact.eligibility_status = "verified"
    if company_id is not None:
        contact.company_id = company_id
    ce_rows = (
        await db.execute(select(ContactEmail).where(ContactEmail.contact_id == contact.id))
    ).scalars().all()
    now = utcnow()
    for ce in ce_rows:
        ce.verification_status = "verified"
        if ce.verified_at is None:
            ce.verified_at = now
    await record_relationship_event(
        db,
        owner_id=contact.owner_id,
        contact_id=contact.id,
        event_type="contact_verified",
        source="user",
        related_company_id=contact.company_id,
        summary="Contact promoted from Pending Review to verified",
    )
    await db.flush()
    return contact


async def reject_contact(db: AsyncSession, contact: Contact) -> Contact:
    contact.eligibility_status = "rejected"
    await record_relationship_event(
        db,
        owner_id=contact.owner_id,
        contact_id=contact.id,
        event_type="contact_rejected",
        source="user",
        related_company_id=contact.company_id,
        summary="Discovered contact rejected from campaign eligibility",
    )
    await db.flush()
    return contact


async def _resolve_company_for_row(
    db: AsyncSession,
    *,
    raw_company: Any,
    email_addr: str,
    default_company_id: int | None,
) -> int | None:
    if isinstance(raw_company, int):
        comp = await db.get(Company, raw_company)
        if comp is not None:
            return comp.id
    if isinstance(raw_company, str) and raw_company.strip():
        val = raw_company.strip()
        if val.isdigit():
            comp = await db.get(Company, int(val))
            if comp is not None:
                return comp.id
        comp = (
            await db.execute(
                select(Company).where(
                    or_(
                        func.lower(Company.name) == val.lower(),
                        func.lower(Company.slug) == val.lower(),
                    )
                )
            )
        ).scalar_one_or_none()
        if comp is not None:
            return comp.id

    dom = normalize_domain(email_addr)
    if dom:
        cd = (
            await db.execute(
                select(CompanyDomain)
                .where(
                    CompanyDomain.domain == dom,
                    CompanyDomain.is_active.is_(True),
                    CompanyDomain.verification_status.in_(("verified", "inferred")),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if cd is not None:
            return cd.company_id

    return default_company_id


async def import_contacts_csv(
    db: AsyncSession,
    *,
    owner_id: int,
    raw_bytes: bytes,
    filename: str = "contacts.csv",
    default_company_id: int | None = None,
) -> dict[str, Any]:
    """Import user-supplied employee contacts from CSV or JSON with per-row validation."""
    text = raw_bytes.decode("utf-8-sig", errors="replace").strip()
    if not text:
        raise ValueError("Uploaded file is empty")

    rows: list[tuple[int, dict[str, Any]]] = []
    if filename.lower().endswith(".json") or text.startswith("[") or text.startswith("{"):
        parsed = json.loads(text)
        if isinstance(parsed, dict) and "contacts" in parsed:
            parsed = parsed["contacts"]
        if not isinstance(parsed, list):
            raise ValueError("JSON import must be a list of contact objects")
        for idx, item in enumerate(parsed, start=1):
            if isinstance(item, dict):
                rows.append((idx, {str(k).strip().lower(): v for k, v in item.items()}))
            else:
                rows.append((idx, {"__invalid__": "Row is not a JSON object"}))
    else:
        reader = csv.DictReader(io.StringIO(text))
        for idx, item in enumerate(reader, start=2):
            rows.append(
                (idx, {str(k).strip().lower(): v for k, v in item.items() if k is not None})
            )

    imported: list[dict[str, Any]] = []
    updated: list[dict[str, Any]] = []
    invalid_rows: list[dict[str, Any]] = []

    for row_num, raw in rows:
        if "__invalid__" in raw:
            invalid_rows.append({"row": row_num, "reason": raw["__invalid__"]})
            continue
        email_val = str(raw.get("email") or raw.get("email_address") or "").strip()
        norm = normalize_email(email_val)
        if not norm:
            invalid_rows.append({"row": row_num, "email": email_val, "reason": "Invalid or missing email"})
            continue

        full_name = str(raw.get("full_name") or raw.get("name") or "").strip() or None
        job_title = str(raw.get("job_title") or raw.get("title") or raw.get("role") or "").strip() or None
        department = str(raw.get("department") or "").strip() or None
        linkedin_url = str(raw.get("linkedin_url") or raw.get("linkedin") or "").strip() or None
        notes = str(raw.get("notes") or "").strip() or None
        company_ref = raw.get("company_id") or raw.get("company") or raw.get("company_name")

        resolved_company_id = await _resolve_company_for_row(
            db,
            raw_company=company_ref,
            email_addr=norm,
            default_company_id=default_company_id,
        )

        contact, created = await upsert_contact(
            db,
            owner_id=owner_id,
            email=norm,
            full_name=full_name,
            company_id=resolved_company_id,
            job_title=job_title,
            department=department,
            linkedin_url=linkedin_url,
            source="csv_import",
            eligibility_status="verified",
            notes=notes,
            evidence_summary=f"Imported via {filename}",
        )
        entry = {
            "row": row_num,
            "contact_id": contact.id,
            "email": norm,
            "company_id": contact.company_id,
        }
        if created:
            imported.append(entry)
        else:
            updated.append(entry)

    return {
        "total_rows": len(rows),
        "imported_count": len(imported),
        "updated_count": len(updated),
        "invalid_count": len(invalid_rows),
        "imported": imported,
        "updated": updated,
        "invalid_rows": invalid_rows,
    }


async def get_contact_timeline(
    db: AsyncSession, *, owner_id: int, contact_id: int
) -> dict[str, Any]:
    contact = (
        await db.execute(
            select(Contact)
            .options(
                selectinload(Contact.emails),
                selectinload(Contact.evidence),
                selectinload(Contact.events),
            )
            .where(Contact.id == contact_id, Contact.owner_id == owner_id)
        )
    ).scalar_one_or_none()
    if contact is None:
        raise KeyError("Contact not found")

    email_addrs = [ce.normalized_email for ce in contact.emails]
    messages: list[EmailMessage] = []
    if email_addrs:
        msg_rows = (
            (
                await db.execute(
                    select(EmailMessage)
                    .join(EmailParticipant, EmailParticipant.email_message_id == EmailMessage.id)
                    .where(
                        EmailMessage.owner_id == owner_id,
                        EmailParticipant.normalized_email.in_(email_addrs),
                    )
                    .order_by(desc(EmailMessage.sent_at), desc(EmailMessage.id))
                    .limit(50)
                )
            )
            .scalars()
            .unique()
            .all()
        )
        messages = list(msg_rows)

    suppressed = False
    for addr in email_addrs:
        if await is_email_suppressed(db, owner_id=owner_id, normalized_email=addr):
            suppressed = True
            break

    items: list[dict[str, Any]] = []
    for ev in contact.events:
        items.append(
            {
                "kind": "relationship_event",
                "event_type": ev.event_type,
                "occurred_at": (ensure_utc(ev.occurred_at) or utcnow().astimezone(timezone.utc)).isoformat(),
                "summary": ev.summary,
                "source": ev.source,
            }
        )
    for m in messages:
        dt = ensure_utc(m.sent_at or m.received_at or m.created_at) or utcnow()
        items.append(
            {
                "kind": "email",
                "event_type": f"email_{m.direction}",
                "occurred_at": dt.isoformat(),
                "summary": f"[{m.direction}] {m.subject or '(no subject)'}",
                "thread_id": m.thread_id,
                "message_id": m.id,
                "category": m.email_category,
            }
        )
    items.sort(key=lambda x: x["occurred_at"], reverse=True)
    return {"contact": contact, "is_suppressed": suppressed, "timeline": items}
