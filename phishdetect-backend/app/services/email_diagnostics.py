"""Read-only email configuration check; never sends mail or prints credentials.

Run inside the current app container:
    python -B -m app.services.email_diagnostics
This checks runtime settings rather than assuming the host .env is active.
"""
import json

from app.core.config import settings
from app.core.email import EmailDeliveryError, _validated_web_origin


def email_configuration_status() -> dict:
    host = settings.SMTP_HOST.strip().lower()
    local_capture = host == "mailpit"
    result = {
        "transport": "mailpit" if local_capture else "smtp",
        "smtp_service": "mailpit" if local_capture else "gmail" if host == "smtp.gmail.com" else "custom",
        "smtp_port": settings.SMTP_PORT,
        "smtp_security": settings.SMTP_SECURITY,
        "smtp_username_configured": bool(settings.SMTP_USERNAME),
        "smtp_password_configured": bool(settings.SMTP_PASSWORD),
        "sender_configured": bool(settings.SMTP_FROM),
        "local_18000_links": settings.VERIFICATION_WEB_ORIGIN.rstrip("/") == "http://127.0.0.1:18000",
        "smtp_acceptance": "not_tested",
        "provider_delivery": "not_tested",
        "gmail_inbox_receipt": "not_tested",
    }
    try:
        _validated_web_origin()
    except EmailDeliveryError as exc:
        result.update(configuration="invalid", reason_code=exc.reason_code)
    else:
        result["configuration"] = "valid"
    if local_capture:
        result["delivery_scope"] = "local_capture_only"
    return result


if __name__ == "__main__":
    print(json.dumps(email_configuration_status(), sort_keys=True))
