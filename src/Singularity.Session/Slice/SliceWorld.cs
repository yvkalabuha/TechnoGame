using System.Buffers.Binary;
using System.Collections.Immutable;
using System.Security.Cryptography;
using System.Text;
using Singularity.Core.Commands;
using Singularity.Core.Data;
using Singularity.Core.Industry;
using Singularity.Core.Knowledge;
using Singularity.Core.Policy;
using Singularity.Core.Products;
using Singularity.Core.Institutes;
using Singularity.Core.Intelligence;
using Singularity.Core.Reserve;
using Singularity.Core.WhyNot;
using Singularity.Kernel;

namespace Singularity.Session;

/// <summary>
/// The world of the jet slice assembled in one place (ADR-0014 п. 1, SLICE_COMPOSITION §2): one table with a row per actor (a site is an
/// actor, spec §3.5 A27), the monthly systems in the fixed order Knowledge → Industry → Products → Policy (the order is part of the
/// column schema), the input adapters, the RNG streams, the channel switches and the initialisation phase (A8). Nothing here
/// computes domain formulas: the adapters call the public pure functions of Core. Internal: a world is reached through
/// <see cref="SliceSession"/>. The events of T6d (licences, alloy disruption) live in the Policy system (spec A43): they are decided there and act from the next month.
/// </summary>
internal sealed class SliceWorld
{
    /// <summary>Version of the column schema (ADR-0013 п. 2); raised with every change of the table layout (pinned by a fingerprint test).</summary>
    public const int SchemaVersion = 15;

    // Layout constants of the slice (spec §1.4, §3.3, §2): engineer and skilled pools, bureaus, cohort years 1945…2030 (#423).
    public const int WorkforceCategories = 2;
    public const int Bureaus = 2;
    /// <summary>
    /// Cohort years: 2030 − 1945 + 1. Fixed, not derived from the length of a run, so the column layout (and the schema fingerprint) does not
    /// depend on the manifest (ADR-0013 p. 2). A run past 2030-12 fails loudly in <c>ProductsSystem</c> (outside the cohort years).
    /// </summary>
    public const int Years = 86;
    public const string ProductClass = "jet_fighter";

