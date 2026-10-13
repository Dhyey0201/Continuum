import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime

# Structured `extra=` fields copied into the JSON line. None of them may carry user text.
LOG_FIELDS = (
    "method",
    "path",
    "status",
    "elapsed_ms",
    "mode",
    "model_id",
    "stop_reason",
    "input_tokens",
    "output_tokens",
    "validation_status",
    "attempts",
    "reason",
)

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": request_id_var.get(),
        }
        for key in LOG_FIELDS:
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
