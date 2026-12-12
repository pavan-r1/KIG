import asyncio
import hashlib
import hmac
import secrets
import smtplib
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.otp_challenge import OTPChallenge
from app.services.sms_service import SMSDeliveryError, mask_mobile_number, send_login_otp


class OTPError(Exception):
    pass


class OTPDeliveryError(Exception):
    pass


class OTPResendCooldownError(OTPError):
    pass


def _digest(challenge_id: str, purpose: str, code: str) -> str:
    payload = f"{challenge_id}:{purpose}:{code}".encode("utf-8")
    return hmac.new(settings.jwt_secret_key.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if not domain:
        return "your registered email"
    visible = local[:1] or "*"
    return f"{visible}{'*' * max(2, len(local) - 1)}@{domain}"


def _send_email(to_email: str, code: str, purpose: str) -> None:
    if not settings.smtp_host or not settings.smtp_from_email:
        raise OTPDeliveryError("Email OTP delivery is not configured.")

    subject = "KIG sign-in verification code" if purpose == "login" else "KIG account verification code"
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from_email
    message["To"] = to_email
    message.set_content(
        f"Your KIG verification code is {code}. It expires in "
        f"{settings.login_otp_ttl_minutes} minutes. If you did not request this code, ignore this email."
    )

    if settings.smtp_port == 465:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)
        return

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        smtp.ehlo()
        if settings.smtp_use_tls:
            smtp.starttls()
            smtp.ehlo()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)


async def create_otp_challenge(
    db: AsyncSession,
    *,
    user_id: int | None,
    email: str,
    purpose: str,
) -> tuple[str, str]:
    challenge_id = str(uuid.uuid4())
    code = f"{secrets.randbelow(1_000_000):06d}"
    now = datetime.now(timezone.utc)
    challenge = OTPChallenge(
        id=challenge_id,
        user_id=user_id,
        purpose=purpose,
        otp_digest=_digest(challenge_id, purpose, code),
        expires_at=now + timedelta(minutes=settings.login_otp_ttl_minutes),
    )
    db.add(challenge)
    await db.commit()
    try:
        await asyncio.to_thread(_send_email, email, code, purpose)
    except Exception as exc:
        challenge.consumed_at = datetime.now(timezone.utc)
        await db.commit()
        if isinstance(exc, OTPDeliveryError):
            raise
        raise OTPDeliveryError("The verification email could not be sent.") from exc
    return challenge_id, mask_email(email)


async def validate_otp_challenge(
    db: AsyncSession,
    *,
    challenge_id: str,
    code: str,
    purpose: str,
) -> OTPChallenge:
    result = await db.execute(
        select(OTPChallenge).where(OTPChallenge.id == challenge_id).with_for_update()
    )
    challenge = result.scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if (
        challenge is None
        or challenge.purpose != purpose
        or challenge.consumed_at is not None
        or challenge.expires_at <= now
        or challenge.failed_attempts >= settings.login_otp_max_attempts
    ):
        raise OTPError("This verification code is invalid or expired. Request a new code.")

    expected = _digest(challenge.id, purpose, code)
    if not hmac.compare_digest(challenge.otp_digest, expected):
        challenge.failed_attempts += 1
        await db.commit()
        raise OTPError("This verification code is invalid or expired. Request a new code.")
    return challenge


async def create_farmer_sms_login_challenge(
    db: AsyncSession, *, user_id: int, phone_number: str
) -> tuple[str, str]:
    challenge_id = str(uuid.uuid4())
    code = f"{secrets.randbelow(1_000_000):06d}"
    now = datetime.now(timezone.utc)
    challenge = OTPChallenge(
        id=challenge_id,
        user_id=user_id,
        purpose="farmer_sms_login",
        otp_digest=_digest(challenge_id, "farmer_sms_login", code),
        expires_at=now + timedelta(minutes=settings.otp_expiry_minutes),
        created_at=now,
    )
    db.add(challenge)
    await db.commit()
    try:
        await send_login_otp(phone_number, code)
    except (SMSDeliveryError, ValueError) as exc:
        challenge.consumed_at = datetime.now(timezone.utc)
        await db.commit()
        raise OTPDeliveryError(str(exc)) from exc
    return challenge_id, mask_mobile_number(phone_number)


async def resend_farmer_sms_login_challenge(
    db: AsyncSession, *, challenge_id: str
) -> tuple[str, str]:
    result = await db.execute(
        select(OTPChallenge).where(
            OTPChallenge.id == challenge_id,
            OTPChallenge.purpose == "farmer_sms_login",
        ).with_for_update()
    )
    previous = result.scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if previous is None or previous.consumed_at is not None or previous.expires_at <= now:
        raise OTPError("This verification code is invalid or expired. Sign in again.")
    created_at = previous.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    seconds_left = 30 - int((now - created_at).total_seconds())
    if seconds_left > 0:
        raise OTPResendCooldownError(f"Please wait {seconds_left} seconds before requesting another code.")

    from app.models.role import Role
    from app.models.user import User

    user_result = await db.execute(
        select(User, Role.name)
        .join(Role, Role.id == User.role_id)
        .where(User.id == previous.user_id, User.is_active.is_(True))
    )
    row = user_result.one_or_none()
    if row is None or row[1] != "farmer":
        raise OTPError("This account cannot sign in.")
    user = row[0]
    previous.consumed_at = now
    await db.commit()
    return await create_farmer_sms_login_challenge(db, user_id=user.id, phone_number=user.phone_number)

