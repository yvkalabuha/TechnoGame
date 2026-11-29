"""Typed results of the tools (they become the outputSchema of each tool)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Item(BaseModel):
    id: str
    type: str | None = None
    status: str | None = None
    level: str | None = None
    milestone: str | None = None
    agent: str | None = None
    category: str | None = None
    priority: str | None = None
    needs_owner: bool | None = None
    approved_by: str | None = None
    approved_at: str | None = None
    approval_ref: str | None = None
    path: str | None = Field(None, description="Repository-relative path of the item file")
    title: str | None = None
    updated: str | None = None


class ItemsResult(BaseModel):
    items: list[Item]
    count: int
    truncated: bool = Field(description="More rows matched than `limit`")


class ItemResult(BaseModel):
    item: Item
    text: str | None = Field(None, description="File text when include_text=true")
    text_truncated: bool = False


class Fact(BaseModel):
    id: str
    statement: str | None = None
    source: str | None = None
    keywords: str | None = None
    reviewed: str | None = None
    drift: bool = Field(False, description="The probe of this fact disagrees with the files")
    drift_text: str | None = None


class FactsResult(BaseModel):
    facts: list[Fact]
    count: int
    truncated: bool


class Decision(BaseModel):
    kind: str = Field(description="log = DECISIONS_LOG (number), orch = ORCH_DECISIONS (O-NNN)")
    id: str = Field(description="'#622' or 'O-113'")
    date: str | None = None
    text: str | None = None
    source: str | None = Field(None, description="Who decided (log) or the basis (orch)")
    superseded_by: int | None = None
    file: str | None = None


class DecisionsResult(BaseModel):
    decisions: list[Decision]
    count: int
    truncated: bool


class ConsumerLimit(BaseModel):
    consumer: str
    state: str = Field(description="ok | low | short | out | unknown")
    headroom: float | None = None
    resets_at: str | None = None
    reason: str | None = None


class LimitsResult(BaseModel):
    consumers: list[ConsumerLimit]


class LockHolder(BaseModel):
    name: str
    pid: int | None = None
    since: float | None = None
    branch: str | None = None
    cmd: str | None = None


class CapacityResult(BaseModel):
    cores: int
    load1: float
    heavy: dict[str, int] = Field(description="Heavy processes by kind: test, godot, land")
    test_runs: int
    agent_slots_free: int
    autopilot_stopped: bool
    block_tests: bool = Field(description="Test and build runs are refused now")
    locks: list[LockHolder] | None = Field(None, description="Land/test/godot lock holders; null when Redis is down")