    public SliceWorld(GameData data, SliceRunConfig config)
    {
        // The table the market runs on goes into the config before anything reads it, so the fingerprint carries its identity (editing alliances.yaml changes it).
        if (config.LicenceMarket && config.Alliances is null && data.AlliancesOf(data.Scenario(config.ScenarioId)) is { } scenarioAlliances)
            config = config with { Alliances = scenarioAlliances };
        if (!Enum.IsDefined(config.Layer))
            throw new InvalidOperationException($"Layer control {(int)config.Layer} is not defined.");
        // The canonical L_P product layer has no AdoptLicensedDesign step: a paid licence would never become a project.
        if (config.LicenceMarket && config.Layer == LayerControl.Lp)
            throw new ArgumentException("The licence market needs the full product layer (not Layer = Lp).", nameof(config));
        if ((config.Layer == LayerControl.Lk) != (config.LkTables is not null))
            throw new ArgumentException("LkTables are needed exactly with Layer = Lk.", nameof(config));
        if ((config.Layer is LayerControl.Lc or LayerControl.Lp) != (config.CapabilityTables is not null))
            throw new ArgumentException("CapabilityTables are needed exactly with Layer = Lc or Lp.", nameof(config));
        if (config.CapabilityTables is { } cap)
            ValidateCapabilityTables(cap);
        // The tables are copied: a caller changing its arrays later must not change a running world.
        Config = config.LkTables is { } src ? config with { LkTables = CopyTables(src) } : config;
        Data = data;
        Streams = SliceStreams.Create(config);
        ScenarioData scenario = data.Scenario(config.ScenarioId);
        scenario = config.Start switch
        {
            StartVariant.Perturbed => scenario.Perturbed(i => PolicyRng.StartMultiplier(Streams.Start, i), data.Nodes, data.ProductClasses),
            StartVariant.Symmetric => scenario.Symmetrized(data.Nodes, data.ProductClasses),
            _ => scenario,
        };
        Scenario = scenario;

        KnowledgeParams kp = new();
        IndustryParams ip = new();
        ProductsParams pp = new();
        // «К» first: a channel ablation (α = 0) and the grid (h_max × 0,5 / 2) act on the calibrated value.
        (kp, ip, pp) = ApplyCalibration(config, kp, ip, pp);
        (kp, ip, pp) = ApplyChannels(config.Channels, kp, ip, pp);
        (kp, ip) = ApplyGrid(config.Grid, kp, ip);
        kp = kp with { CalendarOriginMonths = (scenario.StartYear - 1945) * 12 + scenario.StartMonth - 1 };
        // Hcap(t) and the mastery rules start with 1978-01 (hcap-growth.md §4): the run of 1945-1977 is the run without them.
        int from1978 = (1978 - scenario.StartYear) * 12 + 1 - scenario.StartMonth;
        ip = ip with { HcapGrowthOnset = from1978 };
        pp = pp with { Mastery = pp.Mastery with { FromMonth = from1978, Rules = config.MasteryRules } };
        KnowledgeParameters = kp;
        IndustryParameters = ip;
        pp = pp with { LicenceMarket = config.LicenceMarket };
        ProductsParameters = pp;
        pp = ApplySaleArm(config.SaleArm, pp);
        PolicyParams policy = new()
        {
            YProd = pp.YProd, TField = pp.HBuild, NServiceMin = pp.NServiceMin, FleetArm = config.FleetArm, FleetLineCond = config.FleetLineCond,
            LineClose = config.LineClose,
            PilotProfiles = config.PilotProfiles,
            PilotForm = config.PilotForm,
            ToolingTarget = config.ToolingTarget,
            LicOff = config.LicOff, T6dOff = config.T6dOff,
            LicenceMarket = config.LicenceMarket, LicenceExternalRows = config.LicenceExternalActors.IsDefault ? [] : config.LicenceExternalActors,
            MarketActorIds = config.LicenceMarket ? scenario.ActorId : [], MarketStartYear = scenario.StartYear, MarketStartMonth = scenario.StartMonth,
            Alliances = config.LicenceMarket ? config.Alliances ?? throw new ArgumentException("The licence market needs the alliances table (AllianceTable.Load of scenarios/<id>/alliances.yaml): without it the Bloc and Friends circles are silently empty.", nameof(config)) : AllianceTable.Empty,
            Mastery = pp.Mastery,
        };
        config.ToolingTarget.Validate();
        if (!Enum.IsDefined(config.PilotForm) || !Enum.IsDefined(config.PilotProfiles))
            throw new ArgumentException($"A41 options out of range: form {config.PilotForm}, profiles {config.PilotProfiles}.", nameof(config));
        ScenarioData baseScenario = data.Scenario(config.ScenarioId);
        // fv_budget: 24 median procurement budgets of the great powers at t0 (spec §5.5); the actors that exist among USA, GBR, SUN.
        var great = new List<Fx6>();
        foreach (string id in (string[])["USA", "GBR", "SUN"])
        {
            if (baseScenario.ActorIndex(id) is int i and >= 0)
                great.Add(baseScenario.BudgetIndex[i]);
        }
        // fv_budget is a constant of the world fixed by the main shares: the EFFORT_SHARE arm changes the shares only.
        PolicyParameters = ApplyEffortShare(config.EffortShare, policy with { FvBudget = policy.FvBudgetOf(great.Count > 0 ? [.. great] : [.. baseScenario.BudgetIndex]) });

        Graph = KnowledgeGraph.FromData(data.Nodes, scenario.Disciplines, kp);
        ResearchWeight = ResearchWeightsOf(config.ResearchWeightByDiscipline, Graph);
        KnowledgeStart kStart = KnowledgeStart.FromScenario(scenario, Graph);
        // The product layout fixes how many requester ids the capability layer must hold (lines, bureaus, fix teams).
        IndustryLayout probe = IndustryLayout.FromData(data.Nodes, scenario, WorkforceCategories, 64);
        int requesters = ProductsLayout.FromData(data.Nodes, data.ProductClasses, ProductClass, probe, Bureaus, scenario.StartYear, Years, scenario.MaxDesigns).Requesters;
        // One more id above every line, bureau and fix-team id: the quality programme, which the bureaus outrank in the rounding of grants (A41).
        QualityRequester = requesters;
        IndustryLayout = IndustryLayout.FromData(data.Nodes, scenario, WorkforceCategories, requesters + 1);
        // A site is an actor (A27): row s of the actor tables is the site of actor s. Per-actor buffers and memos are indexed by this identity.
        for (int s = 0; s < IndustryLayout.SiteCount; s++)
        {
            if (IndustryLayout.SiteOwner[s] != s)
                throw new InvalidOperationException($"Site {s} belongs to actor {IndustryLayout.SiteOwner[s]}: the slice needs one site per actor (A27).");
        }
        IndustryStart iStart = IndustryStart.FromScenario(scenario, data.Nodes, IndustryLayout, ip);
        // S-2 (spec §1.1): a process the base scenario calls mastered must have yield(t0) >= 0.7; checked before START_PERT, which scales culture by design.
        if (!config.SkipStartValidation)
            StartYieldValidator.Validate(baseScenario, data.Nodes, IndustryLayout, ip);
        ProductsLayout = ProductsLayout.FromData(data.Nodes, data.ProductClasses, ProductClass, IndustryLayout, Bureaus, scenario.StartYear, Years, scenario.MaxDesigns);
        ProductsStart pStart = ProductsStart.FromScenario(scenario, data.Nodes, data.ProductClasses, ProductsLayout);

        Table = new Table(scenario.ActorCount);
        Calendar = new TickCalendar(new CivilDate(scenario.StartYear, scenario.StartMonth, 1));
        int chunks = TickRunner.ChunkCountFor(Table.RowCount, config.ChunkSize);

        // The slot science model needs the institutes, the full knowledge layer and no other control of knowledge.
        SlotsOn = config.Institutes && config.ScienceSlots && config.Layer is not (LayerControl.Lk or LayerControl.Lk0);
        InstituteLayout? layout0 = config.Institutes ? InstituteLayout.FromData(data.Institutes, scenario, Graph, new InstituteParams()) : null;
        Knowledge = NewKnowledge(kStart, kp, chunks, layout0);
        ICultureRule rule = config.Channels.HasFlag(SliceChannels.CultureR0) ? new V23CultureRule() : new CbCultureRule();
        IndustryInputs = new IndustryInputsAdapter(this);
        Industry = new IndustrySystem(Table, IndustryLayout, iStart, ip, IndustryInputs, chunks, rule,
            config.Layer switch { LayerControl.Lc0 => IndustryMode.ConstLc0, LayerControl.Lc => IndustryMode.CurveLc, _ => IndustryMode.Full },
            config.CapabilityTables is { } tables && config.Layer == LayerControl.Lc ? tables.Curves : default);
        ProductsInputs = new ProductsInputsAdapter(this);
        Products = new ProductsSystem(Table, ProductsLayout, pStart, pp, ProductsInputs, Industry.CreateMailbox(chunks, Cadence.Monthly),
            config.Layer == LayerControl.Lp ? ProductsMode.CanonicalLp : ProductsMode.Full, startMonth: scenario.StartMonth);

        StartVectors(scenario, out var actorNumber, out var budget0, out var growth, out var forced);
        BudgetAtStart = budget0;
        // The liveness of the give-up rule (spec A40, L-C1…L-C3) is a property of the manifest, not of a seed: checked on the scenario before START_PERT.
        PolicyLiveness.Validate(pp, PolicyParameters, ProductsLayout, baseScenario.BudgetIndex.AsSpan(), baseScenario.GrowthPa.AsSpan());
        // L-C3a (spec A40, E1): the upkeep of the start fleet is below the procurement item at t0.
        var startUpkeep = new Fx6[scenario.ActorCount];
        for (int a = 0; a < startUpkeep.Length; a++)
        {
            for (int d = 0; d < ProductsLayout.Designs; d++)
            {
                if (Products.Stage(a, d) is DesignStage.Series or DesignStage.InService)
                    startUpkeep[a] += Products.Upkeep(a, d) * Products.InService(a, d);
            }
        }
        PolicyLiveness.ValidateStartUpkeep(PolicyParameters, startUpkeep, budget0.AsSpan());
        Policy = new PolicySystem(Table, PolicyParameters, actorNumber, budget0, growth, Streams.Ai, new PolicyInputsAdapter(this),
            Industry.CreateMailbox(chunks, Cadence.Monthly), QualityRequester, forced,
            products: config.ProductAi ? new PolicyProductsAdapter(this) : null, designs: ProductsLayout.Designs,
            generations: ProductsLayout.Generations, derive: config.Derive, startLines: StartLines(pStart),
            events: Streams.Events, eventInputs: new PolicyEventsAdapter(this), disruptionExposure: scenario.Exposure,
            budgetRule: BudgetRulePlan.For(config.BudgetRule, scenario.ActorId), wideLicenceMask: MaxLicensableNumber(ProductsLayout, config.LicenceMarket) > LicenceMask.NarrowMaxNumber,
            securityPreset: config.Intelligence ? (data.Intelligence?.Params.PresetNormal ?? Fx6.Zero) : Fx6.Zero,   // O-040: the second word only for data whose licensable PRC need it
            adviser: config.EffectiveAdviserActors.IsDefaultOrEmpty ? null : new AdviserPlan(config.EffectiveAdviserActors, config.AdviserRefuseYears, config.AdviserMaxLines));
        if (config.Reserve)
            Reserve = new ReserveSystem(Table, new ReserveParams(), new ReserveInputsAdapter(this));
        if (config.Intelligence)
        {
            IntelligenceData intel = data.Intelligence ?? throw new InvalidOperationException("Intelligence is on but the data has no `intelligence` object.");
            IntelParams = intel.Params;
            Intel = new IntelSystem(Table, intel.Params, new IntelInputsAdapter(this), Streams.Events, scenario.ActorId);
            IntelDataHash = intel.Hash;
        }
        InstituteOrders? orders = null;
        if (config.Institutes)
        {
            InstituteLayout layout = layout0!;
            orders = new InstituteOrders(Table, layout);
            InstituteOrders = orders;
            Institutes = new InstituteSystem(Table, layout, new InstituteParams(), Graph, new InstituteInputsAdapter(this), slots: SlotsOn ? Config.SlotParameters ?? new SlotParams() : null);
            if (SlotsOn)
            {
                SlotOrders = new SlotOrders(Table, layout, Config.SlotParameters ?? new SlotParams(), new SlotOrderProbe(this));
                _mpi = Table.AddLong("inst.mpi");
                _goalSince = new[] { Table.AddLong("goal.since1"), Table.AddLong("goal.since2"), Table.AddLong("goal.since3") };
                _goalPrev = Table.AddLong("goal.prev");
                _goalChange = Table.AddLong("goal.change");
                _goalBest = Table.AddLong("goal.best");
            }
        }
        Commands = new CommandState(Table, ProductsLayout.SlotCount, ProductsLayout.Designs,
            ImmutableArray.CreateRange(MasteryParams.ProgrammeProcesses(ProductsLayout).Select(k => ProductsLayout.ProcNumber[k])),
            adviserActors: Policy.Adviser?.Rows ?? default, fundProgramme: config.Reserve, intelligence: config.Intelligence, institutes: orders, slotOrders: SlotOrders);
        Limits = new CommandLimits(scenario.ActorCount, ProductsLayout.SlotCount, ProductsLayout.Designs,
            [.. IndustryLayout.Order.Select(r => IndustryLayout.Number[r]).OrderBy(n => n)])
        {
            ReserveEnabled = config.Reserve,
            InstituteSlots = Institutes is null ? [] : Institutes.Layout.SlotCounts,
            ScheduledKnowledge = config.Layer is LayerControl.Lk or LayerControl.Lk0,
            IntelEnabled = config.Intelligence,
            FundEnabled = config.Reserve && config.Layer is not (LayerControl.Lk or LayerControl.Lk0),
            SlotsEnabled = SlotsOn,
            NodeNumbers = ImmutableArray.CreateRange(Graph.Number.OrderBy(n => n)),
        };
        RegisterRunColumns();
        // why_not reads the three layers' snapshots only (contract §6); ProcessDevelopment is off in the EffortZero ablation (E_full = 0 makes it inert).
        WhyNot = new WhyNotAnalyzer(Graph, kp, Knowledge, Industry, Products, pp, new WhyNotInputsAdapter(this),
            new LeverRegistry(Enum.GetValues<Lever>().Where(l => l != Lever.ProcessDevelopment || !config.Channels.HasFlag(SliceChannels.EffortZero))));

        Policy.Initialize();
        // The reserve runs last: it reads the same snapshot as the others and nothing reads its output within the step.
        var systems = new List<ITickSystem> { Knowledge, Industry, Products, Policy };
        if (Institutes is not null)
            systems.Add(Institutes);
        if (Reserve is not null)
            systems.Add(Reserve);
        if (Intel is not null)
            systems.Add(Intel);
        if (config.DailyTickProbe)
            systems.Add(new DailyProbeSystem());
        DailyViewNeutral = IsDailyViewNeutral(systems);
        Runner = new TickRunner(Table, config.Seed, systems, config.ChunkSize, config.Threads, Calendar);
    }

