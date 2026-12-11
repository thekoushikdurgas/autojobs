"""Phase 0 tests: secret redaction, RFC email/domain parsing, bounce detection, and mail ORM."""

from __future__ import annotations

from email.message import EmailMessage as StdEmailMessage

import pytest

from app.logging_config import redact_secrets
from app.mail.models import CompanyDomain, EmailAccount
from app.mail.parser import (
    extract_company_domain_from_careers_url,
    extract_job_signals,
    is_ats_host,
    is_public_email_domain,
    normalize_domain,
    normalize_email,
    normalize_subject,
    parse_rfc_email_message,
)
from app.services.auth_service import ensure_admin_user
from app.services.company_service import create_company
from app.services.settings_service import _decrypt_secret, _encrypt_secret


def test_redact_secrets_strips_auth_and_app_passwords():
    raw = "IMAP error: AUTH PLAIN dXNlcjpzZWNyZXQ= app_password=abcd1234efgh5678 Authorization: Bearer tok999"
    cleaned = redact_secrets(raw, extra_secrets=("abcd1234efgh5678",))
    assert "dXNlcjpzZWNyZXQ=" not in cleaned
    assert "abcd1234efgh5678" not in cleaned
    assert "tok999" not in cleaned
    assert "[REDACTED]" in cleaned


def test_domain_and_email_normalization_rules():
    assert normalize_email("  MailTo:Alice.Smith@GOOGLE.COM ") == "alice.smith@google.com"
    assert normalize_email("not-an-email") == ""
    # Header-injection / CR-LF must not survive normalization.
    assert normalize_email("alice@google.com\r\nBcc:evil@x.com") == "alice@google.com"
    assert normalize_email("alice\r\n@google.com") == ""
    assert normalize_domain("https://www.NVIDIA.com/en-us/careers") == "nvidia.com"
    assert is_public_email_domain("gmail.com") is True
    assert is_public_email_domain("nvidia.com") is False
    assert is_ats_host("nvidia.wd5.myworkdayjobs.com") is True
    assert extract_company_domain_from_careers_url("https://nvidia.wd5.myworkdayjobs.com/en-US/Site") is None
    assert extract_company_domain_from_careers_url("https://careers.google.com/jobs") == "google.com"
    assert extract_company_domain_from_careers_url("https://www.stripe.com/jobs") == "stripe.com"


def test_parse_rfc_email_extracts_participants_sanitizes_html_and_detects_bounce():
    msg = StdEmailMessage()
    msg["Message-ID"] = "<abc-123@google.com>"
    msg["In-Reply-To"] = "<orig-001@autojobs.local>"
    msg["References"] = "<orig-001@autojobs.local>"
    msg["From"] = "Rahul Sharma <Rahul@google.com>"
    msg["To"] = "koushik@gmail.com"
    msg["Cc"] = "hiring@google.com, Manager <mgr@google.com>"
    msg["Reply-To"] = "talent@google.com"
    msg["Subject"] = "Re: Fwd: Software Engineer II (REQ-12345) — Interview Invitation"
    msg.set_content("Hello Koushik, we would like to schedule an interview for REQ-12345.")
    msg.add_alternative(
        "<html><body><p onclick='alert(1)'>Interview</p><script>evil()</script></body></html>",
        subtype="html",
    )
    msg.add_attachment(b"%PDF-1.4 fake", maintype="application", subtype="pdf", filename="guide.pdf")

    parsed = parse_rfc_email_message(msg.as_bytes())
    assert parsed.rfc_message_id == "<abc-123@google.com>"
    assert parsed.in_reply_to == "<orig-001@autojobs.local>"
    assert parsed.subject_normalized == "Software Engineer II (REQ-12345) — Interview Invitation"
    assert parsed.from_email == "rahul@google.com"
    assert parsed.reply_to_email == "talent@google.com"
    assert parsed.is_bounce is False
    assert "<script>" not in (parsed.body_html_sanitized or "")
    assert "onclick" not in (parsed.body_html_sanitized or "")
    assert len(parsed.attachments) == 1
    assert parsed.attachments[0].filename == "guide.pdf"

    roles_emails = {(p.role, p.normalized_email) for p in parsed.participants}
    assert ("from", "rahul@google.com") in roles_emails
    assert ("to", "koushik@gmail.com") in roles_emails
    assert ("cc", "hiring@google.com") in roles_emails
    assert ("cc", "mgr@google.com") in roles_emails
    assert ("reply_to", "talent@google.com") in roles_emails

    signals = extract_job_signals(parsed.subject, parsed.body_text)
    assert "REQ-12345" in signals["req_ids"]
    assert signals["category"] == "interview_invitation"


