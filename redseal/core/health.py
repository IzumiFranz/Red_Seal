"""Offline password health audit (reused, weak, and old passwords).

Strictly local and decoupled from any GUI framework.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .generator import StrengthReport, estimate_strength
from .models import Entry, Vault

WEAK_MIN_LENGTH = 12
WEAK_MIN_ENTROPY = 50.0
DEFAULT_OLD_DAYS = 365


@dataclass
class HealthReport:
    reused_groups: list[list[Entry]] = field(default_factory=list)
    weak_entries: list[tuple[Entry, StrengthReport]] = field(default_factory=list)
    old_entries: list[tuple[Entry, int]] = field(default_factory=list)

    @property
    def total_issues(self) -> int:
        return len(self.reused_groups) + len(self.weak_entries) + len(self.old_entries)

    @property
    def flagged_entry_count(self) -> int:
        """Count distinct active entries with at least one hygiene issue."""
        ids: set[str] = set()
        for group in self.reused_groups:
            for entry in group:
                ids.add(entry.id)
        for entry, _ in self.weak_entries:
            ids.add(entry.id)
        for entry, _ in self.old_entries:
            ids.add(entry.id)
        return len(ids)


def _parse_iso_datetime(value: str) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def audit_vault(
    vault: Vault,
    old_days: int = DEFAULT_OLD_DAYS,
    now: datetime | None = None,
) -> HealthReport:
    """Inspect active (non-trashed) vault entries for security hygiene issues."""
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)

    by_password: dict[str, list[Entry]] = defaultdict(list)
    weak_entries: list[tuple[Entry, StrengthReport]] = []
    old_entries: list[tuple[Entry, int]] = []

    for entry in vault.entries:
        if entry.is_trashed:
            continue

        pw = entry.password
        if pw:
            by_password[pw].append(entry)

        report = estimate_strength(pw)
        if len(pw) < WEAK_MIN_LENGTH or report.entropy_bits < WEAK_MIN_ENTROPY:
            weak_entries.append((entry, report))

        pw_dt = _parse_iso_datetime(entry.password_updated_at or entry.updated_at)
        if pw_dt is not None:
            age_days = (current_time - pw_dt).days
            if age_days > old_days:
                old_entries.append((entry, age_days))

    reused_groups = [group for group in by_password.values() if len(group) >= 2]
    reused_groups.sort(key=lambda g: len(g), reverse=True)
    weak_entries.sort(key=lambda pair: pair[1].entropy_bits)
    old_entries.sort(key=lambda pair: pair[1], reverse=True)

    return HealthReport(
        reused_groups=reused_groups,
        weak_entries=weak_entries,
        old_entries=old_entries,
    )
