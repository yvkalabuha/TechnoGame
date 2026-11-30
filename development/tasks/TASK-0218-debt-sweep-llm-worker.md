---
id: TASK-0218
title: "Debt sweep llm_worker: DEBT-0038, 0064, 0086, 0098, 0123, 0137"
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
review_ref: "reviewer: APPROVE 49297628 (3 rounds); codex changes_requested 49297628 (3rd return, stop rule #592, tail in DEBT-0141); landed 015cb92"
created: 2026-11-29
---

# TASK-0218 — Debt sweep llm_worker: DEBT-0038, 0064, 0086, 0098, 0123, 0137

## Цель
Закрыть мелкие долги `tools/llm_worker` (разбор долгов 2026-11-29, аудит: все шесть открыты или частично).

## Описание
Полные тексты — строки долгов в `development/TECH_DEBT.md`.
- DEBT-0038: невалидный повторный ответ gate не затирает сохранённый сырой ответ неудачного повтора (`review.py` ~550).
- DEBT-0064: вход второго ревью пропускает сгенерированные файлы (`mods/core/map/*.yaml`, `geo/manifest.json` и подобные), пишет в вход строку «пропущен сгенерированный файл N байт»; дифф карты не превышает MAX_INPUT_BYTES из-за них.
- DEBT-0086: параллельные прогоны `sketch` одной задачи — уникальная папка и имя записи на прогон, блокировка по задаче.
- DEBT-0098: остаток — разбор сохранённой причины отклонения не роняет следующее ревью (проверить все пути), схема меток visual.
- DEBT-0123: остаток по журналу отклонений (rejections.py): перезапись источника, статистика повторов — по тексту долга.
- DEBT-0137: вернуть тесты test_agy_prompt_names_worktree_without_touching_data и test_agy_data_* (удалены в TASK-0216) под новый код agy.
Пункт, который окажется больше S (больше ~1 ч), не делать: описать в «Результат», долг остаётся.

## Критерии приёмки
- [ ] Каждый закрытый долг — тест, падающий без правки (проверено).
- [ ] `python3 -m unittest discover -s tools/llm_worker/tests` зелёный.
- [ ] В «Результат» — список: какой долг закрыт полностью, какой частично и что осталось.

## Связанные документы
development/TECH_DEBT.md; ADR-0015; #592.

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты
- [ ] Тесты (test-engineer) — проходят, покрытие достаточно

## Результат
Закрыто (новый тест падает без правки, проверено откатом правки):
- DEBT-0038: gate пишет «-invalid» запись с `unique=True`; сырой ответ неудачного повтора не затирается.
- DEBT-0064: вход ревью пропускает `mods/core/map/*.yaml` и `geo/manifest.json`, пишет «skipped generated file N bytes» (размер через `git cat-file -s`); в записи ревью поле `generated_skipped` со списком и размерами.
- DEBT-0086 (гонка): блокировка по задаче `sketch.task_lock` в фиксированной папке `LEDGER_DIR/sketch-locks`, общая для Gemini и Codex; второй живой прогон отказывает `task_busy`. Осталось: сверка правил deny agy; «agy рисует меньше картинок, чем просили».
- DEBT-0098: петля симлинков в корне/кадре даёт VisualError, а не RuntimeError (корень с петлёй пропускается); метка кадра ограничена 300 символами схемы (хвост пути + хеш); запись журнала отклонений с нетекстовыми полями: числа становятся текстом, списки/словари дают предупреждение, ревью не падает. Закрыт полностью.
Закрыто частично:
- DEBT-0137: два теста возвращены, пустая проверка убрана. Откатом правки они НЕ проверены: они покрывают поведение, существовавшее до правки (откат удалил бы сами тесты). Осталось: `llm_limits.status()` при явном `--provider`, устаревшая строка docstring `build_review_input`.
Пропущено:
- DEBT-0123: пункты неоднозначны по смыслу и больше ~1 ч; долг остаётся.
Проверка: `nice python3 -m unittest discover -s tools/llm_worker/tests` — Ran 670 tests, OK.
