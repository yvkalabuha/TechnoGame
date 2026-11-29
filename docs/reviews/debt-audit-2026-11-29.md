---
tags: [review, platform, active]
---
# Разбор техдолга 2026-11-29

**Краткий вывод.** [Факт] Открыт 101 долг. Аудит по текущему коду (два агента-аудитора, только чтение): закрытых сами собой и устаревших нет; частично закрыто 35, открыто 66. Около 40 долгов малые (до часа).

[Предл.] Порядок работы:
- TASK-0218 — llm_worker: DEBT-0038, 0064, 0086, 0098, 0123, 0137.
- TASK-0219 — tools/development, MCP-сервер, CSV клиента: DEBT-0095, 0117, 0128, 0134, 0136, 0138, 0139.
- Хуки (DEBT-0124, 0125, 0135) — после вливания ветки фильтра команд ревьюера (orch/guard-bash-reviewer), чтобы не менять ветку, ждущую решения владельца.
- Ядро, Session, Lab, клиент — не сейчас: открыта ветка карты технологий и новая модель науки (полоса A). Малые долги ядра (DEBT-0020, 0029, 0070, 0071, 0077) — пакетом после вливания ветки карты.
- Долги с событием-поводом (save/load, M1, 200 акторов, публичный релиз) остаются до повода.

## Таблица аудита
Вердикт, размер (S/M/L), область, доказательство. Ряды, отмеченные «not verified», — предварительные.

