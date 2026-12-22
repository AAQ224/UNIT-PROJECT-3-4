# Gmail API — Yemnak

Render Free blocks SMTP; the existing notification service now supports HTTPS sending.
Default local transport is still SMTP.

1. Create/select a Google Cloud project; enable Gmail API and keep Standard Tier.
2. Google Auth Platform: create an External OAuth app for educational testing. Add the Yemnak Gmail account as a test user.
3. Add only the scope https://www.googleapis.com/auth/gmail.send.
4. Create OAuth client type Desktop app. Download the JSON to your private Downloads folder, not Git.
5. In the Yemnak manage.py directory:

    python -m pip install google-auth-oauthlib
    python scripts/gmail_authorize.py "C:\path\to\downloaded-client.json"

Approve using the SAME Gmail account configured as EMAIL_HOST_USER. The one-time helper creates an ignored .env.gmail file; it is not loaded into local Django settings. Never commit or share it.

Render environment variables:
- YEMNAK_EMAIL_TRANSPORT=gmail_api
- GMAIL_CLIENT_ID
- GMAIL_CLIENT_SECRET
- GMAIL_REFRESH_TOKEN
- EMAIL_HOST_USER (the authorized Gmail address)
- DEFAULT_FROM_EMAIL (same address with Yemnak display name)
- YEMNAK_EMAIL_ENABLED=1 (after live verification)
- YEMNAK_EMAIL_ALLOWED_RECIPIENTS (start with authorized test addresses)
- YEMNAK_PUBLIC_BASE_URL (the actual HTTPS deployment)
- YEMNAK_EMAIL_ACTION_SECRET (independent random secret)
- YEMNAK_EMAIL_ACTIONS_ENABLED=1 (after HTTPS validation)

EMAIL_HOST_PASSWORD is not needed by gmail_api. Never share secrets or send them in screenshots. The OAuth testing refresh token can expire after seven days; renewal uses the same script with --replace, then update Render. For longer operation review Google's consent and verification requirements. Standard Tier has quotas and Gmail sending limits.

Use the existing admin send-test-email action for end-to-end verification; the old SMTP badge wording may remain in the dashboard.
