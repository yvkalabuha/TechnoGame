---
id: TASK-0215
title: "Platform MCP server singularity-dev pilot: read-only registry, facts, decisions, limits, capacity (#622)"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: DONE         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer         # ответственный агент
category: tooling       # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: medium         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: []
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-29
approval_ref: "DECISIONS_LOG #622"
review_ref: "reviewer: APPROVE d756c545 (5 rounds); codex changes_requested d756c545 (4th return, stop rule #432/#592, tail in DEBT-0139)"
created: 2026-11-29
---

# TASK-0215 — Platform MCP server singularity-dev pilot: read-only registry, facts, decisions, limits, capacity (#622)

## Цель
Решение владельца #622: свой MCP-сервер платформы только для чтения, чтобы агенты без оболочки (critic, advocate, research-scientist, game-designer) и Orchestrator получали задачи, факты, решения, лимиты и слоты типизированно. Записка: docs/architecture/notes/platform-ideas-mcp-2026-11-29.md (п. 2).

## Описание
- Каталог `tools/mcp_server/` (пакет `singularity_mcp`), свой `pyproject.toml` с `mcp==2.2.0` (как llmhub и voicebot-dev), запуск `uv --directory tools/mcp_server run python -m singularity_mcp`, транспорт stdio.
- Инструменты (4–6), все с аннотациями readOnlyHint=true, idempotentHint=true, destructiveHint=false, openWorldHint=false, со structured output (Pydantic-модели → outputSchema):
  - `items` (фильтр по type/status/agent/milestone, как `kb_db.py q items`), `item` (одна запись реестра + путь файла);
  - `facts` (поиск по тексту/ключевым словам, с флагом drift), `decisions` (по номеру или тексту: DECISIONS_LOG и ORCH_DECISIONS);
  - `limits` (`llm_limits.py`), `capacity` (`capacity.py`).
- Логику не дублировать: вызывать существующие модули `tools/development` (импорт или подпроцесс), ответы урезать по размеру.
- Сервер ничего не пишет; секреты в выводе маскируются (образец: /var/www/projectVoiceBot/src/voicebot/devtools/redact.py); чтение только внутри репозитория, без dot-файлов, кроме `.claude/` правил? — нет, `.claude/` не отдавать.
- `instructions` сервера: кратко, когда им пользоваться.
- Регистрацию в `.mcp.json` делает Orchestrator после посадки (файл не в git).

## Критерии приёмки
- [ ] Сервер стартует по stdio, `tools/list` отдаёт инструменты с аннотациями и outputSchema.
- [ ] Каждый инструмент возвращает structuredContent, совпадающий со схемой; ошибки ввода — как ошибка инструмента.
- [ ] Тесты: в процессе (`mcp.Client`) и по реальному stdio (образец /var/www/projectVoiceBot/tests/test_devtools_mcp.py); маскирование секретов; отказ читать вне репозитория.
- [ ] Тесты подключены к `verify.py` (отдельная проверка или к llm_worker-подобной группе), без сети.
- [ ] README в каталоге: запуск, инструменты, пример записи в `.mcp.json`.

## Связанные документы
docs/architecture/notes/platform-ideas-mcp-2026-11-29.md; DECISIONS_LOG #622, #624 (после пилота — разрешения через elicitation); /var/www/devLLMex/products/llmhub/src/llmhub/mcp_server/server.py (образец structured output и аннотаций).

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты
- [ ] Тесты (test-engineer) — проходят, покрытие достаточно
- [ ] Детерминизм L1/L2 — если затронуты src/

## Результат
Сделано (developer, ветка worktree): пакет `singularity_mcp` в `tools/mcp_server/` (свой `pyproject.toml`, `mcp==2.2.0`, `uv.lock`), stdio, 6 инструментов только чтения: `items`, `item`, `facts`, `decisions`, `limits`, `capacity`. Аннотации readOnly/idempotent/не destructive/closed world, structured output (Pydantic → outputSchema), `instructions`. Существующие скрипты (`kb_db.py`, `llm_limits.py`, `capacity.py`) вызываются подпроцессами через заменяемый runner; фильтры kb_db строятся из проверенных параметров; чтение файлов только внутри репозитория без dot-компонентов и с проверкой симлинков; секреты маскируются по значению. README с примером для `.mcp.json`. Шаг `mcp_server` добавлен в `verify.py --full` (через uv).

Файлы: `tools/mcp_server/**`, `tools/development/verify.py`.

Проверка: `uv run pytest` — 35 тестов (в процессе через `mcp.Client`, по реальному stdio, маскирование, отказ читать вне репозитория, валидация structuredContent по outputSchema); без сети и PostgreSQL. Мутации (снять защиту пути; снять маскирование) роняют тесты. Клиент SDK согласует ревизию 2026-07-28.

Не проверено: работа в Claude Code 2.1.332 (какую ревизию он согласует, как показывает structuredContent); CI GitHub не запускает шаг (в `ci.yml` нет uv).
