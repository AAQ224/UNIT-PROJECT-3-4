"""Create local, ignored Gmail OAuth environment values (one-time setup)."""

import argparse
import json
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("client_json", type=Path)
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    output = Path(__file__).resolve().parent.parent / ".env.gmail"
    if output.exists() and not args.replace:
        raise SystemExit("Private .env.gmail already exists. Use --replace only to renew it.")
    flow = InstalledAppFlow.from_client_secrets_file(
        str(args.client_json),
        scopes=["https://www.googleapis.com/auth/gmail.send"],
        autogenerate_code_verifier=True,
    )
    credentials = flow.run_local_server(
        host="localhost",
        port=0,
        prompt="consent",
        access_type="offline",
        authorization_prompt_message="Opening Google authorization in your browser.",
        success_message="Authorization received. You may close this tab.",
    )
    if not all((credentials.client_id, credentials.client_secret, credentials.refresh_token)):
        raise SystemExit("Google did not provide complete OAuth credentials.")
    values = {
        "YEMNAK_EMAIL_TRANSPORT": "gmail_api",
        "GMAIL_CLIENT_ID": credentials.client_id,
        "GMAIL_CLIENT_SECRET": credentials.client_secret,
        "GMAIL_REFRESH_TOKEN": credentials.refresh_token,
    }
    mode = "w" if args.replace else "x"
    with output.open(mode, encoding="utf-8") as file:
        for key, value in values.items():
            file.write(f"{key}={json.dumps(value)}\n")
    print("Private .env.gmail created. Copy its values into Render environment variables.")
    print("Do not share the file or commit it. Local SMTP remains unchanged.")


if __name__ == "__main__":
    main()