    /// <summary>
    /// True when the only system that can run on a tick without a monthly step is view-neutral (writes nothing a view reads): an explicit list,
    /// not a default, so a new daily system must be added here on purpose (F7a).
    /// </summary>
    internal bool DailyViewNeutral { get; }

    /// <summary>Test switch (R2, TASK-0103): false = every snapshot builds the node blocks again instead of reusing those of an unchanged state.</summary>
    internal bool ReuseNodeBlocks { get; set; } = true;

    private NodeShape? _nodeShape;
    private Column[]? _nodeColumns;
    private int _nodeColumnCount;

    /// <summary>The node numbers and process slots shared by the node blocks of all actors; built on first use by the thread that builds snapshots.</summary>
    internal NodeShape NodeShape => _nodeShape ??= BuildNodeShape();

    /// <summary>The node blocks of the last snapshot with the state they were read from (R2); owned by the thread that builds snapshots.</summary>
    internal NodeBlockCache NodeBlocks { get; } = new();

    /// <summary>The last published research array per actor, handed out again while its content is unchanged (owner thread only).</summary>
    internal ImmutableArray<ResearchView>[] ResearchViews => _researchViews ??= new ImmutableArray<ResearchView>[Scenario.ActorCount];
    private ImmutableArray<ResearchView>[]? _researchViews;

    /// <summary>
    /// The sum of the versions of every column the node blocks may read: all of them but the command columns <c>cmd.*</c>, which only hold what the
    /// player asked for and are read by no view of nodes. Versions only grow, so an equal sum means no column changed (R2).
    /// </summary>
    internal long NodeStamp()
    {
        _nodeColumns ??= [.. Table.Columns.Where(c => !c.Name.StartsWith("cmd.", StringComparison.Ordinal))];
        // The set is cached once: a column added later would be missing from the stamp.
        if (_nodeColumnCount != Table.Columns.Count)
            _nodeColumnCount = _nodeColumnCount == 0 ? Table.Columns.Count : throw new InvalidOperationException("The table gained columns after the first snapshot.");
        long sum = 0;
        foreach (Column c in _nodeColumns)
            sum += c.Version;
        return sum;
    }

    private NodeShape BuildNodeShape()
    {
        int count = Graph.Count;
        var processIndex = new int[count];
        var layoutRow = new int[count];
        int processes = 0;
        for (int r = 0; r < count; r++)
        {
            layoutRow[r] = IndustryLayout.RowOf(Graph.Number[r]);
            processIndex[r] = layoutRow[r] < 0 ? -1 : processes++;
        }
        return new NodeShape([.. Graph.Number], processIndex, layoutRow);
    }

    /// <summary>Test switch (F4, TASK-0103): false = the inputs phase keeps no memo of the allocation and the tooling plan, so every reader recomputes. The state must not depend on it.</summary>
    internal bool MemoizeInputs { get; set; } = true;

    // Allow-list: a Weekly or Daily system other than the probe may write what a view reads, so it must not pass as neutral.
    internal static bool IsDailyViewNeutral(IEnumerable<ITickSystem> systems) =>
        systems.All(x => x.Cadence is Cadence.Monthly or Cadence.Yearly || x is DailyProbeSystem);

    // L_K and L_K0 replace the knowledge model by a schedule; the other layers read `known` as before.
    private KnowledgeSystem NewKnowledge(KnowledgeStart kStart, KnowledgeParams kp, int chunks, InstituteLayout? layout)
    {
        var inputs = new KnowledgeInputsAdapter(this);
        switch (Config.Layer)
        {
            case LayerControl.Lk:
                return new KnowledgeSystem(Table, Graph, kStart, kp, inputs, Streams.Know, chunks, KnowledgeMode.ScheduleLk,
                    KnowledgeSchedule.BuildLk(Graph, kStart, Config.LkTables!, Streams.Know), Config.LicKnows);
            case LayerControl.Lk0:
                // The window middles of KnowledgeSchedule.Lk0WindowMid are counted from 1945-09: another start needs its own, which the scenario does not carry yet.
                if (Scenario.StartYear != 1945 || Scenario.StartMonth != 9)
                    throw new InvalidOperationException($"L_K0 is defined for a start in 1945-09, the scenario starts in {Scenario.StartYear}-{Scenario.StartMonth:00}.");
                return new KnowledgeSystem(Table, Graph, kStart, kp, inputs, Streams.Know, chunks, KnowledgeMode.ScheduleLk0,
                    KnowledgeSchedule.BuildLk0(Graph, kStart), Config.LicKnows);
            default:
                // L_C and L_P read t_known (SLICE_COMPOSITION §13.2); in every other mode the columns are absent and the hash is that of main.
                return new KnowledgeSystem(Table, Graph, kStart, kp, inputs, Streams.Know, chunks, licenceTransfersKnowledge: Config.LicKnows,
                    trackKnownSince: Config.Layer is LayerControl.Lc or LayerControl.Lp, fundProgrammes: Config.Reserve && !SlotsOn,
                    priorities: Config.Institutes ? new InstituteParams() : null, slots: SlotsOn ? Config.SlotParameters ?? new SlotParams() : null, slotCount: SlotsOn ? layout!.MaxSlots : 0);
        }
    }

    // E1: the designs that start in stage С (one per actor at most).
    private static ImmutableArray<(int Row, int Design)> StartLines(ProductsStart start)
    {
        var lines = new List<(int, int)>();
        for (int a = 0; a < start.Actors; a++)
        {
            for (int d = 0; d < start.Layout.Designs; d++)
            {
                if (start.Stage[a * start.Layout.Designs + d] == DesignStage.Series)
                    lines.Add((a, d));
            }
        }
        return [.. lines];
    }

    public SliceRunConfig Config { get; }
    public GameData Data { get; }
    public ScenarioData Scenario { get; }
    public SliceStreams Streams { get; }
    /// <summary>
    /// The largest node number a licence can carry: the PRC of the engine and hot-section alternatives (the mask of <see cref="PolicyEventsAdapter.Subject"/>).
    /// Other nodes of the graph (any number, e.g. 180 in synthetic worlds) are not licensable, so they never decide the mask width. Above 127 the build fails.
    /// </summary>
    private static int MaxLicensableNumber(ProductsLayout l, bool wholeProject)
    {
        int max = 0;
        foreach (int slot in wholeProject ? Enumerable.Range(0, l.SlotCount) : (int[])[l.BaseSlot, l.AlloySlot])
        {
            for (int a = l.AltStart[slot]; a < l.AltStart[slot + 1]; a++)
            {
                foreach (int prc in l.PrcOf(a))
                    max = Math.Max(max, prc);
            }
        }
        if (max > LicenceMask.MaxNumber)
            throw new InvalidOperationException($"A licensable PRC has node number {max}, above the licence mask capacity {LicenceMask.MaxNumber}.");
        return max;
    }

