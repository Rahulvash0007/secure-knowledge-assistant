import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path

from app.models import AuthDecision, Principal


def hash_key(raw_key: str, pepper: str) -> str:
    return hmac.new(pepper.encode(), raw_key.encode(), hashlib.sha256).hexdigest()


class KeyStore:
    """Hashed API keys. The file is re-read when it changes, so revocation is immediate."""

    def __init__(self, path: Path, pepper: str) -> None:
        self.path = path
        self.pepper = pepper
        self._mtime: float | None = None
        self._keys: dict = {}
        self._load()

    def _load(self) -> None:
        try:
            mtime = self.path.stat().st_mtime
        except FileNotFoundError:
            self._keys = {}
            self._mtime = None
            return
        if mtime == self._mtime:
            return
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self._keys = data
        self._mtime = mtime

    def verify(self, raw_key: str | None) -> AuthDecision:
        self._load()
        if not raw_key:
            return AuthDecision(None, "missing", None)
        digest = hash_key(raw_key, self.pepper)
        matched_id = None
        matched = None
        for key_id, record in self._keys.items():
            stored = str(record.get("hash", ""))
            if len(stored) == len(digest) and hmac.compare_digest(digest, stored):
                matched_id = key_id
                matched = record
        if matched is None:
            return AuthDecision(None, "invalid", None)
        if matched.get("revoked"):
            return AuthDecision(None, "revoked", matched_id)
        return AuthDecision(Principal(matched_id, str(matched["team"])), None, matched_id)

    def create(self, key_id: str, team: str) -> str:
        self._load()
        if team not in {"hr", "finance", "general"}:
            raise ValueError("team must be hr, finance, or general")
        if key_id in self._keys:
            raise ValueError(f"key id {key_id} already exists")
        raw = "ska_" + secrets.token_urlsafe(18)
        self._keys[key_id] = {"team": team, "hash": hash_key(raw, self.pepper), "revoked": False}
        self._save()
        return raw

    def revoke(self, key_id: str) -> None:
        self._load()
        if key_id not in self._keys:
            raise ValueError(f"unknown key id {key_id}")
        self._keys[key_id]["revoked"] = True
        self._save()

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(self._keys, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, self.path)
        self._mtime = self.path.stat().st_mtime
