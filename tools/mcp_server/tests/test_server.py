from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from mcp import Client, StdioServerParameters
from mcp_types.version import SUPPORTED_PROTOCOL_VERSIONS

from singularity_mcp.redact import mask
from singularity_mcp.runner import Run
from singularity_mcp.server import build_server

from conftest import REPO, FakeRunner

TOOLS = {"items", "item", "facts", "decisions", "limits", "capacity"}

ITEM = {"id": "TASK-1", "type": "TASK", "status": "APPROVED", "agent": "developer", "needs_owner": False,
        "path": "development/tasks/T.md", "title": "t", "updated": "2026-11-29"}
CAPACITY = {"cores": 4, "load1": 1.5, "heavy": {"test": 0, "godot": 0, "land": 1}, "test_runs": 0,
            "agent_slots_free": 2, "autopilot_stopped": False, "block_tests": False,
            "locks": {"land": {"pid": 7, "since": 1.0, "branch": "b"}}, "limits": {}}
LIMITS = {"claude": {"consumer": "claude", "state": "ok", "headroom": 50.0, "resets_at": None, "reason": "r"}}


def answers(**extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "kb_db.py:items": [ITEM],
        "kb_db.py:facts": [{"id": "f1", "statement": "s", "keywords": "k", "drift": False}],
        "kb_db.py:decisions": [{"num": 622, "date": "2026-11-29", "text": "d", "source": "owner",
                                "superseded_by": None, "file": "x.md"}],
        "kb_db.py:orch": [{"id": "O-113", "date": "2026-11-28", "text": "o", "basis": "#617"}],
        "capacity.py": CAPACITY,
        "llm_limits.py": LIMITS,
    }
    base.update(extra)
    return base


def server_instructions(server: Any) -> str | None:
    return server.instructions


async def call(runner: FakeRunner, root: Path, name: str, args: dict[str, Any], **kw: Any):
    async with Client(build_server(runner, root, **kw)) as c:
        tools = {t.name: t for t in (await c.list_tools()).tools}
        res = await c.call_tool(name, args)
        return res, tools[name]


async def ok(runner: FakeRunner, root: Path, name: str, args: dict[str, Any], **kw: Any) -> dict[str, Any]:
    res, tool = await call(runner, root, name, args, **kw)
    assert not res.is_error, res.content
    jsonschema.validate(res.structured_content, tool.output_schema)  # structuredContent matches outputSchema
    return res.structured_content


async def test_tools_list_has_annotations_and_schemas(root: Path) -> None:
    async with Client(build_server(FakeRunner(), root)) as c:
        tools = (await c.list_tools()).tools
        assert {t.name for t in tools} == TOOLS
        for t in tools:
            a = t.annotations
            assert a is not None
            assert (a.read_only_hint, a.idempotent_hint, a.destructive_hint, a.open_world_hint) == (
                True, True, False, False)
            assert t.output_schema
        assert server_instructions(build_server(FakeRunner(), root))


@pytest.mark.parametrize("name,args", [
    ("items", {}), ("item", {"id": "TASK-1"}), ("facts", {}), ("decisions", {"text": "x"}),
    ("limits", {}), ("capacity", {}),
])
async def test_every_tool_returns_schema_valid_output(root: Path, name: str, args: dict[str, Any]) -> None:
    await ok(FakeRunner(answers()), root, name, args)


async def test_items_builds_filters_server_side(root: Path) -> None:
    r = FakeRunner(answers())
    out = await ok(r, root, "items", {"type": "TASK", "status": "approved", "text": "mcp server", "limit": 5})
    assert r.calls[0][1:] == ["q", "items", "type=TASK", "status=approved", "text~mcp server", "limit=6", "--json"]
    assert out["count"] == 1 and out["truncated"] is False


async def test_truncated_flag_and_field_cap(root: Path) -> None:
    rows = [{**ITEM, "id": f"TASK-{i}", "title": "x" * 5000} for i in range(3)]
    out = await ok(FakeRunner(answers(**{"kb_db.py:items": rows})), root, "items", {"limit": 2})
    assert out["count"] == 2 and out["truncated"] is True
    assert len(out["items"][0]["title"]) < 1600


async def test_facts_merges_statement_and_keyword_hits(root: Path) -> None:
    def by_filter(argv: list[str]) -> list[dict[str, Any]]:
        if any(a.startswith("text~") for a in argv):
            return [{"id": "b", "statement": "B"}, {"id": "a", "statement": "A"}]
        return [{"id": "a", "statement": "A"}, {"id": "c", "statement": "C"}]

    r = FakeRunner(answers(**{"kb_db.py:facts": by_filter}))
    out = await ok(r, root, "facts", {"query": "bench", "drift_only": True})
    assert [f["id"] for f in out["facts"]] == ["a", "b", "c"]
    assert all("drift=true" in c for c in r.calls)


