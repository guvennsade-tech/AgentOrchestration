"""Deployment preflight — backup verification before destructive migrations."""

import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional


class PreflightError(Exception):
    """Raised when a deployment preflight check fails."""
    pass


@dataclass
class BackupRecord:
    """Represents a verified backup."""
    timestamp: datetime
    source: str
    restored: bool = False  # Whether a restore test passed


@dataclass
class Migration:
    """Represents a database or schema migration."""
    name: str
    destructive: bool = False
    metadata: Dict = field(default_factory=dict)


class PreflightCheck:
    """
    Verifies backup freshness before allowing destructive migrations.
    """

    # Maximum age a backup can have and still be considered "fresh"
    DEFAULT_MAX_BACKUP_AGE_HOURS = 24

    def __init__(self, max_backup_age_hours: int = DEFAULT_MAX_BACKUP_AGE_HOURS):
        self.max_backup_age = timedelta(hours=max_backup_age_hours)
        self._backups: Dict[str, BackupRecord] = {}

    def register_backup(self, source: str, timestamp: Optional[datetime] = None, restored: bool = False) -> None:
        """Register a verified backup."""
        self._backups[source] = BackupRecord(
            timestamp=timestamp or datetime.now(timezone.utc),
            source=source,
            restored=restored,
        )

    def verify_backup(self, source: str) -> BackupRecord:
        """
        Verify that a backup exists, is fresh, and passed a restore test.

        Raises:
            PreflightError: if backup is missing, stale, or unverified.
        """
        backup = self._backups.get(source)
        if backup is None:
            raise PreflightError(f"No backup registered for source: {source}")

        now = datetime.now(timezone.utc)
        if now - backup.timestamp > self.max_backup_age:
            raise PreflightError(
                f"Backup for {source} is stale. "
                f"Age: {now - backup.timestamp} (max: {self.max_backup_age})"
            )

        if not backup.restored:
            raise PreflightError(f"Backup for {source} has not passed a restore test.")

        return backup

    def get_backup_summary(self, source: str) -> Dict:
        """Return human-readable backup status for preflight reports."""
        backup = self._backups.get(source)
        if backup is None:
            return {"source": source, "status": "missing"}
        now = datetime.now(timezone.utc)
        age = now - backup.timestamp
        return {
            "source": source,
            "status": "verified" if backup.restored and age <= self.max_backup_age else "stale",
            "timestamp": backup.timestamp.isoformat(),
            "age_hours": age.total_seconds() / 3600,
            "restored": backup.restored,
        }


class DeployManager:
    """
    Runs migrations only after preflight checks pass for destructive changes.
    """

    def __init__(self, preflight: PreflightCheck):
        self.preflight = preflight
        self._applied: List[str] = []

    def apply_migration(self, migration: Migration, source: str) -> Dict:
        """
        Apply a migration if preflight passes.

        For destructive migrations, a fresh verified backup is required.
        """
        if migration.destructive:
            backup = self.preflight.verify_backup(source)
            result = {
                "migration": migration.name,
                "destructive": True,
                "backup_timestamp": backup.timestamp.isoformat(),
                "backup_source": backup.source,
                "status": "applied",
            }
        else:
            result = {
                "migration": migration.name,
                "destructive": False,
                "status": "applied",
            }

        self._applied.append(migration.name)
        return result

    def list_applied(self) -> List[str]:
        return self._applied.copy()
