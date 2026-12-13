"""Phase 1 tests: Gmail App Password account connection, bounded IMAP UID sync, and SMTP send/reconcile."""

from __future__ import annotations

from datetime import datetime
from email.message import EmailMessage as StdEmailMessage

import pytest
from sqlalchemy import select

from app.mail.adapters import (
    ConnectionCheckResult,
    FetchedRawMessage,
    FolderSyncResult,
    MailAuthenticationError,
    MailConnectionConfig,
    SendResult,
)
from app.mail.models import EmailMessage, EmailParticipant, EmailSyncState, EmailThread
from app.mail.send_service import send_and_record_email
from app.mail.sync_service import connect_email_account, sync_email_account
from app.services.auth_service import ensure_admin_user


class FakeMailAdapter:
    def __init__(self) -> None:
        self.fail_auth = False
        self.fail_imap = False
        self.fail_smtp = False
        self.fail_send_ambiguous = False
        self.reconcile_found = False
        self.sent_payloads: list[tuple[str, list[str], str]] = []
        self.appended_sent: list[bytes] = []
        self.inbox_messages: list[FetchedRawMessage] = []
        self.sent_messages: list[FetchedRawMessage] = []
        self.uidvalidity = 100

    async def test_connection(self, cfg: MailConnectionConfig) -> ConnectionCheckResult:
        if self.fail_auth:
            return ConnectionCheckResult(
                ok=False, imap_ok=False, smtp_ok=False, error=f"Auth failed for {cfg.email_address}"
            )
        imap_ok = not self.fail_imap
        smtp_ok = not self.fail_smtp
        err_parts: list[str] = []
        if self.fail_imap:
            err_parts.append("IMAP: Auth failed")
        if self.fail_smtp:
            err_parts.append("SMTP: Auth failed")
        return ConnectionCheckResult(
            ok=imap_ok and smtp_ok,
            imap_ok=imap_ok,
            smtp_ok=smtp_ok,
            folders=["INBOX", "[Gmail]/Sent Mail"] if imap_ok else [],
            error="; ".join(err_parts) if err_parts else None,
        )

    async def discover_folders(self, cfg: MailConnectionConfig) -> list[str]:
        if self.fail_auth:
            raise MailAuthenticationError("IMAP invalid credentials")
        return ["INBOX", "[Gmail]/Sent Mail"]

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
        if self.fail_auth:
            raise MailAuthenticationError("IMAP invalid credentials")
        pool = self.sent_messages if "sent" in folder_name.lower() else self.inbox_messages
        eff_last = 0 if (uidvalidity is not None and uidvalidity != self.uidvalidity) else last_uid
        new_msgs = [m for m in pool if m.uid > eff_last][:max_messages]
        highest = max([eff_last] + [m.uid for m in new_msgs])
        return FolderSyncResult(
            folder_name=folder_name,
            uidvalidity=self.uidvalidity,
            highest_uid=highest,
            messages=new_msgs,
        )

    async def send_message(
        self,
        cfg: MailConnectionConfig,
        *,
        raw_mime: bytes,
        from_addr: str,
        recipients: list[str],
        rfc_message_id: str,
    ) -> SendResult:
        if self.fail_send_ambiguous:
            return SendResult(
                accepted=False,
                rfc_message_id=rfc_message_id,
                error="Timeout after DATA",
                ambiguous=True,
            )
        self.sent_payloads.append((from_addr, recipients, rfc_message_id))
        return SendResult(accepted=True, rfc_message_id=rfc_message_id)

    async def append_sent(
        self, cfg: MailConnectionConfig, *, folder_name: str, raw_mime: bytes
    ) -> bool:
        self.appended_sent.append(raw_mime)
        return True

    async def find_sent_by_message_id(
        self, cfg: MailConnectionConfig, *, folder_name: str, rfc_message_id: str
    ) -> bool:
        return self.reconcile_found

    async def fetch_attachment(
        self, cfg: MailConnectionConfig, *, folder_name: str, imap_uid: int, part_id: str
    ):
        return None


def _make_raw_msg(
    *,
    msg_id: str,
    from_addr: str,
    to_addr: str,
    subject: str,
    body: str,
    in_reply_to: str | None = None,
    cc: str | None = None,
) -> bytes:
    msg = StdEmailMessage()
    msg["Message-ID"] = msg_id
    msg["From"] = from_addr
    msg["To"] = to_addr
    if cc:
        msg["Cc"] = cc
    msg["Subject"] = subject
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    msg.set_content(body)
    return msg.as_bytes()


