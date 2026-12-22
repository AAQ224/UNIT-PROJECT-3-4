import base64
import json
import os
from email import message_from_bytes
from email.message import EmailMessage
from unittest.mock import patch

from django.test import SimpleTestCase

from . import email_delivery, gmail_transport


class GmailTransportTests(SimpleTestCase):
    def test_gmail_api_sends_mime_and_reuses_token(self):
        mail = EmailMessage()
        mail["From"] = "sender@example.com"
        mail["To"] = "recipient@example.com"
        mail["Subject"] = "اختبار يمناك"
        mail.set_content("رسالة")
        mail.add_alternative("<p>رسالة</p>", subtype="html")
        env = dict(zip(gmail_transport.ENV_KEYS, ("fake-id", "fake-secret", "fake-refresh")))
        with patch.dict(os.environ, env), patch.object(gmail_transport, "_cached", None), patch.object(
            gmail_transport, "_post", side_effect=[{"access_token": "test", "expires_in": 3600}, {"id": "first"}, {"id": "second"}]
        ) as post:
            gmail_transport.send(mail, "sender@example.com")
            gmail_transport.send(mail, "sender@example.com")
        self.assertEqual(post.call_count, 3)
        url, body, headers = post.call_args_list[1].args
        self.assertTrue(url.endswith("/sender%40example.com/messages/send"))
        self.assertEqual(headers["Authorization"], "Bearer test")
        parsed = message_from_bytes(base64.urlsafe_b64decode(json.loads(body)["raw"]))
        self.assertTrue(parsed.is_multipart())

    def test_smtp_default_unchanged(self):
        with patch.dict(os.environ, {"EMAIL_HOST_USER": "sender@example.com", "EMAIL_HOST_PASSWORD": "example"}, clear=True):
            self.assertTrue(email_delivery.status()["configured"])

    def test_api_needs_all_credentials(self):
        env = {"EMAIL_HOST_USER": "sender@example.com", "YEMNAK_EMAIL_TRANSPORT": "gmail_api", "GMAIL_CLIENT_ID": "example"}
        with patch.dict(os.environ, env, clear=True):
            self.assertFalse(email_delivery.status()["configured"])
            os.environ.update(GMAIL_CLIENT_SECRET="example", GMAIL_REFRESH_TOKEN="example")
            self.assertTrue(email_delivery.status()["configured"])
