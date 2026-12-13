"""Mail provider adapter interface and Gmail App Password IMAP/SMTP implementation."""

from __future__ import annotations

import asyncio
import imaplib
import logging
import smtplib
import ssl
import time
from dataclasses import dataclass, field
from datetime import datetime
from email.message import EmailMessage as StdEmailMessage
from typing import Protocol

from app.logging_config import redact_secrets

logger = logging.getLogger(__name__)


class MailAuthenticationError(RuntimeError):
    """Raised when IMAP/SMTP rejects account credentials (do not retry blindly)."""


class MailAmbiguousSendError(RuntimeError):
    """Raised when SMTP timed out or dropped mid-handshake after DATA submission."""


@dataclass(frozen=True)
class MailConnectionConfig:
    provider: str
    email_address: str
    secret: str
    imap_host: str = "imap.gmail.com"
    imap_port: int = 993
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    use_tls: bool = True

    @property
    def effective_secret(self) -> str:
        # Google App Passwords are displayed in 4-char space-separated groups.
        if self.provider == "gmail_app_password":
            return self.secret.replace(" ", "").strip()
        return self.secret.strip()


@dataclass
class ConnectionCheckResult:
    ok: bool
    imap_ok: bool
    smtp_ok: bool
    folders: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass
class FetchedRawMessage:
    uid: int
    raw_bytes: bytes


@dataclass
class FolderSyncResult:
    folder_name: str
    uidvalidity: int | None
    highest_uid: int
    messages: list[FetchedRawMessage] = field(default_factory=list)


@dataclass
class SendResult:
    accepted: bool
    rfc_message_id: str
    error: str | None = None
    ambiguous: bool = False


class MailProviderAdapter(Protocol):
    async def test_connection(self, cfg: MailConnectionConfig) -> ConnectionCheckResult: ...

    async def discover_folders(self, cfg: MailConnectionConfig) -> list[str]: ...

    async def sync_folder(
        self,
        cfg: MailConnectionConfig,
        *,
        folder_name: str,
        uidvalidity: int | None,
        last_uid: int,
        since_date: datetime | None,
        max_messages: int = 200,
    ) -> FolderSyncResult: ...

    async def send_message(
        self,
        cfg: MailConnectionConfig,
        *,
        raw_mime: bytes,
        from_addr: str,
        recipients: list[str],
        rfc_message_id: str,
    ) -> SendResult: ...

    async def append_sent(
        self,
        cfg: MailConnectionConfig,
        *,
        folder_name: str,
        raw_mime: bytes,
    ) -> bool: ...

    async def find_sent_by_message_id(
        self,
        cfg: MailConnectionConfig,
        *,
        folder_name: str,
        rfc_message_id: str,
    ) -> bool: ...

    async def fetch_attachment(
        self,
        cfg: MailConnectionConfig,
        *,
        folder_name: str,
        imap_uid: int,
        part_id: str,
    ) -> tuple[str, str, bytes] | None: ...


def _scrub(err: object, secret: str) -> str:
    return redact_secrets(f"{type(err).__name__}: {err}", extra_secrets=(secret,))


def _parse_uidvalidity(imap: imaplib.IMAP4_SSL) -> int | None:
    resp = imap.response("UIDVALIDITY")
    if resp and len(resp) > 1 and resp[1]:
        try:
            raw = resp[1][0]
            val = raw.decode("ascii", errors="ignore") if isinstance(raw, bytes) else str(raw)
            return int(val.strip())
        except (ValueError, TypeError):
            return None
    return None


def _open_imap(cfg: MailConnectionConfig, timeout_s: float = 20.0) -> imaplib.IMAP4_SSL:
    ctx = ssl.create_default_context()
    imap = imaplib.IMAP4_SSL(cfg.imap_host, cfg.imap_port, ssl_context=ctx, timeout=timeout_s)
    try:
        imap.login(cfg.email_address, cfg.effective_secret)
    except imaplib.IMAP4.error as exc:
        try:
            imap.logout()
        except Exception:
            pass
        raise MailAuthenticationError(_scrub(exc, cfg.secret)) from exc
    return imap


def _open_smtp(cfg: MailConnectionConfig, timeout_s: float = 25.0) -> smtplib.SMTP:
    ctx = ssl.create_default_context()
    if cfg.smtp_port == 465 and cfg.use_tls:
        smtp: smtplib.SMTP = smtplib.SMTP_SSL(
            cfg.smtp_host, cfg.smtp_port, timeout=timeout_s, context=ctx
        )
    else:
        smtp = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=timeout_s)
        if cfg.use_tls:
            smtp.starttls(context=ctx)
    try:
        smtp.login(cfg.email_address, cfg.effective_secret)
    except smtplib.SMTPAuthenticationError as exc:
        try:
            smtp.quit()
        except Exception:
            pass
        raise MailAuthenticationError(_scrub(exc, cfg.secret)) from exc
    return smtp


