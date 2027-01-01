"""Data models for the offline password vault.

Strictly decoupled from any GUI framework.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
import uuid

CATEGORIES: tuple[str, ...] = (
    "Email & Google",
    "Finance",
    "Work & Dev",
    "Gaming",
    "Social",
    "Other",
)

MAX_PASSWORD_HISTORY = 5
CURRENT_SCHEMA_VERSION = 1


def utc_now_iso() -> str:
    """Return the current UTC timestamp as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


@dataclass
class CustomField:
    label: str
    value: str
    is_secret: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "value": self.value,
            "is_secret": bool(self.is_secret),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CustomField:
        return cls(
            label=str(data.get("label", "")),
            value=str(data.get("value", "")),
            is_secret=bool(data.get("is_secret", False)),
        )


@dataclass
class PasswordHistoryEntry:
    password: str
    changed_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "password": self.password,
            "changed_at": self.changed_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PasswordHistoryEntry:
        return cls(
            password=str(data.get("password", "")),
            changed_at=str(data.get("changed_at", utc_now_iso())),
        )


@dataclass
class Entry:
    id: str
    title: str
    category: str = "Other"
    url: str = ""
    username: str = ""
    password: str = ""
    notes: str = ""
    custom_fields: list[CustomField] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    is_favorite: bool = False
    is_trashed: bool = False
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)
    password_updated_at: str = field(default_factory=utc_now_iso)
    password_history: list[PasswordHistoryEntry] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        title: str,
        category: str = "Other",
        url: str = "",
        username: str = "",
        password: str = "",
        notes: str = "",
        custom_fields: list[CustomField] | None = None,
        tags: list[str] | None = None,
        is_favorite: bool = False,
    ) -> Entry:
        now = utc_now_iso()
        clean_category = str(category).strip() or "Other"
        return cls(
            id=str(uuid.uuid4()),
            title=title,
            category=clean_category,
            url=url,
            username=username,
            password=password,
            notes=notes,
            custom_fields=list(custom_fields) if custom_fields else [],
            tags=list(tags) if tags else [],
            is_favorite=is_favorite,
            is_trashed=False,
            created_at=now,
            updated_at=now,
            password_updated_at=now,
            password_history=[],
        )

    def update_password(self, new_password: str) -> None:
        """Update the entry's password, archiving the previous one (last 5)."""
        if new_password == self.password:
            return
        now = utc_now_iso()
        if self.password:
            self.password_history.append(
                PasswordHistoryEntry(password=self.password, changed_at=now)
            )
            if len(self.password_history) > MAX_PASSWORD_HISTORY:
                self.password_history = self.password_history[-MAX_PASSWORD_HISTORY:]
        self.password = new_password
        self.password_updated_at = now
        self.updated_at = now

    def touch(self) -> None:
        self.updated_at = utc_now_iso()

    def clear_sensitive_data(self) -> None:
        self.title = ""
        self.url = ""
        self.username = ""
        self.password = ""
        self.notes = ""
        for cf in self.custom_fields:
            cf.label = ""
            cf.value = ""
        self.custom_fields.clear()
        self.tags.clear()
        for hist in self.password_history:
            hist.password = ""
        self.password_history.clear()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "category": self.category,
            "url": self.url,
            "username": self.username,
            "password": self.password,
            "notes": self.notes,
            "custom_fields": [cf.to_dict() for cf in self.custom_fields],
            "tags": list(self.tags),
            "is_favorite": bool(self.is_favorite),
            "is_trashed": bool(self.is_trashed),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "password_updated_at": self.password_updated_at,
            "password_history": [h.to_dict() for h in self.password_history],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Entry:
        now = utc_now_iso()
        raw_category = str(data.get("category", "Other")).strip()
        category = raw_category or "Other"
        created_at = str(data.get("created_at", now))
        updated_at = str(data.get("updated_at", created_at))
        password_updated_at = str(data.get("password_updated_at", updated_at))
        custom_fields = [
            CustomField.from_dict(cf) for cf in data.get("custom_fields", [])
        ]
        password_history = [
            PasswordHistoryEntry.from_dict(h) for h in data.get("password_history", [])
        ][-MAX_PASSWORD_HISTORY:]
        tags = [str(t) for t in data.get("tags", [])]
        return cls(
            id=str(data.get("id", str(uuid.uuid4()))),
            title=str(data.get("title", "")),
            category=category,
            url=str(data.get("url", "")),
            username=str(data.get("username", "")),
            password=str(data.get("password", "")),
            notes=str(data.get("notes", "")),
            custom_fields=custom_fields,
            tags=tags,
            is_favorite=bool(data.get("is_favorite", False)),
            is_trashed=bool(data.get("is_trashed", False)),
            created_at=created_at,
            updated_at=updated_at,
            password_updated_at=password_updated_at,
            password_history=password_history,
        )