# Debt audit part1 (DEBT-0005..0080, status open). Excluded: DEBT-0016 (status частично; verdict PARTIAL: adaptive preset and save module remain).
# id | verdict | effort | area | evidence (not re-verified items are marked so)
DEBT-0005 | PARTIAL | S | lab | RefreshMaxima and cache fields remain (ToyFunnelModel.cs:129,425,447); off-Table fields now documented (line 44); no save/load.
DEBT-0007 | OPEN | M | lab | proto/model.py:135 frozen c_tau0/delta_tau; ToyFunnelConfig.cs:118 reads manifest; no C# recalibration.
DEBT-0020 | OPEN | S | policy | PolicyInputsAdapter.cs:19 and ProductsInputsAdapter.cs:136 still gate on run-level Config.ProductAi, not AiLine.
DEBT-0029 | OPEN | S | core | Low-severity latent item; no fix evidence found; not re-verified in code.
DEBT-0031 | PARTIAL | S | tests | [Scratch] on _mailboxes is gone (IndustrySystem.cs:75); no out/ref or inherited-field rule found in ScratchTests.
DEBT-0037 | OPEN | M | core | No save/load code in Session; q[design,y] only in StateHash (ProductsSystem.cs:72).
DEBT-0038 | PARTIAL | S | tools | review.py:428 keeps failed-retry raw body on exception; gate overwrite path (review.py:550) not confirmed fixed.
DEBT-0039 | PARTIAL | S | tests | DailyTickProbeTests.cs:48 compares View.Tick; SynthWorld closure, Scale floor and seed items not verified.
DEBT-0040 | PARTIAL | S | core | IndustryLayout.Create validates clusters and labour (IndustryLayout.cs:84-105); PrcSet still returns int[] (IPolicyProducts.cs:35).
DEBT-0041 | OPEN | S | client | AudioLogic.cs:70 MaxVoices=3 still applies to P0; other review items not re-verified.
DEBT-0042 | OPEN | S | data | locale/data.csv:88 Бангладеш and gender/stamp items show no change; not fully re-verified.
DEBT-0043 | PARTIAL | M | data | Danzig is own region owned POL (owners.yaml:82), DEU claim gone; CI checks for tools/map not verified.
DEBT-0044 | OPEN | M | session | SimHost.cs:95,208 still Submit(SourceClass.Player, 0) for any actor; no ownership check.
DEBT-0045 | PARTIAL | M | kernel | Column.Load throws inside a tick (Column.cs Load); save/hash acceptance (p.2, p.10) absent; lexical hash test open.
DEBT-0046 | PARTIAL | S | kernel | Load-in-tick now throws (Column.cs Load); no lock(this) found; HashEveryTick tautology not verified.
DEBT-0047 | OPEN | M | client | Fixed 1600x900 base and tree-legend 150 % items: no fix evidence found; not fully re-verified.
DEBT-0048 | OPEN | S | data | Region-limit warning and Q52 item not verified; no evidence of change; not fully re-verified.
DEBT-0049 | OPEN | M | client | Overlay.cs:69 LegendOpen=true by default: legend not collapsed at 1280x720; right-panel overflow not verified.
DEBT-0050 | PARTIAL | S | client | Credits screen exists (CreditsSheet.cs, assets/credits.json:2); music credit lines and Buckley URL recheck pending.
DEBT-0052 | PARTIAL | M | session | SliceCommand.cs carries DesignHandle for StartSeries/CloseLine; command log and CommandCodec not re-verified.
DEBT-0056 | OPEN | M | lab | No Rust-port comparison in Lab Bench (grep empty); trigger not reached; deferred by plan.
DEBT-0057 | OPEN | M | session | Cause documented (docs/simulation/debt-0057-gen2.md); snapshot path still per month (SliceSession.cs:97); not fixed.
DEBT-0058 | PARTIAL | M | data | algeria_ouargla renamed algeria_oasis (tools/map/spec/regions/world.yaml:9); owners.yaml:108 still notes merged mascara/tipaza/mila.
DEBT-0059 | OPEN | S | client | No E1 dial change found in GaugeControl evidence; 100 % scale not re-verified.
DEBT-0060 | OPEN | S | lab | HarnessChecks.cs:23 alloc split check still tagged DEBT-0060; no load-independent change found.
DEBT-0062 | PARTIAL | M | core | CostGenMultiplier now G0-G6 and throws G7+ (KnowledgeParams.cs:40-42); node>63 and PRC tier 6 cost_M (IndustryParams.cs:48) still missing.
DEBT-0063 | PARTIAL | M | tools | land.py requires Codex review record (land.py:14, 362-363); catch-up of about 30 R2 reviews not verified.
DEBT-0064 | OPEN | S | tools | MAX_INPUT_BYTES still 1_000_000 (review.py:24); no generated-file skip found.
DEBT-0065 | OPEN | S | client | credits.json exists; author-note and CC BY mixing items not re-verified; no fix evidence found.
DEBT-0066 | OPEN | S | client | GaugeControl.cs contrast and keyboard items not re-measured; no fix evidence found.
DEBT-0067 | OPEN | M | core | ProductsSystem.Fleet.cs:137-141 CurrentCounts still loops all _y years; no snapshot-allocation fix found.
DEBT-0068 | OPEN | M | client | No ring-count tooltip found in TechTree.cs; other 150 % items not re-verified.
DEBT-0069 | OPEN | M | lab | SupplyProbe.cs still reads Session world state directly; no CapabilityView change found.
DEBT-0070 | OPEN | S | core | ThreadStatic buffers still present (PolicySystem.Products.cs:239, IndustryMath.cs:151, ToolingPlan.cs:140); NodeClosure.cs:114 not on list.
DEBT-0071 | OPEN | S | tests | ApiSurfaceTests.cs covers Session only; no Kernel surface snapshot found.
DEBT-0072 | PARTIAL | S | kernel | TableSnapshot.cs:95,127 and TickRunner.cs:219 check InTick or RunActive; boundary continuity test and LE helper not verified.
DEBT-0073 | OPEN | S | client | Rail.cs:130 Count.ToString() still in draw; TechTree LINQ and ToArray not re-verified.
DEBT-0074 | OPEN | M | lab | TickPathAllocationTests has no Subscribed probe; ViewSubscriptionTests exists without 200-actor P8 probe.
DEBT-0075 | PARTIAL | M | lab | G5/G6 checks exist (SliceChecks.cs:75); RNG key collision and layer-rejection behaviour not verified.
DEBT-0076 | OPEN | M | core | ViewBuilder.cs:363 wraps array without copy (AsImmutableArray); exemption list remains (NoMutableStaticsTests.cs:160).
DEBT-0077 | OPEN | S | tests | UnsafeUses exemption list still present (NoMutableStaticsTests.cs:160); no fix evidence.
DEBT-0078 | OPEN | M | client | SimHost.cs:169,213 Sync/Stale path present; unplanned full rebuild and missing chain test not verified fixed.
DEBT-0079 | PARTIAL | S | core | PolicySystem.Events.cs:294 still allocates new long[n] above 512 actors; PRC>127 and fingerprint items not verified.
DEBT-0080 | PARTIAL | S | client | Main.cs:1065 checks tip contains the number mark (missing-№ case covered); exit-code path (Main.cs:856) not verified.


