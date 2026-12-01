---
id: TASK-0163
title: "Globe country names: no plate, size by country extent with a minimum, hide when not fitting until zoomed (#523)"
status: DONE         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M05
agent: developer         # ответственный агент
category: client
priority: high
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: []
approved_by: owner
approved_at: 2026-11-25
approval_ref: "#523"
review_ref: "reviewer: APPROVE (branch review + recheck 5a7bf3db, orchestrator read 49b7bb49); ui-art-director PASS interim round 3 (#641); codex 5 rounds, fixes 8c7d6b14, f319315f, 49abaaa0, tails DEBT-0156/0157 by #592; landed 46c1429"
created: 2026-11-25
tags: [task, map, ui, active]
---

# TASK-0163 — Globe country names: no plate, size by country extent with a minimum, hide when not fitting until zoomed (#523)

## Цель
Подписи стран на глобусе без белой подложки; размер шрифта по размеру страны на экране с нижним порогом; не помещается в страну — показывается только при приближении (#523).

## Описание
Читаемость без подложки — тонкий ореол/обводка цвета фона (контраст ≥ 4,5:1 к тону страны, A1–A3); подпись внутри контура страны (полюс недоступности или центр самой большой части); выноски малых стран (TASK-0142) — без подложки. Только клиент.

## Критерии приёмки
- [ ] Ни одна подпись не выходит за границу своей страны на кадрах 1920x1080 100 % (общий вид и 2 шага зума) и серый
- [ ] ui-art-director PASS с мнением Gemini; reviewer APPROVE

## Связанные документы

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты
- [ ] Тесты (test-engineer) — проходят, покрытие достаточно
- [ ] Детерминизм L1/L2 — если затронуты src/

## Результат
[Факт] Сделано в коммитах 0ed9a87c, c99b703f, f30b9902 (клиент, без изменений симуляции): подписи стран без подложки, размер по собственной суше страны (одна шкала), выноски малых стран ищутся перебором 8 направлений (чужая суша, другие подписи, линии выносок), без места — скрыты; выноски только над открытой водой; лимб 0.95; проверка Гренландии в журнале запуска. Визуальные заметки: docs/ui/reviews (f3a1712c). Не проверено мной в этой сессии: кадры 1920x1080 и серый двойник, вердикты ui-art-director и reviewer (критерии приёмки не отмечены, статус не менял).
