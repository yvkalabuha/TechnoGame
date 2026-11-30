---
id: TASK-0239
title: "Security debt: zone gate for tasks of agents without an agent file uses write_paths only (DEBT-0153)"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: DONE         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer         # ответственный агент
category: tooling         # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: high         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: [TASK-0222, TASK-0223, TASK-0224]
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-30
approval_ref: "владелец 2026-11-30: «продолжай с долгами безопасности»"
review_ref: "reviewer: APPROVE 26e0a902 (tests run by orchestrator: 45 OK); deepseek accept; landed 9d3dc09"
created: 2026-11-30
---

# TASK-0239 — Security debt: zone gate for tasks of agents without an agent file uses write_paths only (DEBT-0153)

## Цель
DEBT-0153: land.py zone_gate отказывает кодом 8 для agent: general-purpose («zone of agent 'general-purpose' cannot be read»), хотя O-120 предусматривает write_paths. Блокирует вливание TASK-0236.

## Описание
- Агент без файла `.claude/agents/<agent>.md` (general-purpose, claude): зона = только write_paths задачи; без write_paths — отказ 8, как сейчас.
- zone_check.py: то же правило, если оно нужно ему.
- Тесты: general-purpose с write_paths и файлами внутри — проход; файл вне write_paths — 8; без write_paths — 8.

## Критерии приёмки
- [ ] Тесты падают на старом коде; test_land_protection зелёный.

## REVIEW
- [ ] reviewer; второе ревью; «влей» владельца (проверка вливаний)

## Результат
- `land.py` zone_gate: если файла `.claude/agents/<agent>.md` нет (general-purpose, claude), зона = только write_paths задачи; без write_paths отказ (код 8). Агент с файлом работает как раньше. `zone_check.py` не менялся: `outside_zone([], files, root, write_paths)` уже даёт эту зону.
- Тест `test_agent_without_file_uses_write_paths_only` в `tools/development/test_land_protection.py` (внутри write_paths — проход; вне — 8; без write_paths — 8).
- Проверка: `unittest tools.development.test_land_protection` 45 тестов OK; без правки land.py новый тест падает (проверено, 1 failure).
- Не проверено: реальное вливание TASK-0236 через land.py.
