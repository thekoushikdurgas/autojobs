import json
import ssl
import smtplib
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from jose import jwt
from sqlalchemy import create_engine, text

email = "durgassaha999@gmail.com"
pwd = "biriqjayhcxjnzpx"
ctx = ssl.create_default_context()
smtp = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=25, context=ctx)
smtp.login(email, pwd)
print("SMTP OK")
smtp.quit()

url = None
with open(r"e:\durgas\durgas_ai\Autojobs\backend\.env", encoding="utf-8") as f:
    for line in f:
        if line.startswith("SYNC_DATABASE_URL="):
            url = line.split("=", 1)[1].strip()
            break
        if line.startswith("DATABASE_URL=") and url is None:
            raw = line.split("=", 1)[1].strip()
            url = raw.replace("postgresql+asyncpg://", "postgresql+psycopg2://")

eng = create_engine(url, pool_pre_ping=True)
with eng.begin() as conn:
    row = conn.execute(
        text(
            "select id, email_address, status, left(coalesce(last_error,''), 80) "
            "from email_accounts where id=2"
        )
    ).fetchone()
    print("BEFORE", tuple(row) if row else None)
    conn.execute(
        text(
            "update email_accounts set status='active', last_error=null, updated_at=now() "
            "where id=2"
        )
    )
    row = conn.execute(
        text("select id, email_address, status, last_error from email_accounts where id=2")
    ).fetchone()
    print("AFTER", tuple(row) if row else None)

secret = None
with open(r"e:\durgas\durgas_ai\Autojobs\backend\.env", encoding="utf-8") as f:
    for line in f:
        if line.startswith("SECRET_KEY="):
            secret = line.split("=", 1)[1].strip()
            break

token = jwt.encode(
    {
        "sub": "2",
        "username": "koushikchandrasaha558",
        "role": "admin",
        "exp": datetime.now(timezone.utc) + timedelta(hours=2),
    },
    secret,
    algorithm="HS256",
)
BASE = "https://api.184-196-137-240.sslip.io"
opener = urllib.request.build_opener(
    urllib.request.HTTPSHandler(context=ssl.create_default_context())
)


def req(method, path, body=None, timeout=180):
    data = None
    headers = {"Accept": "application/json", "Cookie": f"autojobs_session={token}"}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    r = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with opener.open(r, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = raw[:800]
        return e.code, parsed


st, accts = req("GET", "/api/v1/email/accounts")
for a in accts:
    if a.get("id") == 2:
        print("API", {k: a.get(k) for k in ("id", "email_address", "status", "last_error")})

st, rp = req("GET", "/api/v1/outreach/messages?status=retry_pending&limit=1")
print("retry sample", st, rp[0] if isinstance(rp, list) and rp else rp)
if isinstance(rp, list) and rp:
    mid = rp[0]["id"]
    st, send = req("POST", f"/api/v1/outreach/messages/{mid}/send")
    print("SEND", st, send)
