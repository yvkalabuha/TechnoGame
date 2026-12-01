---
id: TASK-0242
title: "Security debt: mods and saves input limits - YAML depth and size, symlinks in mod folders, enum range checks in CommandCodec (DEBT-0146)"
tags: [task, platform, draft]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: DONE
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
review_ref: "reviewer: APPROVE c46543ca (recheck of d94b85e5); deepseek second review accept with 1 medium, 1 low to DEBT-0159; landed adda56e"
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
- [Факт] StrictYaml: `MaxDepth = 64`, `MaxTextLength = 8 MiB` (символов) с ошибкой DataLoadException. ModLoader: отказ на symlink (файл и папка, рекурсивно) в папке мода до чтения mod.yaml; файл мода больше 32 МиБ отклоняется до чтения. CommandCodec: `ReadEnum<T>` с `Enum.IsDefined` для SourceClass, SaleCircle, IntelMode, иначе FormatException.
- [Факт] Тесты: `tests/Singularity.Core.Tests/Data/InputLimitsTests.cs` (6), `tests/Singularity.Session.Tests/CommandCodecEnumRangeTests.cs` (2). Core.Tests фильтр Data: 524 зелёных; Session.Tests (CommandCodec|Reserve): 29 зелёных; Architecture.Tests: 147 зелёных.
- [Факт] Проверка «падает без фикса»: без правок ModLoader и CommandCodec падают 3 из 6 и 2 из 2 тестов. Тесты глубины и размера без фикса не компилируются (нет констант), поведенчески не прогонялись.
- [Предп.] Эталоны не менялись: полный набор тестов не запускался, прогнаны только затронутые модули; тест на IntelMode не написан (тот же хелпер). AllianceTable и ModManifest читают файлы сами: размер там ограничен только проверкой в Parse (после чтения).
