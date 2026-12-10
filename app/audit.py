import json
from datetime import datetime, timezone
from pathlib import Path

from app.context import request_id_var, scrub

_ALLOWED = {
    "key_id",
    "team",
    "channel",
    "tool",
    "query",
    "outcome",
    "n_results",
    "cited_ids",
    "latency_ms",
}


class AuditLog:
    def __init__(self, path: Path) -> None:
        self.path = path

    def write(self, **fields: object) -> None:
        unknown = set(fields) - _ALLOWED
        if unknown:
            raise ValueError(f"audit log refused fields: {sorted(unknown)}")
        query = fields.get("query")
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "request_id": request_id_var.get(),
            "key_id": fields.get("key_id") or "anonymous",
            "team": fields.get("team") or "",
            "channel": fields.get("channel") or "",
            "tool": fields.get("tool") or "",
            "query": scrub(str(query)) if query else "",
            "outcome": fields.get("outcome") or "",
            "n_results": int(fields.get("n_results") or 0),
            "cited_ids": list(fields.get("cited_ids") or []),
            "latency_ms": round(float(fields.get("latency_ms") or 0), 1),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=True) + "\n")
