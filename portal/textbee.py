import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


class TextBeeDeliveryError(Exception):
    pass


def _normalize_phone_number(phone_number):
    value = re.sub(r"[\s().-]", "", phone_number or "")
    if re.fullmatch(r"09\d{9}", value):
        return "+63" + value[1:]
    if re.fullmatch(r"639\d{9}", value):
        return "+" + value
    if re.fullmatch(r"\+?[1-9]\d{7,14}", value):
        return value if value.startswith("+") else "+" + value
    raise TextBeeDeliveryError("The profile mobile number must be in international format.")


def send_textbee_sms(phone_number, message):
    api_key = getattr(settings, "TEXTBEE_API_KEY", "")
    base_url = getattr(settings, "TEXTBEE_BASE_URL", "https://api.textbee.dev/api/v1").rstrip("/")
    if not api_key:
        raise ImproperlyConfigured("TEXTBEE_API_KEY must be configured to send SMS.")

    payload = json.dumps({
        "recipients": [_normalize_phone_number(phone_number)],
        "message": message,
    }).encode("utf-8")
    request = Request(
        f"{base_url}/gateway/send-sms",
        data=payload,
        headers={
            "x-api-key": api_key,
            "Content-Type": "application/json",
            "User-Agent": "DocuTrack/1.0",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=15) as response:
            if not 200 <= response.status < 300:
                raise TextBeeDeliveryError(
                    f"TextBee API returned HTTP {response.status}."
                )
            response.read()
    except HTTPError as exc:
        raise TextBeeDeliveryError(
            f"TextBee API rejected the SMS with HTTP {exc.code}."
        ) from exc
    except (URLError, TimeoutError) as exc:
        raise TextBeeDeliveryError("Could not connect to the TextBee API.") from exc
