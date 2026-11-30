---
id: TASK-0231
title: "Security wave 2e: audio downloads fail on hash mismatch, https on listed hosts only, pinned hashes in prepare_external (code audit C3, C4)"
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

# TASK-0231 — Вторая волна (д): проверка скачиваний звука

## Цель
Аудит кода C3, C4: `tools/audio/build_listening_pack.py:294-295` при несовпадении sha256 только предупреждает, адрес из Commons API не проверяется (urlopen принимает file://); `tools/audio/prepare_external.py:33-42` скачивает три файла без хеша и кладёт в звуки клиента.

## Описание
- Несовпадение хеша — ошибка (выход ≠ 0), файл не записывается.
- Только https и хосты из списка (upload.wikimedia.org, commons.wikimedia.org и те, что реально используются — проверить по данным).
- В `prepare_external.py` закрепить sha256 трёх файлов (взять от уже лежащих в репозитории файлов, если они там есть; не качать заново без нужды); несовпадение — ошибка.
- Без сети в тестах: подмена urlopen.

## Критерии приёмки
- [ ] Тесты: хеш не совпал — отказ; file:// и чужой хост — отказ; верный хеш — проход. Падают на старом коде.
- [ ] Существующие файлы звука не меняются.

## REVIEW
- [ ] Code review (reviewer)

## Результат
