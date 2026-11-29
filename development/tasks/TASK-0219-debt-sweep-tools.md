---
id: TASK-0219
title: "Debt sweep tools: DEBT-0095, 0117, 0128, 0134, 0136, 0138, 0139"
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
approved_by: orchestrator       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-29
approval_ref: "владелец 2026-11-29: «тех долги, разбери … и отработай по возможности»"
created: 2026-11-29
---

# TASK-0219 — Debt sweep tools: DEBT-0095, 0117, 0128, 0134, 0136, 0138, 0139

## Цель
Закрыть мелкие долги `tools/development`, `tools/mcp_server` и одну ошибку данных клиента (разбор долгов 2026-11-29).

## Описание
Полные тексты — строки долгов в `development/TECH_DEBT.md`.
- DEBT-0095: `locale/ui.csv` (стр. ~63): поля с запятой — в кавычках; тест, проверяющий, что каждая строка CSV разбирается в нужное число полей.
- DEBT-0117: `errors.py` — автоимпорт не сливает разные ошибки с потерей деталей; повтор закрытой ошибки открывает её (по тексту долга).
- DEBT-0128: `llm_limits.py` — неудачный запрос не затирает последний хороший ответ в кэше.
- DEBT-0134: `kb_check.py` — путь probe из FACTS.yaml: realpath внутри репозитория, ссылки наружу — ошибка probe.
- DEBT-0136: `land.py` second_review — берёт запись маршрута auto для головы ветки; при расхождении записей (явный --provider позже) — отказ с причиной.
- DEBT-0138: MCP-сервер — текстовые фильтры работают по маскированному тексту или запрещены для маскируемых полей.
- DEBT-0139: остаток — ошибка при несовместимых фильтрах; строка в README.
Пункт больше S (больше ~1 ч) не делать: описать в «Результат».

## Критерии приёмки
- [ ] Каждый закрытый долг — тест, падающий без правки (проверено).
- [ ] Тесты модулей: `python3 -m unittest tools/development/test_*.py` по затронутым, тесты `tools/mcp_server`.
- [ ] В «Результат» — какой долг закрыт полностью, какой частично и что осталось.

## Связанные документы
development/TECH_DEBT.md; ADR-0015; #592; TASK-0215, TASK-0216.

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты
- [ ] Тесты (test-engineer) — проходят, покрытие достаточно

## Результат
