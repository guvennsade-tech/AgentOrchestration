"""Docker build validation — ensures network-off packaging stage."""

import json
import subprocess
from pathlib import Path
from typing import List

DOCKERFILE = Path(__file__).parent.parent / "Dockerfile"


def get_dockerfile_stages() -> List[str]:
    """Parse Dockerfile and return named stage names."""
    stages = []
    with open(DOCKERFILE, "r") as f:
        for line in f:
            stripped = line.strip()
            if stripped.upper().startswith("FROM") and " AS " in stripped.upper():
                stage_name = stripped.split(" AS ")[-1].split()[0]
                stages.append(stage_name)
    return stages


def test_final_stage_has_network_disabled_label():
    """Regression test for #1574 — final stage must declare network-off policy."""
    assert DOCKERFILE.exists(), "Dockerfile must exist"
    content = DOCKERFILE.read_text()

    # Must be multi-stage
    stages = get_dockerfile_stages()
    assert len(stages) >= 2, f"Expected >=2 stages, found {stages}"

    # Final stage must have network-off label
    lines = content.splitlines()
    final_from_idx = max(
        i for i, line in enumerate(lines)
        if line.strip().upper().startswith("FROM")
    )
    tail = "\n".join(lines[final_from_idx:])
    assert 'network-policy="disabled"' in tail, (
        "Final stage must declare network-off policy label"
    )


def test_final_stage_has_no_network_tools():
    """Final stage should not install curl, wget, or apt."""
    content = DOCKERFILE.read_text()
    lines = content.splitlines()

    # Find the final FROM and check everything after it
    final_from_idx = max(
        i for i, line in enumerate(lines)
        if line.strip().upper().startswith("FROM")
    )
    tail_lines = lines[final_from_idx:]

    banned = ["curl", "wget", "apt-get", "pip install"]
    for line in tail_lines:
        lower = line.lower()
        for cmd in banned:
            assert cmd not in lower, (
                f"Final packaging stage must not use '{cmd}': {line.strip()}"
            )


def test_only_copy_from_builder_in_final_stage():
    """Final stage must only COPY from builder, not download anything."""
    content = DOCKERFILE.read_text()
    lines = content.splitlines()

    final_from_idx = max(
        i for i, line in enumerate(lines)
        if line.strip().upper().startswith("FROM")
    )
    tail_lines = lines[final_from_idx:]

    for line in tail_lines:
        stripped = line.strip()
        if stripped.upper().startswith("COPY") or stripped.upper().startswith("ADD"):
            assert "--from=" in stripped, (
                f"Final stage must only COPY from previous stage: {stripped}"
            )


def test_builder_stage_exists():
    """There must be a builder stage before the packager."""
    stages = get_dockerfile_stages()
    assert "builder" in [s.lower() for s in stages], "Must have a builder stage"
    assert "packager" in [s.lower() for s in stages], "Must have a packager stage"
