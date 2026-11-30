---
id: TASK-0231
title: "Security wave 2e: audio downloads fail on hash mismatch, https on listed hosts only, pinned hashes in prepare_external (code audit C3, C4)"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: DONE         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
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
review_ref: "reviewer: APPROVE 07efc520 (+orchestrator fixes 9c8af861, 1609c979 for second-review findings); deepseek accept 1609c979; landed 673c3ed"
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
- [Факт] Новый модуль `tools/audio/safe_download.py`: только https и хосты из списка (freesound, cdn.freesound, bigsoundbank, commons и upload.wikimedia, scottbuckley, opengameart; список сверён с `listening_pack_manifest.json`); перенаправления проверяются тем же правилом; открыватель без `file://` и ftp. `http://` у двух ссылок Scott Buckley из манифеста поднимается до https (хеш всё равно сверяется).
- `build_listening_pack.py`: расхождение sha256 с закреплённым в манифесте — `HashMismatch`, выход ≠ 0, кэшированный файл удаляется, манифест не перезаписывается; `--repin` заменяет закрепление осознанно.
- `prepare_external.py`: словарь `PINS` и `check_pin` до записи файла и до ffmpeg. [Факт] Исходники трёх файлов в репозитории отсутствуют (лежат только перекодированные OGG), поэтому хеши не придуманы: значения `None`, запуск отказывает и печатает наблюдаемый хеш. Нужно: владелец или агент с сетью скачивает три файла один раз, сверяет с лицензионной страницей и вписывает хеши в `PINS`.
- Тесты: `tools/audio/test_downloads.py` (13 тестов, без сети, подмена `safe_download._open`): file:// и чужой хост отказ, http отказ, редирект наружу отказ, верный хеш проход, несовпадение отказ без записи, repin, хосты всего манифеста проходят проверку.
- Проверка «падает на старом коде»: [Факт] старый `http()` вернул содержимое локального файла по `file://` (запущено вручную); остальные тесты на старом коде не запускались (нет модуля/параметра), отдельно не гонялись.
- Звуковые файлы и эталоны не менялись. Не проверено: реальное скачивание (сети нет по условию), ffmpeg-ветки после проверки.
Дополнение Orchestrator (посадка 673c3ed): хеши трёх источников prepare_external закреплены 9c8af861 по одному скачиванию https 2026-11-30 (доверие при первом скачивании); отказ в адресе останавливает сборку пакета прослушивания (1609c979, второе ревью DeepSeek #1). Запись выше «PINS = None» устарела.
