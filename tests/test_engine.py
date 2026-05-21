import pytest
from unittest.mock import AsyncMock, patch
from src.orchestrator.engine import OrchestrationEngine
from src.agent import AgentRegistry, AgentStatus


class TestOrchestrationEngine:
    @pytest.fixture
    def engine(self):
        return OrchestrationEngine()

    @pytest.fixture
    def failing_agent(self):
        def _handler():
            raise RuntimeError("Simulated agent failure")
        return {"name": "FailingAgent", "handler": _handler}

    @pytest.fixture
    def success_agent(self):
        def _handler():
            return {"status": "ok"}
        return {"name": "SuccessAgent", "handler": _handler}

    @pytest.mark.asyncio
    async def test_failure_records_status_and_reason(self, engine, failing_agent):
        """Regression test for #1592 — failure must record terminal state before shutdown."""
        agent_id = engine.registry.register("test", "type1")
        engine.registry._agents[agent_id].update(failing_agent)
        task = {"id": "task-1", "target_agent": agent_id}

        with patch.object(engine, "_run_agent_task", side_effect=RuntimeError("Simulated failure")):
            await engine._execute_task(task)

        agent = engine.registry.get(agent_id)
        assert agent["status"] == AgentStatus.FAILED.value
        assert "failure_reason" in agent
        assert "Simulated failure" in agent["failure_reason"]

    @pytest.mark.asyncio
    async def test_failure_increments_error_metric(self, engine):
        """Each failure should increment the agent's error metric."""
        agent_id = engine.registry.register("test", "type1")
        task = {"id": "task-1", "target_agent": agent_id}

        with patch.object(engine, "_run_agent_task", side_effect=RuntimeError("Fail 1")):
            await engine._execute_task(task)

        with patch.object(engine, "_run_agent_task", side_effect=RuntimeError("Fail 2")):
            await engine._execute_task(task)

        agent = engine.registry.get(agent_id)
        assert agent["metrics"]["errors"] == 2

    @pytest.mark.asyncio
    async def test_success_does_not_record_failure(self, engine, success_agent):
        """Successful tasks should not leave a failure_reason entry."""
        agent_id = engine.registry.register("test", "type1")
        engine.registry._agents[agent_id].update(success_agent)
        task = {"id": "task-1", "target_agent": agent_id}

        with patch.object(engine, "_run_agent_task", return_value={"status": "ok"}):
            await engine._execute_task(task)

        agent = engine.registry.get(agent_id)
        assert agent["status"] == AgentStatus.PAUSED.value
        assert "failure_reason" not in agent or agent.get("failure_reason") is None

    @pytest.mark.asyncio
    async def test_failure_triggers_on_error_hooks(self, engine):
        """on_error hooks should still fire after status recording."""
        agent_id = engine.registry.register("test", "type1")
        task = {"id": "task-1", "target_agent": agent_id}
        hook_mock = AsyncMock()
        engine.register_hook("on_error", hook_mock)

        with patch.object(engine, "_run_agent_task", side_effect=ValueError("Bad input")):
            await engine._execute_task(task)

        hook_mock.assert_awaited_once()
        # Verify hook was called *after* status was recorded
        agent = engine.registry.get(agent_id)
        assert agent["status"] == AgentStatus.FAILED.value