    public KnowledgeParams KnowledgeParameters { get; }
    public IndustryParams IndustryParameters { get; }
    public ProductsParams ProductsParameters { get; }
    public PolicyParams PolicyParameters { get; }
    public KnowledgeGraph Graph { get; }

    /// <summary>Research priority multiplier by discipline index of <see cref="Graph"/>; empty = all 1 (the default config).</summary>
    internal Fx6[] ResearchWeight { get; } = [];

    private static Fx6[] ResearchWeightsOf(ImmutableArray<DisciplineWeight> given, KnowledgeGraph graph)
    {
        if (given.IsDefault)
            return [];
        Fx6[] w = [.. graph.DisciplineNames.Select(_ => Fx6.One)];
        bool[] seen = new bool[w.Length];
        foreach (DisciplineWeight e in given)
        {
            int d = graph.DisciplineNames.IndexOf(e.Discipline);
            if (d < 0)
                throw new ArgumentException($"Research weight: unknown discipline '{e.Discipline}'.", nameof(given));
            if (seen[d])
                throw new ArgumentException($"Research weight: discipline '{e.Discipline}' is given twice.", nameof(given));
            if (e.Weight <= Fx6.Zero)
                throw new ArgumentException($"Research weight of '{e.Discipline}' must be positive.", nameof(given));
            seen[d] = true;
            w[d] = e.Weight;
        }
        return w;
    }
    public IndustryLayout IndustryLayout { get; }
    public ProductsLayout ProductsLayout { get; }
    public Table Table { get; }
    public TickCalendar Calendar { get; }
    public KnowledgeSystem Knowledge { get; }
    public IndustryInputsAdapter IndustryInputs { get; }
    public ProductsInputsAdapter ProductsInputs { get; }
    public int QualityRequester { get; }
    public IndustrySystem Industry { get; }
    public ProductsSystem Products { get; }
    public PolicySystem Policy { get; }
    public CommandState Commands { get; }

    /// <summary>The reserve account system; null when <see cref="SliceRunConfig.Reserve"/> is off.</summary>
    public ReserveSystem? Reserve { get; }

    /// <summary>The institutes system; null when <see cref="SliceRunConfig.Institutes"/> is off.</summary>
    public InstituteSystem? Institutes { get; }

    /// <summary>The standing orders of the player to the institutes (the columns <c>set_priority_node</c> writes); null without institutes.</summary>
    public InstituteOrders? InstituteOrders { get; }

    /// <summary>The slot science model runs (see <see cref="SliceRunConfig.ScienceSlots"/>).</summary>
    public bool SlotsOn { get; }

    private readonly LongColumn? _mpi;

    // The air power goal (#565): per actor, since which month (+1, 0 = not there) the ratio holds each line, the step before the last change and the month of that change (+1, 0 = none).
    private readonly LongColumn[]? _goalSince;
    private readonly LongColumn? _goalPrev, _goalChange, _goalBest;
    // Scratch buffers of RefreshGoal (per world, reused every month: no allocation on the step path).
    private long[][]? _goalSinceBuf;
    private long[]? _goalPrevBuf, _goalChangeBuf, _goalBestBuf;

    /// <summary>The since-values (month + 1, 0 = not at the step) of the actor for parity, superiority and dominance; zeros without the slot model.</summary>
    public void GoalSince(int actor, out long s1, out long s2, out long s3)
    {
        s1 = s2 = s3 = 0;
        if (_goalSince is null)
            return;
        s1 = _goalSince[0].Current[actor];
        s2 = _goalSince[1].Current[actor];
        s3 = _goalSince[2].Current[actor];
    }

    /// <summary>The step the actor stood at before its last change of step.</summary>
    public GoalStage GoalPrevious(int actor) => _goalPrev is null ? GoalStage.None : (GoalStage)_goalPrev.Current[actor];

    /// <summary>The highest step the actor ever held for the full 60 months (only grows).</summary>
    public long GoalBest(int actor) => _goalBest is null ? 0 : _goalBest.Current[actor];

    /// <summary>The month of the last change of step (−1 none).</summary>
    public long GoalChange(int actor) => _goalChange is null ? -1 : _goalChange.Current[actor] - 1;

    /// <summary>
    /// After the air power refresh: moves the goal columns of every actor by the ratio to the best rival (see <see cref="GoalMath"/>), once per monthly step between ticks.
    /// <paramref name="month"/> is the month the next step computes.
    /// </summary>
    internal void RefreshGoal(long month)
    {
        if (_goalSince is null || _goalPrev is null || _goalChange is null || _goalBest is null)
            return;
        int n = Table.RowCount;
        long[][] since = _goalSinceBuf ??= [new long[n], new long[n], new long[n]];
        long[] prev = _goalPrevBuf ??= new long[n];
        long[] change = _goalChangeBuf ??= new long[n];
        long[] best = _goalBestBuf ??= new long[n];
        for (int a = 0; a < n; a++)
        {
            GoalSince(a, out long o1, out long o2, out long o3);
            GoalStage old = GoalMath.Standing(o1, o2, o3);
            GoalStage now = GoalMath.StageOf(AirPowerRatio(a), Mpi(a) > Fx6.Zero);
            since[0][a] = GoalMath.Advance(o1, 1, now, month);
            since[1][a] = GoalMath.Advance(o2, 2, now, month);
            since[2][a] = GoalMath.Advance(o3, 3, now, month);
            bool moved = now != old;
            prev[a] = moved ? (long)old : _goalPrev.Current[a];
            change[a] = moved ? month + 1 : _goalChange.Current[a];
            best[a] = Math.Max(_goalBest.Current[a], (long)GoalMath.HeldFully(since[0][a], since[1][a], since[2][a], month));
        }
        for (int k = 0; k < 3; k++)
            _goalSince[k].Load(since[k]);
        _goalPrev.Load(prev);
        _goalChange.Load(change);
        _goalBest.Load(best);
    }

    /// <summary>The best of the others by air power (lowest row on a tie); −1 when nobody else has any.</summary>
    public int BestRival(int actor)
    {
        int best = -1;
        for (int b = 0; b < Table.RowCount; b++)
        {
            if (b != actor && Mpi(b) > Fx6.Zero && (best < 0 || Mpi(b) > Mpi(best)))
                best = b;
        }
        return best;
    }

    /// <summary>The player's lists and focus of the slot model; null without it.</summary>
    public SlotOrders? SlotOrders { get; }

    /// <summary>
    /// Air power index MPI of the actor (#565): the fleet value of its best design at the common budget (<see cref="ProductsSystem.MaxFleetValue"/>); a pure read of the
    /// snapshot, defined every month.
    /// </summary>
    public Fx6 AirPower(int actor, long month) => Products.MaxFleetValue(actor, Fx6.One, PolicyParameters.FvBudget, month);

    /// <summary>
    /// Writes the air power index of every actor into the column `inst.mpi` (slot model): once per actor at the end of each monthly step, between ticks, so the AI of the next step reads
    /// a number and no system of the tick path computes a fleet value. A pure function of the state; <paramref name="month"/> is the month the next step computes.
    /// </summary>
    internal void RefreshAirPower(long month)
    {
        if (_mpi is null)
            return;
        var values = new long[Table.RowCount];
        for (int a = 0; a < values.Length; a++)
            values[a] = AirPower(a, month).Raw;
        _mpi.Load(values);
    }

    /// <summary>
    /// After a monthly step: a node a player's institute works on that was taken from the queue of another institute (a free one takes an unstarted node, O-089c) leaves that queue
    /// and stands in the list of the institute that works on it (§4.1), between ticks like every write of the lists.
    /// </summary>
    internal void SettleBorrowed()
    {
        if (Institutes is not { } inst || SlotOrders is not { } orders || Config.PlayerActor is not int a)
            return;
        orders.DropKnown(a);
        for (int k = 0; k < inst.Layout.SlotCount(a); k++)
        {
            int node = inst.ActiveNode(new InstituteHandle(a, k));
            if (node != 0 && inst.Standing(new InstituteHandle(a, k)))
                orders.Transfer(a, k, node);
        }
    }

