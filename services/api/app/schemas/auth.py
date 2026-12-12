
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field
from decimal import Decimal


class FarmerRegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)

    phone_number: str = Field(
        min_length=10,
        max_length=20,
        pattern=r"^\+?[0-9]{10,19}$",
    )

    email: EmailStr | None = None

    password: str = Field(min_length=8, max_length=128)

    preferred_language: str = Field(default="kn", max_length=10)

    father_or_guardian_name: str | None = Field(
        default=None, max_length=150
    )
    village: str | None = Field(default=None, max_length=150)
    taluk: str | None = Field(default=None, max_length=150)
    district: str | None = Field(default=None, max_length=150)
    state: str = Field(default="Karnataka", max_length=100)
    postal_code: str | None = Field(default=None, max_length=10)


class RegistrationLandRequest(BaseModel):
    survey_number: str | None = Field(default=None, max_length=100)
    village: str = Field(min_length=1, max_length=150)
    taluk: str = Field(min_length=1, max_length=150)
    district: str = Field(min_length=1, max_length=150)
    state: str = Field(default="Karnataka", min_length=1, max_length=100)
    area_acres: Decimal = Field(gt=0, le=100000)
    soil_type: str | None = Field(default=None, max_length=100)
    irrigation_source: str | None = Field(default=None, max_length=100)


class CompleteFarmerRegistrationRequest(FarmerRegisterRequest):
    full_name: str = Field(min_length=2, max_length=150)
    village: str = Field(min_length=1, max_length=150)
    taluk: str = Field(min_length=1, max_length=150)
    district: str = Field(min_length=1, max_length=150)
    postal_code: str = Field(min_length=4, max_length=10)
    lands: list[RegistrationLandRequest] = Field(min_length=1, max_length=10)


class LoginRequest(BaseModel):
    phone_number: str = Field(
        min_length=10,
        max_length=20,
        pattern=r"^\+?[0-9]{10,19}$",
    )
    password: str = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: EmailStr | None
    phone_number: str
    preferred_language: str
    is_active: bool
    is_verified: bool


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class OTPStartResponse(BaseModel):
    requires_otp: Literal[True] = True
    challenge_id: str
    masked_email: str
    message: str = "A verification code was sent to your registered email address."


class FarmerSMSOTPStartResponse(BaseModel):
    otp_required: Literal[True] = True
    channel: Literal["sms"] = "sms"
    role: Literal["farmer"] = "farmer"
    challenge_id: str
    masked_phone: str
    message: str = "A verification code was sent to your registered mobile number."


class OTPVerifyRequest(BaseModel):
    challenge_id: str = Field(min_length=36, max_length=36)
    code: str = Field(pattern=r"^\d{6}$")


class OTPResendRequest(BaseModel):
    challenge_id: str = Field(min_length=36, max_length=36)


class PasswordForgotRequest(BaseModel):
    phone_number: str = Field(min_length=10, max_length=20, pattern=r"^\+?[0-9]{10,19}$")


class PasswordForgotResponse(BaseModel):
    challenge_id: str
    message: str = "If an eligible account has a registered email address, a reset code has been sent."


class PasswordResetRequest(OTPVerifyRequest):
    new_password: str = Field(min_length=8, max_length=128)

class OfficerCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    phone_number: str = Field(
        min_length=10,
        max_length=20,
        pattern=r"^\+?[0-9]{10,19}$",
    )
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    preferred_language: str = Field(default="en", max_length=10)


class LanguagePreferenceRequest(BaseModel):
    preferred_language: Literal["en", "kn", "hi", "te", "ta", "ml", "mr", "bn", "gu", "pa", "or", "ur"]
