---
id: TASK-0235
title: "Security debts: Python verify steps in the sandbox, platform tool tests in verify, land.py review tails (DEBT-0148, 0149, 0150, 0143 #3)"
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
review_ref: "reviewer: APPROVE 008899b1 (after round c77e1ff5); deepseek #1 rejected false (clean_env whitelist); landed 638650c"
created: 2026-11-30
---

# TASK-0235 — Security debts: Python verify steps in the sandbox, platform tool tests in verify, land.py review tails (DEBT-0148, 0149, 0150, 0143 #3)

## Цель
Закрыть DEBT-0148, DEBT-0149, DEBT-0150 и DEBT-0143 #3 (development/TECH_DEBT.md).

## Описание
- DEBT-0148: шаги verify на Python (geo, registry, hooks, errors, kb_db, land_guards, py_security, verify_unit, kb_structure, analysis, llm_worker, mcp_server, map-*) при `--sandbox-test` идут в Sandbox (без сети, пустой HOME; нужные кэши — карты `SINGULARITY_MAP_CACHE`, uv — только для чтения; Redis/PostgreSQL — шаги, которым они нужны, должны пропускаться как сейчас без них, а не падать). Если шагу нужна сеть или служба — объяснить и оставить вне песочницы списком в «Результат».
- DEBT-0149: шаг `platform` = `python -m unittest discover -s tools/development -p 'test_*.py'` (как в CI); дубли с шагом hooks убрать, если они есть.
- DEBT-0150: reviewer_text — имена файлов из `git diff --name-only -z`; имя в кавычках считать защищённым; тест предупреждения SINGULARITY_SEAL_KEY_FILE; newer_explicit_refusal сверяет base; блок `__main__` в test_land_protection.py — в конец файла.
- DEBT-0143 #3: SINGULARITY_SANDBOX_ROOT не наследуется шагами verify; verify_unit проверяет sandbox из дерева.

## Критерии приёмки
- [ ] Тесты на каждое; новые падают на старом коде.
- [ ] Полный `verify.py --sandbox-test` зелёный; замер времени до/после.

## REVIEW
- [ ] reviewer; второе ревью; «влей» владельца (меняет проверку вливаний)

## Результат

**Сделано** (ветка worktree-agent-a44dacabd7f78deb1; все изменения в `tools/development/`):
- DEBT-0148: `verify.py --sandbox-test` гонит в Sandbox все шаги, кроме записанных в `UNSANDBOXED` (запрет по умолчанию; запись требует причину). Сейчас там одна запись, `mcp_server`; остальные (registry, platform, py_security, geo, analysis, llm_worker, map-*, dotnet-шаги) идут в песочнице. Без сети, пустой HOME; только для чтения: кэш карты (`SINGULARITY_MAP_CACHE`), gitleaks, каталоги git рабочего дерева (`git_dirs()`), интерпретатор под HOME. Сеть только у `restore` и нового `restore_map`; эти два шага не получают монтирований кэша карты, gitleaks и каталогов git (ревью 2) (пакеты MapBuilder, нужны geo и map-*; идёт до geo). Без сети NuGet-аудит выключен (`NuGetAudit=false`, иначе NU1900 как ошибка).
- DEBT-0149: шаг `platform` = `python -m unittest discover -s tools/development -p 'test_*.py'`. Он заменил шаги hooks, errors, kb_db, land_guards, verify_unit, kb_structure (те же файлы, запускались дважды). `--only hooks` и т. п. больше не существуют.
- DEBT-0150: reviewer_text берёт имена из `git diff --name-only -z` (n-й заголовок патча = n-е имя; расхождение — RuntimeError, посадка не проходит); имя в кавычках git больше не искажается, защита путей срабатывает; патч делится по \n, а не splitlines (форм-фид в добавленной строке не прячет фразу). `newer_explicit_refusal` сверяет task и base, как `record()`. Тест предупреждения SINGULARITY_SEAL_KEY_FILE. Блок `__main__` в test_land_protection.py — в конце.
- DEBT-0143 #3: `run()` снимает SINGULARITY_SANDBOX_ROOT из env шагов (make_sandbox читает его из os.environ), поэтому verify_unit проверяет sandbox дерева.

**Вне песочницы (список):** `mcp_server` — uv берёт блокировку в своём кэше (11 ГБ, копировать нельзя; bwrap 0.6.1 без overlay), запись в кэш из песочницы дала бы ветке способ отравить кэш хоста. Остаток DEBT-0148: этот шаг по-прежнему исполняет код дерева на хосте; нужно решение (новый bwrap с overlay или отдельный кэш uv для verify).
**Потеря покрытия, осознанная:** 21 тест с PostgreSQL («PostgreSQL is not available») теперь автоматически не идёт нигде: в песочнице нет сети, CI тоже пропускает их без PostgreSQL. Раньше шаги kb_db/kb_structure запускали их на хосте с PostgreSQL. Нужен долг (Orchestrator). По заданию они пропускаются, а не падают.
**Замер** (`verify.py --sandbox-test --full --map`, чистое дерево после `git clean -xfd`, nice; шум из-за параллельных запусков): до — сумма шагов 1163 с (geo 86, hooks+errors+kb_db+land_guards+verify_unit+kb_structure 96, test 393); после — 1222 с (geo 158 при параллельной нагрузке, platform 110, test 278). Разница в пределах шума.
**Тесты:** test_land_protection 42 (+8), test_verify 26 (+9). Новые падают на старом коде (проверено подменой land.py и verify.py на HEAD): 5 из 8 в land (тест предупреждения SEAL_KEY_FILE старый код проходит: это покрытие, не исправление) и 10 в verify. Полный `verify.py --sandbox-test --full --map` зелёный (все 15 шагов OK, вывод прочитан).
**Не проверено:** посадка через land.py (verify main берёт свой verify.py, новый вступит в силу после слияния); окружение CI (GitHub) для шага platform; запуск на хосте без gitleaks и без `~/.cache/singularity/map` (geo в песочнице без кэша упадёт с подсказкой ensure_geo); тесты с PostgreSQL в песочнице.

**Правки по ревью (раунд 2):** (1) reviewer_text читает вывод git как байты, делит по LF, декодирует surrogateescape: одиночный CR в добавленной строке не прячет фразу; (2) шаги с сетью не получают git_dirs, кэш карты и gitleaks; (3) неизвестное имя в `--only` — ошибка (код 2, `KNOWN_STEPS`); (4) расхождение патча и списка имён в land.py — код выхода 11 с сообщением (описан в docstring); (5) эти формулировки.
