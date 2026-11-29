---
id: TASK-0221
title: "Debt sweep hooks: DEBT-0124, 0125, 0127, 0128, 0142"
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
approval_ref: "владелец 2026-11-29: «продолжай с долгами хуков»"
created: 2026-11-29
---

# TASK-0221 — Debt sweep hooks: DEBT-0124, 0125, 0127, 0128, 0142

## Цель
Закрыть мелкие долги хуков `.claude/hooks` и связанных инструментов (разбор долгов 2026-11-29, O-116).

## Описание
Полные тексты — строки долгов в `development/TECH_DEBT.md`.
- DEBT-0124: guard_bash --deny-db — опции watch со значением (`watch -n 5 psql`, `-q` и прочие) не скрывают вызов; строка `watch 'psql -c 1'` разбирается как команда; в docstring — `\c` внутри psql. client_permit.py: разрешение, выданное при упавшем Redis, не отклоняется после его подъёма; int() в permit_set не укорачивает срок.
- DEBT-0125: #3 проверка «Факты:» в guard_dispatch не принимает «нет связанных» без признака запуска kb_check related; #4 внутренняя ошибка ворот фактов (плохой regex зонда) даёт понятную ошибку этого факта, а не остановку всех посадок без причины. #2 (facts-ok из любого коммита ветки) — только из -m посадки, если это просто.
- DEBT-0127: #2 kb_guard pick_unseen не зависит от точного начала строки; #3 пустая строка в архиве долгов не рвёт таблицу; #4 session_context считает активные задачи по строкам задач, а не по непустым строкам.
- DEBT-0128 #2: таймаут llm_limits в session_context с запасом (запрос 1,5 с).
- DEBT-0142: `git -C DIR` — относительные пути проверяются от DIR (готовая правка в патче, см. задание); проверка (verify, шаг hooks или kb_structure): в отслеживаемом дереве нет символических ссылок (git mode 120000).
- DEBT-0122 не входит (связан с TASK-0201).
Пункт больше ~1 ч — не делать, описать в «Результат».

## Критерии приёмки
- [ ] Каждый закрытый пункт — тест, падающий без правки (проверено).
- [ ] `python3 -m unittest` по tools/development/test_hooks.py и затронутым тестам зелёный.
- [ ] В «Результат» — что закрыто полностью, частично, что осталось.

## Связанные документы
development/TECH_DEBT.md; #601 (правки хуков показываются владельцу до посадки); #592; TASK-0220.

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты

## Результат
