---
id: TASK-0245
title: "Review chain starts with agy Gemini (gemini-4-neon) per owner #652, route tests updated; Gemini neon used where it fits"
tags: [task, platform, draft]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: DONE
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer
category: tooling
priority: high
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: [TASK-0225]
approved_by: owner
approved_at: 2026-12-01
approval_ref: "#652"
review_ref: "reviewer: APPROVE 699b6a03 (recheck of bd380bbf); deepseek second review accept, 0 findings; landed 988bd57"
created: 2026-12-01
---

# TASK-0245 — Review chain starts with agy Gemini (gemini-4-neon) per owner #652, route tests updated; Gemini neon used where it fits

## Цель
Владелец (#652): модели Gemini в agy (gemini-4-neon) не исчерпаны — использовать максимально.

## Описание
- tools/development/route_profiles.yaml: kinds.review-diff.chain = [agy-gemini, deepseek, codex, agy-sonnet]; комментарий с #652.
- tools/llm_worker/tests/test_route.py (15 тестов читают реальный порядок): обновить под новый порядок, не ослабляя проверок; лучше — тесты на фикстуре профилей плюс один тест, что реальный файл начинается с agy-gemini.
- Проверить, что agy-gemini в роли второго ревью работает (модель gemini-4-neon-high, agyreview.py): один реальный прогон review на маленьком диффе, запись в runs.
- Посмотреть другие места, где Gemini neon подходит (research, gate --stance third) — только предложение в «Результат», без смены.
- FACTS.yaml факт second-review: обновить после вливания (Orchestrator).

## Критерии приёмки
- [ ] Тесты route зелёные; реальный прогон второго ревью через agy-gemini прошёл.

## REVIEW
- [ ] reviewer; второе ревью

## Результат
- [Факт] route_profiles.yaml: review-diff.chain = [agy-gemini, deepseek, codex, agy-sonnet], комментарий с #652; тексты справки в __main__.py и README обновлены.
- [Факт] Тесты: test_route.py — правила подъёма и пропуска идут на фикстуре со старой цепочкой (old_profiles), добавлен RealOrderTest (реальный файл начинается с agy-gemini, модель gemini-4-neon-high, переход к deepseek при исчерпанном окне Gemini); CLI-тесты переписаны. test_agy_review.py, test_review.py обновлены под новый порядок (без ослабления проверок). Весь tools/llm_worker/tests: 721 passed.
- [Факт] Реальный прогон: `python3 -m tools.llm_worker review --task TASK-0245 --base f5a4e7d4 --head 7caef740 --provider agy-gemini` — provider agy-gemini (gemini-4-neon-high), verdict accept, 2 low (справка CLI — исправлена; тест подъёма — исправлен). Запись в runs (не коммитится).
- [Предл.] Где ещё нужен Gemini neon: research (llm_worker research) и gate --stance third — как первый вариант при свободном окне gemini-models:7d; без смены в этой задаче.
- Не проверено: проверка «тест падает без правки» сделана косвенно (15 тестов падали на новой цепочке до правки тестов); golden-хэши ядра не затрагивались.
