---
id: TASK-0205
title: "Data: build candidate institutes 1960-2030 for USA, SUN, GBR, FRA, SWE with directions and levels (#589, O-110)"
status: IN_PROGRESS         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M0
agent: research-scientist         # ответственный агент
category: data                # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: medium         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: []
approved_by: orchestrator
approved_at: 2026-11-26
approval_ref: "DECISIONS_LOG #589; O-110"
created: 2026-11-26
tags: [task, institutions, data, active]
---

# TASK-0205 — Data: build candidate institutes 1960-2030 for USA, SUN, GBR, FRA, SWE with directions and levels (#589, O-110)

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

## Цель
#589/O-110: правилу ИИ «строить институт при излишке» нужно, что строить после 1990. В mods/core/institutes.yaml нет кандидатов позже 1961.

## Объём
1. research-scientist: исторические научные институты и лаборатории, основанные 1960–2030, по USA, SUN/RUS, GBR, FRA, SWE (по 6–12 на страну), с годом, 2–4 направлениями из 13 (aero, prop, met, mat, chem, struct, mfg, elec, sens, ctrl, nuc, ord, space) и уровнями, ценой/временем по SCIENCE_SLOTS §2a. Сбор и проверка фактов — через `python3 -m tools.llm_worker research` (DeepSeek, #577), Claude проверяет.
2. Записка docs/research/notes/institutes-1960-2030.md с источниками (URL + дата) и YAML-блоком для mods/core/institutes.yaml.
3. Правка данных — developer по записке (после проверки).

## Результат (2026-11-26, на паузе #595)
- Записка docs/research/notes/institutes-1960-2030.md: 31 институт 1960–2016, проверка DeepSeek 17/12/2.
- Ветка worktree-agent-a4e34095a3a969c03 (7f454dd5, поверх TASK-0199): 31 кандидат в mods/core/institutes.yaml; Core 1283 OK; Session 27 падений — эталоны до 1990 сдвинулись структурно (слоты inst.abuild/prog.3/4/6 по порядку id и хеш данных run.inst.data; остальные 3766 колонок равны на месяце 36). Поведение до 1990 на месяце 529 не подтверждено; CancelBuild-тест упал по неразобранной причине.
- Решение при возобновлении: перезаписать эталоны до 1990 одним пакетом с TASK-0193/0199 или исключить слоты/хеш данных из привязки теста 1989 года; разобрать CancelBuild.

## Результат пакета эталонов (2026-11-29, O-113, решение Orchestrator от 2026-11-29, вариант (а))
- CancelBuild: ошибка теста, не кода. Слоты идут «стоящие, затем кандидаты по id»; первым нестоящим слотом SUN стал sun_ihep (1963), окно которого ещё закрыто, и сборка отклонялась (TooEarly). Тест берёт первый слот с CanBuild == Ok.
- Первое сравнение (данные без 31 кандидата против данных с ними) показало реальное расхождение мира до 1990: ИИ строит новые исторические институты с 1950 г. (окно 10 лет) и они дают исследовательскую ёмкость (первое расхождение содержательных колонок на месяце 77, 1952-01). Решение решение Orchestrator от 2026-11-29, вариант (а): поле not_before в institutes.yaml; самый ранний старт = max(окно ref_year, not_before). У 31 кандидата not_before: 1990. Поле входит в хеш таблицы, только если задано (данные без него сохраняют хеш).
- Pre1990CandidatesTests: на каждом месяце 1945-09…1989-12 (seed 3) все колонки равны с кандидатами и без них; слотовые колонки (inst.*.k, know.snode/sprog.k) сравниваются по id института, а не по номеру слота; исключён только run.inst.data. Расхождений нет. Без правки CanBuild тест падает (проверено, первое расхождение на месяце 77).
- NotBeforeTests (Core): not_before блокирует старт до года и разрешает с него; падает без правки (проверено).
- Перезаписанные эталоны (один раз): LinkedRunTests.Golden60 (32cce126… → ec4c66a3…), ViewTests (f11d6ec4… → a4c2d98a…), TwoWorldsOnOnePoolTests.Pinned для seed 1, 2, 3, 4, 5, 7. Причина у всех одна: 31 слот-кандидат добавляет слоты и колонки института и меняет хеш данных run.inst.data (он в хеше состояния с месяца 0); по значению мир до 1990 прежний (Pre1990CandidatesTests). EraPriceSurplusTests.Before1990OnMain не менялся: тест теперь прогоняет данные без 31 кандидата и сверяется с тем же хешем main. Эталоны Lab не сдвинулись (Lab 231/231 без правок).
- Следствие для мира после 1990: все кандидаты с ref_year до 1990 становятся доступны в 1990 и ИИ может начать их разом (ограничения: потолок содержания, один проект за раз).
