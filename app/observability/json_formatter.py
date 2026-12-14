import json
import logging

from datetime import datetime, timezone


class JSONFormatter(logging.Formatter):

    def format(self, record):

        log_data = {
            "timestamp": datetime.fromtimestamp(
                record.created,
                tz=timezone.utc
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage()
        }

        structured_fields = (
            "request_id",
            "provider",
            "model",
            "attempt",
            "error_type",
            "latency_ms",
            "logical_model",
            "attempts",
            "retry_number",
            "delay_seconds"
        )

        for field in structured_fields:

            if hasattr(record, field):
                log_data[field] = getattr(record, field)

        return json.dumps(log_data)