---
id: TASK-0225
title: "Model router by task kind and model strengths: capability profiles from measured review history"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: IN_PROGRESS         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: gate             # light | gate | gate+research
milestone: MS-M0
agent: systems-architect         # ответственный агент
category: tooling        # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: medium         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: []
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-29
approval_ref: "владелец 2026-11-30: «нужно чтобы наш роутер моделей учитывал особенности моделей, их сильные и слабые стороны»"
created: 2026-11-29
---

# TASK-0225 — Роутер моделей: учёт сильных и слабых сторон моделей

## Цель
Запрос владельца 2026-11-30: роутер (`tools/development/route.py`, `route_profiles.yaml`, TASK-0216, #623–#627) выбирает исполнителя не только по приоритету и лимитам, но и по особенностям моделей — что каждая делает хорошо и плохо.

## Описание
Этап 1 — документ `docs/architecture/notes/router-model-strengths-2026-11-30.md` (без кода):
- Замер по истории: `tools/llm_worker/runs/*.json` (+ `.confirm.json` с отклонёнными находками), ledger `/home/user/.local/share/singularity-llm/ledger.jsonl` (стоимость), `codex_attempts.jsonl`. По каждому исполнителю (deepseek, deepseek-flash/v4-pro, codex, agy-sonnet, agy-gemini, gemini-flash) и виду работы (review по областям: hooks/безопасность, tools, Core/Session C#, данные mods, документы/gate, visual/UI, research, sketch): число прогонов, находок по важности, доля отклонённых (ложных), находки, подтверждённые другим исполнителем, стоимость, время, отказы (limit, failed, input too large).
- Наблюдения этой сессии: DeepSeek в TASK-0220 находил каждый круг новый обход (настойчив в безопасности, но дорог по кругам), Codex читает файлы сам (/work) и проверяет поведение, agy-sonnet — та же семья, что автор; Gemini — UI (#578).
- Как devLLMex учитывает силу моделей (/var/www/devLLMex: rp route, профили, ADR-yk-0008/0009) — что взять.
- Предложение: профили возможностей в `route_profiles.yaml` (сильные области, слабые, предел входа, цена, независимость от автора), выбор цепочки по виду работы и области диффа (например хуки/безопасность — Codex первым; большой дифф данных — DeepSeek; UI — Gemini), обновление профилей по замерам (раз в неделю), запись причины выбора в запись ревью. Цена, риски, пилот.
Ограничение: решения #623–#628 о порядке DeepSeek → Codex → Sonnet → Gemini остаются для вида review-diff по умолчанию; изменение порядка по областям — вопрос владельцу.

## Критерии приёмки
- [ ] Таблица замеров по исполнителям и видам работы с числами и источником.
- [ ] Предложение профилей, правило выбора, пилот, вопросы владельцу.
- [ ] Ворота: critic + advocate + DeepSeek third.

## REVIEW
- [ ] critic, advocate, DeepSeek third

## Результат
