
import uuid
import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.core.security import create_access_token, hash_password
from app.database.postgres import get_db
from app.models.otp_challenge import OTPChallenge
from app.models.audit_log import AuditLog
from app.models.role import Role
from app.models.user import User
from app.models.farmer import FarmerProfile
from app.models.land import LandRecord
from app.models.land_document import LandDocument
from app.schemas.auth import (
    AuthResponse,
    CompleteFarmerRegistrationRequest,
    FarmerRegisterRequest,
    LoginRequest,
    OTPStartResponse,
    OTPVerifyRequest,
    OTPResendRequest,
    PasswordForgotRequest,
    PasswordForgotResponse,
    PasswordResetRequest,
    OfficerCreateRequest,
    UserResponse,
    LanguagePreferenceRequest,
    FarmerSMSOTPStartResponse,
)
from app.services.auth_service import (
    AuthenticationError,
    RegistrationError,
    authenticate_credentials,
    create_officer,
    register_farmer,
    start_farmer_login_verification,
)
from app.services.otp_service import (OTPDeliveryError, OTPError, OTPResendCooldownError,
    create_otp_challenge, resend_farmer_sms_login_challenge, validate_otp_challenge)


# Initialize router before defining endpoints.
router = APIRouter(prefix="/auth", tags=["Authentication"])

LAND_DOCUMENT_TYPES = {"rtc_pahani", "ownership_tenancy", "id_proof", "bank_proof", "crop_policy"}
LAND_DOCUMENT_MIME_TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
LAND_DOCUMENT_MAX_SIZE = 10 * 1024 * 1024


# --------------------------------------------------
# 1. FARMER REGISTRATION
# --------------------------------------------------

