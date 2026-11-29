---
id: TASK-0199
title: "Core: AI builds institutes on science surplus + era node price curve D by min(node year, calendar year) (#589)"
status: DONE         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer         # ответственный агент
category: core                # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: medium         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: [TASK-0193]
related: []
approved_by: owner
approved_at: 2026-11-26
approval_ref: "DECISIONS_LOG #589"
review_ref: "reviewer: APPROVE 00c429bc (3 rounds); codex accept 00c429bc (2 medium, 1 low to DEBT-0132)"
created: 2026-11-26
tags: [task, science, economy, institutions, active]
---

# TASK-0199 — Core: AI builds institutes on science surplus + era node price curve D by min(node year, calendar year) (#589)

## Цель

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
<!-- Заполняет исполнитель: что сделано, файлы, коммит. -->
**Сделано (developer, ветка worktree-agent-ab03f95d4984d29b1).**
- Эра-цена: `SlotParams.EraPrice` (кривая D: 1990 ×1, 2000 ×2, 2010 ×4, 2020 ×8, 2030 ×16, линейно между точками, после 2030 плоско), таблица по годам 1945–2100 считается один раз в конструкторе (`KnowledgeSystem._era`, целые числа); `CEffOf` в режиме слотов умножает на множитель года min(год узла, календарный год). Пустая кривая = ×1.
- Правило ИИ «строить институт при излишке»: `InstituteSystem.AiSurplusBuild`: среднее (экспоненциальное окно 12 мес.) доли возврата денег науки > 20 %, CanBuild = Ok (в нём потолок по содержанию #574, окно и цена стройки по SCIENCE_SLOTS §2a), не чаще раза в 24 мес. на страну, ничего не строится в этот момент. Колонки `inst.surplus`, `inst.surplus_built`; до 1990 не пишутся (нули).
- Параметры: `SlotParams` (код, как все константы слотов; `SliceRunConfig.SlotParameters` internal для тестов и Lab, в отпечатке конфигурации только при переопределении).
- Эталоны перезаписаны одним пакетом (TwoWorldsOnOnePool, LinkedRun Golden60, ViewTests): причина — две новые колонки в хэше; старые колонки до 1990 не меняются (тест).
- Тесты: `tests/Singularity.Session.Tests/EraPriceSurplusTests.cs`. Прогон: Session 716 ок / 4 пропущено, Core 1279 ок, Architecture 147 ок, Lab.Tests 231 ок.

## Цель
Решение #589: после 1990 деньги науки лидеров идут на науку — ИИ строит институты при излишке и цена тем мягко растёт с эпохой.

## Объём
1. Core/Session: множитель цены узла по эпохе, кривая D (×2 за 10 лет от 1990, потолок ×16 к 2030), год = min(год узла, календарный год) — мир до 1990 побитно прежний. Параметры в данных (mods/core). Описание правки: docs/simulation/era-node-price.md §5.1 (ветка worktree-agent-ac007901863348194).
2. ИИ: правило «строить институт при излишке»: если доля возврата денег науки за последние 12 мес. > 20 % и число институтов < потолка по содержанию (#574) — заложить институт (стройка с ценой и временем по SCIENCE_SLOTS §2a); не чаще раза в N мес.
3. Lab: замер simulation-engineer после ядра — возврат после 1990 < 20 % (USA, SUN), GAP36, полосы G2–G4, простой, SWE/GBR не теряют открытий сверх 2 узлов.

## Критерии приёмки
- Тесты: мир до 1990 не меняется (хэш по месяцам 1945–1989 равен прежнему); правило стройки срабатывает при излишке и не срабатывает без него; L1/L2.
- Эталоны перезаписаны одним пакетом с объяснением.

## Второе ревью (Codex b5ba8b27)
- #1 отклонено: сравнение «правило включено/выключено» по месяцам и Pre1990CandidatesTests есть (O-113).
- #2 отклонено: скользящее среднее по замыслу (O-110).
- #3 исправлено: излишек для среднего теперь берётся от денег науки того же шага, что и возвращённые деньги (новая колонка know.stepBudget, IInstituteInputs.StepSurplusShare). SurplusShare для фокуса ИИ не менялся, чтобы мир до 1990 остался прежним. Тест EraPriceSurplusTests.TheSurplusShare_IsTakenAgainstTheResearchMoneyOfTheStepTheReturnedMoneyCameFrom: бюджет следующего месяца отличается от бюджета шага; падает, если колонка пишет бюджет другого месяца (проверено).
- #4 отклонено: идёт в технический долг (запись ведёт Orchestrator).
- #5 исправлено: ARunWithTheCurveAndTheRule_IsTheSameOnOneAndTwoThreads идёт с кривой от 1945 (x2 с 1946) и проверяет, что цена узла выше x1 в конце прогона.
- #6 отклонено: замер в TASK-0195 после посадки.
- Эталоны Session перезаписаны ещё раз (новая колонка know.stepBudget двигает хеши: это новая колонка записи, заполняется с 1945 г.; других колонок до 1990 она не меняет): Golden60, хеш ViewTests, Pinned seed 1, 2, 3, 4, 5, 7.

## Второе ревью, вторая запись (Codex b88c0fb2)
- #1 отклонено (O-105). #3 отклонено (технический долг, запись ведёт Orchestrator). #4 отклонено (метрика Lab, технический долг, запись ведёт Orchestrator).
- #2 исправлено (класс, не экземпляр): с первого года правила излишка (1990) любой старт ИИ (историческое окно, обрезанное или нет, общее правило, излишек) идёт через единый выбор: стройка страны не идёт и старт получает первый по порядку слот, которого хочет какое-либо правило; остальные ждут. До 1990 историческое правило прежнее. Тест SurplusBuildTests.After1990_AHistoricalStartAndASurplusStart_NeverRunTogether: без правки два проекта разом (starts 538,561,611,654, most 2), с правкой один (проверено).
