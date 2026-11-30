---
id: TASK-0236
title: "Security debt: guard_bash accepts quoted paths after cd and git -C (DEBT-0144)"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: IN_PROGRESS         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M0
agent: general-purpose         # ответственный агент
category: tooling         # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: high         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: [TASK-0222, TASK-0223, TASK-0224]
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-30
approval_ref: "владелец 2026-11-30: «продолжай с долгами безопасности»"
write_paths: [".claude/hooks/**", "tools/development/test_hooks.py", "development/tasks/TASK-0236-*.md"]
created: 2026-11-30
---

# TASK-0236 — Security debt: guard_bash accepts quoted paths after cd and git -C (DEBT-0144)

## Цель
DEBT-0144: путь после `cd` и `git -C` в кавычках ('/path' — так экранирует REPL `$`) отклоняется проверкой SAFE_DIR; ревьюер не может работать в worktree (сегодня — 4 ревью подряд).

## Описание
- `.claude/hooks/guard_bash.py`: снимать парные кавычки вокруг DIR (shlex) до проверки; запрет на `;&|`…` и остальное FORBIDDEN остаётся; путь вне проекта и его worktree — по-прежнему отказ.
- Тесты в `tools/development/test_hooks.py`: `cd '/var/www/gameDev/.claude/worktrees/x' && git status` проходит; `cd '/etc'` — отказ; кавычки с внедрением (`cd '/x'; rm`) — отказ.

## Критерии приёмки
- [ ] test_hooks зелёный; новые тесты падают на старом хуке.

## REVIEW
- [ ] reviewer; второе ревью; «влей» владельца (#630)

## Результат
