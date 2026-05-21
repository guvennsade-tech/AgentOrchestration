"""Tests for deployment preflight — backup freshness checks."""

import pytest
from datetime import datetime, timedelta, timezone

from src.deploy.preflight import (
    BackupRecord,
    Migration,
    PreflightCheck,
    PreflightError,
    DeployManager,
)


class TestPreflightCheck:
    def test_missing_backup_fails(self):
        """Regression test for #1664 — destructive migration without backup must fail."""
        preflight = PreflightCheck()
        with pytest.raises(PreflightError, match="No backup registered"):
            preflight.verify_backup("db-prod")

    def test_stale_backup_fails(self):
        preflight = PreflightCheck(max_backup_age_hours=1)
        old_time = datetime.now(timezone.utc) - timedelta(hours=2)
        preflight.register_backup("db-prod", timestamp=old_time, restored=True)
        with pytest.raises(PreflightError, match="stale"):
            preflight.verify_backup("db-prod")

    def test_unrestored_backup_fails(self):
        preflight = PreflightCheck()
        preflight.register_backup("db-prod", restored=False)
        with pytest.raises(PreflightError, match="not passed a restore test"):
            preflight.verify_backup("db-prod")

    def test_fresh_restored_backup_passes(self):
        preflight = PreflightCheck()
        preflight.register_backup("db-prod", restored=True)
        backup = preflight.verify_backup("db-prod")
        assert backup.source == "db-prod"
        assert backup.restored is True

    def test_backup_summary_shows_verified(self):
        preflight = PreflightCheck()
        preflight.register_backup("db-prod", restored=True)
        summary = preflight.get_backup_summary("db-prod")
        assert summary["status"] == "verified"
        assert summary["restored"] is True

    def test_backup_summary_shows_missing(self):
        preflight = PreflightCheck()
        summary = preflight.get_backup_summary("db-prod")
        assert summary["status"] == "missing"

    def test_backup_summary_shows_stale(self):
        preflight = PreflightCheck(max_backup_age_hours=1)
        old_time = datetime.now(timezone.utc) - timedelta(hours=2)
        preflight.register_backup("db-prod", timestamp=old_time, restored=True)
        summary = preflight.get_backup_summary("db-prod")
        assert summary["status"] == "stale"


class TestDeployManager:
    def test_destructive_migration_requires_backup(self):
        preflight = PreflightCheck()
        deploy = DeployManager(preflight)
        migration = Migration("drop_legacy_table", destructive=True)
        with pytest.raises(PreflightError, match="No backup registered"):
            deploy.apply_migration(migration, "db-prod")

    def test_destructive_migration_with_verified_backup_succeeds(self):
        preflight = PreflightCheck()
        preflight.register_backup("db-prod", restored=True)
        deploy = DeployManager(preflight)
        migration = Migration("drop_legacy_table", destructive=True)
        result = deploy.apply_migration(migration, "db-prod")
        assert result["status"] == "applied"
        assert result["destructive"] is True
        assert "backup_timestamp" in result

    def test_non_destructive_migration_skips_backup_check(self):
        preflight = PreflightCheck()
        deploy = DeployManager(preflight)
        migration = Migration("add_index", destructive=False)
        result = deploy.apply_migration(migration, "db-prod")
        assert result["status"] == "applied"
        assert result["destructive"] is False
        assert "backup_timestamp" not in result

    def test_applied_migrations_tracked(self):
        preflight = PreflightCheck()
        preflight.register_backup("db-prod", restored=True)
        deploy = DeployManager(preflight)
        deploy.apply_migration(Migration("m1", destructive=False), "db-prod")
        deploy.apply_migration(Migration("m2", destructive=True), "db-prod")
        assert deploy.list_applied() == ["m1", "m2"]
