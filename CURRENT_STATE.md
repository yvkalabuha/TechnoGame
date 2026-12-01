# CURRENT STATE

## Сводка
- **2026-12-01 (1):** безопасность: волна 2 и долги влиты (0227–0239: песочница для всех шагов verify, CodeQL и Dependabot, запечатанные записи второго ревью, фильтр связки ключей agy, MCP только по вопросу #636); CI и CodeQL зелёные, 0 замечаний. Ветка карты технологий влита как временный вид (#641, #643; 46c1429), хвосты Codex — DEBT-0156/0157. Рельеф и реки на глобусе — TASK-0240 (#642), эскизы Gemini ждут квоты картинок agy.
- **2026-11-28 (1):** владелец снял паузу продукта (#617): первым вливается пакет эталонов 0193+0199+0205, затем ветка карты технологий; кадры — после новой модели науки (#618); предел руководителя +12 % (#619); 3D G1–G6 уже готов (#620, ERR-0007).
- **2026-11-27 (1):** платформа: ветки разобраны — 15 закрыто, сохранены метками `archive/*` (24 метки, отправлены на GitHub, #615); worktree 57 → 3; #607 по размерам выполнен (все файлы в пределах). Красный CI (тест лимитов зависел от часов) исправлен — TASK-0214, CI зелёный. Решения #613–#616: пауза остаётся, кадры позже, идеи Gemini для карты — все в следующий раунд.
- **Постоянное:** пауза продукта снята (#617); режим /autopilot (#583); лимиты моделей — `python3 tools/development/llm_limits.py` (#605). Решения: журнал `docs/decisions/DECISIONS_LOG.md` (+ `docs/decisions/log/`), Orchestrator — `ORCH_DECISIONS.md`. Стек: .NET 10 в `~/.dotnet`, Godot 4.7.2 mono в `~/.local/opt/godot`, Python 3 + PyYAML, gitleaks. Внешние: второе ревью Codex → agy-sonnet → DeepSeek (#456, #605); DeepSeek — третий голос gate и сбор фактов; Gemini (agy) — ведущий арт-директор (#578).
- **История сводки:** `development/archive/CURRENT_STATE-history.md`.
- **Последний handoff:** `development/handoff/2026-12-01-1.md`

## Активные задачи
<!-- registry:active:start -->
- TASK-0166 [IN_PROGRESS] M1: verify 1945 owners of 379 regions against sources (T-M1-10) (research-scientist)
- TASK-0195 [IN_PROGRESS] Era price of research nodes: node cost grows with era so leaders spend science money after 1990 (#579) (simulation-engineer)
- TASK-0196 [IN_PROGRESS] Tech map stage 2 design: immersive volumetric map, free mouse travel, compact institute cards with emblems and icons (#582) (ui-art-director)
- TASK-0222 [IN_PROGRESS] Security system analysis and design: threats, current guards, gaps, security agent role with skills, hooks and tests (systems-architect)
- TASK-0225 [IN_PROGRESS] Model router by task kind and model strengths: capability profiles from measured review history (systems-architect)
- TASK-0240 [IN_PROGRESS] Globe relief and rivers: draw baked terrain (mountains, swamps, forests) and Natural Earth rivers on the globe in the paper style - Gemini design, then client (#528, #642) (developer)
- TASK-0241 [IN_PROGRESS] Verify step for PostgreSQL tool tests outside the sandbox (DEBT-0151, #639) (developer)
- TASK-0242 [IN_PROGRESS] Security debt: mods and saves input limits - YAML depth and size, symlinks in mod folders, enum range checks in CommandCodec (DEBT-0146) (developer)
- TASK-0243 [IN_PROGRESS] Tooling debt: agy image quota in llm_limits, Codex sketch fallback, MapBuilder download test cleanup (DEBT-0152, 0154, 0155) (developer)
- TASK-0111 [REVIEW] UI instruments: Flask, Caliper, Pencil controls and E1 gauge legibility at 100% (UI_INSTRUMENTS §8 steps 3-5, DEBT-0059) (developer)
- TASK-0244 [APPROVED] Top bar in the common strategy layout: flag and budget on the left with a budget tooltip, time controls and date on the right (#647) - Gemini sketch, then client (developer)
<!-- registry:active:end -->

## Блокеры
- Квота картинок agy (Gemini) для эскизов TASK-0240 — сброс около 2026-12-01 02:30Z; в llm_limits её не видно (DEBT-0154).

## Точка продолжения
Последний handoff: `development/handoff/2026-12-01-1.md`. Эскизы TASK-0240 через `llm_worker sketch`, затем ui-art-director и developer. Затем задача по DEBT-0151 (шаг тестов с PostgreSQL вне песочницы, #639) и долги безопасности 0146–0148, 0152.