@pytest.mark.asyncio
async def test_connect_and_incremental_uid_sync_with_threading(db_session):
    user, _ = await ensure_admin_user(db_session, "syncuser", "StrongPass123!")
    adapter = FakeMailAdapter()
    adapter.fail_auth = True
    with pytest.raises(ValueError, match="Auth failed"):
        await connect_email_account(
            db_session,
            owner_id=user.id,
            email_address="me@gmail.com",
            app_password="bad pass",
            adapter=adapter,
        )

    adapter.fail_auth = False
    account, folders = await connect_email_account(
        db_session,
        owner_id=user.id,
        email_address="Me@Gmail.com",
        app_password="abcd efgh ijkl mnop",
        display_name="Koushik",
        adapter=adapter,
    )
    assert account.email_address == "me@gmail.com"
    assert account.encrypted_credential != "abcd efgh ijkl mnop"
    assert "INBOX" in folders

    # Seed an outbound message in Sent Mail and a reply in INBOX
    adapter.sent_messages.append(
        FetchedRawMessage(
            uid=10,
            raw_bytes=_make_raw_msg(
                msg_id="<sent-1@gmail.com>",
                from_addr="me@gmail.com",
                to_addr="emp@acme.com",
                subject="Referral inquiry for Backend Engineer",
                body="Hi, could you refer me?",
            ),
        )
    )
    adapter.inbox_messages.append(
        FetchedRawMessage(
            uid=20,
            raw_bytes=_make_raw_msg(
                msg_id="<reply-1@acme.com>",
                from_addr="Acme Employee <emp@acme.com>",
                to_addr="me@gmail.com",
                cc="hr@acme.com",
                subject="Re: Referral inquiry for Backend Engineer",
                body="Happy to refer you! Please share your resume.",
                in_reply_to="<sent-1@gmail.com>",
            ),
        )
    )

    res1 = await sync_email_account(db_session, account, adapter=adapter)
    assert res1["synced"] == 2

    # Second run with same UIDs syncs 0 duplicates
    res2 = await sync_email_account(db_session, account, adapter=adapter)
    assert res2["synced"] == 0

    # UIDVALIDITY change resets last_uid and deduplicates by Message-ID
    adapter.uidvalidity = 200
    res3 = await sync_email_account(db_session, account, adapter=adapter)
    assert res3["synced"] == 0
    assert res3["skipped"] == 2

    threads = (await db_session.execute(select(EmailThread))).scalars().all()
    assert len(threads) == 1
    assert threads[0].message_count == 2

    states = (await db_session.execute(select(EmailSyncState))).scalars().all()
    assert len(states) == 2


@pytest.mark.asyncio
async def test_send_captures_bcc_appends_sent_and_reconciles_timeout(db_session):
    user, _ = await ensure_admin_user(db_session, "senduser", "StrongPass123!")
    adapter = FakeMailAdapter()
    account, _ = await connect_email_account(
        db_session,
        owner_id=user.id,
        email_address="sender@gmail.com",
        app_password="abcd efgh ijkl mnop",
        adapter=adapter,
    )

    outcome = await send_and_record_email(
        db_session,
        account=account,
        to_email="recruiter@nvidia.com",
        bcc_emails=["archive@mydomain.com"],
        subject="Backend Engineer Referral",
        body_text="Hello, I would love to apply.",
        adapter=adapter,
    )
    assert outcome.ok is True
    assert outcome.reconciled_from_sent is False
    assert len(adapter.appended_sent) == 1
    assert outcome.email_message is not None

    bcc_rows = (
        await db_session.execute(
            select(EmailParticipant).where(
                EmailParticipant.email_message_id == outcome.email_message.id,
                EmailParticipant.role == "bcc",
            )
        )
    ).scalars().all()
    assert [b.normalized_email for b in bcc_rows] == ["archive@mydomain.com"]

    # Timeout where Gmail actually accepted into Sent Mail -> reconcile prevents retry duplicate
    adapter.fail_send_ambiguous = True
    adapter.reconcile_found = True
    outcome2 = await send_and_record_email(
        db_session,
        account=account,
        to_email="eng@nvidia.com",
        subject="Follow up",
        body_text="Checking in.",
        rfc_message_id="<fixed-msg-99@gmail.com>",
        adapter=adapter,
    )
    assert outcome2.ok is True
    assert outcome2.reconciled_from_sent is True
    # Only persisted once
    msgs = (
        await db_session.execute(
            select(EmailMessage).where(EmailMessage.rfc_message_id == "<fixed-msg-99@gmail.com>")
        )
    ).scalars().all()
    assert len(msgs) == 1


