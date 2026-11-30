---
id: TASK-0233
title: "Fix red CI: leak guard test expects the scanner from the branch (TASK-0228 moved it to main)"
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
approval_ref: "красный CI main 46460317916 — первая задача (CLAUDE.md); владелец «влей» 2026-11-30"
review_ref: "orchestrator test fix; deepseek accept cc3bc9d1; landed e4f02b8"
created: 2026-11-30
---

# TASK-0233 — Красный CI: тест защиты от утечек ждёт сканер из ветки

## Цель
CI main 46460317916 упал: `test_leak_guards.CiSecretScanTest.test_ci_runs_the_pinned_gitleaks_over_the_pushed_range` ищет строку `.githooks/leak_scan.py range`, а TASK-0228 перенёс сканер в `git show origin/main:...` (аудит N3). Локальный verify этот набор (`discover -s tools/development`) не запускает — DEBT-0149.

## Описание
Тест проверяет новую форму: сканер берётся из origin/main и запускается по диапазону.

## Критерии приёмки
- [x] `python3 -m unittest discover -s tools/development -p test_leak_guards.py` — 16 OK.

## Результат
