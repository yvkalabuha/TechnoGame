---
id: TASK-0238
title: "Security debt: low code audit items in tools - map download size limit, provider answer size limit, command line kept out of Redis locks (DEBT-0147 part)"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: IN_PROGRESS         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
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
created: 2026-11-30
---

# TASK-0238 — Security debt: low code audit items in tools - map download size limit, provider answer size limit, command line kept out of Redis locks (DEBT-0147 part)

## Цель
Часть DEBT-0147 (аудит кода TASK-0229, низкие C5, C6, C14, C17), только инструменты.

## Описание
- C5/C6: скачивания карты (`tools/map`, fetch и ensure_geo) — предел размера ответа и проверка хеша до записи в кэш (посмотреть, что уже есть).
- C14: ответ провайдера в `tools/llm_worker/provider.py:248` читается без предела — предел (например 8 МиБ) и понятная ошибка.
- C17: командная строка под замком пишется в Redis — хранить только имя программы и хеш аргументов, не аргументы целиком.
- Не трогать: src/** (NuGet lock, флаги клиента — после ветки карты технологий), C15 (маркеры research), C16 (сокет Blender — внешний аддон).

## Критерии приёмки
- [ ] Тесты на каждый предел, падают на старом коде; существующие тесты зелёные.

## REVIEW
- [ ] reviewer; второе ревью

## Результат