@pytest.mark.asyncio
async def test_sync_all_selectable_imap_folders_and_dedup(db_session):
    from app.mail.sync_service import _select_sync_folders

    ordered = _select_sync_folders(
        [
            "[Gmail]",
            "[Gmail]/Trash",
            "[Gmail]/Drafts",
            "[Gmail]/All Mail",
            "[Gmail]/Spam",
            "Jobs",
            "[Gmail]/Sent Mail",
            "INBOX",
        ],
        "[Gmail]/Sent Mail",
    )
    assert ordered == [
        "INBOX",
        "[Gmail]/Sent Mail",
        "Jobs",
        "[Gmail]/Spam",
        "[Gmail]/All Mail",
    ]

    class MultiFolderAdapter(FakeMailAdapter):
        def __init__(self) -> None:
            super().__init__()
            self.folder_msgs: dict[str, list[FetchedRawMessage]] = {}

        async def test_connection(self, cfg: MailConnectionConfig) -> ConnectionCheckResult:
            return ConnectionCheckResult(
                ok=True,
                imap_ok=True,
                smtp_ok=True,
                folders=list(self.folder_msgs.keys()),
            )

        async def discover_folders(self, cfg: MailConnectionConfig) -> list[str]:
            return list(self.folder_msgs.keys())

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
            pool = self.folder_msgs.get(folder_name, [])
            new_msgs = [m for m in pool if m.uid > last_uid][:max_messages]
            highest = max([last_uid] + [m.uid for m in new_msgs])
            return FolderSyncResult(
                folder_name=folder_name,
                uidvalidity=100,
                highest_uid=highest,
                messages=new_msgs,
            )

    user, _ = await ensure_admin_user(db_session, "folderuser", "StrongPass123!")
    mf = MultiFolderAdapter()
    shared_inbox_raw = _make_raw_msg(
        msg_id="<shared-1@corp.com>",
        from_addr="hr@corp.com",
        to_addr="f@gmail.com",
        subject="Inbox Hello",
        body="In inbox and all mail.",
    )
    spam_raw = _make_raw_msg(
        msg_id="<spam-1@corp.com>",
        from_addr="recruiter@corp.com",
        to_addr="f@gmail.com",
        subject="Recruiter Spam Folder",
        body="Interview invite landed in spam.",
    )
    archived_raw = _make_raw_msg(
        msg_id="<arch-1@corp.com>",
        from_addr="eng@corp.com",
        to_addr="f@gmail.com",
        subject="Archived Referral",
        body="Only in All Mail.",
    )
    mf.folder_msgs = {
        "INBOX": [FetchedRawMessage(uid=10, raw_bytes=shared_inbox_raw)],
        "[Gmail]/Sent Mail": [],
        "[Gmail]/Spam": [FetchedRawMessage(uid=20, raw_bytes=spam_raw)],
        "[Gmail]/All Mail": [
            FetchedRawMessage(uid=30, raw_bytes=shared_inbox_raw),
            FetchedRawMessage(uid=31, raw_bytes=archived_raw),
        ],
        "[Gmail]/Trash": [
            FetchedRawMessage(
                uid=40,
                raw_bytes=_make_raw_msg(
                    msg_id="<trash-1@corp.com>",
                    from_addr="x@corp.com",
                    to_addr="f@gmail.com",
                    subject="Deleted",
                    body="Should not sync.",
                ),
            )
        ],
    }
    acct, _ = await connect_email_account(
        db_session,
        owner_id=user.id,
        email_address="f@gmail.com",
        app_password="abcd efgh ijkl mnop",
        adapter=mf,
    )
    res = await sync_email_account(db_session, acct, adapter=mf)
    assert res["synced"] == 3

    saved = (
        (
            await db_session.execute(
                select(EmailMessage).where(EmailMessage.email_account_id == acct.id)
            )
        )
        .scalars()
        .all()
    )
    by_mid = {m.rfc_message_id: m.folder_name for m in saved}
    assert by_mid["<shared-1@corp.com>"] == "INBOX"
    assert by_mid["<spam-1@corp.com>"] == "[Gmail]/Spam"
    assert by_mid["<arch-1@corp.com>"] == "[Gmail]/All Mail"
    assert "<trash-1@corp.com>" not in by_mid
