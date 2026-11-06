"""SMTP adapter: success means SMTP acceptance, not inbox delivery."""
import asyncio
import html
import ipaddress
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from urllib.parse import urlencode, urlsplit

from app.core.config import settings


class EmailDeliveryError(Exception):
    """Safe error; provider replies can contain addresses or credentials."""

    REASON_CODES = frozenset({
        "configuration", "authentication", "tls", "connection", "recipient",
        "sender", "data", "transport",
    })

    def __init__(self, reason_code: str = "transport"):
        # Never retain an arbitrary provider reply supplied by a caller.
        self.reason_code = reason_code if reason_code in self.REASON_CODES else "transport"
        super().__init__("Email transport failed")


def _validate_transport_settings() -> None:
    host = settings.SMTP_HOST
    if (not host or host != host.strip() or any(c.isspace() for c in host)
            or any(c in host for c in "/\\@?#") or any(ord(c) < 32 or ord(c) == 127 for c in host)):
        raise EmailDeliveryError("configuration")
    if ":" in host:
        try:
            ipaddress.IPv6Address(host)
        except ValueError:
            raise EmailDeliveryError("configuration") from None
    if not settings.SMTP_FROM or any(ord(c) < 32 or ord(c) == 127 for c in settings.SMTP_FROM):
        raise EmailDeliveryError("configuration")
    try:
        probe = EmailMessage()
        probe["From"] = settings.SMTP_FROM
        sender = probe["From"]
        valid_sender = (not sender.defects and len(sender.addresses) == 1
                        and sender.addresses[0].username and sender.addresses[0].domain)
    except (ValueError, IndexError):
        valid_sender = False
    if not valid_sender:
        raise EmailDeliveryError("configuration")
    if bool(settings.SMTP_USERNAME) != bool(settings.SMTP_PASSWORD):
        raise EmailDeliveryError("configuration")
    if host.lower() == "smtp.gmail.com":
        # Switching only the host must not silently reuse Mailpit's anonymous
        # transport or its no-reply@phishdetect.local sender default.
        if (not settings.SMTP_USERNAME or not settings.SMTP_PASSWORD
                or sender.addresses[0].addr_spec.casefold() != settings.SMTP_USERNAME.casefold()):
            raise EmailDeliveryError("configuration")
    if settings.SMTP_SECURITY == "plain" and (settings.ENV == "production" or settings.SMTP_USERNAME):
        # Local Mailpit remains usable without credentials; never send a real
        # SMTP password over an unencrypted connection in any environment.
        raise EmailDeliveryError("configuration")


def _validated_web_origin() -> str:
    origin = settings.VERIFICATION_WEB_ORIGIN.rstrip("/")
    try:
        parsed = urlsplit(origin)
        parsed.port  # Force validation of malformed/non-numeric port values.
    except ValueError:
        parsed = None
    if (parsed is None or parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username
            or parsed.password or parsed.path or parsed.query or parsed.fragment):
        raise EmailDeliveryError("configuration")
    if parsed.scheme == "http" and parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise EmailDeliveryError("configuration")
    _validate_transport_settings()
    return origin


def _new_message(to_email: str, subject: str) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.SMTP_FROM
    message["To"] = to_email
    message["Date"] = formatdate(usegmt=True)
    # Use the configured sender domain, avoiding the container's private name.
    message["Message-ID"] = make_msgid(domain=message["From"].addresses[0].domain)
    return message


def verification_message(to_email: str, username: str, token: str) -> EmailMessage:
    origin = _validated_web_origin()
    # Fragments never enter HTTP access logs or Referer headers.
    link = origin + "/verify-email#" + urlencode({"token": token})
    expiry = f"{settings.VERIFICATION_TOKEN_TTL_SECONDS / 3600:g} giờ"
    message = _new_message(to_email, "Xác minh địa chỉ email của bạn — PhishDetect AI")
    message.set_content(
        f"Xin chào {username},\n\n"
        "Cảm ơn bạn đã đăng ký PhishDetect AI. Mở liên kết sau để xác minh tài khoản:\n"
        f"{link}\n\nLiên kết có hiệu lực trong {expiry} và chỉ sử dụng một lần.\n"
        "Nếu bạn không đăng ký tài khoản, hãy bỏ qua email này.\n\nPhishDetect AI"
    )
    name, href = html.escape(username), html.escape(link, quote=True)
    message.add_alternative(f"""<!doctype html><html lang="vi"><head><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:24px 12px;background:#0b192c;color:#f8fafc;font-family:Arial,sans-serif">
<table role="presentation" style="width:100%;max-width:560px;margin:auto;border:1px solid #2a4770;border-radius:16px;background:#152a4a"><tr><td style="padding:32px">
<p style="color:#38bdf8;font-weight:bold;letter-spacing:1px">PhishDetect AI</p>
<h1 style="font-size:24px;line-height:1.4">Xác minh địa chỉ email của bạn</h1>
<p>Xin chào {name},</p><p style="line-height:1.7">Cảm ơn bạn đã tạo tài khoản. Xác nhận địa chỉ email để đăng nhập và lưu lịch sử phân tích của bạn.</p>
<p style="margin:28px 0"><a href="{href}" style="display:inline-block;padding:14px 24px;background:#2563eb;color:white;text-decoration:none;border-radius:8px;font-weight:bold">Xác minh tài khoản</a></p>
<p style="color:#cbd5e1;line-height:1.7">Liên kết có hiệu lực trong {expiry} và chỉ dùng một lần. Nếu bạn không thực hiện đăng ký, hãy bỏ qua email này.</p>
<p style="font-size:12px;color:#94a3b8">Nếu nút không hoạt động, sao chép liên kết:</p>
<p style="font-size:12px;word-break:break-all"><a style="color:#7dd3fc" href="{href}">{href}</a></p>
</td></tr></table></body></html>""", subtype="html")
    return message


