---
id: TASK-0246
title: "Metrics in the database: second-review model quality, GitHub CI and CodeQL runs, game speed at landing (#653)"
tags: [task, platform, draft]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: IN_PROGRESS
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer
category: tooling
priority: medium
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: [TASK-0225, TASK-0226]
approved_by: owner
approved_at: 2026-12-01
approval_ref: "#653"
created: 2026-12-01
---

# TASK-0246 — Metrics in the database: second-review model quality, GitHub CI and CodeQL runs, game speed at landing (#653)

## Цель
Владелец (#653): добавить в метрики PostgreSQL (tools/development/metrics.py, #593) три источника.

## Описание
- Качество моделей: по каждой находке второго ревью — провайдер, модель, серьёзность, итог (подтверждено review-confirm --confirmed, ложно --rejected с классом, не разобрано). Сначала проверить, что уже делает tools/development/route_stats.py (TASK-0226) — не дублировать, а свести в одну таблицу и отчёт. Нужно маршрутизатору TASK-0225.
- CI на GitHub: `gh run list --json` для CI и CodeQL — длительность, исход, первый упавший шаг (gh run view --json jobs); collect идемпотентен по run id; без сети — пропуск.
- Скорость игры: при каждом вливании land.py пишет время шага test и, если есть, бенчмарк тика (найти существующий бенчмарк в lab/ или tests; если нет — короткий замер: N тиков эталонной партии) в landings; отчёт сравнивает с прошлыми вливаниями и предупреждает при росте больше 10 %.
- Только числа и id, никаких текстов (правило файла metrics.py).

## Критерии приёмки
- [ ] Три новых раздела в `metrics.py report`; тесты с базой (шаг verify --only db, TASK-0241) и без базы.

## REVIEW
- [ ] reviewer; второе ревью

## Результат
