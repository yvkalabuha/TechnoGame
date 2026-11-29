---
id: TASK-0222
title: "Security system analysis and design: threats, current guards, gaps, security agent role with skills, hooks and tests"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: IN_PROGRESS         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: gate             # light | gate | gate+research
milestone: MS-M0
agent: systems-architect         # ответственный агент
category: design         # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: medium         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: []
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-29
approval_ref: "владелец 2026-11-29: «нужно провести анализ и создание системы безопасности; возможно агент безопасности с правами создания скилов, хуков и тестов, контроль и проверка безопасности, формирование предложений»"
created: 2026-11-29
---

# TASK-0222 — Система безопасности платформы: анализ и проект

## Цель
Запрос владельца 2026-11-29: проанализировать безопасность платформы разработки и предложить систему безопасности — возможно, отдельного агента безопасности с правом создавать навыки (skills), хуки и тесты, проверять и контролировать безопасность и формировать предложения.

## Описание
Этап 1 (эта задача, только документ): `docs/architecture/notes/security-system-2026-11-29.md`.
- Что защищаем (активы): код и история git, секреты (ключи API, токены agy/Codex/DeepSeek/GitHub, .mcp.json, ~/.config), машина владельца, деньги (лимиты LLM), данные (лицензии ADR-0009), разрешение на запуск игры, решения владельца.
- Угрозы: агенты Claude (ошибка, выход из зоны, обход хуков через Bash), внешние исполнители (Codex, DeepSeek, agy/Gemini: что им отправляется, песочницы bwrap), промпт-инъекции в данных (файлы, веб, ответы моделей, MCP), цепочка поставок (pip/uv/NuGet/npm, Godot, ассеты), CI GitHub Actions, MCP-серверы (llmhub, singularity-dev, сторонние), утечки в публичный репозиторий, Redis/базы.
- Что есть сейчас: хуки (.claude/hooks: guard_bash, guard_zone, guard_dispatch, guard_global, guard_shots, guard_load, kb_guard), zone_check, client_permit, gitleaks в llm_worker, второе ревью (ADR-0015), правило #601 (хуки показываются владельцу), лимиты, решения O-117/O-118, ошибки в development/errors.yaml, долги DEBT-0122/0124/0125/0135/0138–0142. Найти пробелы — с файлами и строками.
- Сравнить с /var/www/devLLMex и /var/www/projectVoiceBot (их .claude, decisions/ ADR): что у них есть по безопасности.
- Роль «агент безопасности» (security-auditor или подобное): что он делает (аудит, проверка диффов хуков/инструментов/CI/зависимостей, сканы секретов, предложения), права записи (зона), что ему запрещено, как не дать ему самому стать риском (агент, который пишет хуки, — сам точка обхода: кто проверяет его правки — #601, второе ревью, владелец), чем он отличается от reviewer.
- Предложения: навыки (например /security-audit), хуки, тесты, проверки в verify/CI, периодичность, отчёт; каждое с ценой (часы, токены) и приоритетом; что брать первым (пилот).
Без кода и без правок хуков в этой задаче.

## Критерии приёмки
- [ ] Документ с разделами: краткий вывод, активы, угрозы (вероятность × ущерб), что есть, пробелы с ссылками на файлы, роль агента, предложения с ценой и приоритетом, пилот, вопросы владельцу.
- [ ] Метки [Факт]/[Предп.]/[Предл.]; не больше ~400 строк.
- [ ] Ворота: critic + advocate + третий голос DeepSeek; решение владельца по агенту и пилоту.

## Связанные документы
docs/decisions/ADR-0015-external-executors-providers.md; DECISIONS_LOG #174, #590, #601; ORCH_DECISIONS O-117, O-118; development/errors.yaml; development/TECH_DEBT.md.

## REVIEW
- [ ] critic, advocate, DeepSeek third

## Результат
