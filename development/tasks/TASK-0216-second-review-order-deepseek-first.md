---
id: TASK-0216
title: "Second review order for Claude-authored code: DeepSeek first, then Codex; no agy-sonnet for code (#623)"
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
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-29
approval_ref: "DECISIONS_LOG #623"
review_ref: "reviewer: APPROVE e9aab0e3 (3 rounds); second review agy-sonnet accept e9aab0e3 (1 medium, 3 low to DEBT-0137)"
created: 2026-11-29
---

# TASK-0216 — Second review order for Claude-authored code: DeepSeek first, then Codex; no agy-sonnet for code (#623)

## Цель
Решение владельца #623: второе ревью кода, написанного Claude, — сначала DeepSeek, затем Codex; agy-sonnet (модель Claude) для кода не используется, потому что это та же «семья», что автор.

## Описание
- `tools/llm_worker/review.py`: цепочка `auto` для ревью кода — `deepseek`, затем `codex`; `agy-sonnet` в цепочку кода не вставлять (сейчас `_service_skip` и `_chain` вставляют его при лимите Codex). Явный `--provider agy-sonnet` для кода — отказ с понятной причиной.
- Ревью документов (если есть отдельный путь) не менять.
- `tools/development/land.py`: комментарий о цепочке (стр. ~61), таймауты под новый порядок; запись `fallbacks` прежняя.
- Учесть лимиты (#605): DeepSeek — по балансу; при отказе DeepSeek — Codex; при отказе обоих — отказ посадки с причиной (как сейчас для последнего в цепочке).
- Тесты llm_worker на новый порядок и на отказ agy-sonnet для кода.

## Дополнение (#625, владелец 2026-11-29)
- Выбор поставщика второго ревью делает роутер по образцу /var/www/devLLMex/src/rp/route.py (`pick`) и ADR-yk-0008, ADR-yk-0009 (/var/www/devLLMex/decisions/): цепочка из файла профилей (новый `tools/development/route_profiles.yaml`, вид review-diff: deepseek, затем codex), пропуск по лимитам `llm_limits.py` (out/short), независимость от автора (поставщик семьи автора не засчитывается: код Claude — без claude/agy-sonnet), распределение нагрузки по ADR-yk-0009, запись входов `inputs_sha256` и пропусков в запись ревью.
- Роутер переносится в `tools/development/route.py` (у devLLMex он завязан на свой журнал задач rp — берём алгоритм, не импорт); только чтение, ничего не вызывает сам.
- `review.py` (`auto`) берёт цепочку у роутера.

## Дополнение 2 (#626, владелец 2026-11-29)
- Как в devLLMex: распределение нагрузки по ADR-yk-0009 между DeepSeek, Gemini через agy (`gemini-4-neon-high`) и моделями Anthropic по подписке agy (Sonnet); Codex — запасной в конце цепочки.
- Запрет agy-sonnet для кода из #623 снят. Независимость от автора: исполнитель той же семьи, что автор (Claude), идёт после независимых и помечается в записи ревью (`same_family: true`).

## Критерии приёмки
- [ ] Цепочка review-diff (#627): deepseek, codex, agy:sonnet, agy:gemini-4-neon-high; распределение нагрузки и пропуски по лимитам — тестами.
- [ ] `route.py pick --kind review-diff --author claude` даёт deepseek при свободном лимите, codex при исчерпанном DeepSeek; результат детерминирован при тех же входах (тест).
- [ ] (заменено #626/#627) agy-sonnet допускается для кода после независимых исполнителей, с пометкой same_family: true; порядок deepseek, codex, agy-sonnet, agy-gemini.
- [ ] Тесты падают без правки (проверить), `verify.py --full` зелёный.
- [ ] Факт `second-review` в FACTS.yaml и ADR-0015 правит Orchestrator после посадки (не исполнитель).

## Связанные документы
DECISIONS_LOG #623, #605, #592; ADR-0015; docs/architecture/notes/platform-ideas-mcp-2026-11-29.md (п. 4).

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты
- [ ] Тесты (test-engineer) — проходят, покрытие достаточно
- [ ] Детерминизм L1/L2 — если затронуты src/

## Результат
Сделано (с учётом дополнений владельца 2026-11-29):
- `tools/development/route.py` + `route_profiles.yaml`: перенос алгоритма devLLMex (`rp route pick`, ADR-yk-0009), только чтение. Вид review-diff: deepseek, codex, agy-sonnet, agy-gemini. Пропуск по `llm_limits.py` (out/short) и по запомненному лимиту Codex; семья автора идёт после независимых (флаг same_family); подъём подписки по правилам А/Б, пробы по записям runs/ (≤3 за 7 суток, ts ≤ now); `inputs_sha256`, `skipped`, `reorder` в записи ревью (`route`).
- `tools/llm_worker/review.py`: `auto` берёт цепочку у роутера; DeepSeek в цепочке может отказать и уступить следующему; последний в цепочке — отказ с причиной (`no_reviewer`, `codex_limit`, `agy_*`); новые поставщики agy-gemini и agy-sonnet (модель из профиля, `agyreview.run_agy`), same_family в записи.
- `land.py`: таймаут 7500 с под новую цепочку, вывод fallbacks. README llm_worker обновлён.
Проверка после ревью (Codex раунд 1, b0b69dfe): `python3 -m unittest discover -s tools/llm_worker/tests` — `Ran 657 tests in 87.251s`, `OK`. `verify.py --full`: geo, registry, hooks, errors, kb_structure, build 9.7 s, test 333.2 s, selftest 71.7 s, analysis 216.5 s, llm_worker 68.6 s — OK; kb_db упал на пороге 5 с (5,87 с при loadavg 11–20, DEBT-0133), отдельный повтор `python3 -m unittest tools/development/test_kb_db.py` — `Ran 33 tests in 20.566s`, `OK`. Первый полный прогон до правок (b0b69dfe): все шаги OK, `verify: OK`.
