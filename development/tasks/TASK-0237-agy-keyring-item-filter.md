---
id: TASK-0237
title: "Security debt: agy sandbox reaches only its own keyring item through a method and path filtered D-Bus proxy (DEBT-0145)"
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
approval_ref: "владелец 2026-11-30: «продолжай с долгами безопасности»; проба #638"
review_ref: "reviewer: APPROVE 4659992a (+orchestrator fix 7e3df695); deepseek accept 7e3df695; landed 2bcb57f"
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
Сделано (ветка worktree-agent-a4cc176f4565396db):
- `sketch.py`: `--talk=org.freedesktop.secrets` заменён на `secrets_rules()`: `--see` и шесть `--call` (Properties.Get, Service.OpenSession, Service.Unlock на корне; Collection.SearchItems на коллекции login; Session.Close на session/*; Item.GetSecret только на пути элемента agy). Путь элемента ищет `find_agy_items()` через `busctl SearchItems` по атрибутам (service=gemini, username=antigravity), читаются только пути, не значения. Элемент не найден: правила GetSecret нет вовсе, agy просит вход (отказ закрытый, не широкий).
- Проба 2026-11-30 (заголовки, значения не читались): agy models делает 10 вызовов: Hello, AddMatch/GetNameOwner (служебные), Properties.Get, Unlock, SearchItems(login), OpenSession, Unlock, Item.GetSecret(login/9), Session.Close. С узким фильтром agy models отработал (rc 0, список моделей), все вызовы получили ответы.
- Отрицательная проба через прокси (gdbus, фиктивный аргумент сессии, значения не могли вернуться): GetSecret на чужие элементы login/7, login/1 и на несуществующий login/99999, а также Service.GetSecrets для чужого элемента: AccessDenied от прокси; на элементе agy вызов дошёл до службы (InvalidArgs из-за фиктивного аргумента); OpenSession разрешён. Тестовый элемент не создавался: secret-tool не установлен, вместо него чужие существующие пути с фиктивной сессией.
- Тесты: test_agy_review (обновлён тест прокси, 2 новых: правила и поиск пути). Без правки sketch.py три теста падают (проверено через временный откат файла). test_agy_review, test_visual_agy, test_sketch: 134 OK.
Файлы: tools/llm_worker/sketch.py, tools/llm_worker/tests/test_agy_review.py, это описание.
Не проверено: состояние «хранилище заблокировано» (Prompt не разрешён: при блокировке agy потеряет вход, а не откроет окно); Unlock принимает объекты в теле, прокси его не видит (только разблокировка, не чтение); вызов agy с реальным запросом модели не делался (расход квоты); полный verify см. отчёт.
Дополнение Orchestrator: остаточный риск (ревью) — SearchItems на коллекции login отдаёт песочнице пути (не значения и не метки) элементов; Unlock без Prompt; при заблокированном хранилище agy теряет вход (отказ закрытый). Вместо тестового элемента через secret-tool (не установлен) отрицательная проверка сделана на существующих чужих путях с фиктивной сессией — принято.
