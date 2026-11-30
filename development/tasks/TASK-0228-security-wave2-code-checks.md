---
id: TASK-0228
title: "Security wave 2b: code security checks in verify and CI (analyzers, vulnerable packages, Python patterns, CodeQL, pinned actions, Dependabot, leak scanner from main)"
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
review_ref: "reviewer: APPROVE a0d4874b; deepseek changes_requested a0d4874b, #1 false (CodeQL build-mode none supports C#), #2 accepted-risk; landed 61d2c0a"
created: 2026-11-30
---

# TASK-0228 — Вторая волна безопасности (б): проверки безопасности кода в verify и CI

## Цель
Владелец 2026-11-30: «нужно учитывать безопасность кода». Автоматические проверки безопасности самого кода (C# и Python) и цепочки поставок, плюс находки аудита N3 и G12 (предложения S3, S8).

## Описание
- C#: включить правила безопасности анализаторов .NET (`AnalysisModeSecurity` или эквивалент в `src/Directory.Build.props`; сейчас `TreatWarningsAsErrors`). Реальные находки: исправить, если правка мала и не меняет поведение симуляции (эталоны не должны измениться); иначе подавить точечно с обоснованием и списком в «Результат».
- C#: шаг CI `dotnet list package --vulnerable --include-transitive`, отказ при найденной уязвимости.
- Python: `tools/development/py_security_check.py` (AST, без новых зависимостей) по `tools/**`, `.githooks/**`, `.claude/hooks/**`: `subprocess` с `shell=True`, `os.system`/`os.popen`, `eval`/`exec`, `pickle`/`marshal` загрузка, `yaml.load` без SafeLoader, `tempfile.mktemp`, `verify=False`. Список исключений в файле с причиной у каждой строки. Шаг в `verify.py` (быстрый) и в CI. Тесты на фикстурах.
- CodeQL: `.github/workflows/codeql.yml` для `csharp` (build-mode none, если работает) и `python` (репозиторий публичный — бесплатно); по push в main, PR и раз в неделю.
- S8: все `uses:` в workflow — по полному SHA с комментарием тега; `.github/dependabot.yml` для `github-actions`, `nuget`, `pip`/`uv` (раз в неделю, лимит открытых PR небольшой).
- S3: в `ci.yml` `leak_scan.py` берётся из `origin/main` (по образцу шага классификатора риска для `llm/*`), а не из проверяемой ветки.
- Не трогать: `.claude/**`, `tools/development/land.py` и `verify.py` кроме добавления шага py_security_check (TASK-0227 правит verify — добавить шаг минимальной правкой, конфликт решит слияние).

## Критерии приёмки
- [ ] Сборка Release с правилами безопасности зелёная; эталонные хеши не изменились.
- [ ] `py_security_check.py`: тест ловит каждый шаблон; на текущем дереве чисто (с исключениями).
- [ ] Новые тесты падают без проверки (проверено и записано).
- [ ] YAML workflow корректен (`python3 -c "import yaml..."` или actionlint, если есть); SHA взяты через `gh api`, не выдуманы.
- [ ] `python3 tools/development/verify.py` зелёный.

## Связанные документы
docs/security/audit-2026-11-30.md (N3, G12); docs/architecture/notes/security-system-2026-11-29.md (P7); DECISIONS_LOG #630, #631.

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты
- [ ] Второе ревью (защитные пути) и «влей» владельца (#630)

## Результат
- C#: `src/Directory.Build.props` — `EnableNETAnalyzers` + `AnalysisModeSecurity=All`. Находок в src/** нет, правок кода и подавлений нет, эталоны не тронуты. Проба: временный `MD5.HashData` в Kernel даёт ошибку CA5351 (файл удалён). Правило не распространено на `tests/Directory.Build.props` (там свои настройки; вне объёма).
- `tools/development/py_security_check.py` (+ `test_py_security_check.py`, 13 тестов): shell=True, os.system/popen, eval/exec, pickle/marshal, yaml.load без SafeLoader, mktemp, verify=False. Исключения — файл `py_security_exceptions.txt` (строка + причина, устаревшее исключение — ошибка); сейчас файла нет, дерево чисто. Шаг `py_security` в `verify.py`. Под Python < 3.12 файлы с новым синтаксисом (tools/mcp_server, PEP 695) пропускаются с сообщением SKIP; в CI (3.12) проверяются.
- CI: все `uses:` по полному SHA с комментарием тега (SHA через `gh api`, теги v4/v5/v3 разрешены до коммита); шаг «Vulnerable packages» (`dotnet list package --vulnerable --include-transitive`, отказ при находках); шаг py_security_check; S3: `leak_scan.py` и `py_security_check.py` берутся из `origin/main`.
- `.github/workflows/codeql.yml` (csharp и python, build-mode none, push main, PR, еженедельно); `.github/dependabot.yml` (github-actions, nuget, uv для tools/mcp_server; раз в неделю, лимит 2-3).
- Проверка «тест падает без проверки»: обнуление ветки os.system в сканере роняет 5 тестов (проверено).
- Не проверено: работа CodeQL build-mode none для csharp и разбор YAML самим GitHub (только yaml.safe_load); шаг Vulnerable packages в CI на английском выводе (локально вывод русский, найденных уязвимостей нет); Dependabot. Первый PR: шаг py_security в CI берёт скрипт из main, где его ещё нет, поэтому упадёт до посадки (ожидаемо; после посадки в main — зелёный).
- Доработка по ревью (070cbac1 -> следующий коммит): `py_security_check.py --root` (CI передаёт `$GITHUB_WORKSPACE`), ноль найденных файлов — ошибка; файл исключений в CI берётся из main (нет в main — пустой), ветка не может внести исключение для себя; `leak_scan.py` из `$RUNNER_TEMP` определяет репозиторий через `git rev-parse --show-toplevel` от cwd шага (рабочая копия), а не от своей папки (прочитано в коде, в CI не запускалось). Сканер понимает алиасы импорта (`import os as o`, `from os import system`, `from pickle import loads`, `from yaml import load`), всегда ловит `subprocess.getoutput/getstatusoutput`, `yaml.unsafe_load/full_load`; локальная `run(..., shell=x)` без импорта из subprocess не находка. Шаг уязвимых пакетов — `--format json`, отказ при любой найденной уязвимости, при `problems` и при нечитаемом отчёте (разбор проверен на трёх образцах: чисто, уязвимость, мусор). Тесты запускаются и как `python3 -m unittest tools.development.test_py_security_check`. На старом сканере 5 из 19 тестов падают (алиасы, нулевые файлы).
- Ограничение: в PR и `llm/**` ветка может убрать из своего `ci.yml` шаг «из main» целиком; защита — классификатор риска и второе ревью для `.github/**`.
