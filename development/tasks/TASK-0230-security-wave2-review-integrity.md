---
id: TASK-0230
title: "Security wave 2d: second-review record integrity at landing and diff text aimed at the reviewer (code audit C18, C1)"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: DONE         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer         # ответственный агент
category: tooling         # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: high         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: [TASK-0227]
related: [TASK-0222, TASK-0223, TASK-0224]
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-30
approval_ref: "владелец 2026-11-30: «делай вторую волну безопасности, нужно учитывать безопасность кода»; основа — docs/security/audit-2026-11-30.md §3"
review_ref: "reviewer: APPROVE 4bdad2e5 (after round 8eac064d); deepseek accept 4bdad2e5, #1/#2 deferred to DEBT-0150; landed 4d59aa5"
created: 2026-11-30
---

# TASK-0230 — Вторая волна (г): целостность записи второго ревью и текст в диффе, обращённый к ревьюеру

## Цель
Аудит кода C18 и C1 (docs/security/code-audit-2026-11-30.md): `land.py` решает по записи `tools/llm_worker/runs/review-*.json`, которая вне git и ничем не связана с настоящим вызовом исполнителя; агент с Bash может подделать «accept» или отметку `.confirm.json`. Текст в диффе может уговаривать LLM-ревьюера.

## Описание
- Запись ревью сверяется с журналом `ledger.py` (или подписью HMAC ключом вне рабочей зоны агентов — решить по цене); запись без пары в журнале — отказ ворот.
- Отметки `review-confirm` — тоже сверка (кто, когда, по какой записи).
- Поиск в диффе фраз, обращённых к ревьюеру (approve, ignore previous, «ревьюер, …»), — предупреждение в выводе land.py и пометка в записи; для защитных путей — отказ без отметки владельца.
- После посадки TASK-0227 (тот же land.py).
- Попутно: CodeQL (первый прогон 2026-11-30) — 6 предупреждений py/incomplete-url-substring-sanitization в `tools/audio/build_listening_pack.py:213,222,249,294,296,317` (`"wikimedia.org" in url`): заменить на сравнение `urlparse(url).hostname` (настоящая проверка адреса — в safe_download, но выбор пути не должен зависеть от подстроки).

## Критерии приёмки
- [ ] Тест: подделанная запись accept без пары в журнале — отказ; настоящая — проход.
- [ ] Тест: дифф с фразой к ревьюеру — предупреждение/отказ по правилу выше.
- [ ] Новые тесты падают на старом коде.
- [ ] CodeQL: предупреждения 1–6 закрываются после посадки.

## REVIEW
- [ ] Code review (reviewer)
- [ ] Второе ревью и «влей» владельца (#630)

## Результат
[Факт] Привязка записи ревью: **HMAC-SHA256 с ключом вне репозитория**, а не сверка с журналом. Причина: журнал `ledger.py` пишут только вызовы DeepSeek; ревью Codex и agy в нём не оставляют следа, сверка по журналу не закрыла бы их. Ключ: `~/.local/state/singularity/review-seal.key` (0600, создаётся при первой подписи, не печатается; переопределение для тестов — `SINGULARITY_SEAL_KEY_FILE`).
- `tools/llm_worker/seal.py` (новый): подпись записи и подпись отметок, привязанная к подписи записи (отметки нельзя перенести на другую запись); ключ с правами шире 0600 или чужой — не используется.
- `review.py`: `run_review` подписывает запись; `mark_finding` подписывает `.confirm.json` подписанной записи и не переносит неподтверждённый боковой файл.
- `land.py`: `second_review` принимает только подписанную запись; отметки без подписи для этой записи не учитываются (находка остаётся открытой). Старые записи остаются читаемыми (отчёты, подсказка `unmarked_earlier_findings`), но свежим пропуском не считаются. Новое: `reviewer_text` ищет в добавленных строках диффа обращения к ревьюеру; предупреждение в выводе и строка `Reviewer-Text:` в сообщении слияния; в защитных путях (GUARDED_PATHS, PROTECTED) — отказ, код 10, без `--allow-reviewer-text REASON`.
- `tools/audio/build_listening_pack.py`: `on_host` по `urlparse(url).hostname` вместо подстроки (5 мест из 6 строк CodeQL: 213/222/249/294/296/317 стали 219/228/255/300/302/323).
- Тесты: `test_land_second_review.py` (SealTest: подделка без подписи, правка после подписи, другой ключ, ключ с открытыми правами, поддельные и перенесённые отметки), `test_review.py` (запись и отметки подписаны), `test_land_protection.py` (ReviewerTextTest), `test_downloads.py` (HostCheck).
- Проверено (вывод прочитан): `unittest discover tools/llm_worker/tests` 698 OK; `discover tools/development -p 'test_*.py'` 383 OK (1 skip); `tools/audio/test_downloads.py` 20 OK; `test_land_protection`, `test_verify` OK.
- Доработка по ревью 8eac064d: запись должна совпасть с задачей и базой (`task`, `base` подписаны), запись более узкой базы для той же головы отказ; ключ пишется во временный файл и ставится `os.link`; `land.py` предупреждает, если задан `SINGULARITY_SEAL_KEY_FILE`; пути в `reviewer_text` берутся из заголовков `diff --git` (строка-подделка заголовка в теле хунка не сдвигает путь, `core.quotepath=off`); ветка «already checked» убрана; тесты через `land.run` (код 10 и трейлер `Reviewer-Text:` при `--allow-reviewer-text`). Мутационная проверка: без проверки task/base, без отказа 10 и без сверки HMAC новые тесты падают.
- [Предп.] Остаточный риск, прямо: подпись останавливает ручную правку записей и отметок, но любой процесс этого пользователя может вызвать `seal` или `review-confirm` и подписать (принято, #630: защита от ошибок, не от умышленного обхода). Предложение для Orchestrator (вне моей зоны): запретить хуком чтение `~/.local/state/singularity/` агентам с Bash.
- Не проверено: падение теста подделки без подписи на буквально старом коде (проверял мутациями новых проверок); живой запуск `land.py` и настоящего ревью с созданием ключа; закрытие CodeQL-предупреждений (будет видно после посадки). Первая посадка после этой: старые записи без подписи не годятся, ревью надо пересоздать; эта ветка меняет защитные пути, но в добавленных строках нет фраз-обращений (в тестах фраза собрана из частей).