# Part 2 debt audit (DEBT-0081..0139, status open), 2026-11-29

id | verdict | effort | area | evidence
DEBT-0081 | PARTIAL | S | tools | visual.py:169 rejects symlinked root (fixed); schema per-criterion and corrupt-reply handling not verified
DEBT-0082 | OPEN | M | client | MainGlobeLook.cs:25 still reapplies --globe-look on return to menu; no heightmap for relief (no PD map yet)
DEBT-0083 | OPEN | M | core | CbCultureRule.cs:192 still allocates new ProgrammeSnapshot per evaluation; buffer and clock items unverified
DEBT-0084 | PARTIAL | S | client | TimeIcons.cs:18-49 mouse-focus flag handled; scale-change rebinding of ring/glyphs not located
DEBT-0085 | OPEN | S | client | TechTree.cs legend note for hexagon target absent; owning TASK-0132 is DEFERRED
DEBT-0086 | OPEN | S | tools | sketch.py has no lock or per-run folder; no flock found; parallel runs can overwrite
DEBT-0087 | OPEN | S | client | AudioDirector.cs:235 compares CmdSeq only; no Applied-as-accepted rule or game-turn threshold found
DEBT-0088 | OPEN | S | client | AudioDirector.cs:50-57 effects added only to newly created buses; existing bus without effect is skipped
DEBT-0089 | PARTIAL | S | tools | sketch.py collect_images:438 keeps one image per sub-agent; parent-folder binding by step not verified
DEBT-0090 | PARTIAL | S | client | LabelPlacement.cs:71 FitOnGrid grid search exists; use for all edge labels not verified
DEBT-0091 | PARTIAL | S | lab | ahead_probe.py:55-68 checks differing arms; check that the factor actually changes not confirmed; KnowledgeMath loop not inspected
DEBT-0092 | OPEN | S | session | ViewBuilder.cs:114-120 ImmutableArray.CreateBuilder per month; comment on AlloyCoverage not checked
DEBT-0093 | OPEN | M | tools | sketch.py:509 and 555: org.freedesktop.secrets still allowed through dbus_filter; accepted residual risk
DEBT-0094 | OPEN | M | core | no AbNone_IsNeverNew test or ab_none fix found in src or tests; planned for next train
DEBT-0095 | OPEN | S | client | locale/ui.csv:63 unquoted Russian text with comma "определить, что" breaks the CSV row
DEBT-0096 | PARTIAL | S | tools | test_hooks.py:491,898 cover --only with map-frames; live batch run and FinishShotRun path not verified
DEBT-0097 | PARTIAL | M | core | KnowledgeSystem.cs:333 visited-mark walk per goal (TASK-0174); per-actor scratch group labels not done
DEBT-0098 | PARTIAL | S | tools | review.py:345 rejected-findings read guarded by try/except; visual label schema check not verified (schema path absent)
DEBT-0099 | OPEN | S | session | no test linking I2 per deal with programme and licence flows found; not located in tests
DEBT-0100 | OPEN | M | core | IntelSystem rolls per month (SliceWorld.cs:182, Core IntelligenceData); no StochasticEventSystem in src; pending #228
DEBT-0101 | OPEN | S | data | nodes.yaml:1323 digital_beamforming entry: no effect block in its lines; hazard none; verify effect list
DEBT-0102 | OPEN | S | tools | no_images paths covered by tests (test_codexsketch.py:105); no live Codex capture recorded
DEBT-0103 | OPEN | M | core | L = 6 months ally-buying logic and country mask not located; unverified
DEBT-0104 | PARTIAL | M | kernel | Table.cs:111 FullCopyMode inherits Parent (fixed); ChunkTable compute write refusal not located
DEBT-0105 | PARTIAL | S | core | SliceWorld.cs:200 uses named argument for adviserActors (risk reduced); positional param remains CommandState.cs:45
DEBT-0106 | OPEN | M | core | KnowledgeSystem.cs:308 heap long[_n] above 512 nodes still present; trigger M1
DEBT-0107 | OPEN | M | core | InstituteSystem.cs:214 stretch price rule present; no game-designer decision or tolerance in invariant found
DEBT-0108 | OPEN | M | data | Terrain.cs:111-112 documents area_pct upper bound (open water and rice); threshold loss of swamp unchanged
DEBT-0109 | PARTIAL | S | tools | fighters_v2.py:9-11 exit codes via --python-exit-code; export-without-scene and --out overwrite not verified
DEBT-0110 | OPEN | S | core | ColumnProjection.cs and FleetRunTests present; 0.2 % residual not decomposed; no separate all-column hash
DEBT-0111 | OPEN | M | core | InstituteSystem.cs:502-505 stackalloc up to 512, heap above; per-tick allocation remains above 512
DEBT-0112 | OPEN | S | client | TASK-0161 still REVIEW; numeric effect chips, radial menu and Gemini round-6 opinion not confirmed
DEBT-0113 | OPEN | S | tools | agyvisual.py frame-read check not changed; single live run evidence per row
DEBT-0114 | PARTIAL | S | tools | research.py:174 quote_in_text substring check; per-verdict Claude check per TASK-0191 DONE; remaining items unverified
DEBT-0115 | PARTIAL | S | client | FreeNoticeThrottle.cs exists in Session/Views; no client wiring found in Client.Spike; S13 test not located
DEBT-0116 | OPEN | S | lab | SliceChecks.cs:32 Golden150 constant; comments and MasteryRules InRange not changed; mod data edit pending
DEBT-0117 | OPEN | S | tools | errors.py:14,185 same-key repeats kept; auto-import merge and reopen-on-recurrence not verified
DEBT-0118 | OPEN | M | tools | watch.py has UNLANDED/ORPHAN checks; front-agent unsubmitted and frame-tree items not located; trigger TASK-0201 DONE
DEBT-0119 | OPEN | S | docs | measurement due about 2026-12-10 (two weeks after 2026-11-26); not yet due
DEBT-0120 | OPEN | S | tools | metrics.py LLM count and tool-call items not verified; trigger week-one metrics not yet reached
DEBT-0121 | OPEN | M | tools | release.py present (TASK-0207 DONE); pace PASS, export check, approve race items not verified
DEBT-0122 | PARTIAL | S | hooks | guard_dispatch.py:10,152 redispatch tag and facts check present; lock and shell-wrapper items not located
DEBT-0123 | PARTIAL | S | tools | rejections.py:108-111 sidecar lock in .claude/.state exists; source overwrite and repeat-stats items unverified
DEBT-0124 | OPEN | S | hooks | guard_bash.py:57 watch table has no -q option; watch -q 5 psql still hides the call
DEBT-0125 | OPEN | S | tools | facts-ok self-attestation and facts check text-only scope in guard_dispatch not changed; verified by grep only
DEBT-0127 | PARTIAL | S | hooks | kb_guard.py:32 ITEM regex still only FACT and DECISION prefixes; empty-goal review item not located
DEBT-0128 | OPEN | S | tools | llm_limits.py:~100 failed fetch stores payload None, overwriting last good answer
DEBT-0129 | OPEN | M | docs | institutes.yaml:9-11 sources still en.wikipedia.org; ADR-0009 requires PD, CC0 or CC BY
DEBT-0130 | OPEN | S | core | InstituteSystem.Slots.cs:373-383 FirstBuildableAndNoneRunning unchanged; latent until candidates open earlier
DEBT-0131 | OPEN | S | lab | SlotProbe.cs:127-132 science budget read; unused-share calc not changed; TASK-0195 IN_PROGRESS
DEBT-0132 | PARTIAL | S | tests | EraPriceSurplusTests.cs present (rule moved to 1940s); items 1-3 not verified; trigger TASK-0195 in progress
DEBT-0134 | OPEN | S | tools | kb_check.py:220 probe path only prefix-checked before read; containment on read not added
DEBT-0135 | OPEN | S | hooks | guard_bash.py: no check on unittest discover or pytest path arguments; template-expansion item not located
DEBT-0136 | OPEN | S | tools | land.py:130 still picks newest created_at record; no auto-route tie rule
DEBT-0137 | OPEN | S | tools | removed agy tests absent from test_agy_review.py; test_same_family:431 present
DEBT-0138 | OPEN | M | tools | service.py:73 text filters passed raw to kb_db; masking applies only to output (68,102)
DEBT-0139 | PARTIAL | S | tools | redact.py:37 PEM block masked across lines (fixed); offline mcp check in verify.py:75 present; filter-drop and README items not verified

