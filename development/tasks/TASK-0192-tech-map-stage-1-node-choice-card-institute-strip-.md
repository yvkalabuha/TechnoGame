---
id: TASK-0192
title: "Tech map stage 1: node choice card, institute strip, queue, path to goal — Gemini design, then client (#561, #578)"
status: DONE         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light
milestone: MS-M0
agent: developer
category: client
priority: high
needs_owner: false       # true = ждёт решения владельца
depends_on: [TASK-0187]
related: []
shots:
  - {branch: worktree-agent-a1cad8ee202670e8e, only: "tech_s1_*", flags: "--shots"}
  - {branch: worktree-agent-a1cad8ee202670e8e, only: "map1945_*", flags: "--map-frames"}
approved_by: owner
approved_at: 2026-11-25
approval_ref: "#561, #563, #576, #578"
write_paths: ["development/FACTS.yaml", "src/Singularity.Lab/Models/Slice/JetSliceModel.cs"]   # O-120, O-123: api-version fact; SurfaceVersion 28 -> 29 (one line, follows TestApiVersion 29)
review_ref: "reviewer: APPROVE (branch review + recheck 5a7bf3db, orchestrator read 49b7bb49); ui-art-director PASS interim round 3 (#641); codex 5 rounds, fixes 8c7d6b14, f319315f, 49abaaa0, tails DEBT-0156/0157 by #592; landed 46c1429"
created: 2026-11-25
tags: [task, ui, science, active]
---

# TASK-0192 — Tech map stage 1: node choice card, institute strip, queue, path to goal — Gemini design, then client (#561, #578)

## Цель
Первый этап карты технологий новой модели (`docs/ui/specs/pivot-561-tech-map.md` стадии 0–1): игрок выбирает тему вручную и видит цену, срок, направления, институты, очередь и путь к цели.

## Описание
Шаг 1: бриф для Gemini (ui-art-director) → эскизы Gemini (`llm_worker sketch`, agy) по кольцу «год от центра» + карточка выбора + полоса институтов внизу + очередь (активная + 5, #567) + путь к цели; Gemini — ведущий (#578), Claude-проверяющий сверяет с §12. Шаг 2: developer реализует по утверждённому эскизу на Session-запросах TASK-0187 (FitInstitutes, FocusQuote, PathToGoal, SuggestQueues, команды AssignNode/ApplyQueues/BuyFocus/SetFocus). Остатки DEBT-0112 (TASK-0161) и материалы веток TASK-0156/TASK-0132 (O-097) — вход.

## Критерии приёмки
- [ ] Эскиз утверждён (вердикт Gemini + проверка Claude); владелец видит эскиз
- [ ] Клиент: выбор темы, назначение в институт, очередь, ускорение, путь к цели; кадры 1920x1080 на новой модели; вердикт Gemini и проверка; reviewer APPROVE
<!-- Какие тесты доказывают выполнение критериев. -->

## Связанные документы

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты
- [ ] Тесты (test-engineer) — проходят, покрытие достаточно
- [ ] Детерминизм L1/L2 — если затронуты src/

## Результат
Шаг 2 (клиент), ветка worktree-agent-a1cad8ee202670e8e. Сделано: (1) DEBT-0115: ReorderQueue принимает опубликованную очередь (без активного узла), ApplyQueues получил Acknowledged и проверку 60 % (O-096), тесты SlotClientSupportTests; (2) ScienceMapLogic (чистые правила, 9 тестов); (3) SimHost: AskScience, ScienceSnap, FreeNoticeThrottle (S12), автозаполнение советником выключено по умолчанию (O-099); (4) TechTree.Science.cs: полоса институтов, карточка узла, панель очереди, путь к цели с окном «Разложить», RU/EN. Сделано коммитом f045aa1b: номера 1…N пути на карте, Alt+↑/↓ (порядок очереди), сравнение А/Б, кадры tech_s1_* с проверками на живом состоянии. Не сделано: заимствование свободным институтом без проверки 60 % (изменение симуляции), кольцо лет по спецификации.

**Блокер A2 (визуальное ревью, docs/ui/reviews/task-0192-visual.md).** Метки узлов на планисфере были 10 du при общем виде и перекрывались в секторе «Аэродинамика». Теперь метка не меньше 16 du на любом шаге зума (MarkRadius обзора 1.0, было 0.65). Чистая функция `NodeDensity.Pick` (src/Singularity.Client.Spike/NodeDensity.cs) на каждый сектор решает: метки, если все пары узлов сектора стоят не ближе «сторона метки + 4 du»; иначе сводка сектора (строка на состояние: метка состояния и число, `SummaryLines`). Узлы выбранный, цель, корень, наведённый и на маршруте рисуются всегда; в сводном секторе остальные узлы не рисуются, не подписываются и не ловят клики. Тесты: tests/Singularity.Client.Audio.Tests/NodeDensityTests.cs (6, проходят). Файлы: NodeDensity.cs, TechTree.cs, NodeDensityTests.cs, csproj тестов. Проверка плотности теперь по квадратам меток (диагональное смещение 15 du считается перекрытием).

**Визуальная приёмка.** [Факт] docs/ui/reviews/task-0192-visual.md, раунд 3 на main: PASS как интерим; кадры сняты оркестратором после правок A2 и A9. Не проверено мной: проверки живых кадров для назначения и платного ускорения через клиент (долг, п. 8 второго ревью Codex); строка полосы при 125 % и 150 % на кадрах.

**Правки ревью Codex.** Обрабатывается отказ при применении; цель, перерисовка инспектора, привязка приказа ускорения к узлу (SetFocus.Node, в том числе «выключить»), страницы полосы по ширине, главная кнопка только переводит фокус, маршрут и линия маршрута из пути сессии, полный список отклоняет перенос, подтверждение 60 % привязано к точной команде, предупреждение о недофинансировании у принятых приказов, план перед отправкой отсекает ушедшие темы.
