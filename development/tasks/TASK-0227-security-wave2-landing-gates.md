---
id: TASK-0227
title: "Security wave 2a: landing gates read from the base commit, dirty main refused, build and selftest in the sandbox"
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
approval_ref: "владелец 2026-11-30: «делай вторую волну безопасности, нужно учитывать безопасность кода»; основа — docs/security/audit-2026-11-30.md §3"
created: 2026-11-30
---

# TASK-0227 — Вторая волна безопасности (а): ворота посадки из коммита, отказ при грязной копии, сборка и selftest в песочнице

## Цель
Закрыть находки аудита N1, N2, N5, N6 (docs/security/audit-2026-11-30.md, предложения S1, S2, S7): код ветки не должен исполняться на машине владельца вне песочницы при посадке, а ворота `land.py` не должны зависеть от незакоммиченных правок в основной копии.

## Описание
- S1. `tools/development/land.py`: всё, что ворота читают с main (файл задачи с `agent:`/`write_paths`, `zone_check.py`, `tools.llm_worker.risk`, `kb_check.py`), берётся из коммита `base` (`git show` / `git archive` во временную папку — как уже сделано для `verify.py`), а не из рабочей копии. Перед посадкой отказ (новый код выхода, описать в README/навыке), если `git status --porcelain` основной копии показывает изменения в `.claude/`, `.githooks/`, `tools/development/`, `tools/llm_worker/`, `development/tasks/`.
- S2. `tools/development/verify.py`: шаги `build` и `selftest` идут в той же песочнице, что `test` (`tools/llm_worker/sandbox.py`: без сети, пустой $HOME, кэш NuGet только для чтения; restore — до песочницы). Если сборка в bwrap не идёт — хотя бы `selftest`, причина в «Результат». Замер времени verify до и после.
- S7. `CODE_PATHS` в `land.py` дополнить `.claude/` и `.githooks/` (сдвиг main в этих путях во время verify — повторная проверка). Пропуск ворот зоны для `orch/*` — только если задача из `--task` принадлежит agent: orchestrator, а не по имени ветки.
- Не трогать: `.claude/**` (кроме чтения), `src/**`, CI (это TASK-0228).

## Критерии приёмки
- [ ] Тест: незакоммиченная правка `zone_check.py` или файла задачи в основной копии не меняет решение ворот (ворота берут коммит); грязная основная копия в защитных путях — отказ.
- [ ] Тест: `orch/x` с задачей агента developer проходит проверку зоны; правка `.claude/` на main во время verify вызывает повторную проверку.
- [ ] `verify.py --sandbox-test` (или новый флаг) запускает build и selftest в bwrap; без сети selftest не падает.
- [ ] Новые тесты падают на старом коде (проверено и записано).
- [ ] `python3 -m unittest discover -s tools/development` (или текущий набор тестов land/verify) зелёный.

## Связанные документы
docs/security/audit-2026-11-30.md; docs/architecture/notes/security-system-2026-11-29.md; DECISIONS_LOG #630, #632; ORCH_DECISIONS O-120.

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты
- [ ] Второе ревью (защитные пути) и «влей» владельца (#630)

## Результат
