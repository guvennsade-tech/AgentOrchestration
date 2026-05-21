"""Tests for AgentRegistry protocol-version enforcement."""

import pytest
from src.agent.registry import AgentRegistry, ProtocolVersionError


class TestProtocolVersion:
    def test_register_with_compatible_version(self):
        registry = AgentRegistry()
        agent_id = registry.register("test", "type1", protocol_version="2.1.0")
        agent = registry.get(agent_id)
        assert agent["protocol_version"] == "2.1.0"

    def test_register_with_exact_version(self):
        registry = AgentRegistry()
        agent_id = registry.register("test", "type1", protocol_version="2.0.0")
        assert registry.get(agent_id) is not None

    def test_register_rejects_incompatible_major(self):
        """Regression test for #1580 — incompatible protocol upgrades must be blocked."""
        registry = AgentRegistry()
        with pytest.raises(ProtocolVersionError, match="Incompatible protocol version"):
            registry.register("test", "type1", protocol_version="3.0.0")

    def test_register_rejects_old_major(self):
        registry = AgentRegistry()
        with pytest.raises(ProtocolVersionError, match="Incompatible protocol version"):
            registry.register("test", "type1", protocol_version="1.9.9")

    def test_register_rejects_malformed_version(self):
        registry = AgentRegistry()
        with pytest.raises(ProtocolVersionError, match="Incompatible protocol version"):
            registry.register("test", "type1", protocol_version="not-a-version")

    def test_get_rejects_incompatible_at_resolution(self):
        """An agent that becomes incompatible after registration must raise at get()."""
        registry = AgentRegistry()
        agent_id = registry.register("test", "type1", protocol_version="2.0.0")
        # Simulate a downstream protocol bump by mutating the stored version
        registry._agents[agent_id]["protocol_version"] = "3.0.0"
        with pytest.raises(ProtocolVersionError, match="incompatible protocol"):
            registry.get(agent_id)

    def test_default_version_is_compatible(self):
        """When no protocol_version is supplied, default should succeed."""
        registry = AgentRegistry()
        agent_id = registry.register("test", "type1")
        assert registry.get(agent_id) is not None

    def test_invalidate_incompatible_removes_stale_agents(self):
        registry = AgentRegistry()
        registry.register("good", "type1", protocol_version="2.0.0")
        bad_id = registry.register("bad", "type1", protocol_version="2.0.0")
        # Make one agent incompatible
        registry._agents[bad_id]["protocol_version"] = "3.0.0"
        removed = registry.invalidate_incompatible()
        assert removed == 1
        assert registry.get(bad_id) is None
        assert registry.count() == 1