@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def farmer_register(
    data: FarmerRegisterRequest,
    db: AsyncSession = Depends(get_db),
):
    try:
        user: User = await register_farmer(db, data)
        return user

    except RegistrationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post("/register/complete", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def farmer_register_complete(
    registration: str = Form(...),
    document_manifest: str = Form(...),
    land_documents: list[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db),
):
    try:
        payload = CompleteFarmerRegistrationRequest.model_validate_json(registration)
        manifest = json.loads(document_manifest)
        if not isinstance(manifest, list) or len(manifest) != len(land_documents):
            raise ValueError("Each uploaded document must have matching land and document details.")
        normalized_manifest = []
        used_file_indexes = set()
        required_by_land: dict[int, set[str]] = {}
        for item in manifest:
            if not isinstance(item, dict):
                raise ValueError("Invalid land document details.")
            land_index = int(item.get("land_index", -1))
            file_index = int(item.get("file_index", -1))
            document_type = str(item.get("document_type", ""))
            if not 0 <= land_index < len(payload.lands) or not 0 <= file_index < len(land_documents):
                raise ValueError("Land document is linked to an invalid parcel or file.")
            if file_index in used_file_indexes or document_type not in LAND_DOCUMENT_TYPES:
                raise ValueError("Invalid or duplicate land document details.")
            used_file_indexes.add(file_index)
            required_by_land.setdefault(land_index, set()).add(document_type)
            normalized_manifest.append((land_index, file_index, document_type))
        if used_file_indexes != set(range(len(land_documents))):
            raise ValueError("Every uploaded file must be linked to a land parcel.")
        for land_index in range(len(payload.lands)):
            required = required_by_land.get(land_index, set())
            if not {"rtc_pahani", "ownership_tenancy"}.issubset(required):
                raise ValueError("Each land parcel requires RTC/Pahani and ownership/tenancy proof.")

        stored_files: list[Path] = []
        try:
            phone_result = await db.execute(select(User).where(User.phone_number == payload.phone_number))
            if phone_result.scalar_one_or_none():
                raise HTTPException(status_code=409, detail="Phone number is already registered.")
            if payload.email:
                email_result = await db.execute(select(User).where(User.email == str(payload.email)))
                if email_result.scalar_one_or_none():
                    raise HTTPException(status_code=409, detail="Email address is already registered.")
            role_result = await db.execute(select(Role).where(Role.name == "farmer"))
            farmer_role = role_result.scalar_one_or_none()
            if farmer_role is None:
                raise HTTPException(status_code=500, detail="Farmer role is not configured.")

            user = User(
                role_id=farmer_role.id,
                full_name=payload.full_name.strip(),
                email=str(payload.email) if payload.email else None,
                phone_number=payload.phone_number,
                password_hash=hash_password(payload.password),
                preferred_language=payload.preferred_language,
                is_active=True,
                is_verified=False,
            )
            db.add(user)
            await db.flush()
            profile = FarmerProfile(
                user_id=user.id,
                father_or_guardian_name=payload.father_or_guardian_name,
                village=payload.village,
                taluk=payload.taluk,
                district=payload.district,
                state=payload.state,
                postal_code=payload.postal_code,
                total_land_acres=sum((parcel.area_acres for parcel in payload.lands), start=0),
            )
            db.add(profile)
            await db.flush()

            land_rows = []
            for parcel in payload.lands:
                land = LandRecord(farmer_id=profile.id, **parcel.model_dump())
                db.add(land)
                land_rows.append(land)
            await db.flush()

            documents_by_file: dict[int, tuple[int, str]] = {
                file_index: (land_index, document_type)
                for land_index, file_index, document_type in normalized_manifest
            }
            for file_index, upload in enumerate(land_documents):
                extension = Path(upload.filename or "").suffix.lower()
                expected_mime = LAND_DOCUMENT_MIME_TYPES.get(extension)
                if not expected_mime or upload.content_type != expected_mime:
                    raise HTTPException(status_code=400, detail="Land documents must be PDF, JPG, JPEG, or PNG files with matching file types.")
                content = await upload.read(LAND_DOCUMENT_MAX_SIZE + 1)
                if not content or len(content) > LAND_DOCUMENT_MAX_SIZE:
                    raise HTTPException(status_code=413, detail="Each land document must be between 1 byte and 10 MB.")
                land_index, document_type = documents_by_file[file_index]
                land_folder = (Path.cwd() / "storage" / "lands" / str(land_rows[land_index].id)).resolve()
                land_folder.mkdir(parents=True, exist_ok=True)
                filename = f"{uuid.uuid4().hex}{extension}"
                file_path = land_folder / filename
                file_path.write_bytes(content)
                stored_files.append(file_path)
                db.add(LandDocument(
                    land_id=land_rows[land_index].id,
                    document_type=document_type,
                    original_filename=Path(upload.filename or "document").name,
                    storage_key=file_path.relative_to(Path.cwd()).as_posix(),
                    mime_type=expected_mime,
                ))
            await db.commit()
            await db.refresh(user)
            return user
        except Exception:
            await db.rollback()
            for stored_file in stored_files:
                stored_file.unlink(missing_ok=True)
            raise
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors(include_context=False)) from exc
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Phone number or email is already registered.") from exc

    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Phone number or email is already registered.",
        ) from exc


# --------------------------------------------------
# 2. USER LOGIN
# --------------------------------------------------

