using System.Collections.Immutable;
using Singularity.Core.Intelligence;
using Singularity.Core.Policy;
using Singularity.Core.Products;
using Singularity.Kernel;

namespace Singularity.Core.Commands;

/// <summary>
/// Class of a command source (ADR-0014 п. 2): the fixed order at equal <c>apply_tick</c>, the player first. Part of the journal
/// schema: a change of the numbers or of the order is a change of the format (SLICE_COMPOSITION О-2).
/// </summary>
public enum SourceClass
{
    Player = 0,

    /// <summary>A Lab harness (the FORCE proxy, §6.8): an external source, not the AI.</summary>
    Harness = 1,

    /// <summary>Decisions of the AI; they are <c>pol.*</c> columns, never journal entries: Submit refuses this class. It keeps the key order complete.</summary>
    Ai = 2,
}

/// <summary>
/// Order key of a command (ADR-0014 п. 2): <c>(apply_tick, source_class, source_id, local_n)</c>. <c>local_n</c> is the number
/// of the command at its source, set by the sender and kept in the command itself.
/// </summary>
public readonly record struct CommandKey(long ApplyTick, SourceClass Source, int SourceId, int LocalN) : IComparable<CommandKey>
{
    public int CompareTo(CommandKey other)
    {
        int c = ApplyTick.CompareTo(other.ApplyTick);
        if (c != 0)
            return c;
        c = ((int)Source).CompareTo((int)other.Source);
        if (c != 0)
            return c;
        c = SourceId.CompareTo(other.SourceId);
        return c != 0 ? c : LocalN.CompareTo(other.LocalN);
    }

    public static bool operator <(CommandKey a, CommandKey b) => a.CompareTo(b) < 0;
    public static bool operator >(CommandKey a, CommandKey b) => a.CompareTo(b) > 0;
    public static bool operator <=(CommandKey a, CommandKey b) => a.CompareTo(b) <= 0;
    public static bool operator >=(CommandKey a, CommandKey b) => a.CompareTo(b) >= 0;
}

public enum CommandKind
{
    SetBudgetShares = 0,
    SetEffortFocus = 1,
    ComposeDesign = 2,
    DeriveDesign = 3,
    StartSeries = 4,
    CloseLine = 5,
    CancelDesign = 6,
    RetireCohort = 7,
    SellCohort = 8,
    StartMasteryProgramme = 9,
    CancelMasteryProgramme = 10,
    FundProgramme = 11,
    BuyLicence = 12,
    OfferLicence = 13,
    RefuseProposal = 14,
    SetPriorityNode = 15,
    BuildInstitute = 16,
    AssignNode = 17,
    Unassign = 18,
    ReorderQueue = 19,
    SetFocus = 20,
    CancelBuild = 21,
    ApplyQueues = 22,
}

/// <summary>
/// A typed external command of the slice (ADR-0014 п. 3; contract §5). Arguments are integers, <see cref="Fx6"/> and <see cref="DesignHandle"/> (a pair of integers); a command about a design always names it by handle (ADR-0005 p. 3).
/// Only commands with a consumer in the current build exist; AI decisions are not commands (they are <c>pol.*</c> columns).
/// </summary>
public abstract record SliceCommand(int Actor)
{
    public abstract CommandKind Kind { get; }
}

/// <summary>
/// <c>set_budget_shares</c>: R / capability / D / procurement / QP and, in a run with intelligence, the seventh item security; sums to exactly 1 (validated at Submit).
/// <paramref name="Targets"/> (intelligence only, TASK-0160): at most three targets with a mode; <c>default</c> keeps the plan in force (the AI plan, or the last one the
/// player set), an empty array sets "no targets". It travels with the shares so the command set has no new family (ADR-0027 draft).
/// </summary>
public sealed record SetBudgetShares(int Actor, BudgetShares Shares, ImmutableArray<IntelTarget> Targets = default) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.SetBudgetShares;
}

/// <summary>
/// <c>set_effort_focus</c>: up to three process numbers in priority order, no repeats (contract §3.1). Player only; the AI has no focus.
/// An empty list clears the focus.
/// </summary>
public sealed record SetEffortFocus(int Actor, ImmutableArray<int> Processes) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.SetEffortFocus;
}

/// <summary><c>compose_design(g*, alts[5])</c>: one layout-global alternative index per slot.</summary>
public sealed record ComposeDesign(int Actor, int Generation, ImmutableArray<int> Alts) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.ComposeDesign;
}