async def test_decisions_routing(root: Path) -> None:
    r = FakeRunner(answers())
    out = await ok(r, root, "decisions", {"ref": "#622"})
    assert [c[2] for c in r.calls] == ["decisions"] and "num=622" in r.calls[0]
    assert out["decisions"][0]["id"] == "#622" and out["decisions"][0]["kind"] == "log"
    r = FakeRunner(answers())
    out = await ok(r, root, "decisions", {"ref": "o-113"})
    assert [c[2] for c in r.calls] == ["orch"] and "id=O-113" in r.calls[0]
    r = FakeRunner(answers())
    out = await ok(r, root, "decisions", {"text": "x", "since": "2026-11-01"})
    assert [d["id"] for d in out["decisions"]] == ["#622", "O-113"]  # newest first, both logs


async def test_limits_and_capacity_shape(root: Path) -> None:
    r = FakeRunner(answers())
    lim = await ok(r, root, "limits", {})
    assert lim["consumers"][0]["consumer"] == "claude"
    cap = await ok(r, root, "capacity", {})
    assert cap["agent_slots_free"] == 2 and cap["locks"][0]["name"] == "land"
    assert "limits" not in cap


@pytest.mark.parametrize("name,args", [
    ("item", {"id": "../etc/passwd"}),
    ("item", {"id": "TASK-1; rm"}),
    ("items", {"status": "DONE --json; x"}),
    ("items", {"text": "a\nb"}),
    ("items", {"limit": 0}),
    ("items", {"limit": 101}),
    ("decisions", {"ref": "abc"}),
    ("decisions", {"since": "yesterday"}),
])
async def test_bad_input_is_a_tool_error_without_running_anything(
    root: Path, name: str, args: dict[str, Any]
) -> None:
    r = FakeRunner(answers())
    res, _ = await call(r, root, name, args)
    assert res.is_error
    assert r.calls == []


async def test_failing_script_is_a_tool_error(root: Path) -> None:
    r = FakeRunner(answers(**{"capacity.py": Run(2, "", "boom")}))
    res, _ = await call(r, root, "capacity", {})
    assert res.is_error and "boom" in res.content[0].text  # type: ignore[union-attr]


async def test_unknown_item_is_an_error(root: Path) -> None:
    res, _ = await call(FakeRunner(answers(**{"kb_db.py:items": []})), root, "item", {"id": "TASK-9"})
    assert res.is_error


async def test_include_text_reads_item_file(root: Path) -> None:
    out = await ok(FakeRunner(answers()), root, "item", {"id": "TASK-1", "include_text": True})
    assert out["text"] == "task body"


@pytest.mark.parametrize("path", [".claude/secret.md", "../outside.md", "/etc/passwd", "development/../.claude/secret.md"])
async def test_refuses_to_read_outside_the_readable_repo(root: Path, path: str) -> None:
    rows = [{**ITEM, "path": path}]
    res, _ = await call(FakeRunner(answers(**{"kb_db.py:items": rows})), root, "item",
                        {"id": "TASK-1", "include_text": True})
    assert res.is_error
    assert "hidden" not in str(res.content)