@router.post(
    "/login",
    response_model=AuthResponse | OTPStartResponse | FarmerSMSOTPStartResponse,
    status_code=status.HTTP_200_OK,
)
async def farmer_login(
    data: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    try:
        user, role = await authenticate_credentials(
            db=db,
            phone_number=data.phone_number,
            password=data.password,
        )
        if role.name == "farmer":
            challenge_id, masked_phone = await start_farmer_login_verification(db, user=user, role=role)
            return FarmerSMSOTPStartResponse(challenge_id=challenge_id, masked_phone=masked_phone)
        if role.name == "admin":
            raise HTTPException(status_code=403, detail="Administrator sign-in is available at /adminlogin.")
        if role.name != "officer":
            raise AuthenticationError("This account cannot sign in here.")
        if not user.is_verified:
            raise HTTPException(status_code=403, detail="Your officer account is awaiting administrator approval.")
        if not user.email:
            raise HTTPException(status_code=403, detail="No registered email address is available for officer verification.")
        challenge_id, masked_email = await create_otp_challenge(
            db, user_id=user.id, email=user.email, purpose="login"
        )
        return OTPStartResponse(challenge_id=challenge_id, masked_email=masked_email)

    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    except OTPDeliveryError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/verify-otp", response_model=AuthResponse)
async def verify_farmer_sms_login(payload: OTPVerifyRequest, db: AsyncSession = Depends(get_db)):
    try:
        challenge = await validate_otp_challenge(
            db, challenge_id=payload.challenge_id, code=payload.code, purpose="farmer_sms_login"
        )
    except OTPError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    user_result = await db.execute(select(User).where(User.id == challenge.user_id))
    user = user_result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="This account cannot sign in.")
    role_result = await db.execute(select(Role).where(Role.id == user.role_id))
    role = role_result.scalar_one_or_none()
    if role is None or role.name != "farmer":
        raise HTTPException(status_code=400, detail="This verification code is not valid for farmer sign-in.")
    challenge.consumed_at = datetime.now(timezone.utc)
    await db.commit()
    access_token = create_access_token(str(user.id), additional_claims={"role": "farmer"})
    return AuthResponse(access_token=access_token, token_type="bearer", user=user)


@router.post("/resend-otp", response_model=FarmerSMSOTPStartResponse)
async def resend_farmer_sms_login(payload: OTPResendRequest, db: AsyncSession = Depends(get_db)):
    try:
        challenge_id, masked_phone = await resend_farmer_sms_login_challenge(db, challenge_id=payload.challenge_id)
    except OTPResendCooldownError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except OTPDeliveryError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OTPError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return FarmerSMSOTPStartResponse(challenge_id=challenge_id, masked_phone=masked_phone)


async def _verify_login_code(
    payload: OTPVerifyRequest,
    db: AsyncSession,
    expected_role: str,
) -> AuthResponse:
    try:
        challenge = await validate_otp_challenge(
            db, challenge_id=payload.challenge_id, code=payload.code, purpose="login"
        )
    except OTPError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user_result = await db.execute(select(User).where(User.id == challenge.user_id))
    user = user_result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="This account cannot sign in.")
    role_result = await db.execute(select(Role).where(Role.id == user.role_id))
    role = role_result.scalar_one_or_none()
    if role is None or role.name != expected_role:
        raise HTTPException(status_code=400, detail="This verification code is not valid for this sign-in.")
    if role.name == "officer" and not user.is_verified:
        raise HTTPException(status_code=403, detail="Your officer account is awaiting administrator approval.")
    challenge.consumed_at = datetime.now(timezone.utc)
    await db.commit()
    access_token = create_access_token(str(user.id), additional_claims={"role": role.name})
    return AuthResponse(access_token=access_token, token_type="bearer", user=user)


@router.post("/login/verify", response_model=AuthResponse)
async def verify_officer_login(payload: OTPVerifyRequest, db: AsyncSession = Depends(get_db)):
    return await _verify_login_code(payload, db, "officer")


@router.post("/admin/login", response_model=OTPStartResponse)
async def start_admin_login(data: LoginRequest, db: AsyncSession = Depends(get_db)):
    try:
        user, role = await authenticate_credentials(db, data.phone_number, data.password)
        if role.name != "admin":
            raise AuthenticationError("Invalid phone number or password.")
        if not user.email:
            raise HTTPException(status_code=403, detail="No registered email address is available for administrator verification.")
        challenge_id, masked_email = await create_otp_challenge(
            db, user_id=user.id, email=user.email, purpose="login"
        )
        return OTPStartResponse(challenge_id=challenge_id, masked_email=masked_email)
    except AuthenticationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except OTPDeliveryError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/admin/login/verify", response_model=AuthResponse)
