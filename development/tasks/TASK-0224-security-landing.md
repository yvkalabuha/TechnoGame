---
id: TASK-0224
title: "Security wave 1b: land.py second review for protection paths, zone_check and verify.py from main, sandboxed dotnet test"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: IN_PROGRESS         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer         # ответственный агент
category: tooling        # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: medium         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: []
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-29
approval_ref: "DECISIONS_LOG #630, #632"
created: 2026-11-29
---

# TASK-0224 — Security wave 1b: land.py second review for protection paths, zone_check and verify.py from main, sandboxed dotnet test

## Цель
Изменения защит не вливаются без внешнего ревью; ветка не может подменить свою проверку; тесты C# при вливании идут в изоляции.

## Описание
- `tools/development/land.py` `needs_second_review`: плюс пути `.claude/**`, `.githooks/**`, `.github/**`, `CLAUDE.md` (не весь R3: `development/**` не включать).
- `land.py`: `zone_check` по агенту задачи (поле agent:) с `--base merge-base`; отказ при записи вне зоны (Orchestrator-ветки orch/* — по списку разрешённых путей задачи или без проверки, решить и описать).
- `land.py`: `verify.py` и его список шагов берутся из main (копия во временную папку), а не из ветки.
- Шаг `test` (dotnet test) при посадке — через `tools/llm_worker/sandbox.py` (bwrap) без сети, домашняя папка закрыта, `~/.nuget/packages` и `~/.dotnet` только для чтения; замер времени до/после в «Результат». Если restore требует сети — restore до песочницы, тесты с `--no-restore`.
Источник: docs/architecture/notes/security-system-2026-11-29.md (раздел «Ворота 2026-11-30»).

## Критерии приёмки
- [ ] Ветка, меняющая .claude/hooks, без второго ревью не садится (тест).
- [ ] Ветка с правкой verify.py проверяется verify.py из main (тест).
- [ ] dotnet test в песочнице: сеть и $HOME недоступны (проба в тесте), полный verify зелёный.
- [ ] Каждая правка — тест, падающий без неё (проверено); обычная работа агентов не ломается.

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты

## Результат