    /// <summary>The air power index of the actor as of the last refresh (the column; 0 without the slot model).</summary>
    public Fx6 Mpi(int actor) => _mpi is null ? Fx6.Zero : Fx6.FromRaw(_mpi.Current[actor]);

    /// <summary>
    /// Own air power over the best of the others (#565): 1 when nobody has any, a large number when only the actor has. Parity ≥ 1, superiority ≥ 1.5, dominance ≥ 2.
    /// </summary>
    public Fx6 AirPowerRatio(int actor)
    {
        Fx6 own = Mpi(actor);
        Fx6 best = Fx6.Zero;
        for (int b = 0; b < Table.RowCount; b++)
        {
            if (b != actor && Mpi(b) > best)
                best = Mpi(b);
        }
        if (best == Fx6.Zero)
            return own == Fx6.Zero ? Fx6.One : Fx6.FromInt(100);
        return own / best;
    }
    /// <summary>The intelligence system; null when <see cref="SliceRunConfig.Intelligence"/> is off.</summary>
    public IntelSystem? Intel { get; }

    private IntelParams? IntelParams { get; }

    /// <summary>Hash of the intelligence parameters ("" without intelligence): part of the identity of a snapshot, as they are outside the data hash.</summary>
    internal string IntelDataHash { get; } = "";
    public WhyNotAnalyzer WhyNot { get; }
    public CommandLimits Limits { get; }
    public TickRunner Runner { get; }
    public ImmutableArray<Fx6> BudgetAtStart { get; }

    /// <summary>Shares in force: the player's <c>set_budget_shares</c> if one was applied, else the AI profile's.</summary>
    public BudgetShares SharesOf(int actor) =>
        Commands.SharesOverride(actor) ?? (IntelParams is null ? Policy.Shares(actor) : WithSecurity(Policy.Shares(actor), IntelParams.PresetNormal));

    /// <summary>
    /// The AI's split with the seventh item: the "normal" preset is taken first from the quality item (it has no reader in the core), the rest from procurement.
    /// The sum stays 1, so the AI invariants and the reserve (which the AI feeds nothing) are those of a run without intelligence. [Предп., O-NNN: economy-analyst
    /// decides the source of the item, INTELLIGENCE.md OPEN 3.]
    /// </summary>
    private static BudgetShares WithSecurity(BudgetShares s, Fx6 security) => s.WithSecurity(security);

    /// <summary>Procurement budget of the month in force: <c>share_P·budget_a</c> (spec §3.3, §3.4); one definition for the product layer and <c>why_not</c>.</summary>
    /// <summary>
    /// The share of the budget that flows into the reserve account: the remainder the player left out, plus the share set on the quality item when the
    /// player set the split (that item has no reader in the core, so its money is not lost but kept in the reserve). The AI's own split sums to 1 and
    /// feeds nothing.
    /// </summary>
    public Fx6 ReserveShare(int actor) => Commands.SharesOverride(actor) is { } s ? s.Reserve + s.Quality : Fx6.Zero;

    public Fx6 ProcurementBudget(int actor) => ProcurementBase(actor) + (FlowViaReserve(actor) ? Fx6.Zero : LicenceFlow(actor));

    /// <summary>
    /// With the reserve and the licence market on, the licence fee of an externally controlled actor is paid from and into its reserve (O-055); everybody else, and every
    /// run without the market, keeps the flow in the procurement item as before (the AI has no reserve).
    /// </summary>
    /// <summary>
    /// The actor may produce the process by a licence of the market without having researched it (#158: a production right, no knowledge); false without the market.
    /// Only the industry reads it: designs are still composed from researched nodes.
    /// </summary>
    public bool ProductionLicensed(int actor, int processNumber) =>
        Config.LicenceMarket && Policy.Licensable(processNumber) && LicenceActive(actor) && LicenceRules.Has(Policy.LicenceMask(actor), processNumber);

    public bool FlowViaReserve(int actor) => Reserve is not null && Config.LicenceMarket && Policy.IsExternal(actor);

    /// <summary>
    /// What the actor may pay for a licence at the start of <paramref name="month"/>: the reserve after its leak and after the programmes funded this month (so the
    /// reserve invariant holds whatever the order of the commands), else the procurement base of the shares in force.
    /// </summary>
    public Fx6 LicenceFunds(int actor, long month) =>
        FlowViaReserve(actor) ? Reserve!.Spendable(actor) - Knowledge.ProgrammeSpend(actor, month)
        : Config.LicenceMarket && Policy.IsExternal(actor) ? Fx6.Zero   // without the reserve the market is closed to the player (O-055)
        : ProcurementBase(actor);

    /// <summary><c>ProcurementBase(a, t) = share_P·budget_a(t)</c>: the procurement item without licence flows and sale revenue (contract r6 §5).</summary>
    public Fx6 ProcurementBase(int actor) => SharesOf(actor).Procurement * Policy.Budget(actor) + SurplusToBudget(actor);

    /// <summary>
    /// Slot model (O-089b): the research money the institutes did not ask last month returns to the common budget, which is spent where the budget is spent on a flow: the procurement
    /// item (not the reserve, so that idle institutes cannot save science money). Zero without the slot model.
    /// </summary>
    public Fx6 SurplusToBudget(int actor) => SlotsOn ? Knowledge.ReturnedToBudget(actor) : Fx6.Zero;

    /// <summary>
    /// <c>LicenceFlow(a, t)</c>: buyer pays, seller receives the licence price (spec A41). Licences are the events of T6d, which does not exist
    /// yet, so no money moves and the flow is 0; the sum is kept so that <see cref="ProcurementBudget"/> is base + licence as the contract has it.
    /// </summary>
    public Fx6 LicenceFlow(int actor) => Policy.LicenceFlow(actor);

    /// <summary><c>g_a</c> (spec A43.2): the highest engine generation among the actor's designs in С or В; 0 without one.</summary>
    public int EngineGen(int actor)
    {
        int g = 0;
        for (int d = 0; d < ProductsLayout.Designs; d++)
        {
            if (Products.Stage(actor, d) is not (DesignStage.Series or DesignStage.InService))
                continue;
            // With the market a licensed project (or a derivative of one) is not the buyer's own engine: it must neither lapse its own licences nor raise g_a.
            if (Products.LicensedFrom(actor, d) >= 0)
                continue;
            g = Math.Max(g, ProductsLayout.AltEngGen[Products.AltAt(actor, d, ProductsLayout.BaseSlot)]);
        }
        return g;
    }

    /// <summary><c>LicenceActive(b)</c> (contract §5): <c>lic_gen &gt; 0</c> and the buyer has no series of an engine generation above the licence.</summary>
    public bool LicenceActive(int actor) => Policy.LicenceGen(actor) > 0 && EngineGen(actor) <= Policy.LicenceGen(actor);