async def verify_admin_login(payload: OTPVerifyRequest, db: AsyncSession = Depends(get_db)):
    return await _verify_login_code(payload, db, "admin")


@router.post("/farmer/verification/start", response_model=OTPStartResponse)
async def start_farmer_verification(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    if current_user.is_verified:
        raise HTTPException(status_code=409, detail="This farmer account is already verified.")
    if not current_user.email:
        raise HTTPException(status_code=400, detail="Add an email address to your account before verifying it.")
    try:
        challenge_id, masked_email = await create_otp_challenge(
            db, user_id=current_user.id, email=current_user.email, purpose="farmer_verification"
        )
    except OTPDeliveryError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return OTPStartResponse(challenge_id=challenge_id, masked_email=masked_email)


@router.post("/farmer/verification/confirm", response_model=UserResponse)
async def confirm_farmer_verification(
    payload: OTPVerifyRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    try:
        challenge = await validate_otp_challenge(
            db, challenge_id=payload.challenge_id, code=payload.code, purpose="farmer_verification"
        )
    except OTPError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if challenge.user_id != current_user.id:
        raise HTTPException(status_code=400, detail="This verification code is not valid for this account.")
    challenge.consumed_at = datetime.now(timezone.utc)
    current_user.is_verified = True
    await db.commit()
    await db.refresh(current_user)
    return current_user


@router.post("/password/forgot", response_model=PasswordForgotResponse)
async def start_password_reset(payload: PasswordForgotRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.phone_number == payload.phone_number))
    user = result.scalar_one_or_none()
    challenge_id = str(uuid.uuid4())
    if user is not None and user.is_active and user.email:
        role_result = await db.execute(select(Role).where(Role.id == user.role_id))
        role = role_result.scalar_one_or_none()
        if role is not None and role.name == "farmer":
            try:
                challenge_id, _ = await create_otp_challenge(
                    db, user_id=user.id, email=user.email, purpose="password_reset"
                )
            except OTPDeliveryError:
                pass
    return PasswordForgotResponse(challenge_id=challenge_id)


@router.post("/password/reset")
async def reset_farmer_password(payload: PasswordResetRequest, db: AsyncSession = Depends(get_db)):
    try:
        challenge = await validate_otp_challenge(
            db, challenge_id=payload.challenge_id, code=payload.code, purpose="password_reset"
        )
    except OTPError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    user_result = await db.execute(select(User).where(User.id == challenge.user_id))
    user = user_result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=400, detail="This reset code is invalid or expired.")
    role_result = await db.execute(select(Role).where(Role.id == user.role_id))
    role = role_result.scalar_one_or_none()
    if role is None or role.name != "farmer":
        raise HTTPException(status_code=400, detail="This reset code is invalid or expired.")
    challenge.consumed_at = datetime.now(timezone.utc)
    user.password_hash = hash_password(payload.new_password)
    await db.commit()
    return {"message": "Password reset successfully. You can now sign in."}


# --------------------------------------------------
# 3. CURRENT USER PROFILE
# --------------------------------------------------

@router.get(
    "/me",
    response_model=UserResponse,
)
async def get_my_profile(
    current_user: User = Depends(get_current_user),
):
    return current_user


@router.patch("/me/language", response_model=UserResponse)
async def update_my_language(
    payload: LanguagePreferenceRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    current_user.preferred_language = payload.preferred_language
    await db.commit()
    await db.refresh(current_user)
    return current_user


# --------------------------------------------------
# 4. ADMIN-ONLY OFFICER CREATION
# --------------------------------------------------

@router.post(
    "/officers",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_officer_account(
    data: OfficerCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(require_roles("admin")),
):
    try:
        officer = await create_officer(db, data)
        db.add(AuditLog(
            admin_id=current_admin.id,
            target_user_id=officer.id,
            action="OFFICER_CREATED",
            details="Officer account created; awaiting approval.",
        ))
        await db.commit()
        return officer

    except RegistrationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Phone number or email is already registered.",
        ) from exc