async def test_refuses_symlink_escape(root: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    outside = tmp_path_factory.mktemp("out") / "o.md"
    outside.write_text("outside", encoding="utf-8")
    (root / "development" / "link.md").symlink_to(outside)
    (root / "development" / "tolink.md").symlink_to(root / ".claude" / "secret.md")
    for p in ("development/link.md", "development/tolink.md"):
        rows = [{**ITEM, "path": p}]
        res, _ = await call(FakeRunner(answers(**{"kb_db.py:items": rows})), root, "item",
                            {"id": "TASK-1", "include_text": True})
        assert res.is_error, p


async def test_long_item_file_is_cut_and_huge_file_refused(root: Path) -> None:
    (root / "development" / "tasks" / "long.md").write_text("x" * 50_000, encoding="utf-8")
    (root / "development" / "tasks" / "huge.md").write_bytes(b"y" * ((1 << 20) + 1))
    rows = [{**ITEM, "path": "development/tasks/long.md"}]
    out = await ok(FakeRunner(answers(**{"kb_db.py:items": rows})), root, "item", {"id": "TASK-1", "include_text": True})
    assert len(out["text"]) == 40_000 and out["text_truncated"] is True
    rows = [{**ITEM, "path": "development/tasks/huge.md"}]
    res, _ = await call(FakeRunner(answers(**{"kb_db.py:items": rows})), root, "item", {"id": "TASK-1", "include_text": True})
    assert res.is_error


async def test_unexpected_exception_is_masked(root: Path) -> None:
    secret = "ZZZ-environment-secret-ZZZ"

    def boom(_argv: Any) -> Run:
        raise KeyError(secret)

    res, _ = await call(boom, root, "capacity", {}, masker=lambda o: mask(o, {secret}))  # type: ignore[arg-type]
    text = res.content[0].text  # type: ignore[union-attr]
    assert res.is_error and "KeyError" in text and secret not in text


@pytest.mark.parametrize("item_id", ["MS-M0", "MS-M05", "TASK-0215", "ADR-0027", "EXP-0008", "HYP-0005", "RR-0016"])
async def test_item_accepts_every_registry_id_format(root: Path, item_id: str) -> None:
    # The ids are real ones returned by items (one per format of the registry).
    rows = [{**ITEM, "id": item_id}]
    out = await ok(FakeRunner(answers(**{"kb_db.py:items": rows})), root, "item", {"id": item_id})
    assert out["item"]["id"] == item_id


async def test_secret_straddling_the_field_cut_is_not_partly_visible(root: Path) -> None:
    secret = "ZZZ-environment-secret-ZZZ"
    masker = lambda o: mask(o, {secret})  # noqa: E731
    rows = [{**ITEM, "title": "a" * 1490 + secret + "tail"}]
    out = await ok(FakeRunner(answers(**{"kb_db.py:items": rows})), root, "items", {}, masker=masker)
    assert "ZZZ" not in str(out) and "environment" not in str(out)
    (root / "development" / "tasks" / "long.md").write_text("x" * 39_995 + secret, encoding="utf-8")
    rows = [{**ITEM, "path": "development/tasks/long.md"}]
    out = await ok(FakeRunner(answers(**{"kb_db.py:items": rows})), root, "item",
                   {"id": "TASK-1", "include_text": True}, masker=masker)
    assert "ZZZ" not in out["text"] and "environment" not in out["text"]
    err = Run(1, "", "q" * 10 + secret + "z" * 795)
    res, _ = await call(FakeRunner(answers(**{"capacity.py": err})), root, "capacity", {}, masker=masker)
    assert res.is_error and "secret" not in res.content[0].text and "ZZZ" not in res.content[0].text  # type: ignore[union-attr]


async def test_decisions_are_sorted_before_the_limit(root: Path) -> None:
    log = [{"num": 5, "date": "2026-11-29", "text": "a"}, {"num": 4, "date": "2026-11-28", "text": "b"}]
    orch = [{"id": "O-1", "date": "2026-11-29", "text": "c"}, {"id": "O-2", "date": "2026-11-27", "text": "d"}]
    r = FakeRunner(answers(**{"kb_db.py:decisions": log, "kb_db.py:orch": orch}))
    out = await ok(r, root, "decisions", {"text": "x", "limit": 2})
    assert [d["id"] for d in out["decisions"]] == ["#5", "O-1"]
    assert out["truncated"] is True


async def test_capacity_never_returns_command_lines(root: Path) -> None:
    cap = {**CAPACITY, "locks": {"land": {"pid": 7, "since": 1.0, "branch": "b", "cmd": "tool --password hunter22 -p x"}}}
    out = await ok(FakeRunner(answers(**{"capacity.py": cap})), root, "capacity", {})
    assert "hunter22" not in str(out) and "cmd" not in out["locks"][0]
    assert out["locks"][0]["pid"] == 7


async def test_json_with_unicode_line_separators_is_parsed(root: Path) -> None:
    title = "a" + chr(0x2028) + "b" + chr(0x2029) + "c"
    import json

    # kb_db prints ensure_ascii=False: the separators arrive raw inside the JSON string.
    raw = Run(0, json.dumps([{**ITEM, "title": title}], ensure_ascii=False) + "\n", "")
    out = await ok(FakeRunner(answers(**{"kb_db.py:items": raw})), root, "items", {})
    assert out["items"][0]["title"] == title


async def test_secret_assignments_are_masked_in_errors_and_item_bodies(root: Path) -> None:
    err = Run(1, "", 'failed: {"password": "a b c leakme"} and token=leakme2')
    res, _ = await call(FakeRunner(answers(**{"capacity.py": err})), root, "capacity", {})
    text = res.content[0].text  # type: ignore[union-attr]
    assert res.is_error and "leakme" not in text
    (root / "development" / "tasks" / "b.md").write_text("api_key='x y leakme3'\nsecret: leakme4", encoding="utf-8")
    rows = [{**ITEM, "path": "development/tasks/b.md"}]
    out = await ok(FakeRunner(answers(**{"kb_db.py:items": rows})), root, "item", {"id": "TASK-1", "include_text": True})
    assert "leakme" not in out["text"]


async def test_facts_smaller_limit_is_a_prefix_of_larger(root: Path) -> None:
    table = {"a": "A", "b": "B", "c": "C", "d": "D"}

    def fake(argv: list[str]) -> list[dict[str, Any]]:
        assert "order=id" in argv  # the same key as the final order
        n = int(next(a for a in argv if a.startswith("limit=")).split("=")[1])
        hit = sorted(table) if any(a.startswith("text~") for a in argv) else ["d", "c", "b"][::-1]
        return [{"id": k, "statement": table[k]} for k in hit[:n]]

    ids = {}
    for lim in (1, 2, 3):
        out = await ok(FakeRunner(answers(**{"kb_db.py:facts": fake})), root, "facts", {"query": "q", "limit": lim})
        ids[lim] = [f["id"] for f in out["facts"]]
    assert ids[1] == ids[2][:1] and ids[2] == ids[3][:2]


async def test_text_filter_does_not_match_masked_secret(root: Path) -> None:
    """DEBT-0138: a row that matches only through a secret is dropped, so row counts do not reveal the value."""
    secret = "ZZZ-environment-secret-ZZZ"
    masker = lambda o: mask(o, {secret})  # noqa: E731
    rows = [{**ITEM, "id": "TASK-1", "title": f"leak {secret}"}, {**ITEM, "id": "TASK-2", "title": "plain environment note"}]
    r = FakeRunner(answers(**{"kb_db.py:items": rows}))
    # the fake runner returns every row, as if kb_db had matched both on raw text
    out = await ok(r, root, "items", {"text": "environment"}, masker=masker)
    assert [i["id"] for i in out["items"]] == ["TASK-2"]  # TASK-1 contains the word only inside the secret
    assert out["truncated"] is True  # a row was dropped by the masked-text check: the answer may be incomplete
    out = await ok(r, root, "items", {"text": "leak"}, masker=masker)
    assert [i["id"] for i in out["items"]] == ["TASK-1", "TASK-2"]  # still visible after masking
    assert out["truncated"] is False


async def test_masked_check_looks_only_at_the_filtered_field(root: Path) -> None:
    """A match in an unrelated field must not let a row with a secret in the filtered field pass."""
    secret = "ZZZ-environment-secret-ZZZ"
    masker = lambda o: mask(o, {secret})  # noqa: E731
    rows = [{**ITEM, "title": f"leak {secret}", "agent": "environment"}]
    out = await ok(FakeRunner(answers(**{"kb_db.py:items": rows})), root, "items", {"text": "environment"}, masker=masker)
    assert out["items"] == [] and out["truncated"] is True


async def test_decision_ref_with_other_filters_is_an_error(root: Path) -> None:
    """DEBT-0139 #2: ref used to drop text and since silently."""
    r = FakeRunner(answers())
    res, _ = await call(r, root, "decisions", {"ref": "#622", "text": "x"})
    assert res.is_error and r.calls == []
    res, _ = await call(r, root, "decisions", {"ref": "O-113", "since": "2026-11-01"})
    assert res.is_error and r.calls == []


async def test_secrets_are_masked_in_results_and_errors(root: Path) -> None:
    secret = "ZZZ-environment-secret-ZZZ"
    rows = [{**ITEM, "title": f"leak {secret} and Bearer abcdefgh12345"}]
    r = FakeRunner(answers(**{"kb_db.py:items": rows, "capacity.py": Run(1, "", f"oops {secret}")}))
    masker = lambda o: mask(o, {secret})  # noqa: E731
    out = await ok(r, root, "items", {}, masker=masker)
    assert secret not in str(out) and "abcdefgh12345" not in str(out)
    res, _ = await call(r, root, "capacity", {}, masker=masker)
    assert res.is_error and secret not in res.content[0].text  # type: ignore[union-attr]


async def test_stdio_call_over_the_wire_matches_schema() -> None:
    launcher = Path(__file__).with_name("stdio_fake_server.py")
    params = StdioServerParameters(command=sys.executable, args=[str(launcher)], cwd=str(REPO))
    async with Client(params) as c:
        tool = next(t for t in (await c.list_tools()).tools if t.name == "capacity")
        res = await c.call_tool("capacity", {})
        assert not res.is_error
        jsonschema.validate(res.structured_content, tool.output_schema)
        assert res.structured_content["agent_slots_free"] == 2


async def test_stdio_subprocess() -> None:
    """The real entry point over stdio; a bad id fails before any platform script is started."""
    params = StdioServerParameters(command=sys.executable, args=["-m", "singularity_mcp"], cwd=str(REPO))
    async with Client(params) as c:
        assert {t.name for t in (await c.list_tools()).tools} == TOOLS
        res = await c.call_tool("item", {"id": "not an id"})
        assert res.is_error
        assert c.protocol_version in SUPPORTED_PROTOCOL_VERSIONS
