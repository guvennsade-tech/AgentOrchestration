"""Docker multi-architecture manifest validation."""

from typing import Dict, List, Set


class ManifestValidationError(Exception):
    """Raised when a multi-arch manifest fails validation gates."""
    pass


class ManifestValidator:
    """
    Validates per-architecture digests before a multi-arch manifest push.

    Each architecture entry must include:
      - digest: the image digest string
      - tested: bool indicating test results passed
      - scanned: bool indicating security scan passed

    The manifest push is gated: any architecture missing required
    validation fails closed.
    """

    REQUIRED_ARCHITECTURES: Set[str] = {"amd64", "arm64"}

    def __init__(self, manifest: Dict[str, Dict]) -> None:
        self._manifest = manifest

    def validate(self) -> None:
        """
        Validate that every required architecture is present and
        has passed both test and scan gates.

        Raises:
            ManifestValidationError: if coverage is incomplete or any
            architecture has failed / missing validation.
        """
        if not self._manifest:
            raise ManifestValidationError("Manifest is empty.")

        present = set(self._manifest.keys())
        missing = self.REQUIRED_ARCHITECTURES - present
        if missing:
            raise ManifestValidationError(
                f"Missing architectures: {sorted(missing)}"
            )

        for arch, entry in self._manifest.items():
            digest = entry.get("digest")
            if not digest:
                raise ManifestValidationError(
                    f"Architecture '{arch}' has no digest."
                )

            if not entry.get("tested", False):
                raise ManifestValidationError(
                    f"Architecture '{arch}' digest {digest} has not passed tests."
                )

            if not entry.get("scanned", False):
                raise ManifestValidationError(
                    f"Architecture '{arch}' digest {digest} has not passed security scan."
                )

    def push(self) -> Dict[str, str]:
        """
        Push the manifest after validation.

        Returns:
            A summary dict mapping each architecture to its digest.

        Raises:
            ManifestValidationError: if validation fails.
        """
        self.validate()
        return {
            arch: entry["digest"]
            for arch, entry in self._manifest.items()
        }

    def summary(self) -> List[Dict]:
        """
        Return a summary of each architecture and its validation status.

        Useful for release notes and CI logs.
        """
        result = []
        for arch in sorted(self._manifest.keys()):
            entry = self._manifest[arch]
            result.append({
                "architecture": arch,
                "digest": entry.get("digest", "N/A"),
                "tested": entry.get("tested", False),
                "scanned": entry.get("scanned", False),
                "ready": entry.get("tested", False) and entry.get("scanned", False),
            })
        return result
