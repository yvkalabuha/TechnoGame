---
id: TASK-0226
title: "Review accounting: confirmed marks, rejection reason classes, run times, deepseek_failed cause in the review record"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: DONE         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer         # ответственный агент
category: tooling        # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: medium         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: []
approved_by: orchestrator       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-29
approval_ref: "ворота TASK-0225 2026-11-30 (D2)"
review_ref: "reviewer: APPROVE 39801750 (+second-review fixes 56fdaff9); deepseek accept 56fdaff9; landed c6e03f2"
created: 2026-11-29
---

# TASK-0226 — Учёт ревью для роутера: подтверждения, классы отклонений, время, причина отказа DeepSeek

## Цель
Данные для решения о силе моделей (TASK-0225): сейчас все 97 отметок — «отклонено», подтверждённые находки не пишутся, причины не классифицированы.

## Описание
- `python3 -m tools.llm_worker review-confirm`: отметка `--confirmed` (находка верна и исправлена, со ссылкой на коммит) наравне с `--rejected`; у отклонения обязательный класс `--class false|deferred|accepted-risk|out-of-scope` (старые записи без класса читаются).
- Запись ревью: время прогона (начало, конец, секунды) для всех исполнителей; при отказе DeepSeek — тип и текст ошибки в поле fallbacks записи ревью (не только в -invalid).
- `land.py`: при посадке, если находка исправлена в ветке (новая голова), можно отметить её confirmed — подсказка в выводе, не автоматически.
- `tools/development/route_stats.py` (только чтение): таблица по исполнителям и видам работы — прогоны, находки по важности, подтверждено, отклонено по классам, время, стоимость; снимок с датой.
- Документация: README llm_worker, навык /land (шаг review-confirm с классом).

## Критерии приёмки
- [ ] Тесты: confirmed/rejected с классом, старые записи читаются, время и причина отказа в записи, route_stats на фикстурах.
- [ ] `python3 -m unittest discover -s tools/llm_worker/tests` зелёный.

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты

## Результат
Сделано (ветка worktree-agent-aa762e0f5af7f5522):
- `review-confirm`: `--confirmed [--commit SHA]`, `--rejected --class false|deferred|accepted-risk|out-of-scope` (класс обязателен в CLI; `mark_finding` принимает `rej_class`, `commit`). Метки в sidecar: `classes`, `commits`; старые sidecar без них читаются (в сводке unclassified).
- Запись ревью: `run` {started_at, finished_at, seconds, provider_seconds} для всех исполнителей; отказ DeepSeek: `error_type`, `error` (до 300 знаков) в `fallbacks`.
- `tools/development/route_stats.py` (только чтение) + `test_route_stats.py`: таблица вид x исполнитель (review, gate), прогоны, находки по важности, подтверждено, отклонено по классам, не отмечено, среднее время, токены, снимок с датой. Стоимость в долларах по записи не считается (ledger ведётся по задаче) — указано в выводе.
- README llm_worker обновлён.
Не сделано (вне зоны): подсказка в `land.py` («исправлено в ветке: отметьте confirmed») и строка в навыке /land. Нужная строка для /land: «после слияния отметить находки: `python3 -m tools.llm_worker review-confirm <запись> --finding N --confirmed --commit <sha>` или `--rejected --class false|deferred|accepted-risk|out-of-scope --reason ...`».
Проверка: `python3 -m unittest discover -s tools/llm_worker/tests` — 689 OK; `python3 tools/development/test_route_stats.py` — 4 OK. Два старых теста обновлены (test_auto_deepseek_failure_goes_to_codex, test_confirm_cli): они падали на новом поведении, что подтверждает действие правок. Новые тесты на старом коде не прогонялись.
