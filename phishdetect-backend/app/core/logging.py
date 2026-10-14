"""Keep activation credentials and user search input out of HTTP access logs."""
import logging


class AccessQueryFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # Uvicorn access arguments: client, method, target, version, status.
        # Modify only the log record, never the ASGI scope or request itself.
        if isinstance(record.args, tuple) and len(record.args) == 5 and isinstance(record.args[2], str):
            client, method, target, version, status = record.args
            path, separator, _ = target.partition("?")
            record.args = (client, method, path + ("?[redacted]" if separator else ""), version, status)
        return True


def protect_access_logs() -> None:
    logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(item, AccessQueryFilter) for item in logger.filters):
        logger.addFilter(AccessQueryFilter())
