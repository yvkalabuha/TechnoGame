---
id: TASK-0221
title: "Debt sweep hooks: DEBT-0124, 0125, 0127, 0128, 0142"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: APPROVED         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer         # ответственный агент
category: tooling        # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: medium         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: []
approved_by: orchestrator       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-29
approval_ref: "владелец 2026-11-29: «продолжай с долгами хуков»"
created: 2026-11-29
---

# TASK-0221 — Debt sweep hooks: DEBT-0124, 0125, 0127, 0128, 0142

## Цель
Закрыть мелкие долги хуков `.claude/hooks` и связанных инструментов (разбор долгов 2026-11-29, O-116).

## Описание
Полные тексты — строки долгов в `development/TECH_DEBT.md`.
- DEBT-0124: guard_bash --deny-db — опции watch со значением (`watch -n 5 psql`, `-q` и прочие) не скрывают вызов; строка `watch 'psql -c 1'` разбирается как команда; в docstring — `\c` внутри psql. client_permit.py: разрешение, выданное при упавшем Redis, не отклоняется после его подъёма; int() в permit_set не укорачивает срок.
- DEBT-0125: #3 проверка «Факты:» в guard_dispatch не принимает «нет связанных» без признака запуска kb_check related; #4 внутренняя ошибка ворот фактов (плохой regex зонда) даёт понятную ошибку этого факта, а не остановку всех посадок без причины. #2 (facts-ok из любого коммита ветки) — только из -m посадки, если это просто.
- DEBT-0127: #2 kb_guard pick_unseen не зависит от точного начала строки; #3 пустая строка в архиве долгов не рвёт таблицу; #4 session_context считает активные задачи по строкам задач, а не по непустым строкам.
- DEBT-0128 #2: таймаут llm_limits в session_context с запасом (запрос 1,5 с).
- DEBT-0142: `git -C DIR` — относительные пути проверяются от DIR (готовая правка в патче, см. задание); проверка (verify, шаг hooks или kb_structure): в отслеживаемом дереве нет символических ссылок (git mode 120000).
- DEBT-0122 не входит (связан с TASK-0201).
Пункт больше ~1 ч — не делать, описать в «Результат».

## Критерии приёмки
- [ ] Каждый закрытый пункт — тест, падающий без правки (проверено).
- [ ] `python3 -m unittest` по tools/development/test_hooks.py и затронутым тестам зелёный.
- [ ] В «Результат» — что закрыто полностью, частично, что осталось.

## Связанные документы
development/TECH_DEBT.md; #601 (правки хуков показываются владельцу до посадки); #592; TASK-0220.

## REVIEW
- [ ] Code review (reviewer) — находки high закрыты

## Результат
Ветка агента developer, 2026-11-29. Каждый пункт — тест в `tools/development/test_hooks.py`; все новые тесты сначала запущены без правок и падали (11 падений), после правок зелёные; для kblog, git -C, session_context и permit_set дополнительно проверено откатом одного файла к HEAD.

- **DEBT-0142 — закрыт.** `git -C DIR`: правка из патча (chdir в DIR), тест дополнен случаем, который без правки проходил (cwd=tools, `git -C ROOT diff -- ../x` → 2). Проверка ссылок: тест `test_tracked_tree_has_no_symlinks` (шаг hooks в verify): `git ls-files -s` без режима 120000 во временном репозитории со ссылкой и в реальном дереве.
- **DEBT-0124 — закрыт по пунктам задачи.** guard_bash --deny-db: у watch опции `-q/--equexit` со значением; аргументы watch разбираются как одна командная строка (`watch 'psql -c 1'`); неизвестная опция со значением (`watch -Z 5 psql`) — отказ (fail closed); `watch git status` проходит. В docstring — `\c` внутри psql не ловится. client_permit: grant при упавшем Redis пишет метку `client-launch-ok.nokey` с тем же сроком; после подъёма Redis live() восстанавливает ключ и не отклоняет разрешение; файл без ключа и без совпадающей метки по-прежнему отклоняется; revoke удаляет метку. permit_set округляет срок вверх (math.ceil). Не сделано (вне задачи): kbtest_ через окружение хука.
- **DEBT-0125 — #3 и #4 закрыты, #2 закрыт.** #3: «Факты: нет связанных» принимается только рядом со следом поиска (команда `kb_check related <тема>`, строка «nothing related found in FACTS.yaml», заголовок `kb_db.py pack`); текст отказа подсказывает новый вид строки. Это по-прежнему самоаттестация — поиск лишь стал проще обхода. #4: плохой regex зонда — `ProbeError` с id факта: в `kb_check check` это ошибка этого факта (раньше падение), в посадке — «facts gate failed internally: ProbeError: fact '<id>' ...» (тест test_land_lock остаётся зелёным; посадки по-прежнему стоят, пока зонд не исправлен, но с причиной). #2: `facts-ok` берётся только из -m посадки, не из коммитов ветки (land.py, kb_check, decision-facts — тексты обновлены).
- **DEBT-0127 #2–#4 — закрыты.** kb_guard pick_unseen находит FACT/DECISION в любом месте строки (формат ключей прежний); kblog при записи архива срезает пустые строки после строки таблицы, пустая строка в `development/archive/TECH_DEBT-closed.md` удалена; session_context считает только строки задач (`_нет активных задач_` → 0).
- **DEBT-0128 #2 — закрыт.** Таймаут llm_limits в session_context — константа 3,0 с; тест: не меньше TIMEOUT_S + 1 с.

Проверка: `nice python3 tools/development/test_hooks.py` — 123 OK; `python3 -m unittest` test_kb_structure, test_kb_db, test_release, tools/llm_worker/tests/test_land_lock — 117 OK.
Не проверено: watch процедуры procps 4 на машине (стоит 3.3.17, `-q` взят из документации procps-ng 4); live() с настоящим Redis (тесты на FakeRedis); полный verify.py.