def _extract_folder_names_sync(imap: imaplib.IMAP4_SSL) -> list[str]:
    status, lines = imap.list()
    if status != "OK" or not lines:
        return ["INBOX"]
    folders: list[str] = []
    for raw in lines:
        text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
        flags_end = text.find(")")
        flags = text[:flags_end].lower() if "(" in text and flags_end > 0 else ""
        if "\\noselect" in flags:
            continue
        if ' "/" ' in text:
            name = text.split(' "/" ', 1)[1].strip().strip('"')
        elif " " in text:
            name = text.rsplit(" ", 1)[-1].strip().strip('"')
        else:
            continue
        if name and name not in folders:
            folders.append(name)
    return folders or ["INBOX"]


class GmailImapSmtpAdapter:
    """Production IMAP4_SSL + SMTP adapter for Gmail App Passwords (and custom IMAP/SMTP)."""

    def __init__(self, *, timeout_s: float = 25.0) -> None:
        self.timeout_s = timeout_s

    async def test_connection(self, cfg: MailConnectionConfig) -> ConnectionCheckResult:
        def _run() -> ConnectionCheckResult:
            # Probe IMAP and SMTP independently. Outreach sending only needs SMTP;
            # a disabled/flaky IMAP must not hide a working send path.
            imap_ok = False
            smtp_ok = False
            folders: list[str] = []
            errors: list[str] = []

            try:
                imap = _open_imap(cfg, timeout_s=self.timeout_s)
                try:
                    folders = _extract_folder_names_sync(imap)
                    imap_ok = True
                finally:
                    try:
                        imap.logout()
                    except Exception:
                        pass
            except Exception as exc:
                errors.append(f"IMAP: {_scrub(exc, cfg.secret)}")

            try:
                smtp = _open_smtp(cfg, timeout_s=self.timeout_s)
                try:
                    smtp_ok = True
                finally:
                    try:
                        smtp.quit()
                    except Exception:
                        pass
            except Exception as exc:
                errors.append(f"SMTP: {_scrub(exc, cfg.secret)}")

            return ConnectionCheckResult(
                ok=imap_ok and smtp_ok,
                imap_ok=imap_ok,
                smtp_ok=smtp_ok,
                folders=folders,
                error="; ".join(errors) if errors else None,
            )

        return await asyncio.to_thread(_run)

    async def discover_folders(self, cfg: MailConnectionConfig) -> list[str]:
        def _run() -> list[str]:
            imap = _open_imap(cfg, timeout_s=self.timeout_s)
            try:
                return _extract_folder_names_sync(imap)
            finally:
                try:
                    imap.logout()
                except Exception:
                    pass

        return await asyncio.to_thread(_run)

    async def sync_folder(
        self,
        cfg: MailConnectionConfig,
        *,
        folder_name: str,
        uidvalidity: int | None,
        last_uid: int,
        since_date: datetime | None,
        max_messages: int = 200,
    ) -> FolderSyncResult:
        def _run() -> FolderSyncResult:
            imap = _open_imap(cfg, timeout_s=self.timeout_s)
            try:
                quoted = f'"{folder_name}"' if " " in folder_name and not folder_name.startswith('"') else folder_name
                sel_status, _ = imap.select(quoted, readonly=True)
                if sel_status != "OK":
                    return FolderSyncResult(
                        folder_name=folder_name,
                        uidvalidity=uidvalidity,
                        highest_uid=last_uid,
                        messages=[],
                    )

                server_uidvalidity = _parse_uidvalidity(imap)
                effective_last_uid = last_uid
                if uidvalidity is not None and server_uidvalidity is not None and uidvalidity != server_uidvalidity:
                    effective_last_uid = 0

                if effective_last_uid > 0:
                    criteria = f"UID {effective_last_uid + 1}:*"
                elif since_date is not None:
                    criteria = f"SINCE {since_date.strftime('%d-%b-%Y')}"
                else:
                    criteria = "ALL"

                status, data = imap.uid("SEARCH", None, criteria)
                if status != "OK" or not data or not data[0]:
                    return FolderSyncResult(
                        folder_name=folder_name,
                        uidvalidity=server_uidvalidity or uidvalidity,
                        highest_uid=effective_last_uid,
                        messages=[],
                    )

                uids = [
                    int(tok)
                    for tok in data[0].split()
                    if tok.isdigit() and int(tok) > effective_last_uid
                ]
                uids.sort()
                if max_messages > 0 and len(uids) > max_messages:
                    uids = (
                        uids[-max_messages:]
                        if effective_last_uid == 0
                        else uids[:max_messages]
                    )

                fetched: list[FetchedRawMessage] = []
                highest = max([effective_last_uid] + uids)
                for uid in uids:
                    f_status, f_data = imap.uid("FETCH", str(uid), "(BODY.PEEK[])")
                    if f_status != "OK" or not f_data:
                        continue
                    raw_bytes = b""
                    for item in f_data:
                        if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
                            raw_bytes = item[1]
                            break
                    if raw_bytes:
                        fetched.append(FetchedRawMessage(uid=uid, raw_bytes=raw_bytes))

                return FolderSyncResult(
                    folder_name=folder_name,
                    uidvalidity=server_uidvalidity or uidvalidity,
                    highest_uid=highest,
                    messages=fetched,
                )
            finally:
                try:
                    imap.logout()
                except Exception:
                    pass

        return await asyncio.to_thread(_run)

    async def send_message(
        self,
        cfg: MailConnectionConfig,
        *,
        raw_mime: bytes,
        from_addr: str,
        recipients: list[str],
        rfc_message_id: str,
    ) -> SendResult:
        def _run() -> SendResult:
            try:
                smtp = _open_smtp(cfg, timeout_s=self.timeout_s)
                try:
                    smtp.sendmail(from_addr, recipients, raw_mime)
                finally:
                    try:
                        smtp.quit()
                    except Exception:
                        pass
                return SendResult(accepted=True, rfc_message_id=rfc_message_id)
            except MailAuthenticationError as exc:
                return SendResult(
                    accepted=False,
                    rfc_message_id=rfc_message_id,
                    error=str(exc),
                    ambiguous=False,
                )
            except (TimeoutError, smtplib.SMTPServerDisconnected, OSError) as exc:
                return SendResult(
                    accepted=False,
                    rfc_message_id=rfc_message_id,
                    error=_scrub(exc, cfg.secret),
                    ambiguous=True,
                )
            except smtplib.SMTPResponseException as exc:
                ambiguous = exc.smtp_code >= 500 and "timeout" in str(exc).lower()
                return SendResult(
                    accepted=False,
                    rfc_message_id=rfc_message_id,
                    error=_scrub(exc, cfg.secret),
                    ambiguous=ambiguous,
                )
            except Exception as exc:
                return SendResult(
                    accepted=False,
                    rfc_message_id=rfc_message_id,
                    error=_scrub(exc, cfg.secret),
                    ambiguous=False,
                )

        return await asyncio.to_thread(_run)

    async def append_sent(
        self,
        cfg: MailConnectionConfig,
        *,
        folder_name: str,
        raw_mime: bytes,
    ) -> bool:
        def _run() -> bool:
            try:
                imap = _open_imap(cfg, timeout_s=self.timeout_s)
                try:
                    quoted = f'"{folder_name}"' if " " in folder_name and not folder_name.startswith('"') else folder_name
                    status, _ = imap.append(
                        quoted,
                        "\\Seen",
                        imaplib.Time2Internaldate(time.time()),
                        raw_mime,
                    )
                    return status == "OK"
                finally:
                    try:
                        imap.logout()
                    except Exception:
                        pass
            except Exception as exc:
                logger.warning(
                    "[Mail] Non-fatal Sent-folder append failed for %s: %s",
                    cfg.email_address,
                    _scrub(exc, cfg.secret),
                )
                return False

        return await asyncio.to_thread(_run)

    async def find_sent_by_message_id(
        self,
        cfg: MailConnectionConfig,
        *,
        folder_name: str,
        rfc_message_id: str,
    ) -> bool:
        def _run() -> bool:
            try:
                imap = _open_imap(cfg, timeout_s=self.timeout_s)
                try:
                    quoted = f'"{folder_name}"' if " " in folder_name and not folder_name.startswith('"') else folder_name
                    sel_status, _ = imap.select(quoted, readonly=True)
                    if sel_status != "OK":
                        return False
                    clean_id = rfc_message_id.strip()
                    status, data = imap.uid("SEARCH", None, f'HEADER Message-ID "{clean_id}"')
                    return status == "OK" and bool(data and data[0] and data[0].strip())
                finally:
                    try:
                        imap.logout()
                    except Exception:
                        pass
            except Exception:
                return False

        return await asyncio.to_thread(_run)

    async def fetch_attachment(
        self,
        cfg: MailConnectionConfig,
        *,
        folder_name: str,
        imap_uid: int,
        part_id: str,
    ) -> tuple[str, str, bytes] | None:
        def _run() -> tuple[str, str, bytes] | None:
            import email
            import email.policy

            imap = _open_imap(cfg, timeout_s=self.timeout_s)
            try:
                quoted = f'"{folder_name}"' if " " in folder_name and not folder_name.startswith('"') else folder_name
                sel_status, _ = imap.select(quoted, readonly=True)
                if sel_status != "OK":
                    return None
                f_status, f_data = imap.uid("FETCH", str(imap_uid), "(BODY.PEEK[])")
                if f_status != "OK" or not f_data:
                    return None
                raw_bytes = b""
                for item in f_data:
                    if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
                        raw_bytes = item[1]
                        break
                if not raw_bytes:
                    return None
                msg: StdEmailMessage = email.message_from_bytes(
                    raw_bytes, policy=email.policy.default
                )
                for idx, part in enumerate(msg.walk(), start=1):
                    if part.is_multipart():
                        continue
                    if str(idx) == str(part_id):
                        payload = part.get_payload(decode=True) or b""
                        fname = str(part.get_filename() or f"attachment-{idx}")
                        ctype = str(part.get_content_type() or "application/octet-stream")
                        return fname, ctype, payload
                return None
            finally:
                try:
                    imap.logout()
                except Exception:
                    pass

        return await asyncio.to_thread(_run)
