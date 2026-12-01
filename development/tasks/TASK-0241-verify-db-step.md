---
id: TASK-0241
title: "Verify step for PostgreSQL tool tests outside the sandbox (DEBT-0151, #639)"
tags: [task, platform, draft]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: DONE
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
review_ref: "reviewer: APPROVE 9d15bd33 (recheck of 811564d9); deepseek second review accept, 0 findings; owner #651 влей; landed 3184585"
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
- [Факт] verify.py: шаг `db` (флаг `--db` или `--only db`), не входит в план по умолчанию; идёт вне песочницы (запись в `UNSANDBOXED` с причиной); список тестов `DB_TESTS` (test_kb_db, test_kb_structure, test_metrics). Перед шагом проба `kb_db.available()`: нет сервера — строка `SKIP db  db: skipped, no server`, код возврата 0; сломанная проба — FAIL. Окружение шага отфильтровано (`db_env`: PATH, HOME, LANG, PG*, SINGULARITY_KB_*; токены и ключи не передаются).
- [Факт] land.py: `DB_TOOL_PATHS` (kb_db, kblog, kb_check, kbdocs, metrics и тесты базы) и `touches_db_tools`; при изменении этих путей добавляет `--db`, но только если verify.py на main уже знает флаг (как с `--sandbox-test`).
- [Факт] Файлы: tools/development/verify.py, land.py, test_verify.py (+класс DbStep, 7 тестов), test_land_protection.py (+класс DbStepSelection, 3 теста).
- [Факт] Проверка: `unittest test_verify test_land_protection`: 85 тестов, OK (1 skipped). `verify.py --only db` на этой машине: OK, 111 с (сервер был доступен).
- [Предп.] Новые тесты падают без правки (нет `DB_TESTS`, `db_env`, `touches_db_tools`, параметра `with_db`); отдельным откатом не проверял.
- [Факт] Не проверено: путь «нет сервера» на реальной машине без PostgreSQL (только мок пробы); реальный запуск через land.py с `--db`; шаг вне песочницы выполняет код влитого дерева на хосте (решение #639, нужен показ владельцу как изменение защиты).
