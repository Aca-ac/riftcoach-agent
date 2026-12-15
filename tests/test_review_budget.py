import os
import subprocess
import sys


def test_agent_stop_is_diagnosed_without_payload(caplog):
    from app.agent.draft import AgentDraftPreparationError, AgentFailureObservation
    from app.agent.loop import AgentRunStatus, AgentStopReason
    from app.harness.runtime import ReviewHarness

    error = AgentDraftPreparationError(
        "private", failure=AgentFailureObservation(
            AgentRunStatus.STOPPED, AgentStopReason.MAX_TOOL_CALLS, "private"
        )
    )
    ReviewHarness._step_failure_reason("draft_preparation", error)
    assert "reason=max_tool_calls" in caplog.text
    assert "private" not in caplog.text


def test_diagnostics_are_allowlisted(caplog):
    from app.harness.runtime import ReviewHarness
    reason = ReviewHarness._step_failure_reason
    assert reason("draft_preparation", TimeoutError("private")) == "draft_preparation_failed"
    reason("evaluation", RuntimeError("llm failed with safe code: incomplete_chat_response"))
    reason("evaluation", RuntimeError("llm failed with safe code: private"))
    assert "reason=timeout" in caplog.text
    assert "reason=incomplete_chat_response" in caplog.text
    assert "private" not in caplog.text


def test_worker_budget_covers_extended_response():
    subprocess.run(
        [sys.executable, "-c",
         "from app.model_runtime import GLM53_FLASH_RUNTIME_PROFILE as profile; "
         "assert profile.max_output_tokens == 16384; "
         "assert 180 <= profile.agent_timeout_s <= profile.llm_tool_timeout_s "
         "< profile.transport_timeout_s"],
        env=dict(os.environ, RIFTCOACH_FLASH_REVIEW_BUDGET="1"),
        check=True,
    )