    /// <summary>
    /// The parameters of class «К» of <paramref name="c"/> (spec §8.2) and the L_P tables go into the parameter records; an unset one keeps the
    /// value of §8.1, so the default config returns the records unchanged.
    /// </summary>
    public static (KnowledgeParams K, IndustryParams I, ProductsParams P) ApplyCalibration(SliceRunConfig c, KnowledgeParams k, IndustryParams i, ProductsParams p)
    {
        if (c.CostDivisor <= Fx6.Zero)
            throw new ArgumentException("The c_n divisor k must be positive.", nameof(c));
        if (c.CostDivisor != Fx6.One)
            k = k with { CostByType = [.. k.CostByType.Select(x => x / c.CostDivisor)] };
        if (c.ThetaStart is { } theta)
        {
            if (theta < Fx6.Zero || theta > Fx6.One)
                throw new ArgumentException("θ_start must be in [0; 1].", nameof(c));
            k = k with { ThetaStart = theta };
        }
        if (c.HMax is { } hMax)
        {
            if (hMax < Fx6.Zero || hMax > Fx6.One)
                throw new ArgumentException("h_max must be in [0; 1].", nameof(c));
            k = k with { HMax = hMax };
        }
        if (c.CostMultG5 is { } g5)
            k = k with { CostGenMultiplier = WithGenMultiplier(k.CostGenMultiplier, 5, g5, c) };
        if (c.CostMultG6 is { } g6)
            k = k with { CostGenMultiplier = WithGenMultiplier(k.CostGenMultiplier, 6, g6, c) };
        if (c.AheadCostK is { } ak)
            k = k with { AheadCostK = ak };
        if (c.AheadCostPow is { } ap)
            k = k with { AheadCostPow = ap };
        if (c.AheadCostMax is { } am)
            k = k with { AheadCostMax = am };
        k.Validate();
        if (c.HcapGrowthPerYear is { } hk)
        {
            if (hk < Fx6.Zero)
                throw new ArgumentException("The Hcap growth k must not be negative.", nameof(c));
            i = i with { HcapGrowthPerYear = hk };
        }
        if (c.HcapGrowthMax is { } hmax)
        {
            if (hmax < Fx6.Zero)
                throw new ArgumentException("The Hcap growth limit must not be negative.", nameof(c));
            i = i with { HcapGrowthMax = hmax };
        }
        if (c.MasteryUpkeepMult is { } upkeep)
        {
            if (upkeep < Fx6.One)
                throw new ArgumentException("upkeep_mult must be at least 1.", nameof(c));
            i = i with { UpkeepMult = upkeep };
        }
        if (c.MasteryXProg is { } xProg)
        {
            if (xProg <= Fx6.Zero || xProg > Fx6.One)
                throw new ArgumentException("x_prog must be in (0; 1].", nameof(c));
            p = p with { Mastery = p.Mastery with { XProg = xProg } };
        }
        if (c.KappaQ10 is { } kappa)
        {
            if (kappa is < 0 or > 1024)
                throw new ArgumentException("κ (q10) must be in 0…1024.", nameof(c));
            p = p with { KappaQ10 = kappa };
        }
        if (c.Alpha is { } alpha)
        {
            if (alpha < Fx6.Zero)
                throw new ArgumentException("α must not be negative.", nameof(c));
            i = i with { Alpha = alpha };
        }
        if (!c.XHalfByTier.IsDefault)
        {
            if (c.XHalfByTier.Length != i.XHalfByTier.Length)
                throw new ArgumentException($"X½ needs {i.XHalfByTier.Length} values (tiers 3, 4, 5).", nameof(c));
            i = i with { XHalfByTier = c.XHalfByTier };
        }
        if (c.DeltaH is { } deltaH)
        {
            if (deltaH < Fx6.Zero || deltaH > Fx6.One)
                throw new ArgumentException("δ_H must be in [0; 1].", nameof(c));
            i = i with { DeltaH = deltaH };
        }
        if (c.CM is { } cm)
            i = i with { CM = cm };
        if (c.Layer == LayerControl.Lp && c.CapabilityTables is { } tables)
            p = p with { LpTDesign = tables.TDesign, LpRho = tables.Rho };
        return (k, i, p);
    }

    private static Fx6[] WithGenMultiplier(Fx6[] current, int gen, Fx6 value, SliceRunConfig c)
    {
        if (value <= Fx6.Zero)
            throw new ArgumentException($"The c_n multiplier of generation {gen} must be positive.", nameof(c));
        Fx6[] copy = [.. current];
        copy[gen] = value;
        return copy;
    }

    private static void ValidateCapabilityTables(CapabilityControlTables t)
    {
        // Curves are validated by their constructor (strict knots, yield in [0; 1], positive cost); here the shape of the set.
        if (t.Curves.IsDefault || t.Curves.Length != 3 || t.Curves.Any(c => c is null))
            throw new ArgumentException("CapabilityTables need one curve for each of the tiers 3, 4, 5.", nameof(t));
        if (t.TDesign.IsDefault || t.Rho.IsDefault || t.TDesign.Length != t.Rho.Length || t.TDesign.Any(x => x < 0) || t.Rho.Any(x => x < Fx6.Zero))
            throw new ArgumentException("CapabilityTables need T_design ≥ 0 and ρ ≥ 0 for each generation.", nameof(t));
    }

    /// <summary>
    /// The channel switches (spec §6.2): each one sets exactly one parameter to its "off" value; the culture rule is chosen separately
    /// (<see cref="SliceChannels.CultureR0"/>).
    /// </summary>
    public static (KnowledgeParams K, IndustryParams I, ProductsParams P) ApplyChannels(SliceChannels c, KnowledgeParams k, IndustryParams i, ProductsParams p)
    {
        if (c.HasFlag(SliceChannels.Alpha))
            i = i with { Alpha = Fx6.Zero };
        if (c.HasFlag(SliceChannels.Ramp))
            i = i with { Lambda0 = Fx6.One };
        if (c.HasFlag(SliceChannels.B))
            p = p with { LearningQ10 = 0 };
        if (c.HasFlag(SliceChannels.Eta))
            k = k with { Eta = Fx6.Zero };
        if (c.HasFlag(SliceChannels.KCatch))
            i = i with { KCatch = Fx6.Zero };
        if (c.HasFlag(SliceChannels.Sigma))
            i = i with { Sigma = Fx6.Zero };
        if (c.HasFlag(SliceChannels.KDiff))
            k = k with { KDiff = Fx6.Zero };
        if (c.HasFlag(SliceChannels.EffortZero))
            i = i with { EFull = Fx6.Zero };
        if (c.HasFlag(SliceChannels.KTr))
            i = i with { KTr = Fx6.Zero };
        if (c.HasFlag(SliceChannels.KQp))
            i = i with { KQp = Fx6.Zero };
        return (k, i, p);
    }

    /// <summary>
    /// The P5 grid (spec §7, #190): <c>h_max</c> and <c>k_catch</c> are scaled by ×0,5 (truncating the raw value) / ×2 (checked);
    /// the <c>k_diff</c> axis scales the price share <c>r = 1 − k_diff</c>, so <c>k_diff</c> stays below 1 (c_eff of a node known elsewhere is never zero).
    /// </summary>
    public static (KnowledgeParams K, IndustryParams I) ApplyGrid(GridCell cell, KnowledgeParams k, IndustryParams i)
    {
        static Fx6 Step(GridStep step, Fx6 v) => step switch
        {
            GridStep.Lo => Fx6.FromRaw(v.Raw / 2),
            GridStep.Hi => Fx6.FromRaw(checked(v.Raw * 2)),
            _ => v,
        };
        foreach (GridStep step in (GridStep[])[cell.KCatch, cell.KDiff, cell.HMax])
        {
            if (!Enum.IsDefined(step))
                throw new ArgumentOutOfRangeException(nameof(cell), (int)step, "The grid step is not defined.");
        }
        Fx6 kDiff = Fx6.One - Step(cell.KDiff, Fx6.One - k.KDiff);
        k = k with { KDiff = kDiff, HMax = Step(cell.HMax, k.HMax) };
        return (k, i with { KCatch = Step(cell.KCatch, i.KCatch) });
    }

