"""RFC 5322 email parsing, address/domain normalization, bounce detection, and HTML sanitization."""

from __future__ import annotations

import email
import email.policy
import hashlib
import quopri
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage as StdEmailMessage
from email.utils import getaddresses, parsedate_to_datetime
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from app.models.base import utcnow

MAX_BODY_TEXT_CHARS = 65536
MAX_BODY_HTML_CHARS = 131072
MAX_SNIPPET_CHARS = 300

_EMAIL_RE = re.compile(r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+$")
_SUBJECT_PREFIX_RE = re.compile(r"^(?:\s*(?:re|fwd?|aw|sv|vs)\s*(?:\[\d+\])?:\s*)+", re.IGNORECASE)
_REQ_ID_RE = re.compile(
    r"\b(?:REQ|JR|R|JOB|ID)[-#:\s]?([A-Z0-9]{4,16})\b",
    re.IGNORECASE,
)
_MSG_ID_TOKEN_RE = re.compile(r"<([^>\s]+@[^>\s]+)>")
_RAW_QP_RE = re.compile(r"(?:=3D|=[0-9A-F]{2}|=\r?\n)")
_HTML_FRAGMENT_RE = re.compile(r"</?(?:strong|b|i|em|p|div|span|br|table|tr|td|a|ul|li)\b[^>]*>", re.IGNORECASE)
_AUTOMATED_LOCAL_PARTS = frozenset(
    {
        "noreply",
        "no-reply",
        "donotreply",
        "do-not-reply",
        "mailer-daemon",
        "postmaster",
        "notifications",
        "notification",
        "newsletter",
        "newsletters",
        "billing",
        "invoices",
        "receipts",
        "support",
        "updates",
        "marketing",
        "bounce",
        "bounces",
    }
)


def is_automated_email_address(email_addr: str | None) -> bool:
    norm = normalize_email(email_addr)
    if not norm or "@" not in norm:
        return False
    local = norm.split("@", 1)[0]
    return local in _AUTOMATED_LOCAL_PARTS or local.startswith(("noreply", "no-reply", "donotreply", "mailer-daemon", "bounce+"))


def _strip_nul(value: str | None) -> str:
    """Remove NUL bytes (0x00) that PostgreSQL UTF-8 text columns reject."""
    if not value:
        return ""
    return value.replace("\x00", "")


def _strip_nul_opt(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.replace("\x00", "")
    return cleaned if cleaned else None


def _clean_plain_body(raw: str) -> str:
    text = _strip_nul(raw)
    if _RAW_QP_RE.search(text):
        try:
            decoded = quopri.decodestring(text.encode("utf-8", errors="replace")).decode("utf-8", errors="replace")
            if "=3D" not in decoded or decoded.count("=3D") < text.count("=3D"):
                text = decoded
        except Exception:
            pass
    if _HTML_FRAGMENT_RE.search(text):
        text = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
    text = _strip_nul(text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()

PUBLIC_EMAIL_DOMAINS: frozenset[str] = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "yahoo.com",
        "yahoo.co.in",
        "yahoo.in",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "msn.com",
        "icloud.com",
        "me.com",
        "mac.com",
        "proton.me",
        "protonmail.com",
        "aol.com",
        "zoho.com",
        "yandex.com",
        "gmx.com",
        "mail.com",
        "rediffmail.com",
        "pm.me",
        "tutanota.com",
        "fastmail.com",
        "hey.com",
    }
)

ATS_HOST_SUFFIXES: tuple[str, ...] = (
    "myworkdayjobs.com",
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "smartrecruiters.com",
    "eightfold.ai",
    "icims.com",
    "taleo.net",
    "bamboohr.com",
    "workable.com",
    "recruitee.com",
    "breezy.hr",
    "jobvite.com",
    "successfactors.com",
    "ultipro.com",
    "dayforcehcm.com",
    "linkedin.com",
    "indeed.com",
    "naukri.com",
)

_CAREERS_SUBDOMAIN_PREFIXES = ("careers.", "jobs.", "apply.", "boards.", "talent.", "recruiting.")


def _strip_header_newlines(value: str | None) -> str:
    """Remove CR/LF (and unicode line separators) and NUL bytes that break RFC/DB parsers."""
    if not value:
        return ""
    return re.sub(r"[\r\n\u2028\u2029\x0b\x0c]+", " ", _strip_nul(value)).strip()


def _decode_header_value(value: str | None) -> str:
    """Decode RFC 2047 encoded-words then strip header newlines."""
    if not value:
        return ""
    try:
        from email.header import decode_header, make_header

        decoded = str(make_header(decode_header(value)))
    except Exception:
        decoded = value
    return _strip_header_newlines(decoded)


def normalize_email(raw: str | None) -> str:
    """Normalize an email address to lowercase trimmed form, or '' if invalid."""
    if not raw:
        return ""
    # Truncate at first CR/LF so "addr\r\nBcc:evil" cannot inject headers,
    # then drop any remaining control whitespace inside the address.
    val = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n", 1)[0]
    val = re.sub(r"[\t\u2028\u2029\x0b\x0c]+", "", val).strip().lower()
    if val.startswith("mailto:"):
        val = val[7:].strip()
    val = val.strip("<>\"' ")
    if not val or "@" not in val or len(val) > 320:
        return ""
    if not _EMAIL_RE.match(val):
        return ""
    local, domain = val.rsplit("@", 1)
    norm_domain = normalize_domain(domain)
    if not norm_domain:
        return ""
    return f"{local}@{norm_domain}"


def normalize_domain(raw: str | None) -> str:
    """Normalize a hostname/domain or email domain to lowercase ASCII IDNA without leading www."""
    if not raw:
        return ""
    val = raw.strip().lower()
    if "@" in val:
        val = val.rsplit("@", 1)[1]
    elif "://" in val:
        val = urlparse(val).hostname or ""
    val = val.split(":")[0].strip(".").strip()
    if val.startswith("www."):
        val = val[4:]
    if not val or "." not in val or len(val) > 255:
        return ""
    try:
        val = val.encode("idna").decode("ascii")
    except UnicodeError:
        return ""
    if not re.match(r"^[a-z0-9-]+(?:\.[a-z0-9-]+)+$", val):
        return ""
    return val


def is_public_email_domain(domain: str | None) -> bool:
    norm = normalize_domain(domain)
    return bool(norm and norm in PUBLIC_EMAIL_DOMAINS)


def is_ats_host(domain: str | None) -> bool:
    norm = normalize_domain(domain)
    if not norm:
        return False
    return any(norm == suf or norm.endswith(f".{suf}") for suf in ATS_HOST_SUFFIXES)


def extract_company_domain_from_careers_url(url: str | None) -> str | None:
    """Derive a clean corporate domain from a company's careers URL, ignoring ATS/public hosts."""
    norm = normalize_domain(url)
    if not norm or is_public_email_domain(norm) or is_ats_host(norm):
        return None
    for prefix in _CAREERS_SUBDOMAIN_PREFIXES:
        if norm.startswith(prefix):
            stripped = norm[len(prefix) :]
            if "." in stripped and len(stripped.split(".")) >= 2:
                norm = stripped
            break
    if is_public_email_domain(norm) or is_ats_host(norm):
        return None
    return norm


def normalize_subject(subject: str | None) -> str:
    if not subject:
        return ""
    cleaned = _SUBJECT_PREFIX_RE.sub("", subject.strip())
    return re.sub(r"\s+", " ", cleaned).strip()


def normalize_message_id(raw: str | None) -> str | None:
    if not raw:
        return None
    m = _MSG_ID_TOKEN_RE.search(raw.strip())
    if m:
        return f"<{m.group(1).strip().lower()}>"
    cleaned = raw.strip().strip("<>").strip().lower()
    if "@" in cleaned and " " not in cleaned:
        return f"<{cleaned}>"
    return None


def parse_references(raw: str | None) -> list[str]:
    if not raw:
        return []
    found = _MSG_ID_TOKEN_RE.findall(raw)
    if found:
        return [f"<{x.strip().lower()}>" for x in found if x.strip()]
    out: list[str] = []
    for part in raw.split():
        norm = normalize_message_id(part)
        if norm:
            out.append(norm)
    return out


def sanitize_email_html(raw_html: str | None) -> str | None:
    """Strip unsafe tags, inline event handlers, and NUL bytes from email HTML."""
    if not raw_html or not raw_html.strip():
        return None
    soup = BeautifulSoup(_strip_nul(raw_html)[:MAX_BODY_HTML_CHARS], "html.parser")
    for tag in soup(["script", "style", "iframe", "object", "embed", "form", "meta", "link"]):
        tag.decompose()
    for el in soup.find_all(True):
        for attr in list(el.attrs):
            low = attr.lower()
            if low.startswith("on") or low == "srcdoc":
                del el.attrs[attr]
            elif low in ("href", "src"):
                val = str(el.attrs.get(attr) or "").strip().lower()
                if val.startswith(("javascript:", "vbscript:", "data:text/html")):
                    del el.attrs[attr]
    cleaned = _strip_nul(str(soup)).strip()
    return cleaned[:MAX_BODY_HTML_CHARS] if cleaned else None


@dataclass
class ParsedParticipant:
    role: str
    email_address: str
    normalized_email: str
    display_name: str | None
    domain: str


@dataclass
class ParsedAttachment:
    filename: str
    content_type: str
    size_bytes: int
    imap_part_id: str | None = None


@dataclass
class ParsedEmail:
    rfc_message_id: str | None
    fallback_fingerprint: str
    in_reply_to: str | None
    references: list[str]
    from_email: str
    from_name: str | None
    reply_to_email: str | None
    return_path_email: str | None
    subject: str
    subject_normalized: str
    snippet: str
    body_text: str
    body_html_sanitized: str | None
    sent_at: datetime | None
    participants: list[ParsedParticipant] = field(default_factory=list)
    attachments: list[ParsedAttachment] = field(default_factory=list)
    is_bounce: bool = False
    is_auto_reply: bool = False
    failed_recipients: list[str] = field(default_factory=list)
    raw_headers: dict[str, Any] = field(default_factory=dict)


def _extract_addresses(msg: StdEmailMessage, header_name: str) -> list[tuple[str | None, str]]:
    vals = msg.get_all(header_name, [])
    if not vals:
        return []
    out: list[tuple[str | None, str]] = []
    for name, addr in getaddresses([str(v) for v in vals]):
        norm = normalize_email(addr)
        if norm:
            clean_name = _decode_header_value(name) or None
            out.append((clean_name, norm))
    return out


_DSN_RECIPIENT_RE = re.compile(
    r"(?:Final|Original)-Recipient\s*:\s*(?:rfc822\s*;\s*)?<?([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})>?",
    re.IGNORECASE,
)


def _extract_failed_recipients(msg: StdEmailMessage, body_text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()

    def _add(raw_addr: str) -> None:
        norm = normalize_email(raw_addr)
        if norm and norm not in seen:
            seen.add(norm)
            found.append(norm)

    for raw_hdr in msg.get_all("X-Failed-Recipients", []):
        for part in str(raw_hdr).split(","):
            _add(part)

    for part in msg.walk():
        if (part.get_content_type() or "").lower() == "message/delivery-status":
            try:
                part_text = part.as_string()
            except Exception:
                raw_part = part.get_payload(decode=True) or b""
                part_text = raw_part.decode("utf-8", errors="replace")
            for match in _DSN_RECIPIENT_RE.finditer(part_text):
                _add(match.group(1))

    if body_text:
        for match in _DSN_RECIPIENT_RE.finditer(body_text):
            _add(match.group(1))

    return found


def _detect_bounce(
    msg: StdEmailMessage,
    from_email: str,
    subject: str,
    body_text: str,
    failed_recipients: list[str] | None = None,
) -> bool:
    low_from = from_email.lower()
    low_subj = subject.lower()
    low_body = body_text[:2000].lower()
    ctype = (msg.get_content_type() or "").lower()
    if ctype == "multipart/report" and "delivery-status" in str(msg.get("Content-Type") or "").lower():
        return True
    if any((part.get_content_type() or "").lower() == "message/delivery-status" for part in msg.walk()):
        return True
    if any(x in low_from for x in ("mailer-daemon@", "postmaster@")) and any(
        k in low_subj or k in low_body
        for k in ("undeliverable", "delivery status", "delivery failure", "returned mail", "550 ")
    ):
        return True
    if msg.get("X-Failed-Recipients") or failed_recipients:
        return True
    return False


def _detect_auto_reply(msg: StdEmailMessage, subject: str) -> bool:
    auto_sub = str(msg.get("Auto-Submitted") or "").strip().lower()
    if auto_sub and auto_sub != "no":
        return True
    if msg.get("X-Autoreply") or msg.get("X-Autorespond"):
        return True
    low_subj = subject.lower()
    if any(k in low_subj for k in ("out of office", "automatic reply", "auto-reply", "vacation reply")):
        return True
    return False


def _load_email_message(raw_bytes: bytes) -> StdEmailMessage:
    """Load RFC bytes with a policy that tolerates real-world From/To header junk.

    Python 3.12+ ``email.policy.default`` raises
    ``ValueError: invalid arguments; address parts cannot contain CR or LF``
    when a display-name embeds encoded CR/LF (common in spam/broken clients).
    Prefer default for structured headers, but fall back to compat32 so IMAP sync
    does not abort an entire account on one bad message.
    """
    try:
        msg = email.message_from_bytes(raw_bytes, policy=email.policy.default)
        # Materialize address headers that may raise during lazy parse.
        for header in ("From", "To", "Cc", "Bcc", "Reply-To", "Return-Path"):
            _ = msg.get_all(header, [])
        return msg
    except (ValueError, TypeError):
        return email.message_from_bytes(raw_bytes, policy=email.policy.compat32)


def parse_rfc_email_message(raw_bytes: bytes) -> ParsedEmail:
    """Parse raw RFC 5322 email bytes into normalized fields, participants, and attachment metadata."""
    msg = _load_email_message(raw_bytes)

    rfc_message_id = normalize_message_id(msg.get("Message-ID"))
    in_reply_to = normalize_message_id(msg.get("In-Reply-To"))
    references = parse_references(msg.get("References"))

    from_list = _extract_addresses(msg, "From")
    from_name, from_email = from_list[0] if from_list else (None, "unknown@invalid.local")

    reply_to_list = _extract_addresses(msg, "Reply-To")
    reply_to_email = reply_to_list[0][1] if reply_to_list else None

    return_path_list = _extract_addresses(msg, "Return-Path")
    return_path_email = return_path_list[0][1] if return_path_list else None

    subject = _strip_nul(str(msg.get("Subject") or "")).strip()[:1024]
    subject_norm = _strip_nul(normalize_subject(subject))[:512]

    sent_at: datetime | None = None
    raw_date = msg.get("Date")
    if raw_date:
        try:
            dt = parsedate_to_datetime(str(raw_date))
            if dt is not None:
                sent_at = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        except (TypeError, ValueError, IndexError):
            sent_at = None

    text_parts: list[str] = []
    html_parts: list[str] = []
    attachments: list[ParsedAttachment] = []

    if msg.is_multipart():
        for idx, part in enumerate(msg.walk(), start=1):
            if part.is_multipart():
                continue
            disp = (part.get_content_disposition() or "").lower()
            filename = part.get_filename()
            ctype = (part.get_content_type() or "application/octet-stream").lower()
            if ctype in ("message/delivery-status", "text/rfc822-headers", "application/pgp-signature"):
                continue
            if disp == "attachment" or (filename and ctype not in ("text/plain", "text/html")):
                payload = part.get_payload(decode=True) or b""
                attachments.append(
                    ParsedAttachment(
                        filename=_strip_nul(str(filename or f"attachment-{idx}"))[:512],
                        content_type=_strip_nul(ctype)[:160],
                        size_bytes=len(payload),
                        imap_part_id=str(idx),
                    )
                )
                continue
            try:
                content = part.get_content()
            except Exception:
                raw_part = part.get_payload(decode=True) or b""
                content = raw_part.decode("utf-8", errors="replace")
            if not isinstance(content, str):
                content = str(content)
            if ctype == "text/plain":
                text_parts.append(content)
            elif ctype == "text/html":
                html_parts.append(content)
    else:
        ctype = (msg.get_content_type() or "text/plain").lower()
        try:
            content = msg.get_content()
        except Exception:
            raw_part = msg.get_payload(decode=True) or b""
            content = raw_part.decode("utf-8", errors="replace")
        if not isinstance(content, str):
            content = str(content)
        if ctype == "text/html":
            html_parts.append(content)
        else:
            text_parts.append(content)

    raw_html = "\n".join(html_parts).strip() if html_parts else None
    sanitized_html = sanitize_email_html(raw_html)

    body_text = "\n".join(_clean_plain_body(p) for p in text_parts if p and p.strip()).strip()
    if not body_text and sanitized_html:
        body_text = BeautifulSoup(sanitized_html, "html.parser").get_text(" ", strip=True)
    elif body_text:
        body_text = _clean_plain_body(body_text)
    body_text = _strip_nul(body_text)[:MAX_BODY_TEXT_CHARS]
    snippet = _strip_nul(re.sub(r"\s+", " ", body_text).strip())[:MAX_SNIPPET_CHARS]

    participants: list[ParsedParticipant] = []
    seen_role_email: set[tuple[str, str]] = set()
    for role, header_name in (
        ("from", "From"),
        ("to", "To"),
        ("cc", "Cc"),
        ("bcc", "Bcc"),
        ("reply_to", "Reply-To"),
    ):
        for disp_name, addr in _extract_addresses(msg, header_name):
            key = (role, addr)
            if key in seen_role_email:
                continue
            seen_role_email.add(key)
            dom = normalize_domain(addr)
            if not dom:
                continue
            participants.append(
                ParsedParticipant(
                    role=role,
                    email_address=addr,
                    normalized_email=addr,
                    display_name=disp_name[:255] if disp_name else None,
                    domain=dom,
                )
            )

    failed_recipients = _extract_failed_recipients(msg, body_text)
    is_bounce = _detect_bounce(
        msg, from_email, subject, body_text, failed_recipients=failed_recipients
    )
    is_auto = _detect_auto_reply(msg, subject)

    fp_seed = f"{from_email}|{subject_norm}|{sent_at.isoformat() if sent_at else ''}|{body_text[:400]}"
    fallback_fp = hashlib.sha256(fp_seed.encode("utf-8", errors="replace")).hexdigest()

    raw_headers: dict[str, Any] = {}
    for h in (
        "Message-ID",
        "In-Reply-To",
        "References",
        "Subject",
        "Date",
        "From",
        "To",
        "Cc",
        "Reply-To",
        "Return-Path",
        "Auto-Submitted",
        "X-Failed-Recipients",
    ):
        v = msg.get(h)
        if v is not None:
            raw_headers[h] = _strip_nul(str(v))[:1000]

    return ParsedEmail(
        rfc_message_id=_strip_nul_opt(rfc_message_id),
        fallback_fingerprint=fallback_fp,
        in_reply_to=_strip_nul_opt(in_reply_to),
        references=[_strip_nul(r) for r in references if _strip_nul(r)],
        from_email=_strip_nul(from_email),
        from_name=_strip_nul_opt(from_name[:255] if from_name else None),
        reply_to_email=_strip_nul_opt(reply_to_email),
        return_path_email=_strip_nul_opt(return_path_email),
        subject=subject,
        subject_normalized=subject_norm,
        snippet=snippet,
        body_text=body_text,
        body_html_sanitized=sanitized_html,
        sent_at=sent_at or utcnow(),
        participants=participants,
        attachments=attachments,
        is_bounce=is_bounce,
        is_auto_reply=is_auto,
        failed_recipients=failed_recipients,
        raw_headers=raw_headers,
    )


def extract_job_signals(
    subject: str,
    body_text: str,
    *,
    is_bounce: bool = False,
    is_auto_reply: bool = False,
) -> dict[str, Any]:
    """Extract requisition IDs and preliminary job-email category deterministically."""
    if is_bounce:
        return {"req_ids": [], "category": "bounce"}
    if is_auto_reply:
        return {"req_ids": [], "category": "auto_reply"}

    combined = f"{subject}\n{body_text[:4000]}"
    low = combined.lower()

    req_ids: list[str] = []
    for match in _REQ_ID_RE.finditer(combined):
        tok = match.group(0).strip().upper()
        if tok not in req_ids:
            req_ids.append(tok)

    has_job_context = bool(
        req_ids
        or any(
            ctx in low
            for ctx in (
                "application",
                "applied",
                "candidate",
                "candidacy",
                "position",
                "role",
                "opening",
                "interview",
                "hiring",
                "career",
                "referral",
            )
        )
    )

    category = "generic"
    if any(k in low for k in ("offer letter", "pleased to offer", "employment offer")):
        category = "offer"
    elif any(
        k in low
        for k in (
            "interview invitation",
            "schedule an interview",
            "interview scheduled",
            "technical interview",
            "phone screen",
        )
    ):
        category = "interview_invitation"
    elif any(
        k in low
        for k in ("coding assessment", "hackerrank", "codility", "online assessment", "take-home")
    ):
        category = "assessment"
    elif has_job_context and any(
        k in low
        for k in ("unfortunately", "not moving forward", "other candidates", "regret to inform")
    ):
        category = "rejection"
    elif any(k in low for k in ("referred you", "submitted a referral", "happy to refer")):
        category = "referral_offered"
    elif any(
        k in low
        for k in ("thank you for applying", "application received", "we received your application")
    ):
        category = "application_confirmation"
    elif any(
        k in low for k in ("reaching out about", "exciting opportunity", "recruiter", "talent acquisition")
    ):
        category = "recruiter_outreach"

    return {"req_ids": req_ids[:10], "category": category}
