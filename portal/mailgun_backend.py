import base64
import logging
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail.backends.base import BaseEmailBackend

log = logging.getLogger("portal.mail")


class MailgunDeliveryError(Exception):
    pass


class MailgunEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        messages = list(email_messages)
        if not messages:
            return 0

        sent = 0
        for message in messages:
            try:
                delivered = self._send(message)
            except MailgunDeliveryError:
                if not self.fail_silently:
                    raise
                log.exception("Mailgun API email delivery failed.")
                continue
            sent += int(delivered)
        return sent

    def _send(self, message):
        api_key = getattr(settings, "MAILGUN_API_KEY", "")
        domain = getattr(settings, "MAILGUN_DOMAIN", "")
        sender = message.from_email or settings.DEFAULT_FROM_EMAIL
        region = getattr(settings, "MAILGUN_REGION", "us").lower()
        if not api_key or not domain or not sender:
            raise ImproperlyConfigured(
                "MAILGUN_API_KEY, MAILGUN_DOMAIN, and DEFAULT_FROM_EMAIL must be configured."
            )
        if region not in ("us", "eu"):
            raise ImproperlyConfigured("MAILGUN_REGION must be either 'us' or 'eu'.")
        if message.attachments:
            raise MailgunDeliveryError("Mailgun backend does not support email attachments.")

        recipients = message.recipients()
        if not recipients:
            return False

        host = "api.eu.mailgun.net" if region == "eu" else "api.mailgun.net"
        url = f"https://{host}/v3/{domain}/messages"
        alternatives = getattr(message, "alternatives", [])
        html_body = next(
            (content for content, mimetype in alternatives if mimetype == "text/html"),
            None,
        )
        text_body = message.body
        if getattr(message, "content_subtype", "plain") == "html":
            html_body = message.body
            text_body = ""
        fields = {
            "from": sender,
            "subject": message.subject,
        }
        if text_body:
            fields["text"] = text_body
        if html_body:
            fields["html"] = html_body
        if message.to:
            fields["to"] = message.to
        if message.cc:
            fields["cc"] = message.cc
        if message.bcc:
            fields["bcc"] = message.bcc

        credentials = base64.b64encode(f"api:{api_key}".encode("utf-8")).decode("ascii")
        request = Request(
            url,
            data=urlencode(fields, doseq=True).encode("utf-8"),
            headers={
                "Authorization": f"Basic {credentials}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=15) as response:
                if not 200 <= response.status < 300:
                    raise MailgunDeliveryError(
                        f"Mailgun API returned HTTP {response.status}."
                    )
                response.read()
            return True
        except HTTPError as exc:
            raise MailgunDeliveryError(
                f"Mailgun API rejected the message with HTTP {exc.code}."
            ) from exc
        except URLError as exc:
            raise MailgunDeliveryError("Could not connect to the Mailgun API.") from exc
