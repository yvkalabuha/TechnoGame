---
id: TASK-0236
title: "Security debt: guard_bash accepts quoted paths after cd and git -C (DEBT-0144)"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: DONE         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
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
review_ref: "reviewer: APPROVE 7170e70d (+orchestrator fullmatch ac0b3b4e); deepseek accept ac0b3b4e; landed b1b3724"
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
- **[Факт]** `.claude/hooks/guard_bash.py`: `CD` и `GIT_C` принимают DIR в одной паре одинарных или двойных кавычек; новая `unquote_dir` снимает пару (проверка через shlex) до `SAFE_DIR`. Отказ: кавычка, обратная косая черта или вторая пара внутри, слово, приклеенное к кавычкам (`x'/p'`, `'/p''x'`), `~` в кавычках (оболочка его не раскрывает), пустой DIR. FORBIDDEN, DENY_ARGS, outside_path и проверка cwd не менялись.
- **[Факт]** `tools/development/test_hooks.py`: новый `GuardBashTest.test_quoted_cd_and_git_c_dir` (7 разрешённых, 23 отказа: `/etc`, `/tmp`, `ROOT/..`, `;`, `|`, `$()`, внедрение через кавычки, `'~'`, `'-'`, `''`, пробел внутри, разные кавычки). Из старого теста убран случай `cd '{ROOT}' && git diff` — это и есть поведение, которое задача разрешает.
- **[Факт]** Новый тест падает на старом хуке (`2 != 0: cd '…/.claude/worktrees/x' && git diff`); `python3 -m unittest tools.development.test_hooks` — 125 тестов OK; `verify.py` — OK (все 12 шагов). Эталонные хеши не менялись.
- Коммит: 961eb7e4 (код и тесты).
- Не проверено: живой вызов из REPL ревьюера через настоящий frontmatter агента (проверено только через тестовый вызов хука); путь с пробелами в кавычках по-прежнему отказ (SAFE_DIR не допускает пробелов — вне объёма).
