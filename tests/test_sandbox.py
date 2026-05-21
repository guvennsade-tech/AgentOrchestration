import pytest
import os
import tempfile
from pathlib import Path
from src.agent.sandbox import AgentSandbox, ResourceLimits


class TestAgentSandbox:
    def test_default_base_path_is_absolute(self):
        """Default base_path should be absolute even when created from mkdtemp."""
        sandbox = AgentSandbox()
        assert sandbox.base_path.is_absolute()
        assert sandbox.base_path.exists()

    def test_resolves_relative_base_path(self):
        """Regression test for #1602 — relative paths must be resolved."""
        with tempfile.TemporaryDirectory() as tmp:
            rel = os.path.relpath(tmp)
            sandbox = AgentSandbox(base_path=rel)
            assert sandbox.base_path.is_absolute()
            assert sandbox.base_path.resolve() == Path(tmp).resolve()

    def test_resolves_symlink_in_base_path(self, tmp_path):
        """Symlinks in base_path should be resolved."""
        real_dir = tmp_path / "real"
        real_dir.mkdir()
        link_dir = tmp_path / "link"
        link_dir.symlink_to(real_dir)
        
        sandbox = AgentSandbox(base_path=str(link_dir))
        assert sandbox.base_path == real_dir.resolve()

    def test_create_and_get_path(self):
        sandbox = AgentSandbox()
        path = sandbox.create("agent_1")
        assert path.exists()
        assert sandbox.get_path("agent_1") == path

    def test_destroy_removes_sandbox(self):
        sandbox = AgentSandbox()
        path = sandbox.create("agent_1")
        assert sandbox.destroy("agent_1")
        assert not path.exists()

    def test_cleanup_all(self):
        sandbox = AgentSandbox()
        p1 = sandbox.create("agent_1")
        p2 = sandbox.create("agent_2")
        sandbox.cleanup_all()
        assert not p1.exists()
        assert not p2.exists()
        assert sandbox.get_path("agent_1") is None
