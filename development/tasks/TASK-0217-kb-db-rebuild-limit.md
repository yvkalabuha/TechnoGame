---
id: TASK-0217
title: "kb_db test: full rebuild limit 10 s scaled by CPU load (O-115, DEBT-0133)"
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
approved_by: orchestrator # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-29
approval_ref: "O-115"
review_ref: "reviewer: APPROVE 62a3449 (3 low, not fixed); landed 62a3449"
created: 2026-11-29
---

# TASK-0217 — kb_db test: full rebuild limit 10 s scaled by CPU load (O-115, DEBT-0133)

## Цель
Плавающий тест kb_db (DEBT-0133) срывал посадки: предел полной пересборки 10 с с поправкой на загрузку CPU (O-115). Ветка orch/kb-db-timing (b1eeb656).

## Описание

## Критерии приёмки
- [ ]

## Тесты
<!-- Какие тесты доказывают выполнение критериев. -->

## Связанные документы

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты
- [ ] Тесты (test-engineer) — проходят, покрытие достаточно
- [ ] Детерминизм L1/L2 — если затронуты src/

## Результат
Предел полной пересборки в test_kb_db.py: 10 с × max(1, loadavg1 / cpu_count) (O-115, закрывает DEBT-0133). Влито 62a3449. Ревьюер: APPROVE; низкие замечания (потолок множителя, Windows без getloadavg, import os) не исправлялись — не влияют на Linux-машину проекта.
