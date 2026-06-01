"""Send transactional email via SMTP (Gmail App Password recommended)."""

from __future__ import annotations

import logging
import os
import smtplib
from email.message import EmailMessage
from typing import Optional

logger = logging.getLogger(__name__)


def smtp_configured() -> bool:
    host = os.environ.get("SMTP_HOST", "").strip()
    user = os.environ.get("SMTP_USERNAME", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "").strip()
    return bool(host and user and password)


def smtp_status_message() -> str:
    if smtp_configured():
        host = os.environ.get("SMTP_HOST", "").strip()
        user = os.environ.get("SMTP_USERNAME", "").strip()
        return f"SMTP ready ({host} as {user}) — verification codes will be emailed."
    return (
        "SMTP not configured — verification codes will NOT be emailed. "
        "Add SMTP_HOST, SMTP_USERNAME, and SMTP_PASSWORD to .env "
        "(Gmail: smtp.gmail.com, port 587, App Password)."
    )


def send_plain_email(to_email: str, subject: str, body: str) -> bool:
    """Send a plain-text email. Returns True when accepted by the SMTP server."""
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    if not smtp_host:
        logger.warning("verification email skipped: SMTP_HOST is not set")
        return False

    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USERNAME", "").strip()
    smtp_password = os.environ.get("SMTP_PASSWORD", "").strip()
    smtp_from = os.environ.get("SMTP_FROM", smtp_user or "no-reply@syncit.local").strip()

    if not smtp_user or not smtp_password:
        logger.warning("verification email skipped: SMTP_USERNAME or SMTP_PASSWORD missing")
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = smtp_from
    msg["To"] = to_email
    msg.set_content(body)

    use_ssl = os.environ.get("SMTP_USE_SSL", "").strip().lower() in ("1", "true", "yes") or smtp_port == 465

    try:
        if use_ssl:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20) as smtp:
                smtp.login(smtp_user, smtp_password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as smtp:
                smtp.ehlo()
                smtp.starttls()
                smtp.ehlo()
                smtp.login(smtp_user, smtp_password)
                smtp.send_message(msg)
        logger.info("verification email sent to %s", to_email)
        return True
    except Exception as exc:
        logger.warning("email send failed for %s via %s:%s — %s", to_email, smtp_host, smtp_port, exc)
        return False


def send_verification_code_email(to_email: str, code: str, *, purpose: str) -> bool:
    action = "sign in to SyncIt" if purpose == "login" else "finish creating your SyncIt account"
    return send_plain_email(
        to_email,
        f"Your SyncIt verification code: {code}",
        f"Your SyncIt verification code is {code}.\n\n"
        f"Enter this 4-digit code to {action}. It expires in 10 minutes.\n\n"
        "If you did not request this, you can ignore this email.",
    )
