import pytest
from src.common.docker_manifest import ManifestValidator, ManifestValidationError


class TestManifestValidator:
    def test_valid_manifest_pushes(self):
        """A fully validated manifest should push successfully."""
        manifest = {
            "amd64": {"digest": "sha256:abc123", "tested": True, "scanned": True},
            "arm64": {"digest": "sha256:def456", "tested": True, "scanned": True},
        }
        validator = ManifestValidator(manifest)
        result = validator.push()
        assert result["amd64"] == "sha256:abc123"
        assert result["arm64"] == "sha256:def456"

    def test_missing_architecture_fails(self):
        """Regression test for #725 — missing architecture must fail closed."""
        manifest = {
            "amd64": {"digest": "sha256:abc123", "tested": True, "scanned": True},
        }
        validator = ManifestValidator(manifest)
        with pytest.raises(ManifestValidationError, match="Missing architectures"):
            validator.push()

    def test_untested_architecture_fails(self):
        """An architecture that hasn't passed tests must fail."""
        manifest = {
            "amd64": {"digest": "sha256:abc123", "tested": True, "scanned": True},
            "arm64": {"digest": "sha256:def456", "tested": False, "scanned": True},
        }
        validator = ManifestValidator(manifest)
        with pytest.raises(ManifestValidationError, match="has not passed tests"):
            validator.push()

    def test_unscanned_architecture_fails(self):
        """An architecture that hasn't passed security scan must fail."""
        manifest = {
            "amd64": {"digest": "sha256:abc123", "tested": True, "scanned": True},
            "arm64": {"digest": "sha256:def456", "tested": True, "scanned": False},
        }
        validator = ManifestValidator(manifest)
        with pytest.raises(ManifestValidationError, match="has not passed security scan"):
            validator.push()

    def test_missing_digest_fails(self):
        """An architecture entry without a digest must fail."""
        manifest = {
            "amd64": {"digest": "sha256:abc123", "tested": True, "scanned": True},
            "arm64": {"tested": True, "scanned": True},
        }
        validator = ManifestValidator(manifest)
        with pytest.raises(ManifestValidationError, match="has no digest"):
            validator.push()

    def test_empty_manifest_fails(self):
        """An empty manifest must fail closed."""
        validator = ManifestValidator({})
        with pytest.raises(ManifestValidationError, match="Manifest is empty"):
            validator.push()

    def test_summary_returns_expected_shape(self):
        """summary() should list each architecture with its status."""
        manifest = {
            "amd64": {"digest": "sha256:abc123", "tested": True, "scanned": True},
            "arm64": {"digest": "sha256:def456", "tested": True, "scanned": True},
        }
        validator = ManifestValidator(manifest)
        summary = validator.summary()
        assert len(summary) == 2
        assert all("architecture" in item for item in summary)
        assert all("ready" in item for item in summary)
        assert all(item["ready"] for item in summary)
