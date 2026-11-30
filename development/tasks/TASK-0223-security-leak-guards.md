---
id: TASK-0223
title: "Security wave 1a: gitleaks pre-push, deny rules, guard_shots fail-closed, no agent-granted client permits"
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
approval_ref: "DECISIONS_LOG #631, #630"
review_ref: "reviewer: APPROVE 15764b61 (+fixes); agy-gemini accept ce302746 (1 medium test-skip, 1 low doc); landed cc6f227"
created: 2026-11-29
---

# TASK-0223 — Security wave 1a: gitleaks pre-push, deny rules, guard_shots fail-closed, no agent-granted client permits

## Цель
Секрет не уходит на GitHub с машины; агент не выдаёт себе разрешение на запуск игры; хук кадров не пропускает при ошибке.

## Описание
- `.githooks/pre-push`: gitleaks (`/home/user/.local/bin/gitleaks` 8.30.1) по диапазону отправляемых коммитов; отказ с понятным текстом; без gitleaks — отказ (fail closed). Образец: /var/www/devLLMex/tools/git/pre-push. `.githooks/pre-commit`: gitleaks по индексу и предел размера файла 5 МБ.
- `.claude/settings.json` `permissions.deny`: чтение `~/.config/**`, `~/.ssh/**`, `~/.codex/**`, `.mcp.json`; Bash `*--no-verify*`, `git commit -n*`, `*core.hooksPath*` (оба регистра), `git push --force*`/`-f`;. Пометка в комментарии рядом (или в документе): защита от ошибок, не граница. (запрет Runpod убран по решению владельца #633)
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
[Факт] Все пункты сделаны на ветке developer; тесты — `tools/development/test_leak_guards.py` (16 тестов).
- **gitleaks в хуках.** Новый `.githooks/leak_scan.py` (режимы `staged`, `pre-push REMOTE`, `range`), как `tools/llm_worker/gitleaks.py`: явный конфиг по умолчанию, `gitleaks:allow` и `.gitleaksignore` не действуют, секрет в выводе скрыт (правило, файл, строка, коммит). Без gitleaks или при его сбое — отказ. `.githooks/pre-commit`: сначала предел 5 МиБ на файл в индексе и gitleaks по индексу, потом прежние проверки. Новый `.githooks/pre-push`: сканирует только коммиты, которые добавляет отправка (`remote..local`; для новой ветки `local --not --remotes=REMOTE`); удаление ветки не сканируется. Полную историю не сканируем: в ней 3 ложных срабатывания `generic-api-key` (2026-11-30, `gitleaks git` по всему репозиторию).
- **CI.** В задаче `registry` (`.github/workflows/ci.yml`) шаг «Secret scan (gitleaks)»: gitleaks 8.30.1 с проверкой sha256, тот же `leak_scan.py range` по `before..sha` (push) или `base..head` (PR), иначе `origin/main..sha`; на расписании не запускается.
- **`permissions.deny`** в `.claude/settings.json`: `Read(~/.config/**)`, `Read(~/.ssh/**)`, `Read(~/.codex/**)`, `Read(/.mcp.json)`, `Read(**/.mcp.json)`; Bash: `*--no-verify*`, `git commit -n*`, `*core.hooksPath*`, `*core.hookspath*`, `git push*--force*`, `git push -f*`, `git push * -f[ *]`;. Синтаксис сверен с документацией Claude Code (code.claude.com/docs/en/permissions, 2026-11-30). (запрет Runpod убран по решению владельца #633)
- **Пометка:** всё это — защита от ошибок, а не граница безопасности. JSON без комментариев, поэтому пометка здесь и в докстрингах `leak_scan.py`, `guard_bash.py`. Правила deny ловят только текст команды Bash: `git -C . push -f`, `+ref`, `git commit -an` и `-n` после других опций (`git commit -m x -n`; правило на это ловило бы сообщения с «nice -n 10»), вызов из Python-скрипта ими не ловятся.
- **guard_shots.** `permit_live()`: при исключении в `client_permit` разрешение не действует (раньше `return True`), в stderr — причина.
- **Разрешение на клиент.** `guard_bash.py --deny-db` (уже стоит на каждом Bash) при `agent_id` во входе отказывает команде `client_permit.py ... grant` (в том числе внутри `bash -c`), вызову `client_permit.grant` / `permit_set` в тексте команды и записи `>`/`tee` в `client-launch-ok`. `status`, `revoke`, grep, чтение — проходят; основная сессия не проверяется. [Факт] команды `$` из REPL проходят через этот хук (проба `psql --version` из REPL субагента получила отказ #597).

**Проверка.** `nice python3 -m unittest tools/development/test_leak_guards.py` — 16 OK; `tools/development/test_hooks.py` — 123 OK; вместе с test_verify, test_kb_structure, test_release, test_errors, test_rejections, test_metrics, test_kb_db, test_locale_csv — 190 OK. Повторный `leak_scan.py range origin/main..HEAD` после коммита — чисто. Каждый тест проверен откатом: файл возвращён к HEAD (pre-push удалён) — падают соответствующие тесты (pre-commit 5, pre-push 2, guard_shots 1, guard_bash 1, settings 2, ci 1), после возврата — OK. Новый pre-commit прогнан вручную на индексе этой ветки — проходит; `leak_scan.py range origin/main..HEAD` — чисто.

**Правки по второму ревью (agy-gemini, 7d865411).** CI: отдельный шаг «Install gitleaks» кладёт gitleaks в `$GITHUB_PATH`, тесты hooks в CI не пропускаются (при `CI=true` без gitleaks — падают, проверено подменой `find_gitleaks`: 3 failures); скан на main при неизвестном `before` или пустом диапазоне — отказ, не «0 коммитов». `guard_bash`: ловит `python3 -m tools.development.client_permit grant` и вложенные кавычки в `bash -c` (откат хука — тест падает); докстринг приведён к поведению. Тест в связанном worktree проверяет код возврата. `test_leak_guards.py` — 16 OK.

**Не проверено.** Шаг CI на GitHub (красный на тестовой ветке) — без push не проверить. Что Claude Code реально отказывает по новым deny (проверено только наличие правил и их сопоставление в тесте); чтение `~/.ssh` не пробовалось. Работа хуков в песочнице без `$HOME` (bwrap): там gitleaks из `~/.local/bin` не найдётся — коммит откажет. `core.hooksPath` указывает на `/var/www/gameDev/.githooks`: новые хуки действуют после посадки в main.

**OPEN.** `tools/llm_worker/worktree.py:86` коммитит с `--no-verify` и `core.hooksPath=/dev/null` (Python, правила deny не касаются); ветки `llm/**` всё равно пройдут pre-push и CI. Deny по тексту `*--no-verify*` и `*core.hooksPath*` ловит и безобидные команды: grep этих слов, `git config --get core.hooksPath`, настройку из CLAUDE.md «once per clone», `land.py -m`/`git commit -m` с этими словами в сообщении — держать их вне сообщений. Хук guard_bash по тексту отказывает субагенту и на `grep permit_set`, и на сообщение коммита с `client_permit.py grant` (ревьюер этой ветки может это встретить). Отправка по URL или в remote без отслеживаемых веток сканирует всю историю: 3 старых ложных срабатывания её отклонят, подавления нет (то же, если такую строку добавят заново). Обход через прямую запись файла разрешения из Python-скрипта остаётся (сильный вариант — P4 «выдаёт только владелец»).
