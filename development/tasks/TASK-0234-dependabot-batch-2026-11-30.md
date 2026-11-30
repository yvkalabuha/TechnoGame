---
id: TASK-0234
title: "Dependabot batch 2026-11-30: actions checkout v7, setup-python v7, cache v6, codeql-action v4, Test.Sdk 18, Json.Schema 5, System.IO.Hashing 11, mcp 2.3"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: DONE         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M0
agent: orchestrator         # ответственный агент
category: docs         # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: medium         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: [TASK-0222, TASK-0223, TASK-0224]
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-30
approval_ref: "владелец 2026-11-30: «влей обновления dependabot»"
review_ref: "orchestrator batch merge; deepseek accept 1afed60e; verify OK (goldens unchanged); landed 813f22d"
created: 2026-11-30
---

# TASK-0234 — Пакет обновлений Dependabot (PR #1–#9)

## Цель
Влить первые 9 запросов Dependabot (TASK-0228) одним пакетом с полной проверкой: init и analyze CodeQL должны обновляться вместе, а checkout конфликтовал с остальными правками ci.yml.

## Описание
Ветка orch/dependabot-batch: слияние origin/dependabot/* (PR #1–#4, #6–#9); checkout v7.0.1 (PR #5) применён вручную после конфликта — заменён SHA во всех 6 `uses:`, SHA сверен с тегом через `gh api`. Эталонные хеши меняться не должны (System.IO.Hashing 11 — проверяют тесты детерминизма).

## Критерии приёмки
- [ ] land.py: второе ревью и verify зелёные; CI и CodeQL на main зелёные.

## Результат
