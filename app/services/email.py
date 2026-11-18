# app/services/email.py
"""
Email sending service (verification and password-reset emails).

Providers, chosen with EMAIL_PROVIDER in .env:
  - ""        → console in development (email printed to the backend log)
  - "console" → always print to the backend log
  - "smtp"    → any SMTP server, e.g. Gmail with an app password
                (SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, SMTP_USE_TLS)
  - "resend"  → Resend API (RESEND_API_KEY; requires `pip install resend`)

Sending failures are logged and never break the request that triggered them
(e.g. registration still succeeds; the user can press "Resend" later).
"""
from __future__ import annotations

import asyncio
import logging
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import parseaddr

from app.config import settings

logger = logging.getLogger(__name__)


async def _send(*, to: str, subject: str, html: str) -> None:
    """Send an email using the configured provider. Never raises."""
    provider = settings.email_provider.strip().lower()

    if provider == "console" or (not provider and not settings.is_production):
        _log_to_console(to=to, subject=subject, html=html)
        return

    try:
        if provider == "smtp":
            await asyncio.to_thread(_send_via_smtp, to=to, subject=subject, html=html)
            return
        if provider == "resend":
            await asyncio.to_thread(_send_via_resend, to=to, subject=subject, html=html)
            return
    except Exception:
        logger.exception("[Email] Failed to send '%s' to %s via %s", subject, to, provider)
        return

    logger.warning(
        "[Email] No email provider configured (EMAIL_PROVIDER=%r). "
        "Set EMAIL_PROVIDER=smtp or resend. Email to %s with subject '%s' was not sent.",
        provider, to, subject,
    )


def _log_to_console(*, to: str, subject: str, html: str) -> None:
    logger.info(
        "\n"
        "╔════════════════════════════════════════════════════════════╗\n"
        "║                      EMAIL SENT                           ║\n"
        "╠════════════════════════════════════════════════════════════╣\n"
        "║ To:      %-51s ║\n"
        "║ Subject: %-51s ║\n"
        "╠════════════════════════════════════════════════════════════╣\n"
        "║ Body:                                                      ║\n"
        "%s\n"
        "╚════════════════════════════════════════════════════════════╝\n"
        "Links: %s",
        to,
        subject,
        _format_html_for_log(html),
        " ".join(re.findall(r'href="([^"]+)"', html)),
    )


def _format_html_for_log(html: str) -> str:
    """Format HTML body for readable console output."""
    text = re.sub(r'<br\s*/?>', '\n', html)
    text = re.sub(r'</p>', '\n\n', text)
    text = re.sub(r'</div>', '\n', text)
    text = re.sub(r'<[^>]+>', '', text)
    text = text.strip()
    lines = text.split('\n')
    return '\n'.join(f"║ %-52s ║" % line.strip()[:52] for line in lines if line.strip())


def _html_to_text(html: str) -> str:
    text = re.sub(r'<a [^>]*href="([^"]+)"[^>]*>([^<]*)</a>', r'\2: \1', html)
    text = re.sub(r'</p>', '\n\n', text)
    text = re.sub(r'<[^>]+>', '', text)
    return re.sub(r'\n\s*\n+', '\n\n', text).strip()


def _ssl_context() -> ssl.SSLContext:
    """
    TLS context for SMTP. Prefer certifi's CA bundle: some Python builds
    (e.g. Homebrew) point at a CA file that may not exist, which makes
    certificate verification fail with CERTIFICATE_VERIFY_FAILED.
    """
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _send_via_smtp(*, to: str, subject: str, html: str) -> None:
    if not settings.smtp_host:
        raise ValueError("SMTP_HOST is not set")

    from_addr = settings.email_from
    if "example.com" in from_addr and settings.smtp_username:
        from_addr = f"Social Media Monitoring <{settings.smtp_username}>"

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to
    msg.set_content(_html_to_text(html))
    msg.add_alternative(html, subtype="html")

    context = _ssl_context()
    if settings.smtp_port == 465:
        server: smtplib.SMTP = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=context, timeout=20)
    else:
        server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20)
    with server:
        if settings.smtp_port != 465 and settings.smtp_use_tls:
            server.starttls(context=context)
        if settings.smtp_username:
            server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(msg, from_addr=parseaddr(from_addr)[1] or None)
    logger.info("[Email] Sent via SMTP to=%s subject=%s", to, subject)


def _send_via_resend(*, to: str, subject: str, html: str) -> None:
    import resend  # optional dependency

    if not settings.resend_api_key:
        raise ValueError("RESEND_API_KEY is not set")
    resend.api_key = settings.resend_api_key
    result = resend.Emails.send({  # type: ignore[attr-defined]
        "from": settings.email_from,
        "to": to,
        "subject": subject,
        "html": html,
    })
    logger.info("[Email] Sent via Resend: message_id=%s to=%s", result.get("id"), to)


def _wrap(body: str) -> str:
    return f"""
        <div style="font-family:Arial,sans-serif;font-size:15px;color:#1f2937;max-width:520px">
        <p style="font-weight:bold;color:#0e7490">Social Media Monitoring and Comment Intelligence</p>
        {body}
        </div>
        """


async def send_verification_email(to: str, token: str) -> None:
    verify_url = f"{settings.app_url}/auth/verify-email?token={token}"
    await _send(
        to=to,
        subject="Verify your email address",
        html=_wrap(f"""
        <p>Thanks for signing up! Please verify your email address by clicking the link below.</p>
        <p><a href="{verify_url}">Verify email</a></p>
        <p>This link expires in 24 hours.</p>
        <p>If you didn't create an account, you can safely ignore this email.</p>
        """),
    )


async def send_password_reset_email(to: str, token: str) -> None:
    reset_url = f"{settings.frontend_url}/reset-password?token={token}"
    await _send(
        to=to,
        subject="Reset your password",
        html=_wrap(f"""
        <p>We received a request to reset your password.</p>
        <p><a href="{reset_url}">Reset password</a></p>
        <p>This link expires in 1 hour.</p>
        <p>If you didn't request this, you can safely ignore this email.</p>
        """),
    )
