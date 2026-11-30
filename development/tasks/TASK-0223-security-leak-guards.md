---
id: TASK-0223
title: "Security wave 1a: gitleaks pre-push, deny rules, guard_shots fail-closed, no agent-granted client permits"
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
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-29
approval_ref: "DECISIONS_LOG #631, #630"
created: 2026-11-29
---

# TASK-0223 — Security wave 1a: gitleaks pre-push, deny rules, guard_shots fail-closed, no agent-granted client permits

## Цель
Секрет не уходит на GitHub с машины; агент не выдаёт себе разрешение на запуск игры; хук кадров не пропускает при ошибке.

## Описание
- `.githooks/pre-push`: gitleaks (`/home/user/.local/bin/gitleaks` 8.30.1) по диапазону отправляемых коммитов; отказ с понятным текстом; без gitleaks — отказ (fail closed). Образец: /var/www/devLLMex/tools/git/pre-push. `.githooks/pre-commit`: gitleaks по индексу и предел размера файла 5 МБ.
- `.claude/settings.json` `permissions.deny`: чтение `~/.config/**`, `~/.ssh/**`, `~/.codex/**`, `.mcp.json`; Bash `*--no-verify*`, `git commit -n*`, `*core.hooksPath*` (оба регистра), `git push --force*`/`-f`; `mcp__runpod-key__*`. Пометка в комментарии рядом (или в документе): защита от ошибок, не граница.
- `.claude/hooks/guard_shots.py:55-56`: при исключении разрешение не действует (fail closed).
- `client_permit.py grant` из субагента — отказ (хук guard_bash по agent_id во входе хука, или проверка в самом grant); выдаёт только основная сессия по ответу владельца.
- CI: шаг gitleaks в .github/workflows (дополнительно к защите GitHub, уже включённой 2026-11-30).
Источник: docs/architecture/notes/security-system-2026-11-29.md (раздел «Ворота 2026-11-30»).

## Критерии приёмки
- [ ] Коммит/отправка с тестовым ключом отклоняется (тест на временном репозитории).
- [ ] Субагент не может выдать разрешение (тест хука).
- [ ] guard_shots при исключении отказывает (тест).
- [ ] Каждая правка — тест, падающий без неё (проверено); обычная работа агентов не ломается.

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты

## Результат
