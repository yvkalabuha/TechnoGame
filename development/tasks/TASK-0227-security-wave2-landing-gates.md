---
id: TASK-0227
title: "Security wave 2a: landing gates read from the base commit, dirty main refused, build and selftest in the sandbox"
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
review_ref: "reviewer: APPROVE b745d1dc; deepseek changes_requested b745d1dc, finding #1 deferred to DEBT-0148; landed a91f031"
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

**Сделано** [Факт: код и тесты ниже]
- S1 (N2): `land.py` создаёт чистый worktree коммита `base` до ворот и читает из него файл задачи (`agent:`, `write_paths`), `zone_check.py`, `tools.llm_worker.risk`, `kb_check.py`; рабочая копия main для ворот не читается. Новая функция `dirty_guarded`: `git status --porcelain -uall` по `.claude/ .githooks/ tools/development/ tools/llm_worker/ development/tasks/` (неотслеживаемые файлы тоже), при изменениях отказ с **кодом 9** до любых ворот (описан в docstring `land.py`). Ключ `kb_check landing` из worktree и из корня дал одинаковый вывод.
- S7 (N5, N6): `CODE_PATHS` дополнен `.claude/`, `.githooks/` (сдвиг main там во время verify даёт код 4 «запустите снова»). `zone_gate` больше не принимает имя ветки: пропуск только для задачи agent: orchestrator; `orch/*` без `--task` и с правками вне docs/development получает 8, с задачей developer проверяется зона этого агента.
- S2 (N1): `verify.py --sandbox-test` гонит `restore`, `build`, `test`, `selftest` через `Sandbox` (без сети, пустой HOME, NuGet только чтение). `restore` — отдельный шаг, единственный с сетью (`network=True`, тоже в bwrap, а не на хосте: MSBuild-цели ветки исполняются и при restore); `build` идёт с `--no-restore`; `--only build` добавляет restore. Без bwrap шаг падает, обратного пути без песочницы нет. Selftest без сети проходит.

**Правки после ревью 3dd8e457**
- HIGH (кэш NuGet): `restore` больше не пишет в `~/.nuget/packages`. Хостовый кэш во всех шагах только для чтения и служит fallback-папкой (`NUGET_FALLBACK_PACKAGES`); новые пакеты попадают в свежую папку на один прогон verify (`NUGET_PACKAGES`, `tempfile.mkdtemp`): записываемая только для restore, для build/test/selftest read-only, удаляется в `finally` `main()`. Реализация — `PackageSandbox` в `verify.make_sandbox` (tools/llm_worker/sandbox.py не менялся). Цена: пакет, которого нет в хостовом кэше, скачивается при каждой посадке; кэш пополняет только обычный restore владельца.
- Остаточный риск restore [Факт: сеть в песочнице не фильтруется, `--unshare-net` снят]: код ветки во время restore достигает сети хоста, в том числе сервисов на localhost, и может отправить наружу то, что видит в песочнице (дерево ветки; HOME пуст, секретов нет). Для RISKS.
- MED (second_review): запуск из tmp невозможен без изменения llm_worker: `config.RUNS_DIR/REPO_ROOT` берутся от расположения пакета, переключателя нет, записи и состояние провайдеров лежат в основной копии. Сужены docstring модуля и `second_review`: раннер идёт из main; его код защищён проверкой «грязных» путей (код 9) по `tools/llm_worker/` и `tools/development/`, игнорируемые локальные файлы там не покрыты.
- LOW: тест `test_ignored_state_files_in_guarded_paths_do_not_stop_a_landing` (.gitignore, файлы в `.claude/.state/` и `tools/llm_worker/runs/`: код 9 не выдаётся). Это охранный тест: на коде до 3dd8e457 (проверки не было) он проходит; падает на варианте проверки с `--ignored` (проверено).
- Тест `test_host_cache_stays_read_only_during_restore` падает, если restore снова монтирует хостовый кэш записываемым (проверено подменой: падение). Эта проверка записала пустой `.sandbox-probe` в хостовый кэш; файл удалён, при ревью учесть.
- Проверка: test_land_protection (27) и test_verify (17) OK; `verify.py --sandbox-test`: restore 4,8 с, build 32,3 с, test 277,6 с, selftest 65,4 с OK (шаг verify_unit упал из-за этого пробного файла, после удаления прошёл отдельно); один целиком зелёный прогон после правки не получен, нагрузка машины высокая.

**Замеры verify** (шаги dotnet, нагрузка машины 13–30, один прогон, шум большой): build без песочницы 16.2 с, selftest 72.7 с; в песочнице restore 3.5 + build 39.6 = 43 с (+27 с, вероятно из-за `UseSharedCompilation=false` и отключённых build-серверов в `ENV_SET`), selftest 66.3 с. До изменения (только test в песочнице): build 19.9, test 277.6, selftest 76.7. Полный `verify.py`: hooks 126 с, test 376 с, selftest 79.5 с.

**Файлы**: tools/development/land.py, verify.py, test_land_protection.py, test_verify.py, эта запись. README в tools/development нет; код 9 описан в docstring, навык `.claude/skills/land/SKILL.md` (вне моей зоны) стоит дополнить строкой про код 9.

**Проверка**
- `python3 -m unittest tools/development/test_land_protection.py tools/development/test_verify.py`: 41 тест, OK (в т.ч. `SelftestInSandbox`, реальный Lab selftest в bwrap).
- Новые тесты на старом коде (land.py, verify.py из c111b33a при новых тестах): 16 падений/ошибок, из них 6 поведенческих (грязная копия, ворота из коммита, main сдвинулся в .claude/, orch/* ветка, restore/--no-restore, --only build). Проверено.
- Полный `python3 tools/development/verify.py` на ветке: OK (geo, registry, hooks, errors, kb_db, land_guards, verify_unit, kb_structure, build, test, selftest).
- Один промежуточный прогон `--sandbox-test` при нагрузке 20–30: упал `ViewSubscriptionTests.SnapshotBytes_GrowWithTheSubscribedActorsOnly` (замер аллокаций, чувствителен к нагрузке); отдельно в той же песочнице и в полном verify проходит. Код Session не менялся.

**Не проверено**
- Реальная посадка через `land.py` с настоящим main: только тесты на временном репозитории и ручной сравнительный запуск kb_check.
- Шаги `--map` (`map-tests`, `map-determinism`) по-прежнему идут вне песочницы (нужен кэш карты вне HOME) — вне этой задачи, предложение отдельной задачей.
- Грязный main при ежедневной работе: оркестратору придётся коммитить файлы задач перед посадкой (отказ 9 по `development/tasks/`).
- Второе ревью (#630) и просмотр владельца не проводились.
