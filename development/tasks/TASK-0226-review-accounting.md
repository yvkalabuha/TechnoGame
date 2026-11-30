---
id: TASK-0226
title: "Review accounting: confirmed marks, rejection reason classes, run times, deepseek_failed cause in the review record"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: IN_PROGRESS         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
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
