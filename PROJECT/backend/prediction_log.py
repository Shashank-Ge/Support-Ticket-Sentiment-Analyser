"""Append-only JSON Lines log of every prediction the API serves.

The PRD's architecture diagram lists "Prediction Logs (JSON)" in the storage
layer, and the frontend Dashboard needs historical predictions to chart
sentiment trends over time.

Why JSON Lines (one JSON object per line) and not a single JSON array: an array
cannot be appended to without rewriting the whole file, because the closing
"]" is in the way. With JSONL, writing a record is one `open(..., "a")` and one
`write`, which is cheap, crash-safe (a torn write loses at most the last line)
and still trivially readable with `pandas.read_json(..., lines=True)`.

Why no database: the PRD does not ask for one, and a file the evaluator can
`cat` is more legible for a college project than a schema plus a migration.
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path

from backend.config import PREDICTION_LOG_PATH

logger = logging.getLogger(__name__)

# Appends from concurrent request handlers are serialized with a lock. A single
# small `write` to a file opened in append mode is usually atomic on its own,
# but "usually" is not a guarantee across platforms, and interleaved lines
# would corrupt the file for every later reader. The lock is held for
# microseconds, so it is not a meaningful bottleneck.
_write_lock = threading.Lock()


def log_prediction(
    text: str,
    label: str,
    confidence: float,
    model: str,
    log_path: Path = PREDICTION_LOG_PATH,
) -> None:
    """Append one prediction record. Never raises.

    Logging must never be able to fail a request that already succeeded: a
    full disk or a permissions problem should cost us the log line, not the
    user's prediction. So every error here is caught and reported to the
    server log only.
    """
    record = {
        # ISO-8601 with an explicit UTC offset -- unambiguous when the log is
        # read on a machine in another timezone, which naive datetimes are not.
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "text": text,
        "label": label,
        "confidence": confidence,
        "model": model,
    }
    try:
        with _write_lock:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as handle:
                # ensure_ascii=False keeps non-English text readable in the file
                # rather than storing it as \uXXXX escapes.
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError as exc:
        logger.warning("Could not append to the prediction log: %s", exc)


def read_recent(limit: int = 100, log_path: Path = PREDICTION_LOG_PATH) -> list[dict]:
    """Return up to `limit` most recent records, newest first.

    Provided for the frontend Dashboard and for manual inspection. Malformed
    lines are skipped rather than fatal, because a crash mid-write should not
    make the entire history unreadable.
    """
    if not log_path.exists():
        return []

    records: list[dict] = []
    with log_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records[-limit:][::-1]
