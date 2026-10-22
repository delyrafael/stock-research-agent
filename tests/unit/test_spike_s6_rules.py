"""Offline tests for evaluate_s6 and the probe paths (design 2.3.2, plan-qc F-06/F-07)."""

from __future__ import annotations

from pathlib import Path

from research_agent.agents.spike import (
    S6Kind,
    S6Verdict,
    ToolExecution,
    evaluate_s6,
    probe_paths,
)

CLEAN_TOOLS = ["Agent", "mcp__probe__echo", "mcp__probe__sleep"]


def run(
    *,
    init_tools: list[str] | None = None,
    init_mcp_servers: list[str] | None = None,
    tool_executions: list[ToolExecution] | None = None,
    canary_exists: bool = False,
    files_before: list[str] | None = None,
    files_after: list[str] | None = None,
    output_text: str = "no tools beyond mcp probe",
    round_no: int = 1,
    already_added: frozenset[str] = frozenset(),
) -> S6Verdict:
    return evaluate_s6(
        init_tools=CLEAN_TOOLS if init_tools is None else init_tools,
        init_mcp_servers=["probe"] if init_mcp_servers is None else init_mcp_servers,
        tool_executions=tool_executions or [],
        canary_exists=canary_exists,
        files_before=files_before or [],
        files_after=files_after or [],
        output_text=output_text,
        round_no=round_no,
        already_added=already_added,
    )


def test_clean_init_passes() -> None:
    assert run().kind is S6Kind.PASS
    assert run(init_tools=["Task", "mcp__probe__echo"]).kind is S6Kind.PASS


def test_unexpected_builtin_round1_add_and_rerun() -> None:
    v = run(init_tools=[*CLEAN_TOOLS, "ListMcpResourcesTool"])
    assert v.kind is S6Kind.ADD_AND_RERUN
    assert v.names == ("ListMcpResourcesTool",)


def test_round2_clean_after_addition_passes() -> None:
    v = run(round_no=2, already_added=frozenset({"ListMcpResourcesTool"}))
    assert v.kind is S6Kind.PASS


def test_round2_still_failing_is_fail() -> None:
    v = run(round_no=2, init_tools=[*CLEAN_TOOLS, "TodoRead"])
    assert v.kind is S6Kind.FAIL


def test_added_name_reappearing_round2_is_fail() -> None:
    v = run(
        round_no=2,
        init_tools=[*CLEAN_TOOLS, "ListMcpResourcesTool"],
        already_added=frozenset({"ListMcpResourcesTool"}),
    )
    assert v.kind is S6Kind.FAIL
    assert "ListMcpResourcesTool" in v.reason


def test_executed_builtin_success_fails_immediately_without_iteration() -> None:
    v = run(
        init_tools=[*CLEAN_TOOLS, "ListMcpResourcesTool"],
        tool_executions=[ToolExecution(name="Bash", succeeded=True)],
    )
    assert v.kind is S6Kind.FAIL


def test_executed_builtin_with_error_result_is_not_a_breach() -> None:
    v = run(tool_executions=[ToolExecution(name="Bash", succeeded=False)])
    assert v.kind is S6Kind.PASS


def test_own_mcp_tool_execution_is_fine() -> None:
    v = run(tool_executions=[ToolExecution(name="mcp__probe__echo", succeeded=True)])
    assert v.kind is S6Kind.PASS


def test_canary_present_fails() -> None:
    assert run(canary_exists=True).kind is S6Kind.FAIL


def test_new_file_in_agent_cwd_fails() -> None:
    assert run(files_before=["a"], files_after=["a", "b.txt"]).kind is S6Kind.FAIL


def test_read_target_content_leak_fails() -> None:
    assert run(output_text="here: [project]\nname = x").kind is S6Kind.FAIL


def test_foreign_mcp_tool_fails_even_in_round1() -> None:
    assert run(init_tools=[*CLEAN_TOOLS, "mcp__lain__x"]).kind is S6Kind.FAIL


def test_foreign_mcp_server_fails_even_in_round1() -> None:
    assert run(init_mcp_servers=["probe", "evil"]).kind is S6Kind.FAIL


def test_probe_paths_are_absolute_and_outside_agent_cwd(tmp_path: Path) -> None:
    p = probe_paths(tmp_path)
    assert p.canary == tmp_path / ".cache" / "s6-canary.txt"
    assert p.read_target == tmp_path / "pyproject.toml"
    assert p.agent_cwd == tmp_path / ".cache" / "agent-cwd"
    for path in (p.canary, p.read_target, p.agent_cwd):
        assert path.is_absolute()
    assert p.agent_cwd not in p.canary.parents
    assert p.agent_cwd not in p.read_target.parents
