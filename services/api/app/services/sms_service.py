import logging
import re

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)
FAST2SMS_URL = "https://www.fast2sms.com/dev/bulkV2"


class SMSDeliveryError(Exception):
    """Raised when the configured SMS provider cannot deliver a message."""


def normalize_indian_mobile_number(phone_number: str) -> str:
    digits = re.sub(r"\D", "", phone_number)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in "6789":
        raise ValueError("A valid Indian 10-digit mobile number is required.")
    return digits


def mask_mobile_number(phone_number: str) -> str:
    normalized = normalize_indian_mobile_number(phone_number)
    return f"******{normalized[-4:]}"


async def send_login_otp(phone_number: str, otp: str) -> None:
    phone = normalize_indian_mobile_number(phone_number)
    message = (
        f"Your Krishi Intelligence Grid login OTP is {otp}. "
        f"Valid for {settings.otp_expiry_minutes} minutes."
    )
    provider = settings.sms_provider.casefold()
    if provider == "console":
        logger.warning("FARMER LOGIN SMS OTP phone=%s otp=%s", phone, otp)
        return
    if provider != "fast2sms":
        raise SMSDeliveryError("SMS_PROVIDER must be either 'console' or 'fast2sms'.")
    if not settings.fast2sms_api_key:
        raise SMSDeliveryError("FAST2SMS_API_KEY is required when SMS_PROVIDER=fast2sms.")

    headers = {"authorization": settings.fast2sms_api_key, "Content-Type": "application/json"}
    payload = {"route": settings.fast2sms_route, "message": message, "numbers": phone}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(FAST2SMS_URL, headers=headers, json=payload)
            response.raise_for_status()
            result = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise SMSDeliveryError("The SMS provider could not send the login code.") from exc
    if not isinstance(result, dict) or result.get("return") is not True:
        detail = result.get("message") if isinstance(result, dict) else None
        raise SMSDeliveryError(str(detail or "The SMS provider rejected the login code."))
