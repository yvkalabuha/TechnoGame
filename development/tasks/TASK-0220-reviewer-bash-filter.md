---
id: TASK-0220
title: "Reviewer Bash filter: allow module tests (pytest, uv run), hardened guard_bash allow-list"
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
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-29
approval_ref: "владелец 2026-11-29: «поправь фильтр команд для ревьюера», «влей»"
review_ref: "reviewer: APPROVE c1ae4f40 (recheck after 12 second-review rounds); codex changes_requested 718bfd3d (2 findings rejected: accepted risk O-117, DEBT-0142); landed db533f8"
created: 2026-11-29
---

# TASK-0220 — Reviewer Bash filter: allow module tests (pytest, uv run), hardened guard_bash allow-list

## Цель
Ревьюер может сам запускать тесты модулей на коде ветки (в своей папке worktree), не получая доступа к записи вне проекта.

## Описание
Ветка `orch/guard-bash-reviewer` (Orchestrator, 6 коммитов до 13065833):
- `.claude/hooks/guard_bash.py`: `nice` без числа, один `cd <папка проекта или worktree> &&`, `git -C` внутри проекта, `--allow-re` для команд фиксированного вида; отказ на операторах, `$`, `{`, переводах строк; запрет опций pytest, git, dotnet, пишущих вне проекта (в том числе кластеры коротких опций и сокращения длинных).
- `.claude/agents/reviewer.md`: разрешены `python3 -m pytest`, `uv run [--frozen] pytest`, `bash -n FILE.sh`, проверки карты.
- `tools/development/test_hooks.py`: тесты GuardBash.

## Критерии приёмки
- [x] Тесты GuardBash проходят; обходы, найденные ревьюером за 5 кругов, закрыты тестами.
- [ ] Посадка через land.py, второе ревью.

## Связанные документы
DECISIONS_LOG #601, #592; DEBT-0124, DEBT-0135.

## REVIEW
- [x] Code review (reviewer) — APPROVE 366d5ea2 (5 кругов), low-правки в 13065833

## Результат
Ветка orch/guard-bash-reviewer. После 366d5ea2 — 9 кругов второго ревью (DeepSeek) и перепроверка ревьюера: запрет `*?[@`, URL, путей вне проекта в любом аргументе (с учётом cwd из входа хука и `cd DIR &&`), любых MSBuild-свойств `-p:` (PreBuildEvent исполняет команду), `dotnet --`, источников пакетов. Цена: `git diff -- '*.cs'`, `git show HEAD@{1}`, `git log --author=a@b` у ревьюера теперь отказывают (для поиска — Grep/Glob).
