"""Send existing MIME email through Gmail's HTTPS API with send-only OAuth."""

import base64
import json
import os
import threading
import time
from email.policy import SMTP
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_URL = "https://gmail.googleapis.com/gmail/v1/users"
ENV_KEYS = ("GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET", "GMAIL_REFRESH_TOKEN")
_lock = threading.Lock()
_cached = None


class GmailTransportError(Exception):
    pass


def _credentials():
    return tuple(os.getenv(key, "").strip() for key in ENV_KEYS)


def configured():
    return all(_credentials())


def _post(url, data, headers):
    try:
        request = Request(url, data=data, headers=headers, method="POST")
        with urlopen(request, timeout=10) as response:
            return json.load(response)
    except Exception:
        # Do not expose tokens, recipient details or provider response bodies.
        raise GmailTransportError("Gmail API request failed.") from None


def _access_token():
    global _cached
    creds = _credentials()
    if not all(creds):
        raise GmailTransportError("Missing Gmail API credentials.")
    with _lock:
        now = time.monotonic()
        if _cached and _cached[0] == creds and now < _cached[2]:
            return _cached[1]
        client_id, secret, refresh = creds
        payload = urlencode({
            "client_id": client_id,
            "client_secret": secret,
            "refresh_token": refresh,
            "grant_type": "refresh_token",
        }).encode("ascii")
        result = _post(TOKEN_URL, payload, {
            "Content-Type": "application/x-www-form-urlencoded",
        })
        try:
            token = result["access_token"]
            expiry = int(result["expires_in"])
            if not isinstance(token, str) or not token or expiry <= 0:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise GmailTransportError("Invalid Gmail OAuth response.") from None
        _cached = (creds, token, now + max(0, expiry - 60))
        return token


def send(mail, sender):
    token = _access_token()
    raw = base64.urlsafe_b64encode(mail.as_bytes(policy=SMTP)).decode("ascii")
    result = _post(
        f"{GMAIL_URL}/{quote(sender, safe='')}/messages/send",
        json.dumps({"raw": raw}).encode("utf-8"),
        {"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
    )
    if not isinstance(result, dict) or not result.get("id"):
        raise GmailTransportError("Gmail API did not confirm sending.")
