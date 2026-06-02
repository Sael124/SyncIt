"""Gmail-only addresses and short-lived email verification codes."""

from __future__ import annotations

import hashlib
import hmac
import os
import random
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from app_core.integrity_rules import EMAIL_MAX_LEN

GMAIL_DOMAINS = frozenset({"gmail.com", "googlemail.com"})
_GMAIL_LOCAL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.+]*[a-z0-9])?$")
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")

VERIFICATION_CODE_LENGTH = 4
VERIFICATION_TTL_MINUTES = 10
ACCOUNT_STATUS_PENDING = "pending_verification"
ACCOUNT_STATUS_ACTIVE = "active"


def gmail_auth_relaxed(app_config: Optional[Dict[str, Any]] = None) -> bool:
    """True when Gmail / OTP rules are disabled (tests, CI, explicit opt-out)."""
    if app_config and app_config.get("SYNCIT_RELAX_AUTH"):
        return True
    if os.environ.get("CI", "").strip().lower() == "true":
        return True
    if os.environ.get("GMAIL_AUTH_RELAX", "").strip().lower() in ("1", "true", "yes"):
        return True
    return False


def gmail_required(app_config: Optional[Dict[str, Any]] = None) -> bool:
    if gmail_auth_relaxed(app_config):
        return False
    return os.environ.get("GMAIL_ONLY_ENFORCE", "1").strip().lower() not in ("0", "false", "no")


def registration_verification_required(app_config: Optional[Dict[str, Any]] = None) -> bool:
    """Email code required when creating an account (disabled by default)."""
    if gmail_auth_relaxed(app_config):
        return False
    return os.environ.get("EMAIL_VERIFICATION_ENFORCE", "0").strip().lower() in (
        "1",
        "true",
        "yes",
    )


# Backward-compatible alias (registration only; login never uses OTP).
email_verification_required = registration_verification_required


def normalize_gmail(email_raw: str) -> str:
    """Lowercase email; map googlemail.com → gmail.com."""
    email = str(email_raw or "").strip().lower()
    if "@" not in email:
        return email
    local, domain = email.rsplit("@", 1)
    if domain == "googlemail.com":
        domain = "gmail.com"
    return f"{local}@{domain}"


def _email_format_valid(email_raw: str) -> bool:
    e = email_raw.strip()
    if not e or " " in e:
        return False
    if len(e) > EMAIL_MAX_LEN:
        return False
    return bool(_EMAIL_RE.fullmatch(e))


def gmail_validation_error(email_raw: str) -> Optional[str]:
    """Return user-facing error text when address is not a valid Gmail address."""
    email = normalize_gmail(email_raw)
    if not email:
        return "email is required."
    if not _email_format_valid(email):
        return "email is invalid."
    if len(email) > EMAIL_MAX_LEN:
        return "email is invalid."
    if "@" not in email:
        return "Only Gmail addresses are allowed. Use your @gmail.com address."
    local, domain = email.rsplit("@", 1)
    if domain not in GMAIL_DOMAINS:
        return "Only Gmail addresses are allowed. Use your @gmail.com address."
    if not local or len(local) > 64:
        return "Gmail address is invalid."
    if local.startswith(".") or local.endswith(".") or ".." in local:
        return "Gmail address is invalid."
    if not _GMAIL_LOCAL_RE.fullmatch(local.replace(".", "")):
        return "Gmail address is invalid."
    return None


def generate_verification_code(length: int = VERIFICATION_CODE_LENGTH) -> str:
    digits = max(4, min(int(length or VERIFICATION_CODE_LENGTH), 8))
    upper = 10**digits
    return str(random.SystemRandom().randint(0, upper - 1)).zfill(digits)


def hash_verification_code(code: str) -> str:
    raw = str(code or "").strip()
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_aware_utc(value: Any) -> Optional[datetime]:
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def verification_expires_at(*, now: Optional[datetime] = None, ttl_minutes: int = VERIFICATION_TTL_MINUTES) -> datetime:
    issued = _as_aware_utc(now) or _utc_now()
    return issued + timedelta(minutes=max(1, int(ttl_minutes)))


def store_login_verification(
    users_collection: Any,
    *,
    user_id: Any,
    code: str,
    expires_at: datetime,
) -> None:
    users_collection.update_one(
        {"_id": user_id},
        {
            "$set": {
                "loginVerificationCodeHash": hash_verification_code(code),
                "loginVerificationExpiresAt": expires_at,
            }
        },
    )


def verify_login_code(
    user: Optional[Dict[str, Any]],
    code: str,
    *,
    now: Optional[datetime] = None,
) -> Optional[str]:
    if not user:
        return "invalid email or verification code."
    if (user.get("accountStatus") or ACCOUNT_STATUS_ACTIVE) == ACCOUNT_STATUS_PENDING:
        return "Finish verifying your Gmail address before signing in."
    stored_hash = str(user.get("loginVerificationCodeHash") or "")
    if not stored_hash:
        return "No verification code is pending. Sign in with your password again to receive a new code."
    expires_at = _as_aware_utc(user.get("loginVerificationExpiresAt"))
    current = _as_aware_utc(now) or _utc_now()
    if not expires_at or expires_at < current:
        return "Verification code expired. Sign in again to receive a new code."
    supplied = str(code or "").strip()
    if not supplied or not hmac.compare_digest(stored_hash, hash_verification_code(supplied)):
        return "Invalid verification code."
    return None


def clear_login_verification(users_collection: Any, user_id: Any) -> None:
    users_collection.update_one(
        {"_id": user_id},
        {
            "$unset": {
                "loginVerificationCodeHash": "",
                "loginVerificationExpiresAt": "",
            }
        },
    )


def store_register_verification(
    users_collection: Any,
    *,
    user_id: Any,
    code: str,
    expires_at: datetime,
) -> None:
    users_collection.update_one(
        {"_id": user_id},
        {
            "$set": {
                "accountStatus": ACCOUNT_STATUS_PENDING,
                "registerVerificationCodeHash": hash_verification_code(code),
                "registerVerificationExpiresAt": expires_at,
            }
        },
    )


def verify_register_code(
    user: Optional[Dict[str, Any]],
    code: str,
    *,
    now: Optional[datetime] = None,
) -> Optional[str]:
    if not user:
        return "Registration not found for this Gmail address."
    if (user.get("accountStatus") or ACCOUNT_STATUS_ACTIVE) != ACCOUNT_STATUS_PENDING:
        return "This account is already verified. Sign in instead."
    stored_hash = str(user.get("registerVerificationCodeHash") or "")
    if not stored_hash:
        return "No verification code is pending. Submit the registration form again."
    expires_at = _as_aware_utc(user.get("registerVerificationExpiresAt"))
    current = _as_aware_utc(now) or _utc_now()
    if not expires_at or expires_at < current:
        return "Verification code expired. Submit the registration form again."
    supplied = str(code or "").strip()
    if not supplied or not hmac.compare_digest(stored_hash, hash_verification_code(supplied)):
        return "Invalid verification code."
    return None


def activate_registered_user(users_collection: Any, user_id: Any) -> None:
    users_collection.update_one(
        {"_id": user_id},
        {
            "$set": {"accountStatus": ACCOUNT_STATUS_ACTIVE},
            "$unset": {
                "registerVerificationCodeHash": "",
                "registerVerificationExpiresAt": "",
            },
        },
    )
