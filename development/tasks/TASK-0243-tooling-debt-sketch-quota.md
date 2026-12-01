---
id: TASK-0243
title: "Tooling debt: agy image quota in llm_limits, Codex sketch fallback, MapBuilder download test cleanup (DEBT-0152, 0154, 0155)"
tags: [task, platform, draft]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: DONE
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
review_ref: "reviewer: APPROVE 926274b1 (recheck); deepseek second review 2 rounds, fixes 15016fd6, accept with 1 medium to DEBT-0158; landed 3dbc32c"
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

- **DEBT-0154** [Факт]: `llm_worker sketch` при отказе `agy_quota` пишет время сброса в `~/.cache/singularity/agy-image-quota.json`; успешный запуск файл удаляет. `llm_limits.py` показывает отдельную строку `agy-image` (и в `--session`: «квота картинок agy out до …») только пока сброс не наступил. Если в отказе нет времени сброса, берётся 1 час и строка помечена «assumed» [Предп.]. Карта потребителей и `--json` не менялись.
- **DEBT-0155** [Факт]: имя инструмента картинок Codex в коде и записях не найдено, поэтому разрешить его по имени нельзя [Предп.: имя нужно взять из записи явного запуска `--engine codex`]. Сделано: запасной путь Codex в `auto` выключен (`AUTO_CODEX_FALLBACK = False`; он тратил лимит Codex и попытку в сутки на заведомый отказ), отказ Gemini теперь говорит об этом; запись нарушения для `mcp_tool_call` называет `server.tool`. Явный `--engine codex` работает как раньше.
- **DEBT-0152** [Факт]: `DownloadLimitTests` удаляет временные папки (`IDisposable`); `TerrainSources.DownloadAsync` проверяет размер перед `File.Move` и удаляет .part больше предела.
- Проверка: python (test_llm_limits, test_sketch, test_codexsketch, test_visual_agy, test_route, test_review) 243 теста OK; dotnet `DownloadLimitTests` 15/15. Без правки C# новый тест падает (1 из 15) [Факт]; для python без правок падают 105 тестов (ошибки из-за отсутствующих атрибутов, грубая проверка).
- Не проверено: полный dotnet test, verify.py, реальный запуск agy/Codex, второе ревью.
