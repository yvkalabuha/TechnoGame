---
id: TASK-0219
title: "Debt sweep tools: DEBT-0095, 0117, 0128, 0134, 0136, 0138, 0139"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: DONE         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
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
review_ref: "reviewer: APPROVE 46661fc4 (3 rounds); codex changes_requested 46661fc4 (3rd return, stop rule #592, tail in DEBT-0140); landed cff9892"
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
Ветка worktree-agent-a6361177594852fc5. Закрыты полностью 0134 и 0136, остальные частично (остатки названы в строках ниже). Каждый тест проверен откатом правки: без правки падает (MCP, errors, llm_limits, land, kb_check; CSV-тест падал бы на строках 63 и 364 по построению, откатом не проверен).
- DEBT-0095: закрыт частично. `locale/ui.csv` строки 63 и 364 взяты в кавычки; `tools/development/test_locale_csv.py` проверяет число полей каждой строки. Тексты подсказки сплава и блокера «поколение двигателя» не менялись (содержательное решение, не S).
- DEBT-0117: закрыт #1 (длинное сообщение отказа хука получает хеш полного текста, разные отказы не сливаются) и #2 (повтор закрытой ошибки, в add и в repeat, открывает её). Остались #3 (markdown-ревью, только первая находка) и #4 (кривые repeats) — не делались.
- DEBT-0128: закрыт #1 (неудача не затирает последний хороший ответ, он отдаётся до 600 с). #2 (таймаут 1,8 с в хуке сессии) не делался: `.claude/hooks` вне зоны.
- DEBT-0134: закрыт для kb_check (путь probe вне репозитория, ссылка наружу — ошибка probe) и registry.load_items (ссылка наружу — ошибка реестра).
- DEBT-0136: land.second_review берёт новейшую запись маршрута auto (с .confirm.json как раньше); более старые явные записи и более новый явный accept игнорируются, более новая явная запись с открытыми high/medium находками (после её .confirm.json) даёт отказ с именами обеих записей. Без auto-записей поведение прежнее.
- DEBT-0138: закрыт ЧАСТИЧНО. Строка с секретом попадает в результат текстового поиска, только если запрос найден и в маскированном тексте. Строки, отброшенные проверкой по маскированному тексту, ставят truncated=true. Остаётся: запрос limit+1 и признак truncated по-прежнему раскрывают число строк; строгое сравнение подстрокой вместо tsquery прячет часть законных совпадений у строк с секретом.
- DEBT-0139: #2 (ref вместе с text/since — ошибка) и #3 (строка в README) закрыты. #1 (PEM) не менялся: регулярка уже маскирует блоки BEGIN…PRIVATE KEY…END, отдельного теста не писал.
Файлы: locale/ui.csv, tools/development/{errors,llm_limits,land,kb_check,registry}.py, test_errors/test_hooks/test_locale_csv, tools/llm_worker/tests/test_{llm_limits,land_second_review}.py, tools/mcp_server/{README.md,service.py,tests/test_server.py}.
Проверка: nice unittest (hooks, kb_structure, errors, locale_csv, verify, llm_limits, land_*) — 204 tests OK; mcp_server pytest — 74 passed; registry check OK. Не проверено: сам клиент (CSV в игре), verify.py целиком.
