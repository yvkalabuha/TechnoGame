# singularity-dev: read-only MCP server of the platform (TASK-0215, #622)

Gives agents without a shell (critic, advocate, researchers) and the Orchestrator typed access to the registry, facts, decisions, LLM limits and free agent slots. Pilot: stdio, SDK `mcp==2.2.0`, own environment run by `uv`.

## Run

```
uv --directory tools/mcp_server run --frozen python -m singularity_mcp
```

Entry in `.mcp.json` (the file is not in git; the Orchestrator adds it):

```json
{"mcpServers": {"singularity-dev": {
  "command": "/home/user/.local/bin/uv",
  "args": ["--directory", "/var/www/gameDev/tools/mcp_server", "run", "--frozen", "python", "-m", "singularity_mcp"]
}}}
```

## Tools

All are annotated readOnly, idempotent, not destructive, closed world, and return `structuredContent` with an `outputSchema`. Bad input is a tool error. Limits: at most 100 rows, a text field is cut at 1500 characters, `truncated` tells that more rows matched.

| Tool | Answers | Backed by |
|---|---|---|
| `items` | registry items by type / status / agent / milestone / title text | `kb_db.py q items` |
| `item` | one item by id, file path, optional file text (40000 chars) | `kb_db.py q items` + file read |
| `facts` | facts by text or keyword, `drift` flag | `kb_db.py q facts` |
| `decisions` | DECISIONS_LOG (`#622`) and ORCH_DECISIONS (`O-113`) by ref or text | `kb_db.py q decisions/orch` |
| `limits` | state of the LLM subscriptions | `llm_limits.py --json` |
| `capacity` | load, free agent slots, lock holders | `capacity.py --json` |

The existing scripts run as subprocesses with the server's Python; their logic is not copied.

## Safety

- Filters for kb_db are built from validated values; raw filters are not accepted.
- Text filters (`text`, `query`) run in kb_db on raw text; a row that contains a secret is returned only if the query is still found in its masked text, so counts cannot reveal a masked value. The check looks only at the field the filter targets (item `title`, fact `statement` or `keywords`, decision `text`). When it drops a row, `truncated` is true and the result is not guaranteed to be a prefix of a larger `limit`. `decisions` accepts `ref` alone: with `text` or `since` it is an error.
- The `mcp_server` step of `verify.py` (`python3 tools/development/verify.py --only mcp_server`, also part of `--full`) runs uv with `--offline`, so it needs a filled uv cache: run `uv --directory tools/mcp_server sync --frozen` once online first, or the step fails.
- File reads: only inside the repository, no dot-components (`.claude/`, `.env`), symlinks are resolved and checked.
- Secrets are masked by value (patterns such as `Bearer`, `sk-`, `token=`, and the values of secret-looking environment variables) in results and errors.
- Side effects outside this code (they belong to the scripts it calls): `kb_db.py q` refreshes its PostgreSQL index when files changed, and `llm_limits.py` keeps its cache `~/.cache/singularity/llm-limits.json` and may query the local usage source. The server itself writes no file.

## Tests

```
uv --directory tools/mcp_server run --frozen pytest -q
```

In-process (`mcp.Client`, a fake runner replaces the scripts) and over real stdio; no network, no PostgreSQL. Part of `verify.py --full` (step `mcp_server`).