def test_parse_rfc_email_detects_bounce():
    msg = StdEmailMessage()
    msg["From"] = "Mail Delivery Subsystem <mailer-daemon@googlemail.com>"
    msg["To"] = "koushik@gmail.com"
    msg["Subject"] = "Delivery Status Notification (Failure)"
    msg["X-Failed-Recipients"] = "missing@company.com"
    msg.set_content("550 5.1.1 The email account does not exist.")

    parsed = parse_rfc_email_message(msg.as_bytes())
    assert parsed.is_bounce is True
    assert normalize_subject("Re: Re: Hello") == "Hello"


def test_parse_rfc_email_tolerates_crlf_in_encoded_display_name():
    """Real IMAP spam/broken clients embed =0D=0A in From display-names.

    Python 3.12+ email.policy.default raises:
      ValueError: invalid arguments; address parts cannot contain CR or LF
    which previously aborted Gmail sync and stamped that text onto account.last_error.
    """
    raw = (
        b"From: =?utf-8?q?Bad=0D=0AName?= <evil@x.com>\r\n"
        b"To: you@y.com\r\n"
        b"Subject: hi\r\n"
        b"Message-ID: <crlf-probe@x.com>\r\n"
        b"\r\n"
        b"body\r\n"
    )
    parsed = parse_rfc_email_message(raw)
    assert parsed.from_email == "evil@x.com"
    assert parsed.rfc_message_id == "<crlf-probe@x.com>"
    # Encoded display-name is decoded and CR/LF collapsed to spaces.
    assert parsed.from_name == "Bad Name"
    assert "\r" not in (parsed.from_name or "")
    assert "\n" not in (parsed.from_name or "")


@pytest.mark.asyncio
async def test_mail_models_and_encrypted_credential_roundtrip(db_session):
    admin, _ = await ensure_admin_user(db_session, "mailtester", "StrongPass123!")
    comp = await create_company(
        db_session,
        name="Stripe",
        careers_url="https://stripe.com/jobs",
        source_type="greenhouse",
    )
    domain = CompanyDomain(
        company_id=comp.id,
        domain="stripe.com",
        domain_type="primary",
        verification_status="verified",
        source="careers_url",
    )
    db_session.add(domain)

    enc = _encrypt_secret("abcd efgh ijkl mnop")
    acct = EmailAccount(
        owner_id=admin.id,
        email_address="user@gmail.com",
        encrypted_credential=enc,
    )
    db_session.add(acct)
    await db_session.commit()

    assert _decrypt_secret(acct.encrypted_credential) == "abcd efgh ijkl mnop"


def test_bounce_category_qp_cleanup_and_rejection_guard():
    # Residual =3D / =20 / HTML tags inside text/plain body get stripped cleanly
    msg = StdEmailMessage()
    msg["From"] = "Mail Delivery Subsystem <mailer-daemon@googlemail.com>"
    msg["To"] = "user@gmail.com"
    msg["Subject"] = "Delivery Status Notification (Failure)"
    msg.set_content(
        "Hello=20<strong>Candidate</strong>,<br/>"
        "Address=3Dnot_found at target.com.\n"
        "550 5.1.1 The email account that you tried to reach does not exist."
    )
    parsed = parse_rfc_email_message(msg.as_bytes())
    assert parsed.is_bounce is True
    assert "=3D" not in parsed.body_text
    assert "<strong>" not in parsed.body_text
    signals_bounce = extract_job_signals(
        parsed.subject,
        parsed.body_text,
        is_bounce=parsed.is_bounce,
        is_auto_reply=parsed.is_auto_reply,
    )
    assert signals_bounce["category"] == "bounce"

    # Generic newsletter saying "unfortunately" without job context must NOT become "rejection"
    signals_generic = extract_job_signals(
        "Weekly Developer Digest",
        "Unfortunately, the meetup was postponed to next Thursday due to rain.",
    )
    assert signals_generic["category"] == "generic"
