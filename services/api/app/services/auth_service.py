
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    hash_password,
    verify_password,
)
from app.models.farmer import FarmerProfile
from app.schemas.auth import FarmerRegisterRequest, OfficerCreateRequest
from app.models.role import Role
from app.models.user import User
from app.services.otp_service import create_farmer_sms_login_challenge


class RegistrationError(Exception):
    pass


class AuthenticationError(Exception):
    pass


async def start_farmer_login_verification(
    db: AsyncSession, *, user: User, role: Role
) -> tuple[str, str]:
    if role.name != "farmer":
        raise AuthenticationError("Mobile SMS verification is only available to farmer accounts.")
    return await create_farmer_sms_login_challenge(
        db, user_id=user.id, phone_number=user.phone_number
    )


async def register_farmer(
    db: AsyncSession,
    data: FarmerRegisterRequest,
) -> User:
    # Check for an existing phone number.
    phone_result = await db.execute(
        select(User).where(User.phone_number == data.phone_number)
    )

    if phone_result.scalar_one_or_none():
        raise RegistrationError("Phone number is already registered.")

    # Check email only when supplied.
    if data.email:
        email_result = await db.execute(
            select(User).where(User.email == str(data.email))
        )

        if email_result.scalar_one_or_none():
            raise RegistrationError("Email address is already registered.")

    # Retrieve the Farmer role.
    role_result = await db.execute(
        select(Role).where(Role.name == "farmer")
    )

    farmer_role = role_result.scalar_one_or_none()

    if farmer_role is None:
        raise RegistrationError("Farmer role is not configured.")

    try:
        user = User(
            role_id=farmer_role.id,
            full_name=data.full_name.strip(),
            email=str(data.email) if data.email else None,
            phone_number=data.phone_number,
            password_hash=hash_password(data.password),
            preferred_language=data.preferred_language,
            is_active=True,
            is_verified=False,
        )

        db.add(user)
        await db.flush()

        profile = FarmerProfile(
            user_id=user.id,
            father_or_guardian_name=data.father_or_guardian_name,
            village=data.village,
            taluk=data.taluk,
            district=data.district,
            state=data.state,
            postal_code=data.postal_code,
        )

        db.add(profile)

        await db.commit()
        await db.refresh(user)

        return user

    except Exception:
        await db.rollback()
        raise


async def authenticate_credentials(
    db: AsyncSession,
    phone_number: str,
    password: str,
) -> tuple[User, Role]:
    # Find the user by phone number.
    result = await db.execute(
        select(User).where(User.phone_number == phone_number)
    )

    user = result.scalar_one_or_none()

    # Use a generic error to avoid revealing whether an account exists.
    if user is None:
        raise AuthenticationError("Invalid phone number or password.")

    # Verify the supplied password.
    if not verify_password(password, user.password_hash):
        raise AuthenticationError("Invalid phone number or password.")

    # Reject disabled accounts.
    if not user.is_active:
        raise AuthenticationError("This account is inactive.")

    # Retrieve the assigned role.
    role_result = await db.execute(
        select(Role).where(Role.id == user.role_id)
    )

    role = role_result.scalar_one_or_none()

    if role is None:
        raise AuthenticationError("User role is not configured.")
    return user, role

async def create_officer(
    db: AsyncSession,
    data: OfficerCreateRequest,
) -> User:
    # Check whether the phone number is already registered.
    phone_result = await db.execute(
        select(User).where(User.phone_number == data.phone_number)
    )

    if phone_result.scalar_one_or_none():
        raise RegistrationError("Phone number is already registered.")

    # Check whether the email is already registered.
    email_result = await db.execute(
        select(User).where(User.email == str(data.email))
    )

    if email_result.scalar_one_or_none():
        raise RegistrationError("Email address is already registered.")

    # Retrieve the officer role.
    role_result = await db.execute(
        select(Role).where(Role.name == "officer")
    )

    officer_role = role_result.scalar_one_or_none()

    if officer_role is None:
        raise RegistrationError("Officer role is not configured.")

    try:
        officer = User(
            role_id=officer_role.id,
            full_name=data.full_name.strip(),
            email=str(data.email),
            phone_number=data.phone_number,
            password_hash=hash_password(data.password),
            preferred_language=data.preferred_language,
            is_active=True,
            is_verified=False,
        )

        db.add(officer)
        await db.commit()
        await db.refresh(officer)

        return officer

    except Exception:
        await db.rollback()
        raise
