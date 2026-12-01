---
id: TASK-0244
title: "Top bar in the common strategy layout: flag and budget on the left with a budget tooltip, time controls and date on the right (#647) - Gemini sketch, then client"
tags: [task, platform, draft]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: IN_PROGRESS
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer
category: client
priority: high
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: []
shots:
  - {branch: worktree-agent-a2f336cd50967f9d6, only: "top_bar_*", flags: "--shots --top-bar-shots"}
approved_by: owner
approved_at: 2026-12-01
approval_ref: "#647"
created: 2026-12-01
---

# TASK-0244 — Top bar in the common strategy layout: flag and budget on the left with a budget tooltip, time controls and date on the right (#647) - Gemini sketch, then client

## Цель
Верхняя полоса как в привычных стратегиях (#647): слева флаг страны, бюджет, позже ресурсы; справа управление временем и крайней справа дата.

## Описание
- Шаг 1: эскиз Gemini через agy CLI (#644) по описанию docs/ui/specs/sketch-top-bar.md; вопрос владельцу с картинками (#648).
- Шаг 2: клиент. Подсказка бюджета при наведении: динамика (график за последние месяцы), расход, доход, детали по статьям; числа из Session, не выводить из других видов (ui.md).
- Кнопки событий (СПЛАВ, ЛИЦЕНЗИЯ …) и меню — место решает эскиз.

**Выбор владельца (#650):** эскиз shots-out/sketches/TASK-0244/sketch_3_budget_tooltip_1796128988194.jpg: слева флаг, бюджет (сумма и изменение за месяц), места под ресурсы; справа скорость и крайняя справа дата; кнопки событий полосой внизу по центру; журнал и меню внизу справа; подсказка бюджета (график 12 мес., доход, расход, баланс, статьи). Управление скоростью — старое: пауза, медленнее, быстрее, индикатор уровня скорости.

## Критерии приёмки
- [ ] Эскиз выбран владельцем
- [ ] Клиент: кадры 1920x1080 при 100 %, вердикт Gemini, проверка ui-art-director по §12 (C1, C3, C7, A1, A5, A6, A7); reviewer APPROVE

## REVIEW
- [ ] reviewer; ui-art-director

## Результат
