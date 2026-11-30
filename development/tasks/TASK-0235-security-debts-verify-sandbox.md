---
id: TASK-0235
title: "Security debts: Python verify steps in the sandbox, platform tool tests in verify, land.py review tails (DEBT-0148, 0149, 0150, 0143 #3)"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: IN_PROGRESS         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer         # ответственный агент
category: tooling         # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: high         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: [TASK-0222, TASK-0223, TASK-0224]
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-30
approval_ref: "владелец 2026-11-30: «продолжай с долгами безопасности»"
created: 2026-11-30
---

# TASK-0235 — Security debts: Python verify steps in the sandbox, platform tool tests in verify, land.py review tails (DEBT-0148, 0149, 0150, 0143 #3)

## Цель
Закрыть DEBT-0148, DEBT-0149, DEBT-0150 и DEBT-0143 #3 (development/TECH_DEBT.md).

## Описание
- DEBT-0148: шаги verify на Python (geo, registry, hooks, errors, kb_db, land_guards, py_security, verify_unit, kb_structure, analysis, llm_worker, mcp_server, map-*) при `--sandbox-test` идут в Sandbox (без сети, пустой HOME; нужные кэши — карты `SINGULARITY_MAP_CACHE`, uv — только для чтения; Redis/PostgreSQL — шаги, которым они нужны, должны пропускаться как сейчас без них, а не падать). Если шагу нужна сеть или служба — объяснить и оставить вне песочницы списком в «Результат».
- DEBT-0149: шаг `platform` = `python -m unittest discover -s tools/development -p 'test_*.py'` (как в CI); дубли с шагом hooks убрать, если они есть.
- DEBT-0150: reviewer_text — имена файлов из `git diff --name-only -z`; имя в кавычках считать защищённым; тест предупреждения SINGULARITY_SEAL_KEY_FILE; newer_explicit_refusal сверяет base; блок `__main__` в test_land_protection.py — в конец файла.
- DEBT-0143 #3: SINGULARITY_SANDBOX_ROOT не наследуется шагами verify; verify_unit проверяет sandbox из дерева.

## Критерии приёмки
- [ ] Тесты на каждое; новые падают на старом коде.
- [ ] Полный `verify.py --sandbox-test` зелёный; замер времени до/после.

## REVIEW
- [ ] reviewer; второе ревью; «влей» владельца (меняет проверку вливаний)

## Результат
