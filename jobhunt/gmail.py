"""Optional: put approved emails into your Gmail DRAFTS folder (it never sends).

Setup (one time):
1. pip install -r requirements-gmail.txt
2. Google Cloud Console -> new project -> enable "Gmail API" -> OAuth consent screen (External, add yourself
   as a test user) -> Credentials -> Create OAuth client ID -> "Desktop app" -> download the JSON.
3. Save it as data/gmail_credentials.json, set outreach.use_gmail_drafts: true in config.yaml.
4. The first run opens a browser to sign in; the token is saved to data/gmail_token.json (keep it private).
"""
import base64
import mimetypes
from email.message import EmailMessage
from pathlib import Path

from .config import get_settings

SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]  # create drafts only; cannot read your inbox


def _service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    d = get_settings().data_dir
    token, secret = d / "gmail_token.json", d / "gmail_credentials.json"
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not secret.exists():
                raise RuntimeError("data/gmail_credentials.json not found (see jobhunt/gmail.py for setup)")
            creds = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES).run_local_server(port=0)
        token.write_text(creds.to_json(), encoding="utf-8")
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def create_draft(to: str, subject: str, body: str, attachment: str | None = None):
    msg = EmailMessage()
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    if attachment:
        p = Path(attachment)
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        maintype, subtype = ctype.split("/", 1)
        msg.add_attachment(p.read_bytes(), maintype=maintype, subtype=subtype, filename=p.name)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    return _service().users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()
