import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.sms_service import (
    FAST2SMS_URL,
    SMSDeliveryError,
    mask_mobile_number,
    normalize_indian_mobile_number,
    send_login_otp,
)


class SMSServiceTests(unittest.IsolatedAsyncioTestCase):
    def test_normalizes_indian_number_formats(self):
        self.assertEqual(normalize_indian_mobile_number("+91 98765-43210"), "9876543210")
        self.assertEqual(normalize_indian_mobile_number("09876543210"), "9876543210")
        self.assertEqual(mask_mobile_number("9876543210"), "******3210")

    def test_rejects_invalid_mobile_number(self):
        with self.assertRaises(ValueError):
            normalize_indian_mobile_number("12345")

    async def test_console_provider_does_not_call_http(self):
        with patch("app.services.sms_service.settings.sms_provider", "console"), patch(
            "app.services.sms_service.httpx.AsyncClient"
        ) as client:
            await send_login_otp("9876543210", "012345")
        client.assert_not_called()

    async def test_fast2sms_posts_configured_message(self):
        response = MagicMock()
        response.json.return_value = {"return": True}
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.__aexit__.return_value = False
        client.post.return_value = response
        with patch("app.services.sms_service.settings.sms_provider", "fast2sms"), patch(
            "app.services.sms_service.settings.fast2sms_api_key", "test-key"
        ), patch("app.services.sms_service.settings.fast2sms_route", "q"), patch(
            "app.services.sms_service.settings.otp_expiry_minutes", 5
        ), patch("app.services.sms_service.httpx.AsyncClient", return_value=client):
            await send_login_otp("+91 98765 43210", "012345")
        client.post.assert_awaited_once_with(
            FAST2SMS_URL,
            headers={"authorization": "test-key", "Content-Type": "application/json"},
            json={
                "route": "q",
                "message": "Your Krishi Intelligence Grid login OTP is 012345. Valid for 5 minutes.",
                "numbers": "9876543210",
            },
        )

    async def test_fast2sms_rejection_is_reported(self):
        response = MagicMock()
        response.json.return_value = {"return": False, "message": "Rejected"}
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.__aexit__.return_value = False
        client.post.return_value = response
        with patch("app.services.sms_service.settings.sms_provider", "fast2sms"), patch(
            "app.services.sms_service.settings.fast2sms_api_key", "test-key"
        ), patch("app.services.sms_service.httpx.AsyncClient", return_value=client):
            with self.assertRaises(SMSDeliveryError):
                await send_login_otp("9876543210", "012345")


if __name__ == "__main__":
    unittest.main()