/// <summary><c>derive(parent, alts[5])</c>: −1 = unchanged slot. <paramref name="Parent"/> is the handle of the parent project (ADR-0005 p. 3).</summary>
public sealed record DeriveDesign(int Actor, DesignHandle Parent, ImmutableArray<int> Alts) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.DeriveDesign;
}

/// <summary>
/// <c>start_series(design, rate, force)</c>. <c>force = true</c> is allowed for the player and a harness only (#94, A36): the AI
/// never sends commands at all (<see cref="SourceClass.Ai"/> is refused at Submit).
/// </summary>
public sealed record StartSeries(int Actor, DesignHandle Design, Fx6 Rate, bool Force) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.StartSeries;
}

/// <summary><c>close_line(design)</c>: stage С → В.</summary>
public sealed record CloseLine(int Actor, DesignHandle Design) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.CloseLine;
}

/// <summary>
/// <c>refuse_proposal(design, close)</c> (TASK-0153, #479): the player refuses the adviser's proposal to open (or, with <paramref name="Close"/>, to close) the line of the
/// design; the adviser stays silent about it for the refusal period. The silence is kept per design slot, whatever the generation of the project in it (a new project in the slot is silenced too). Accepting a proposal is an ordinary <see cref="StartSeries"/> or <see cref="CloseLine"/> with the proposal's handle.
/// Valid only in a run with an adviser for the actor.
/// </summary>
public sealed record RefuseProposal(int Actor, DesignHandle Design, bool Close) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.RefuseProposal;
}

/// <summary>
/// <c>cancel_design(design)</c> (contract §4.4e, F14): an own project in П or О becomes «снят». The player may send it any time; the AI only by the
/// rule A40 (a policy decision in <c>pol.*</c>, not a journal command).
/// </summary>
public sealed record CancelDesign(int Actor, DesignHandle Design) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.CancelDesign;
}

/// <summary>
/// <c>retire_cohort(design, n)</c> (contract r6 §4.4f, #141): <c>n</c> units of a project in С or В leave the fleet without money, the oldest first.
/// The player and the AI send the same command (the AI's are <c>pol.*</c> columns). Checks that need the state are the layer's (<c>BAD_RETIRE</c>).
/// </summary>
/// <param name="Acknowledged">
/// The player has seen the warning (#437): without it the session refuses a retirement that lowers the best generation in service with
/// <see cref="CommandRefusal.NeedsConfirmation"/>. The layer ignores it; it is part of the command so that the log replays the same way.
/// </param>
public sealed record RetireCohort(int Actor, DesignHandle Design, int N, bool Acknowledged = false) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.RetireCohort;
}

/// <summary>
/// <c>sell_cohort(design, n)</c> (contract r6 §4.4f, #142): <c>n</c> units of a project in В go to buyers outside the slice for money, the oldest first.
/// Checks that need the state are the layer's (<c>BAD_SELL</c>).
/// </summary>
public sealed record SellCohort(int Actor, DesignHandle Design, int N) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.SellCohort;
}

/// <summary>
/// <c>start_mastery_programme(process, mode)</c> (TASK-0134, production-mastery.md §1a, §5; «Обучение персонала: процесс X»): <paramref name="Abroad"/> sends
/// specialists to a country that has mastered the process (the existing catch-up), else the programme runs on the own pilot site. Checked at
/// application by the same function the AI uses; a refusal carries a <c>why_not</c> code.
/// </summary>
public sealed record StartMasteryProgramme(int Actor, int ProcessNumber, bool Abroad) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.StartMasteryProgramme;
}

/// <summary><c>cancel_mastery_programme(process)</c>: frees the slot and the money of <c>D</c>; the input stops with the next month.</summary>
public sealed record CancelMasteryProgramme(int Actor, int ProcessNumber) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.CancelMasteryProgramme;
}

/// <summary>
/// <c>fund_programme(node, amount)</c> (PLAYER_LEVERS_WAVE1 §A2, #471): a one-off payment from the reserve into the progress of a research node of the actor's
/// frontier. It goes through the same <c>c_eff</c> as the monthly money (ahead-of-time multiplier included), with the return <c>1/(1+k)</c>, <c>k</c> = earlier
/// programmes on the node. One per actor and month. <paramref name="Node"/> is the node number of the data.
/// </summary>
public sealed record FundProgramme(int Actor, int Node, Fx6 Amount) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.FundProgramme;
}

/// <summary>
/// <c>buy_licence(seller, gen)</c> (TASK-0152, the licence market): the seller's own serial project of that engine generation, at the seller's asking price. The deal is
/// checked now (<see cref="CommandRefusal.LicenceRefused"/> names the reason) and queued; it is validated again and paid when the month begins.
/// </summary>
public sealed record BuyLicence(int Actor, int Seller, int Gen) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.BuyLicence;
}

