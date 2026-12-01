---
id: TASK-0243
title: "Tooling debt: agy image quota in llm_limits, Codex sketch fallback, MapBuilder download test cleanup (DEBT-0152, 0154, 0155)"
tags: [task, platform, draft]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: IN_PROGRESS
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer
category: tooling
priority: medium
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: [TASK-0238, TASK-0240]
approved_by: owner
approved_at: 2026-12-01
approval_ref: "владелец 2026-12-01: «делай долги»"
created: 2026-12-01
---

# TASK-0243 — Tooling debt: agy image quota in llm_limits, Codex sketch fallback, MapBuilder download test cleanup (DEBT-0152, 0154, 0155)

## Цель
Закрыть DEBT-0152, DEBT-0154, DEBT-0155.

## Описание
- DEBT-0154: `llm_limits.py` не видит квоту генератора картинок agy; эскиз отказан «agy_quota», а строка gemini-ui = ok. Записывать отказ квоты картинок из `llm_worker sketch` (время сброса) и показывать отдельной строкой.
- DEBT-0155: запасной путь эскизов через Codex всегда отказывает `agent_tool_violation: mcp_tool_call`. Разрешить нужный вызов инструмента картинок или убрать путь с понятным сообщением — по фактам из кода.
- DEBT-0152: `TempDir()` в DownloadLimitTests удаляет временные папки; `File.Move(part, path)` в TerrainSources.cs:91 не продвигает неполный .part.
- Эскизы Gemini идут через agy CLI (`llm_worker sketch`), решение #644 (владелец 2026-12-01).

## Критерии приёмки
- [ ] Тесты на каждую правку; существующие зелёные.

## REVIEW
- [ ] reviewer; второе ревью

## Результат
