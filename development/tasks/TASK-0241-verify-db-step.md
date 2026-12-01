---
id: TASK-0241
title: "Verify step for PostgreSQL tool tests outside the sandbox (DEBT-0151, #639)"
tags: [task, platform, draft]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: IN_PROGRESS
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer
category: tooling
priority: high
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: [TASK-0235]
approved_by: owner
approved_at: 2026-12-01
approval_ref: "#639; владелец 2026-12-01: «задачу на тесты postgresql»"
created: 2026-12-01
---

# TASK-0241 — Verify step for PostgreSQL tool tests outside the sandbox (DEBT-0151, #639)

## Цель
Тесты инструментов, которым нужен PostgreSQL (около 21: kb_db, errors и др.), снова запускаются автоматически (DEBT-0151, решение владельца #639).

## Описание
- [Факт] После TASK-0235 шаг `platform` в `tools/development/verify.py` идёт в песочнице bwrap без сети, тесты с базой там пропускаются; в CI PostgreSQL нет.
- Решение #639: отдельный шаг локальной проверки вне песочницы по флагу (например `--db`), запуск при изменениях инструментов базы; в CI базу не поднимать.
- Сделать: шаг `db` в verify.py (вне песочницы, только по флагу `--db` или когда land.py видит изменения в путях инструментов базы — список путей в одном месте); понятный пропуск, если PostgreSQL недоступен локально (не красный, но строка «db: skipped, no server»); land.py передаёт флаг при изменениях этих путей.
- Шаг не получает секреты: строка подключения как сейчас в тестах; ничего не печатать из ~/.config.
- Не трогать: src/**, другие шаги песочницы, CI workflow.

## Критерии приёмки
- [ ] `verify.py --only db` запускает тесты с базой и они проходят на машине владельца; без сервера — понятный пропуск.
- [ ] land.py включает шаг при изменении путей инструментов базы; тест на выбор путей.
- [ ] Существующие тесты verify/land зелёные.

## REVIEW
- [ ] reviewer; второе ревью; изменение защиты — показ владельцу перед вливанием

## Результат