def password_reset_message(to_email: str, username: str, token: str) -> EmailMessage:
    origin = _validated_web_origin()
    # A fragment never leaves the browser in an HTTP request or Referer header.
    link = origin + "/reset-password#" + urlencode({"token": token})
    expiry_minutes = f"{settings.RESET_PASSWORD_TOKEN_TTL_SECONDS / 60:g} phút"
    message = _new_message(to_email, "Đặt lại mật khẩu PhishDetect AI")
    message.set_content(
        f"Xin chào {username},\n\n"
        "Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản PhishDetect AI của bạn.\n"
        "Mở liên kết sau để tạo mật khẩu mới:\n"
        f"{link}\n\nLiên kết có hiệu lực trong {expiry_minutes} và chỉ sử dụng được một lần.\n"
        "Nếu bạn không yêu cầu đặt lại mật khẩu, hãy bỏ qua email này.\n\nPhishDetect AI"
    )
    name, href = html.escape(username), html.escape(link, quote=True)
    message.add_alternative(f"""<!doctype html><html lang="vi"><head><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:24px 12px;background:#0b192c;color:#f8fafc;font-family:Arial,sans-serif">
<table role="presentation" style="width:100%;max-width:560px;margin:auto;border:1px solid #2a4770;border-radius:16px;background:#152a4a"><tr><td style="padding:32px">
<p style="color:#38bdf8;font-weight:bold;letter-spacing:1px">PhishDetect AI</p>
<h1 style="font-size:24px;line-height:1.4">Đặt lại mật khẩu</h1>
<p>Xin chào {name},</p><p style="line-height:1.7">Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản PhishDetect AI của bạn. Nhấn nút bên dưới để tạo mật khẩu mới.</p>
<p style="margin:28px 0"><a href="{href}" style="display:inline-block;padding:14px 24px;background:#2563eb;color:white;text-decoration:none;border-radius:8px;font-weight:bold">Đặt lại mật khẩu</a></p>
<p style="color:#cbd5e1;line-height:1.7">Liên kết có hiệu lực trong {expiry_minutes} và chỉ dùng một lần. Nếu bạn không yêu cầu đặt lại mật khẩu, hãy bỏ qua email này.</p>
<p style="font-size:12px;color:#94a3b8">Nếu nút không hoạt động, sao chép liên kết:</p>
<p style="font-size:12px;word-break:break-all"><a style="color:#7dd3fc" href="{href}">{href}</a></p>
</td></tr></table></body></html>""", subtype="html")
    return message


def _send(message: EmailMessage) -> None:
    _validate_transport_settings()
    connection = None
    stage = "connection"
    reason = None
    try:
        context = ssl.create_default_context()
        if settings.SMTP_SECURITY == "ssl":
            connection = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT,
                                          timeout=settings.SMTP_TIMEOUT_SECONDS, context=context)
        else:
            connection = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=settings.SMTP_TIMEOUT_SECONDS)
        connection.ehlo()
        if settings.SMTP_SECURITY == "starttls":
            stage = "tls"
            connection.starttls(context=context)
            connection.ehlo()
        if settings.SMTP_USERNAME:
            stage = "authentication"
            connection.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        stage = "data"
        if connection.send_message(message):
            reason = "recipient"
    except smtplib.SMTPAuthenticationError:
        reason = "authentication"
    except smtplib.SMTPRecipientsRefused:
        reason = "recipient"
    except smtplib.SMTPSenderRefused:
        reason = "sender"
    except smtplib.SMTPDataError:
        reason = "data"
    except ssl.SSLError:
        reason = "tls"
    except (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError):
        reason = "connection"
    except smtplib.SMTPException:
        reason = stage
    except OSError:
        reason = "connection"
    except (ValueError, UnicodeError):
        reason = "configuration"
    finally:
        if connection is not None:
            try:
                # SMTP DATA acceptance is final even if socket cleanup fails.
                connection.close()
            except (OSError, smtplib.SMTPException, ValueError):
                pass
    if reason is not None:
        # Raise outside the exception handler so the sanitized error does not
        # retain a provider exception containing credentials or recipient data.
        raise EmailDeliveryError(reason)


async def send_verification_email(to_email: str, username: str, token: str) -> None:
    reason = None
    try:
        message = verification_message(to_email, username, token)
        await asyncio.to_thread(_send, message)
    except ValueError:
        reason = "configuration"
    except OSError:
        reason = "connection"
    if reason is not None:
        raise EmailDeliveryError(reason)


async def send_password_reset_email(to_email: str, username: str, token: str) -> None:
    reason = None
    try:
        message = password_reset_message(to_email, username, token)
        await asyncio.to_thread(_send, message)
    except ValueError:
        reason = "configuration"
    except OSError:
        reason = "connection"
    if reason is not None:
        raise EmailDeliveryError(reason)