@dataclass
class VaultSettings:
    auto_lock_minutes: int = 3
    clipboard_clear_seconds: int = 30
    lock_on_minimize: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "auto_lock_minutes": int(self.auto_lock_minutes),
            "clipboard_clear_seconds": int(self.clipboard_clear_seconds),
            "lock_on_minimize": bool(self.lock_on_minimize),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VaultSettings:
        auto_lock = int(data.get("auto_lock_minutes", 3))
        clip_clear = int(data.get("clipboard_clear_seconds", 30))
        return cls(
            auto_lock_minutes=max(1, min(120, auto_lock)),
            clipboard_clear_seconds=max(5, min(300, clip_clear)),
            lock_on_minimize=bool(data.get("lock_on_minimize", False)),
        )


@dataclass
class Vault:
    entries: list[Entry] = field(default_factory=list)
    settings: VaultSettings = field(default_factory=VaultSettings)
    schema_version: int = CURRENT_SCHEMA_VERSION
    custom_categories: list[str] = field(default_factory=list)

    def all_categories(self) -> list[str]:
        """Return built-in + custom categories with 'Other' always last."""
        result: list[str] = []
        seen: set[str] = set()

        def _add(raw: str) -> None:
            clean = raw.strip()
            if not clean:
                return
            key = clean.lower()
            if key == "other" or key in seen:
                return
            seen.add(key)
            result.append(clean)

        for cat in CATEGORIES:
            _add(cat)
        for cat in self.custom_categories:
            _add(cat)
        for entry in self.entries:
            _add(entry.category)
        result.append("Other")
        return result

    def add_category(self, name: str) -> str:
        """Add a custom category (case-insensitive dedupe) and return canonical name."""
        clean = name.strip()
        if not clean:
            raise ValueError("Category name cannot be empty.")
        key = clean.lower()
        for existing in self.all_categories():
            if existing.lower() == key:
                return existing
        self.custom_categories.append(clean)
        return clean

    def find_entry(self, entry_id: str) -> Entry | None:
        for entry in self.entries:
            if entry.id == entry_id:
                return entry
        return None

    def clear_sensitive_data(self) -> None:
        """Clear all in-memory entry strings and collections."""
        for entry in self.entries:
            entry.clear_sensitive_data()
        self.entries.clear()
        self.custom_categories.clear()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": int(self.schema_version),
            "settings": self.settings.to_dict(),
            "custom_categories": list(self.custom_categories),
            "entries": [entry.to_dict() for entry in self.entries],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Vault:
        schema_version = int(data.get("schema_version", CURRENT_SCHEMA_VERSION))
        settings = VaultSettings.from_dict(data.get("settings", {}))
        raw_custom = data.get("custom_categories", [])
        custom_categories = [
            str(c).strip() for c in raw_custom if str(c).strip()
        ]
        entries = [Entry.from_dict(item) for item in data.get("entries", [])]
        return cls(
            entries=entries,
            settings=settings,
            schema_version=schema_version,
            custom_categories=custom_categories,
        )
