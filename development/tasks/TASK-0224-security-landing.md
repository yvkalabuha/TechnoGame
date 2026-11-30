---
id: TASK-0224
title: "Security wave 1b: land.py second review for protection paths, zone_check and verify.py from main, sandboxed dotnet test"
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
approval_ref: "DECISIONS_LOG #630, #632"
review_ref: "reviewer: APPROVE 121dd632 (+second-review fixes 77597c89); deepseek accept 77597c89 (2 medium, 1 low; DEBT-0143); landed cb2e133"
created: 2026-11-29
---

# TASK-0224 — Security wave 1b: land.py second review for protection paths, zone_check and verify.py from main, sandboxed dotnet test

## Цель
Изменения защит не вливаются без внешнего ревью; ветка не может подменить свою проверку; тесты C# при вливании идут в изоляции.

## Описание
- `tools/development/land.py` `needs_second_review`: плюс пути `.claude/**`, `.githooks/**`, `.github/**`, `CLAUDE.md` (не весь R3: `development/**` не включать).
- `land.py`: `zone_check` по агенту задачи (поле agent:) с `--base merge-base`; отказ при записи вне зоны (Orchestrator-ветки orch/* — по списку разрешённых путей задачи или без проверки, решить и описать).
- `land.py`: `verify.py` и его список шагов берутся из main (копия во временную папку), а не из ветки.
- Шаг `test` (dotnet test) при посадке — через `tools/llm_worker/sandbox.py` (bwrap) без сети, домашняя папка закрыта, `~/.nuget/packages` и `~/.dotnet` только для чтения; замер времени до/после в «Результат». Если restore требует сети — restore до песочницы, тесты с `--no-restore`.
Источник: docs/architecture/notes/security-system-2026-11-29.md (раздел «Ворота 2026-11-30»).

## Критерии приёмки
- [ ] Ветка, меняющая .claude/hooks, без второго ревью не садится (тест).
- [ ] Ветка с правкой verify.py проверяется verify.py из main (тест).
- [ ] dotnet test в песочнице: сеть и $HOME недоступны (проба в тесте), полный verify зелёный.
- [ ] Каждая правка — тест, падающий без неё (проверено); обычная работа агентов не ломается.

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты

## Результат
Ветка worktree-agent-a15a3dddcdcbd802b. Сделано:
- `land.py needs_second_review`: плюс `.claude/`, `.githooks/`, `.github/`, `CLAUDE.md` (`development/**` не включён).
- `land.py zone_gate` (код возврата 8): файлы диффа проверяются по зоне агента из поля `agent:` файла задачи **на main**; `zone_check.outside_zone(agents, files, root)` и `.claude/agents/*.md` читаются тоже из main (ветка не расширит свою зону). Решение: ветки `orch/*`, задачи агента orchestrator и посадка без `--task` не проверяются (у Оркестратора нет зоны; защитные пути всё равно требуют второго ревью); неизвестная задача или нечитаемая зона — отказ.
- `land.py verify_command`: `verify.py` берётся из main (`git show base:...`), запускается лаунчером с `__file__` дерева слияния; список шагов — из main. Флаг `--sandbox-test` передаётся, только если verify.py на main его знает (первая посадка этой ветки идёт со старым verify). Шаги, которые verify запускает из дерева (тесты hooks и т.д.), остаются из ветки.
- `verify.py --sandbox-test`: шаг `test` идёт через `tools/llm_worker/sandbox.py` (bwrap, без сети, пустой $HOME, ~/.dotnet и ~/.nuget/packages только чтение, дерево записываемо); без bwrap шаг падает, обратного перехода на запуск без песочницы нет. Restore не нужен: шаг идёт после build с `--no-build`. Новые шаги verify: `land_guards`, `verify_unit`.
- Замер `dotnet test` (то же дерево, после build, нагрузка 16–21 на 16 ядер): без песочницы 287.7 с, в песочнице 285.7 с — разницы нет.
- Тесты: `tools/development/test_land_protection.py` (защитные пути, зона, verify из main, run() отказывает по `.claude/hooks` без ревью с кодом 6), `test_verify.py` (песочница только на шаге test, без bwrap — отказ; пробы изнутри: сеть недоступна, $HOME пуст кроме .dotnet/.nuget, кэш пакетов только чтение). Откат land.py/verify.py/zone_check.py на HEAD~1: 2 FAIL + 11 ERROR (проверено); со правкой 40 тестов OK (вместе с test_land_second_review, test_land_lock).
- Ревью-правки (решение Оркестратора о write_paths): `write_paths: [glob, ...]` в шапке задачи (читается с main) расширяет зону агента для этой задачи (`zone_check.outside_zone(..., extra_allow)`); registry.py лишних полей не отвергает, правок не нужно. Посадка не-`orch/*` ветки без `--task` с файлами вне docs/ и development/ отказывается (код 8). Копия verify.py лежит в временной папке, которую land.py удаляет в finally. Тесты: задача developer + write_paths [.claude/hooks/**] проходит zone gate (дальше второе ревью), без write_paths — код 8.
- Полный `verify.py --sandbox-test` в worktree (nice), итог: geo 0.1 s, registry 1.2, hooks 52.5, errors 4.0, kb_db 24.8, land_guards 1.9, verify_unit 0.5, kb_structure 27.5, build 22.5, test 337.0 (в песочнице; SINGULARITY_MAP_CACHE не нужен), selftest 183.3; "verify: OK". Счётчики тестов dotnet verify не печатает (-v q).
- Не проверено: полный `verify.py` через настоящую посадку; `land.py` на живой ветке с `--task`; шаги `--full`/`--map` в песочнице не затрагивались; `.github/**` входит в зону developer — ловится только вторым ревью. TECH_DEBT/DECISIONS_LOG не менялись.
