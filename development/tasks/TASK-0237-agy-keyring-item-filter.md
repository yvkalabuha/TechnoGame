---
id: TASK-0237
title: "Security debt: agy sandbox reaches only its own keyring item through a method and path filtered D-Bus proxy (DEBT-0145)"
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
approval_ref: "владелец 2026-11-30: «продолжай с долгами безопасности»; проба #638"
created: 2026-11-30
---

# TASK-0237 — Security debt: agy sandbox reaches only its own keyring item through a method and path filtered D-Bus proxy (DEBT-0145)

## Цель
DEBT-0145, проба 2026-11-30 (#638): песочница agy видит службу хранилища паролей целиком (фильтр `--talk=org.freedesktop.secrets` в `tools/llm_worker/sketch.py:568`). Без шины agy теряет вход (`agy models` — «Please sign in»), с фильтром работает.

## Описание
- Заменить `--talk` на правила `--call=org.freedesktop.secrets=<method>@<path>` (и `--broadcast` для сигналов Prompt, если нужны): только OpenSession, SearchItems, GetSecrets/GetSecret, Unlock/Prompt — для объекта входа agy и его коллекции.
- Методы и пути узнать через `xdg-dbus-proxy --log` во время `agy models` (заголовки). **Никогда не печатать и не сохранять тела ответов (значения)**; в отчёт — только имена методов и пути.
- Если путь объекта заранее неизвестен — найти его в начале прогона через SearchItems по атрибутам agy (без чтения значения) и подставить в правило.
- Тест: сборка правил без живой шины; живая проба `agy models` в Box проходит; GetSecret чужого тестового элемента (создать и удалить через `secret-tool store/clear`, метка singularity-probe) отклоняется прокси.
- Не трогать вход agy: никаких logout/clear по его элементу.

## Критерии приёмки
- [ ] `agy models` в Box работает с узким фильтром; чужой тестовый элемент недоступен.
- [ ] llm_worker тесты зелёные.

## REVIEW
- [ ] reviewer; второе ревью

## Результат
