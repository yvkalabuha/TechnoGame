---
id: TASK-0229
title: "Security wave 2c: code security audit of the game and tools (untrusted inputs, subprocess, deserialization, MCP server)"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: DONE         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M0
agent: orchestrator         # ответственный агент
category: docs         # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: high         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: [TASK-0222, TASK-0223, TASK-0224]
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-30
approval_ref: "владелец 2026-11-30: «делай вторую волну безопасности, нужно учитывать безопасность кода»; основа — docs/security/audit-2026-11-30.md §3"
review_ref: "orchestrator: report accepted, findings split into TASK-0230/0231 and DEBT-0145..0147; docs only 18b836e2"
created: 2026-11-30
---

# TASK-0229 — Вторая волна безопасности (в): аудит безопасности кода игры и инструментов

## Цель
Владелец 2026-11-30: «нужно учитывать безопасность кода». Аудит только для чтения (#629: general-purpose в роли аудитора, отчёт в docs/security): где код игры и инструменты принимают недоверенные данные и что может пойти не так.

## Описание
- Поверхности: сохранения и загрузка (формат, размеры, десериализация), моды и данные `mods/` (пути, размеры, рекурсия, JSON/YAML), кэш карты и `tools/map`, локализация, тестовый мост клиента (#293: порт, кто может подключиться), `tools/mcp_server` (какие инструменты, пути, команды), `tools/llm_worker` (разбор ответов моделей, промпт-инъекции, запись файлов по ответу модели), `subprocess` во всём `tools/`, скачивания (`tools/audio`, `tools/models3d`, карты) — проверка хеша, распаковка архивов (zip slip).
- Для каждой находки: файл:строка, сценарий, серьёзность, предложение с ценой. Метки [Факт]/[Предп.]/[Предл.].
- Отчёт: `docs/security/code-audit-2026-11-30.md`, до ~250 строк, «Краткий вывод» первым.
- Только чтение; не запускать игру, не читать секреты (~/.config, ~/.ssh, ~/.codex, .mcp.json, auth.json).

## Критерии приёмки
- [ ] Отчёт по всем поверхностям из описания (пустая поверхность — «проверено, находок нет» с тем, что смотрели).
- [ ] Каждая находка с файлом:строкой.

## Результат
Отчёт: docs/security/code-audit-2026-11-30.md (general-purpose в роли аудитора, только чтение). 18 находок: высоких 0, средних 5 (C1–C4, C18), низких 13. Порядок: C18 и C1 (подделка записи второго ревью и инъекция в дифф), затем C3, C4 (скачивания аудио без проверки хеша), C2 (agy видит хранилище ключей), затем моды и сохранения (C7–C9), клиент и NuGet (C12, C13). Поверхности без находок: tools/mcp_server, SQL в kb_db, распаковка zip, subprocess без shell=True.