    /// <summary>
    /// <c>EFFORT_SHARE</c> (spec §6.8): <c>share_D′ = x·share_D</c>, the other shares scaled by <c>(1 − share_D′)/(1 − share_D)</c> (floor, <see cref="Int128"/>),
    /// the rounding residue goes to procurement. [Предл.] The spec gives no rounding rule. Applied to the profiles and to the quality programme of P2;
    /// the arm X1 returns <paramref name="p"/> itself. A set of shares that is not valid is an error of the arm, not repaired.
    /// </summary>
    public static PolicyParams ApplyEffortShare(EffortShareArm arm, PolicyParams p)
    {
        if (arm == EffortShareArm.X1)
            return p;
        static BudgetShares Scale(EffortShareArm arm, BudgetShares s)
        {
            long d = s.Effort.Raw;
            long d2 = arm switch
            {
                EffortShareArm.X0 => 0,
                EffortShareArm.X05 => d / 2,
                EffortShareArm.X2 => checked(d * 2),
                _ => checked(d * 4),
            };
            Fx6 Part(Fx6 x) => Fx6.FromRaw((long)((Int128)x.Raw * (Fx6.Scale - d2) / (Fx6.Scale - d)));
            Fx6 research = Part(s.Research), cap = Part(s.Capability), quality = Part(s.Quality);
            var scaled = new BudgetShares(research, cap, Fx6.FromRaw(d2), Fx6.FromRaw(Fx6.Scale - d2 - research.Raw - cap.Raw - quality.Raw), quality);
            return scaled.IsValid ? scaled : throw new InvalidOperationException($"EFFORT_SHARE {arm}: the shares {scaled} are not valid.");
        }
        return p with { SharesByProfile = [.. p.SharesByProfile.Select(s => Scale(arm, s))], MassProgrammeShares = Scale(arm, p.MassProgrammeShares) };
    }

    /// <summary>The sale terms of an arm (spec A42.8): exactly one number changes.</summary>
    public static ProductsParams ApplySaleArm(SaleArm arm, ProductsParams p) => arm switch
    {
        SaleArm.SigmaLo => p with { SaleSigma = Fx6.FromRaw(150_000) },
        SaleArm.PhiFlat => p with { SalePhi = [Fx6.One, Fx6.One, Fx6.One] },
        SaleArm.QuotaLo => p with { SaleQuota = Fx6.FromRaw(50_000) },
        SaleArm.QuotaHi => p with { SaleQuota = Fx6.FromRaw(200_000) },
        SaleArm.ChiOff => p with { SaleChiOff = true },
        _ => p,
    };

    /// <summary>Hash of the column schema: names and types in table order. A layout change without a <see cref="SchemaVersion"/> bump fails a test.</summary>
    public string SchemaFingerprint()
    {
        using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        foreach (Column c in Table.Columns)
            hash.AppendData(Encoding.UTF8.GetBytes(c.Name + ":" + (c is IntColumn ? "i" : "l") + "\n"));
        hash.AppendData(BitConverter.GetBytes(Table.RowCount));
        return Convert.ToHexStringLower(hash.GetHashAndReset());
    }

    private void StartVectors(ScenarioData s, out ImmutableArray<int> actorNumber,
        out ImmutableArray<Fx6> budget0, out ImmutableArray<Fx6> growth,
        out ImmutableArray<int> forced)
    {
        actorNumber = [.. Enumerable.Range(0, s.ActorCount)];
        budget0 = s.BudgetIndex;
        growth = s.GrowthPa;
        int[] f = [.. Enumerable.Repeat(-1, s.ActorCount)];
        if (Config.ProfileCell is int cell)
        {
            var (usa, gbr, sun) = PolicyRules.ProfilesOfCell(cell);
            (int Index, PolicyProfile Profile)[] great = [(s.ActorIndex("USA"), usa), (s.ActorIndex("GBR"), gbr), (s.ActorIndex("SUN"), sun)];
            foreach ((int index, PolicyProfile profile) in great)
            {
                if (index < 0)
                    throw new InvalidOperationException("The factorial plan needs the actors USA, GBR and SUN.");
                f[index] = (int)profile;
            }
        }
        forced = [.. f];
    }

    // run.*: the configuration of the run as columns (every row holds the same value), so it is hashed and saved with the state (ADR-0013 п. 4).
    private void RegisterRunColumns()
    {
        int rows = Table.RowCount;
        static long[] Fill(int n, long v) => [.. Enumerable.Repeat(v, n)];
        // The effective seed of each stream, not the run seed: under FIX_* the fixed source has the same value for every seed, so FIX_ALL gives
        // one trajectory and one hash. The START stream is used only by START_PERT.
        Table.AddLong("run.seed.know").Load(Fill(rows, unchecked((long)Streams.Know.Seed)));
        Table.AddLong("run.seed.events").Load(Fill(rows, unchecked((long)Streams.Events.Seed)));
        Table.AddLong("run.seed.ai").Load(Fill(rows, unchecked((long)Streams.Ai.Seed)));
        Table.AddLong("run.seed.start").Load(Fill(rows, Config.Start == StartVariant.Perturbed ? unchecked((long)Streams.Start.Seed) : 0));
        Table.AddInt("run.fix").Load([.. Enumerable.Repeat((Config.FixK ? 1 : 0) | (Config.FixE ? 2 : 0) | (Config.FixA ? 4 : 0), rows)]);
        Table.AddInt("run.start").Load([.. Enumerable.Repeat((int)Config.Start, rows)]);
        // Only a run on the RHMS_OFF data set carries this column, so every other hash is that of a build without the switch.
        if (Config.SkipStartValidation)
            Table.AddInt("run.skip_s2").Load([.. Enumerable.Repeat(1, rows)]);
        // Intelligence is part of the state: the flag and the hash of its parameters (they are outside the data hash).
        if (Config.Intelligence)
        {
            Table.AddInt("run.intel").Load([.. Enumerable.Repeat(1, rows)]);
            Table.AddLong("run.intel.data").Load(Fill(rows, BitConverter.ToInt64(Convert.FromHexString(IntelDataHash)[..8])));
        }
        // Institutes: the flag is in the config fingerprint; their data hash is outside the data hash.
        if (Config.Institutes)
        {
            Table.AddLong("run.inst.data").Load(Fill(rows, BitConverter.ToInt64(Convert.FromHexString(Data.Institutes.Hash)[..8])));
            // The controlled actor changes whose institutes the AI runs, so it is part of the state identity from the first hash.
            Table.AddInt("run.inst.player").Load([.. Enumerable.Repeat(Config.PlayerActor ?? -1, rows)]);
            if (SlotsOn)
                Table.AddInt("run.slots").Load([.. Enumerable.Repeat(1, rows)]);
        }
        Table.AddInt("run.cell").Load([.. Enumerable.Repeat(Config.ProfileCell ?? -1, rows)]);
        Table.AddInt("run.ai").Load([.. Enumerable.Repeat((Config.ProductAi ? 1 : 0) | (Config.Derive ? 2 : 0), rows)]);
        // T6D_OFF / LIC_OFF / lic_knows are part of the state, so a switch cannot give the hash of main.
        Table.AddInt("run.t6d").Load([.. Enumerable.Repeat((Config.LicOff ? 1 : 0) | (Config.T6dOff ? 2 : 0) | (Config.LicKnows ? 4 : 0), rows)]);
        // The market is part of the state, so a run with it cannot give the hash of main; a run without it adds nothing.
        if (Config.LicenceMarket)
            Table.AddInt("run.market").Load([.. Enumerable.Repeat(1, rows)]);
        Table.AddInt("run.channels").Load([.. Enumerable.Repeat((int)Config.Channels, rows)]);
        // Bit 12 = LINE_CLOSE YPROD (F17b) of a run with the product AI; it is clear for ADMIT and for a player-script run, so their hashes are those of the build before F17b.
        int lineCloseBit = Config.ProductAi && Config.LineClose == LineCloseRule.YProd ? 1 << 12 : 0;
        Table.AddInt("run.fleet").Load([.. Enumerable.Repeat((int)Config.FleetArm | ((int)Config.FleetLineCond << 4) | ((int)Config.SaleArm << 8) | lineCloseBit, rows)]);
        // TOOLING_TARGET and its numbers are part of the hash; V0 (the ablation arm) adds nothing, so its trajectory and hash are those of a build before V5 became the default.
        ToolingTargetSpec tt = Config.ToolingTarget;
        if (tt.Variant != ToolingTarget.V0)
        {
            Table.AddInt("run.tooling").Load([.. Enumerable.Repeat((int)tt.Variant, rows)]);
            Table.AddLong("run.tooling.rho_max").Load(Fill(rows, tt.RhoMax.Raw));
            Table.AddLong("run.tooling.h_lo").Load(Fill(rows, tt.HLo.Raw));
            Table.AddLong("run.tooling.h_hi").Load(Fill(rows, tt.HHi.Raw));
            Table.AddLong("run.tooling.m_lead").Load(Fill(rows, tt.MLead.Raw));
            Table.AddLong("run.tooling.h_hi_b").Load(Fill(rows, tt.HHiControl.Raw));
        }
        // POOL_ORDER and k_cap (Lab only) are part of the hash when they are not the defaults CAN and 1, so a default run carries neither column.
        if (tt.PoolOrder != PoolOrder.Can)
            Table.AddInt("run.tooling.pool").Load([.. Enumerable.Repeat((int)tt.PoolOrder, rows)]);
        if (tt.KCap != Fx6.One)
            Table.AddLong("run.tooling.k_cap").Load(Fill(rows, tt.KCap.Raw));
        // Layer, grid and effort-share are part of the hash when they are not main, so a default run carries none of these columns.
        if (Config.Layer != LayerControl.Full)
            Table.AddInt("run.layer").Load([.. Enumerable.Repeat((int)Config.Layer, rows)]);
        if (Config.LkTables is { } tables)
            Table.AddLong("run.layer.tables").Load(Fill(rows, TablesDigest(tables)));
        // «К» parameters and the L_C/L_P tables: a column only for a value that is not the default (§8.1), so main keeps its hash.
        RegisterCalibrationColumns(rows);
        // A41 options (#244): a column only for a value that is not the default (SLOT, P2+P3), so main carries none (ADR-0013 п. 4).
        if (Config.PilotForm != PilotForm.Slot || Config.PilotProfiles != PilotProfileSet.P2P3)
            Table.AddInt("run.a41").Load([.. Enumerable.Repeat((int)Config.PilotForm * 2 + (int)Config.PilotProfiles, rows)]);
        // A budget-rule variant is part of the state; NOW adds nothing, so its hash is that of a build without the switch.
        if (Config.BudgetRule != BudgetRule.Now)
            Table.AddInt("run.budget_rule").Load([.. Enumerable.Repeat((int)Config.BudgetRule, rows)]);
        if (Config.Grid.Code != 0)
            Table.AddInt("run.grid").Load([.. Enumerable.Repeat(Config.Grid.Code, rows)]);
        // The mastery arms are part of the state; Main adds nothing.
        if (Config.MasteryRules != MasteryRules.Main)
            Table.AddInt("run.mastery").Load([.. Enumerable.Repeat((int)Config.MasteryRules, rows)]);
        if (Config.EffortShare != EffortShareArm.X1)
            Table.AddInt("run.effort_share").Load([.. Enumerable.Repeat((int)Config.EffortShare, rows)]);
        Table.AddLong("run.scenario").Load(Fill(rows, BinaryPrimitives.ReadInt64LittleEndian(Convert.FromHexString(Scenario.Hash.AsSpan(0, 16)))));
    }

