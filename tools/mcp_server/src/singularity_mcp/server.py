"""MCP server singularity-dev: read-only access to the platform state."""

# No `from __future__ import annotations`: MCPServer evaluates the tool signatures.
import asyncio
from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import BaseModel, Field

from singularity_mcp.models import (
    CapacityResult, DecisionsResult, FactsResult, ItemResult, ItemsResult, LimitsResult,
)
from singularity_mcp.redact import Masker, default_masker
from singularity_mcp.runner import REPO_ROOT, Runner, ToolFailure, subprocess_runner
from singularity_mcp.service import MAX_LIMIT, Service

INSTRUCTIONS = (
    "Read-only view of the PROJECT SINGULARITY platform: registry items (tasks, ADRs), facts, "
    "decisions, LLM limits and free agent slots. Use it instead of reading files or running "
    "scripts when you have no shell. Answers are typed, cut to size and have secrets masked. "
    "It never changes anything; statuses and decisions are changed by the Orchestrator only."
)

ANN = ToolAnnotations(read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False)
Limit = Annotated[int, Field(ge=1, le=MAX_LIMIT, description="Maximum rows")]


def _cut(msg: str, cap: int = 800) -> str:
    """Keep the tail of an already masked message: the error is at its end."""
    return msg if len(msg) <= cap else "..." + msg[-cap:]


def build_server(runner: Runner | None = None, root: Path = REPO_ROOT, masker: Masker | None = None) -> MCPServer:
    mask = masker or default_masker()
    svc = Service(root, runner or subprocess_runner(root), lambda s: mask(s))
    server = MCPServer("singularity-dev", instructions=INSTRUCTIONS, log_level="WARNING")

    async def call[T: BaseModel](fn: Any, model: type[T], *args: Any) -> T:
        try:
            result = await asyncio.to_thread(fn, *args)
            return model.model_validate(mask(result.model_dump(mode="json")))
        except ToolFailure as ex:
            raise ToolError(_cut(mask(str(ex)))) from None
        except Exception as ex:  # an unexpected failure must not leak a secret in its message
            raise ToolError(_cut(mask(f"{type(ex).__name__}: {ex}"))) from None

    def tool(name: str, description: str):
        return server.tool(name=name, description=description, annotations=ANN, structured_output=True)

    @tool("items", "List registry items (tasks, ADRs, experiments) as kb_db does. Filters are ANDed; "
                   "status values: PROPOSED, APPROVED, IN_PROGRESS, REVIEW, DONE, BLOCKED, REJECTED, DEFERRED. "
                   "text is a full-text match on the title.")
    async def items(
        type: Annotated[str | None, Field(description="Item type, e.g. TASK, ADR, EXP")] = None,
        status: str | None = None,
        agent: str | None = None,
        milestone: str | None = None,
        text: str | None = None,
        limit: Limit = 30,
    ) -> ItemsResult:
        return await call(svc.items, ItemsResult, type, status, agent, milestone, text, limit)

    @tool("item", "One registry item by id (TASK-0215) with its file path; include_text=true adds the file text "
                  "(cut at 40000 characters). Only files inside the repository, never dot-files.")
    async def item(id: str, include_text: bool = False) -> ItemResult:
        return await call(svc.item, ItemResult, id, include_text)

    @tool("facts", "Search the platform facts (development/FACTS.yaml) by text or keyword; drift=true "
                   "means the probe of a fact disagrees with the files. Empty query lists facts.")
    async def facts(query: str | None = None, drift_only: bool = False, limit: Limit = 30) -> FactsResult:
        return await call(svc.facts, FactsResult, query, drift_only, limit)

    @tool("decisions", "Owner decisions (DECISIONS_LOG, '#622') and Orchestrator decisions (ORCH_DECISIONS, "
                       "'O-113'). Give ref for one decision, or text and/or since (YYYY-MM-DD) to search.")
    async def decisions(ref: str | None = None, text: str | None = None, since: str | None = None,
                        limit: Limit = 20) -> DecisionsResult:
        return await call(svc.decisions, DecisionsResult, ref, text, since, limit)

    @tool("limits", "State of the LLM subscriptions (claude, codex, agy-sonnet, gemini-ui, deepseek): "
                    "ok | low | short | out | unknown, headroom and reset time. Advisory.")
    async def limits() -> LimitsResult:
        return await call(svc.limits, LimitsResult)

    @tool("capacity", "Machine load and free agent slots: cores, load, running tests/landings, "
                      "agent_slots_free, whether test runs are blocked, lock holders.")
    async def capacity() -> CapacityResult:
        return await call(svc.capacity, CapacityResult)

    return server
