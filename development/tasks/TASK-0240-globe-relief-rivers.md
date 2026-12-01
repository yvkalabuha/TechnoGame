---
id: TASK-0240
title: "Globe relief and rivers: draw baked terrain (mountains, swamps, forests) and Natural Earth rivers on the globe in the paper style - Gemini design, then client (#528, #642)"
tags: [task, platform, active]   # kind, area (edit), state (draft → active → done); development/TAGS.yaml
status: IN_PROGRESS         # PROPOSED | APPROVED | IN_PROGRESS | REVIEW | DONE | BLOCKED | REJECTED | DEFERRED
level: light             # light | gate | gate+research
milestone: MS-M0
agent: developer         # ответственный агент
category: client         # core | lab | client | data | tooling | docs | design (lab -> agent simulation-engineer)
priority: high         # high | medium | low
needs_owner: false       # true = ждёт решения владельца
depends_on: []
related: [TASK-0168, TASK-0163, TASK-0167]
shots:
  - {branch: worktree-agent-ac66ee3f7ebf1cca0, only: "map1945_*", flags: "--map-frames"}
approved_by: owner       # owner | orchestrator (orchestrator — только level: light)
approved_at: 2026-11-30
approval_ref: "владелец 2026-11-30 #642 (AskUserQuestion): «сейчас, отдельной задачей»"
created: 2026-11-30
---

# TASK-0240 — Рельеф и реки на глобусе

## Цель
Владелец 2026-11-30: на карте мира нет рек и рельефа. Данные готовы (TASK-0168: `mods/core/map/terrain.yaml` — класс и доли местности по провинции; `mods/core/map/rivers.yaml` — реки Natural Earth атрибутом границ; растры в `~/.cache/singularity/map`), отрисовки в клиенте нет (#528: «на карте и в механиках»).

## Описание
1. Дизайн (Gemini через agy, ведущий по UI #578): как показать в бумажном стиле карты горы/рельеф (штриховка, отмывка), болота, леса и крупные реки, чтобы не спорить с цветами стран (TASK-0167), подписями (TASK-0163), колониями/оккупацией (штриховки). Варианты по масштабу (весь мир → регион), серые кадры, дальтонизм. Ревью ui-art-director по §12. Документ: `docs/ui/specs/globe-relief-rivers.md`.
2. Клиент (developer) — после вливания ветки карты технологий (общие файлы глобуса): отрисовка по спецификации, производительность (FPS на 1920x1080), переключатель слоя, если спецификация его требует.
3. Кадры одной пачкой (map1945_*), вердикт Gemini, ревью арт-директора, показ владельцу.

**Выбор владельца (#646, #649):** объёмный рельеф по эскизу shots-out/sketches/TASK-0240/variant1_low_soft_relief_1796128810391.jpg (низкий объём, мягкие тени, свет с северо-запада). Обязательные правки из docs/ui/reviews/task-0240-sketch-review.md (реки ≥3:1, без подписей, смещение у границ; рельеф приглушён у подписей; синее море; упрощение на масштабе мира; леса и болота только на больших площадях; серые кадры).

## Критерии приёмки
- [ ] Спецификация принята ui-art-director (§12).
- [ ] Реки и рельеф видны на кадрах 1920x1080 100 %, подписи и цвета стран читаются (серые кадры тоже).
- [ ] FPS не хуже текущего более чем на 10 %.

## REVIEW
- [ ] reviewer; ui-art-director PASS

## Результат
