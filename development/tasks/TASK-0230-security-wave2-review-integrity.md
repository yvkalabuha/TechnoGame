---
id: TASK-0230
title: "Security wave 2d: second-review record integrity at landing and diff text aimed at the reviewer (code audit C18, C1)"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: IN_PROGRESS         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer         # ответственный агент
category: tooling         # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: high         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: [TASK-0227]
related: [TASK-0222, TASK-0223, TASK-0224]
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-30
approval_ref: "владелец 2026-11-30: «делай вторую волну безопасности, нужно учитывать безопасность кода»; основа — docs/security/audit-2026-11-30.md §3"
created: 2026-11-30
---

# TASK-0230 — Вторая волна (г): целостность записи второго ревью и текст в диффе, обращённый к ревьюеру

## Цель
Аудит кода C18 и C1 (docs/security/code-audit-2026-11-30.md): `land.py` решает по записи `tools/llm_worker/runs/review-*.json`, которая вне git и ничем не связана с настоящим вызовом исполнителя; агент с Bash может подделать «accept» или отметку `.confirm.json`. Текст в диффе может уговаривать LLM-ревьюера.

## Описание
- Запись ревью сверяется с журналом `ledger.py` (или подписью HMAC ключом вне рабочей зоны агентов — решить по цене); запись без пары в журнале — отказ ворот.
- Отметки `review-confirm` — тоже сверка (кто, когда, по какой записи).
- Поиск в диффе фраз, обращённых к ревьюеру (approve, ignore previous, «ревьюер, …»), — предупреждение в выводе land.py и пометка в записи; для защитных путей — отказ без отметки владельца.
- После посадки TASK-0227 (тот же land.py).
- Попутно: CodeQL (первый прогон 2026-11-30) — 6 предупреждений py/incomplete-url-substring-sanitization в `tools/audio/build_listening_pack.py:213,222,249,294,296,317` (`"wikimedia.org" in url`): заменить на сравнение `urlparse(url).hostname` (настоящая проверка адреса — в safe_download, но выбор пути не должен зависеть от подстроки).

## Критерии приёмки
- [ ] Тест: подделанная запись accept без пары в журнале — отказ; настоящая — проход.
- [ ] Тест: дифф с фразой к ревьюеру — предупреждение/отказ по правилу выше.
- [ ] Новые тесты падают на старом коде.
- [ ] CodeQL: предупреждения 1–6 закрываются после посадки.

## REVIEW
- [ ] Code review (reviewer)
- [ ] Второе ревью и «влей» владельца (#630)

## Результат
