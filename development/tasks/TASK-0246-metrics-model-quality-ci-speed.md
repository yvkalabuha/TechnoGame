---
id: TASK-0246
title: "Metrics in the database: second-review model quality, GitHub CI and CodeQL runs, game speed at landing (#653)"
tags: [task, platform, draft]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: DONE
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
review_ref: "reviewer: APPROVE f6ec5cac (rechecks of 1b41daad, 8595a54a); agy-gemini second review accept with 1 medium, 3 low to DEBT-0161; owner #656; landed 7cacf39"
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

### Сделано (developer, 2026-12-01)
- [Факт] `tools/development/metrics.py`: три новые таблицы БД и три раздела `report` (и строки в `--compare`).
  - `review_findings` (по находке: вид, провайдер, модель, задача, серьёзность, итог confirmed/rejected/unmarked, класс отказа). Источник: run-записи и `.confirm.json` через хелперы `route_stats` (те же правила подсчёта, без дублирования); строка обновляется при поздней отметке. Раздел «Second-review quality».
  - `ci_runs` (id запуска GitHub, workflow, исход, длительность, первый упавший шаг): `gh run list --json` + `gh run view --json jobs` только для упавших и ещё не сохранённых (не более 30 за collect); идемпотентно по id; незавершённые пропускаются; без сети/gh — пропуск без ошибки. Раздел «GitHub runs».
  - Скорость (решение Оркестратора после ревью): бенчмарк тика — шаг `bench` в `verify.py` (после `test`, в песочнице, не валит verify, печатает `bench tick_us=N`); `land.py` только читает число из вывода verify в `steps["bench:tick_us"]` (dotnet на хосте не запускается). Время теста уже было в `verify:test`. Отчёт сравнивает вливание с медианой 5 предыдущих: test_s — warn при росте более 10 %; tick_us — при более 25 % или при двух вливаниях подряд более 10 %, пометка (rough).
- Только числа, id и короткие метки; тексты находок не читаются в БД.
- Файлы: tools/development/metrics.py, land.py, test_metrics.py, это описание.
### Проверка
- [Факт] После правок ревью: `python3 -B -m unittest test_metrics test_land_protection test_verify`: 125 тестов, OK (1 skip); __pycache__ удалён перед запуском.
- [Факт] Тест speed_compare падает при пороге 0.5 вместо 0.10 (проверено); остальные новые тесты на старом коде не запускались (функций нет — упали бы по определению).
- [Предп.] Не проверено: реальный запуск `measure_tick` с настоящим dotnet на смерженном дереве (тест использует поддельный dotnet), реальный `gh` с сетью, полный `verify.py`. Шаг `verify --only db` (TASK-0241) не запускался. Микробенчмарк ~1 мс шумный, предупреждение по нему ориентировочное.
