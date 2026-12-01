---
id: TASK-0194
title: "Air power goal (#565): Session goal state parity/superiority/dominance and a header indicator in the client"
status: DONE         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light
milestone: MS-M0
agent: developer
category: core
priority: high
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: []
approved_by: owner
approved_at: 2026-11-25
approval_ref: "#565, #563"
review_ref: "reviewer: APPROVE (branch review + recheck 5a7bf3db, orchestrator read 49b7bb49); ui-art-director PASS interim round 3 (#641); codex 5 rounds, fixes 8c7d6b14, f319315f, 49abaaa0, tails DEBT-0156/0157 by #592; landed 46c1429"
created: 2026-11-26
tags: [task, gameplay, military, active]
---

# TASK-0194 — Air power goal (#565): Session goal state parity/superiority/dominance and a header indicator in the client

## Цель
Цель партии — воздушная мощь (#565): отношение своей мощи к лучшему сопернику, ступени паритет ≥ 1,0, превосходство ≥ 1,5, господство ≥ 2,0, удержание 5 лет.

## Описание
Session: поле цели игрока — текущее отношение (из столбца inst.mpi, TASK-0187), ступень, сколько месяцев удерживается, лучший соперник; событие «ступень достигнута / потеряна»; итог партии к 2030 (мягкое поражение #422 сохраняется по смыслу). Клиент: индикатор в шапке (число и ступень словами, не только цвет), всплывающее пояснение, строка в итоге партии. Учитывать разведку: мощь чужих — оценка с достоверностью, если разведка включена.

## Критерии приёмки
- [ ] Тесты Session на ступени и удержание (падают без изменения); клиент — чистые функции с тестами
- [ ] Кадр шапки 1920x1080 в следующей пачке; reviewer APPROVE
<!-- Какие тесты доказывают выполнение критериев. -->

## Связанные документы

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты
- [ ] Тесты (test-engineer) — проходят, покрытие достаточно
- [ ] Детерминизм L1/L2 — если затронуты src/

## Результат
**Пересъёмка эталонов на ветке (решение оркестратора D2, один раз).** [Факт] Ветка добавляет колонки мира `goal.since1-3`, `goal.prev`, `goal.change` (только при включённой слотовой модели). Поэтому после слияния main (поезд TASK-0193+0199+0205) хэши ветки отличаются от хэшей main.

**Доказательство, что меняют хэш только новые колонки.** Во временной правке `SliceWorld.cs` (не закоммичена, откатена) регистрация четырёх колонок goal.* была отключена. При этом `LinkedRunTests`, `TwoWorldsOnOnePoolTests` и `ViewTests.Views_DoNotChangeTheHash...` (31 тест) прошли с хэшами main без изменений. Значит, остальной мир ветки идентичен main. Дополнительно `EraPriceSurplusTests.TheWorldBefore1990...OnTheOldColumns` падал только потому, что проекция не исключала новые колонки; в список исключений добавлен префикс `goal.`, тест проходит с прежним хэшем `fc432d8c...` (до 1990 мир ветки равен миру main по старым колонкам).

**Старые → новые хэши.** (второй проход: добавлена колонка `goal.best` — итог партии не сбрасывается; доказательство повторено: с отключёнными колонками goal.* хэши LinkedRun `f1058831...`, ViewTests `c7802e83...` и дайджесты seed 1-5 равны main; seed 7 проверен в первом проходе)
- LinkedRunTests Golden60: `f1058831...` → `b1ea6865...bcd5a`
- ViewTests (seed 2, 150 мес.): `c7802e83...` → `1ff5db2d...cd844d`
- TwoWorldsOnOnePoolTests (дайджесты по сидам): 1 `89257ac2...` → `754e14d4...`; 2 `ea95647e...` → `c2d5bcb5...`; 3 `fad6bfa2...` → `566dd2e0...`; 4 `681e67b9...` → `f6102c3e...`; 5 `60620dcf...` → `e3a3e4f7...`; 7 `9787acc6...` → `0a714c6a...`
(Промежуточные хэши первого прохода, без `goal.best`, не используются.)

**SchemaVersion** остаётся 15: [Факт] так же поступили TASK-0187 и TASK-0199 (новые колонки слотовой модели без повышения, `SchemaTests` с отпечатком конфигурации по умолчанию проходит). Правило «поднять при изменении раскладки» обеспечивается именно этим тестом.

**Итог партии (ревью, O-109).** Колонка `goal.best` (высший шаг, удержанный 60 месяцев, только растёт) обновляется в `RefreshGoal`; `GoalMath.Achieved` читает её. Тест `TheResult_IsTheHighestStepEverHeldFiveYears...` падает без неё (проверка `Achieved(0, ...)` после падения ниже линии). Буферы `RefreshGoal` и список `Overlay.UpdateLabels` переиспользуются.

**Файлы.** tests/Singularity.Session.Tests/{LinkedRunTests,TwoWorldsOnOnePoolTests,ViewTests,EraPriceSurplusTests}.cs, этот файл.

**Правки ревью (ветка worktree-agent-a1cad8ee202670e8e).** (1) ViewBuilder.Goal: при разведке диапазон цели строится по оценке известных узлов соперника [Low, High] (отношение на концах диапазона), а не полосой вокруг точного отношения; SlotScienceView.MpiRatio при разведке равно 0 (точное значение не публикуется, O-109). (2) Тест уровня сессии `TheSession_KeepsTheBestStepInGoalBest_AfterTheRatioFalls` (GoalTests): через `RefreshGoal` на реальном мире; проверено, что падает, если колонка goal.best не обновляется (best[a] = 0). Эталоны не менялись (новых колонок нет). Для п.1 проверка «падает без правки» не делалась: тест WithIntelligence_... расширен (MpiRatio = 0, RatioLow ≤ RatioHigh); старый код вернул бы точное MpiRatio.