/// <summary>
/// <c>offer_licence(gen, m, circle)</c>: the multiplier of the asking price (<c>m × reference</c>, <c>m</c> in [0,5; 2]) and who may buy, for the actor's own serial project of
/// the generation. Standing until changed.
/// </summary>
public sealed record OfferLicence(int Actor, int Gen, Fx6 M, SaleCircle Circle) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.OfferLicence;
}

/// <summary>
/// <c>set_priority_node(slot, node)</c> (research-institutes-priorities §4): the institute in <paramref name="Slot"/> of the actor works on the node first (money first, bonus of its
/// level in the area). <paramref name="Slot"/> is the position of the institute among those of the actor (<see cref="Singularity.Core.Institutes.InstituteHandle"/>), <paramref name="Node"/> the node number of the data.
/// A standing order: it stays until the node is known.
/// </summary>
public sealed record SetPriorityNode(int Actor, int Slot, int Node) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.SetPriorityNode;
}

/// <summary>
/// <c>build_institute(slot)</c> (research-institutes-priorities §8, #491): starts the project of the candidate institute in <paramref name="Slot"/>. It takes a share of the research
/// money while it runs and opens the institute (a slot, capacity, upkeep) after its months. Not before <c>ref_year − 10</c>; a small country builds at most 3 levels per project.
/// </summary>
public sealed record BuildInstitute(int Actor, int Slot) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.BuildInstitute;
}

/// <summary>
/// <c>assign_node(slot, node)</c> (slot model, SCIENCE_SLOTS §12): the node goes to the list of the institute in <paramref name="Slot"/>: the active place when the list is empty, else
/// the end of the queue (at most 5). A node stands in one list of an actor.
/// </summary>
/// <paramref name="Acknowledged"/>: the player confirms a start that the money will not cover (less than 60 % of what the slots ask, §1.2); without it the command is answered <c>NeedsConfirmation</c>.
public sealed record AssignNode(int Actor, int Slot, int Node, bool Acknowledged = false) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.AssignNode;
}

/// <summary><c>unassign(slot, node)</c>: the node leaves the list of the slot; the active node leaving is a replacement (its progress stays with the node, the focus ends).</summary>
public sealed record Unassign(int Actor, int Slot, int Node) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.Unassign;
}

/// <summary><c>reorder_queue(slot, order)</c>: the queued nodes of the slot in a new order (a permutation of the list's nodes).</summary>
public sealed record ReorderQueue(int Actor, int Slot, ImmutableArray<int> Order) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.ReorderQueue;
}

/// <summary>
/// <c>set_focus(slot, level, fromReserve)</c> (O-088, the slot model's paid acceleration, also called BuyFocus): level 0 off, 1 and 2 faster and dearer for the node the slot works on.
/// </summary>
/// <c>Node</c> (0 = any) is the node the buyer was quoted: the order is refused when the slot works on another node when it applies.
public sealed record SetFocus(int Actor, int Slot, int Level, bool FromReserve, int Node = 0) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.SetFocus;
}

/// <summary>
/// <c>cancel_build(slot)</c> (O-090): the running project of the institute stops and takes no more money; what it was paid stays spent and is not returned
/// (a later <c>build_institute</c> continues from it).
/// </summary>
public sealed record CancelBuild(int Actor, int Slot) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.CancelBuild;
}

/// <summary>The list of one institute in an <see cref="ApplyQueues"/> plan: the active node first, then the queue.</summary>
public readonly record struct QueuePlan(int Slot, ImmutableArray<int> Nodes);

/// <summary>
/// <c>apply_queues(plan)</c> (§4.3, #562): the player's lists of several institutes replaced at once by a plan the game proposed (<c>SuggestQueues</c>) and the player confirmed or edited.
/// A node stands once in the plan; the institutes not in the plan keep their lists. <paramref name="Acknowledged"/> confirms the starts the plan makes when the money will cover less than 60 %
/// of what the institutes ask (as for <see cref="AssignNode"/>, O-096).
/// </summary>
public sealed record ApplyQueues(int Actor, ImmutableArray<QueuePlan> Plan, bool Acknowledged = false) : SliceCommand(Actor)
{
    public override CommandKind Kind => CommandKind.ApplyQueues;
}

/// <summary>An accepted command with its key: one line of <c>commands.log</c>.</summary>
public readonly record struct LoggedCommand(CommandKey Key, SliceCommand Command);