    private void RegisterCalibrationColumns(int rows)
    {
        SliceRunConfig c = Config;
        void Add(string name, long v) => Table.AddLong(name).Load([.. Enumerable.Repeat(v, rows)]);
        if (c.CostDivisor != Fx6.One)
            Add("run.k.c_n_div", c.CostDivisor.Raw);
        if (c.ThetaStart is { } theta)
            Add("run.k.theta_start", theta.Raw);
        if (c.HMax is { } hMax)
            Add("run.k.h_max", hMax.Raw);
        if (c.KappaQ10 is { } kappa)
            Add("run.k.kappa_q10", kappa);
        if (c.Alpha is { } alpha)
            Add("run.k.alpha", alpha.Raw);
        if (!c.XHalfByTier.IsDefault)
        {
            for (int t = 0; t < c.XHalfByTier.Length; t++)
                Add($"run.k.x_half.{t + 3}", c.XHalfByTier[t].Raw);
        }
        if (c.CostMultG5 is { } g5)
            Add("run.k.cost_mult_g5", g5.Raw);
        if (c.CostMultG6 is { } g6)
            Add("run.k.cost_mult_g6", g6.Raw);
        if (c.AheadCostK is { } ak)
            Add("run.k.ahead_k", ak.Raw);
        if (c.AheadCostPow is { } ap)
            Add("run.k.ahead_pow", ap);
        if (c.AheadCostMax is { } am)
            Add("run.k.ahead_max", am.Raw);
        if (!c.ResearchWeightByDiscipline.IsDefault)
        {
            for (int d = 0; d < ResearchWeight.Length; d++)
                Add($"run.k.disc_weight.{Graph.DisciplineNames[d]}", ResearchWeight[d].Raw);
        }
        if (c.HcapGrowthPerYear is { } hk)
            Add("run.k.hcap_k", hk.Raw);
        if (c.HcapGrowthMax is { } hmax)
            Add("run.k.hcap_max", hmax.Raw);
        if (c.MasteryXProg is { } xProg)
            Add("run.k.x_prog", xProg.Raw);
        if (c.MasteryUpkeepMult is { } upkeep)
            Add("run.k.upkeep_mult", upkeep.Raw);
        if (c.DeltaH is { } deltaH)
            Add("run.k.delta_h", deltaH.Raw);
        if (c.CM is { } cm)
            Add("run.k.c_m", cm.Raw);
        if (c.CapabilityTables is { } tables)
            Add("run.layer.capability", CapabilityDigest(tables));
    }

    // First 8 bytes of SHA-256 over the curves (tau, yield, unit cost per knot, per tier), then T_design and rho (little-endian).
    private static long CapabilityDigest(CapabilityControlTables t)
    {
        using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        var buf = new byte[8];
        void Put(long v)
        {
            BinaryPrimitives.WriteInt64LittleEndian(buf, v);
            hash.AppendData(buf);
        }
        foreach (CapabilityCurve curve in t.Curves)
        {
            Put(curve.Tau.Length);
            for (int i = 0; i < curve.Tau.Length; i++)
            {
                Put(curve.Tau[i]);
                Put(curve.Yield[i].Raw);
                Put(curve.UnitCost[i].Raw);
            }
        }
        Put(t.TDesign.Length);
        foreach (int d in t.TDesign)
            Put(d);
        foreach (Fx6 r in t.Rho)
            Put(r.Raw);
        return BinaryPrimitives.ReadInt64LittleEndian(hash.GetHashAndReset());
    }

    private static LkTables CopyTables(LkTables t)
    {
        var copy = new LkTables(t.ActorCount, t.MaxNodeNumber);
        t.PCens.CopyTo(copy.PCens, 0);
        t.Mean.CopyTo(copy.Mean, 0);
        t.HalfWidth.CopyTo(copy.HalfWidth, 0);
        t.Delta.CopyTo(copy.Delta, 0);
        return copy;
    }

    // First 8 bytes of SHA-256 over ActorCount, MaxNodeNumber (int32), PCens.Raw, Mean, HalfWidth, Delta (little-endian, in this order).
    private static long TablesDigest(LkTables t)
    {
        var bytes = new byte[8 + t.PCens.Length * 8 + (t.Mean.Length + t.HalfWidth.Length + t.Delta.Length) * 4];
        BinaryPrimitives.WriteInt32LittleEndian(bytes.AsSpan(0), t.ActorCount);
        BinaryPrimitives.WriteInt32LittleEndian(bytes.AsSpan(4), t.MaxNodeNumber);
        int pos = 8;
        foreach (Fx6 v in t.PCens)
        {
            BinaryPrimitives.WriteInt64LittleEndian(bytes.AsSpan(pos), v.Raw);
            pos += 8;
        }
        foreach (int[] array in new[] { t.Mean, t.HalfWidth, t.Delta })
        {
            foreach (int v in array)
            {
                BinaryPrimitives.WriteInt32LittleEndian(bytes.AsSpan(pos), v);
                pos += 4;
            }
        }
        return BinaryPrimitives.ReadInt64LittleEndian(SHA256.HashData(bytes));
    }
}
