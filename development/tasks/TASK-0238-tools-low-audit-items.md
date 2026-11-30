---
id: TASK-0238
title: "Security debt: low code audit items in tools - map download size limit, provider answer size limit, command line kept out of Redis locks (DEBT-0147 part)"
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
approval_ref: "владелец 2026-11-30: «продолжай с долгами безопасности»"
review_ref: "reviewer: APPROVE 9d558a3f (rounds f2f33088); second review deepseek 3 rounds, fixes 29d5f6c8, 3dd7f876 (+orchestrator 171c932d test fake), accept 3dd7f876 with lows deferred to DEBT-0152; landed c7dfd30"
created: 2026-11-30
---

# TASK-0238 — Security debt: low code audit items in tools - map download size limit, provider answer size limit, command line kept out of Redis locks (DEBT-0147 part)

## Цель
Часть DEBT-0147 (аудит кода TASK-0229, низкие C5, C6, C14, C17), только инструменты.

## Описание
- C5/C6: скачивания карты (`tools/map`, fetch и ensure_geo) — предел размера ответа и проверка хеша до записи в кэш (посмотреть, что уже есть).
- C14: ответ провайдера в `tools/llm_worker/provider.py:248` читается без предела — предел (например 8 МиБ) и понятная ошибка.
- C17: командная строка под замком пишется в Redis — хранить только имя программы и хеш аргументов, не аргументы целиком.
- Не трогать: src/** (NuGet lock, флаги клиента — после ветки карты технологий), C15 (маркеры research), C16 (сокет Blender — внешний аддон).

## Критерии приёмки
- [ ] Тесты на каждый предел, падают на старом коде; существующие тесты зелёные.

## REVIEW
- [ ] reviewer; второе ревью

## Результат
- [Факт] C5: `Sources.FetchAsync` сверяет sha256 до записи в кэш и пишет через `.part`; предел ответа 512 МиБ (`Sources.MaxDownloadBytes`, по объявленной длине и по потоку), в том числе для OHM.
- [Факт] C6: `TerrainSources.DownloadAsync` обрывает загрузку сверх предела и удаляет `.part`; `RangeAsync` не читает больше запрошенного; `TiffImage.ReadBlock` отказывает при блоке больше 64 МиБ (`MaxBlockBytes`). `ensure_geo.py` только вызывает `fetch`, правок не потребовалось.
- [Факт] C14: `provider.py` читает `resp.read(MAX_RESPONSE_BYTES + 1)` (8 МиБ), при превышении `ProviderError("response is larger than ...")`, без повтора.
- [Факт] C17: `redis_kv.cmd_info`: в Redis уходят `prog`, `args_sha` (12 hex), `argc`; ключ `cmd` убран (читателей `cmd` в tools/ нет, кроме теста mcp_server на своих данных).
- Тесты: `tests/Singularity.MapBuilder.Tests/DownloadLimitTests.cs` (6, заглушка HttpMessageHandler, без сети; в `TerrainTests.MakeTiff` стал internal), `tools/development/test_redis_kv_cmdinfo.py`, `test_oversized_answer_is_refused` в `tools/llm_worker/tests/test_provider_context.py`.
- [Факт] Проверка: Python-тесты падают без правок (проверено через stash), C#-тесты зелёные (31 из 31 в DownloadLimitTests+TerrainTests); без правки они не собираются (нет нового API), поэтому «падение на старом коде» для C# проверено только так.
- [Предп.] Тесты C# лежат в `tests/` (вне `tools/**`, но нужны по критерию приёмки).
