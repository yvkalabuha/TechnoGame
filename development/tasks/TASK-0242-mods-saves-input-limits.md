---
id: TASK-0242
title: "Security debt: mods and saves input limits - YAML depth and size, symlinks in mod folders, enum range checks in CommandCodec (DEBT-0146)"
tags: [task, platform, draft]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: IN_PROGRESS
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer
category: core
priority: high
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: [TASK-0229]
approved_by: owner
approved_at: 2026-12-01
approval_ref: "владелец 2026-12-01: «делай долги»"
created: 2026-12-01
---

# TASK-0242 — Security debt: mods and saves input limits - YAML depth and size, symlinks in mod folders, enum range checks in CommandCodec (DEBT-0146)

## Цель
Закрыть DEBT-0146 (аудит кода TASK-0229, C7–C9): чтение модов и сохранений не падает и не уходит за пределы на враждебном вводе.

## Описание
- [Факт] `StrictYaml.cs:96-146`: нет предела вложенности и размера файла. `ModLoader.cs:49`: symlink в папке мода проходят. `CommandCodec.cs:162,181,304`: приведения enum без проверки диапазона.
- Сделать: предел глубины (например 64) и размера файла мода (например 8 МиБ) с понятной ошибкой; отказ на symlink (файл и папка) внутри папки мода; при декодировании команд — проверка, что значение enum определено, иначе ошибка формата.
- Детерминизм не меняется; эталоны не должны меняться (если меняются — стоп и объяснение).
- Не трогать: клиент, Lab, карту.

## Критерии приёмки
- [ ] Тест на каждый предел, падает на старом коде.
- [ ] Все существующие тесты зелёные, эталоны не изменились.

## REVIEW
- [ ] reviewer; второе ревью

## Результат
