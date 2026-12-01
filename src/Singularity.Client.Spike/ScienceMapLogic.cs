#nullable enable
using System;
using System.Collections.Generic;
using System.Collections.Immutable;
using System.Linq;
using Singularity.Core.Commands;
using Singularity.Core.Data;
using Singularity.Kernel;
using Singularity.Session;

namespace Singularity.Client.Spike;

public enum SlotKind { Free, Busy, Building, Unavailable }

/// <summary>One card of the institute strip (spec tech-map-stage1 §3). Numbers are those of the view, only rounded for the eye.</summary>
public readonly record struct StripSlot(int Slot, SlotKind Kind, string Id, int FocusLevel, int Queued, int Active, int ProgressPercent, int MonthsLeft, int BuildDone, int BuildLeft);

/// <summary>A direction tag of a node against one institute: the level is the institute's level in that direction (0 = none).</summary>
public readonly record struct DirPart(string Tag, int Direction, bool Main, int Level);

/// <summary>Overlap of a node with one institute: «2 of 3: PRP 4 · MET 3».</summary>
public readonly record struct OverlapInfo(int Matching, int Total, ImmutableArray<DirPart> Parts);

public enum AssignWhy { None, Known, NoInstitute, NotInFrontier, AlreadyAssigned, QueueFull }

/// <summary>Why «Research in an institute» is off (spec §4.3); <see cref="Arg"/> is a slot (AlreadyAssigned) or a node number (NotInFrontier: the first missing requirement; 0 = unknown).</summary>
public readonly record struct AssignState(AssignWhy Why, int Arg = 0) { public bool Enabled => Why == AssignWhy.None; }

/// <summary>A row of the focus selector: level, months and the extra price over level 0, as the session quotes them.</summary>
public readonly record struct FocusRow(int Level, int Months, double Extra, double Flow);

/// <summary>Pure rules of the tech map stage 1 (TASK-0192): no Godot, no simulation maths; the session gives the numbers, this only chooses what to show and how.</summary>
public static class ScienceMapLogic
{
    public const int StripSlots = 6;
    public const int FocusMax = 2;

    static readonly string[] Tags = { "AER", "PRP", "MET", "MAT", "CHM", "STR", "MFG", "ELE", "SEN", "CTL", "NUC", "ORD", "SPC" };

    /// <summary>Three-letter tag of a direction number (order of <see cref="Directions.Ids"/>); "???" outside it.</summary>
    public static string Tag(int direction) => (uint)direction < (uint)Tags.Length ? Tags[direction] : "???";

    static int Ceil(Fx6 v) => v <= Fx6.Zero ? 0 : (int)((v.Raw + Fx6.Scale - 1) / Fx6.Scale);

    /// <summary>The state of an institute for the strip. <paramref name="month"/> is the month of the view.</summary>
    public static StripSlot Strip(InstituteView v, long month)
    {
        int queued = v.Queue.IsDefault ? 0 : v.Queue.Length;
        if (v.Standing)
        {
            SlotKind kind = v.Active > 0 ? SlotKind.Busy : SlotKind.Free;
            int left = Ceil(v.MonthsLeft);
            // The progress as the session publishes it (a share of the node), never months worked worked out from it (ui.md: no inference of a simulation value).
            int percent = v.Active > 0 ? (int)Math.Clamp(v.ActiveProgress.Raw * 100 / Fx6.Scale, 0, 100) : 0;
            return new StripSlot(v.Slot, kind, v.Id, v.FocusLevel, queued, v.Active, percent, left, 0, 0);
        }
        if (v.BuildStart >= 0)
        {
            int total = v.BuildMonths;
            int done = (int)Math.Clamp(month - v.BuildStart, 0, total);
            return new StripSlot(v.Slot, SlotKind.Building, v.Id, 0, 0, 0, 0, 0, done, total - done);
        }
        return new StripSlot(v.Slot, SlotKind.Unavailable, v.Id, 0, 0, 0, 0, 0, 0, 0);
    }

    /// <summary>Institutes standing with no node to work on: the one count the strip header, the cards and the banner all use (never the separate counter of the view).</summary>
    public static int FreeCount(ImmutableArray<InstituteView> views)
    {
        int n = 0;
        foreach (var v in views) if (v.Standing && v.Active == 0) n++;
        return n;
    }

    /// <summary>The «an institute is free» banner shows only while an institute is free in the same view the strip shows (it stayed on with «free: 0»).</summary>
    public static bool NoticeVisible(bool flagged, ImmutableArray<InstituteView> views) => flagged && FreeCount(views) > 0;

    /// <summary>A number that changes whenever anything the strip, the card table or the queue panel shows changes (FNV-1a over the fields); equal views give equal numbers. Used to rebuild them together, from one view.</summary>
    public static long Signature(ImmutableArray<InstituteView> views)
    {
        unchecked
        {
            long h = (long)0xcbf29ce484222325;
            void Add(long x) { h = (h ^ x) * 0x100000001b3; }
            foreach (var v in views)
            {
                Add(v.Slot); Add(v.Standing ? 1 : 0); Add(v.Active); Add(v.FocusLevel); Add(v.BuildStart); Add(v.BuildMonths); Add(v.MonthsLeft.Raw); Add(v.ActiveProgress.Raw);
                if (!v.Queue.IsDefault) foreach (int q in v.Queue) Add(q);
                Add(-1);
            }
            return h;
        }
    }

    /// <summary>Decimals for a money figure: the prices of the model are 0.3…8 units early on, so whole numbers read «0 units» (the first frame showed it).</summary>
    public static int PriceDecimals(double v) => v >= 100 ? 0 : v >= 10 ? 1 : 2;

    /// <summary>Millions of 1990 dollars of an amount in index units, by the factor the session publishes (<see cref="MoneyDisplay"/>).</summary>
    public static double Millions(double index) => index * MoneyDisplay.UsdMillion1990PerIndex.ToDouble();

    /// <summary>Whether an amount of millions reads in billions (1000 and over).</summary>
    public static bool InBillions(double millions) => millions >= 1000;

    /// <summary>The text cut to <paramref name="maxChars"/> with an ellipsis, so a card never grows wider than its slot.</summary>
    public static string FitText(string s, int maxChars) => s.Length <= maxChars ? s : maxChars <= 1 ? "…" : s[..(maxChars - 1)].TrimEnd() + "…";

    /// <summary>The cards of a page as a range for the label «1–6 of 7» (one-based, inclusive).</summary>
    public static (int From, int To, int Total) PageRange(int total, int page, int perPage = StripSlots)
    {
        var (first, count) = Page(total, page, perPage);
        return (count == 0 ? 0 : first + 1, first + count, total);
    }

    /// <summary>The window of cards of a page: the strip shows six, the rest is paged, never squeezed.</summary>
    public static (int First, int Count) Page(int total, int page, int perPage = StripSlots)
    {
        perPage = Math.Clamp(perPage, 1, StripSlots);
        int pages = Math.Max(1, (total + perPage - 1) / perPage);
        int p = Math.Clamp(page, 0, pages - 1);
        return (p * perPage, Math.Min(perPage, Math.Max(0, total - p * perPage)));
    }

    public static int PageCount(int total, int perPage = StripSlots) { perPage = Math.Clamp(perPage, 1, StripSlots); return Math.Max(1, (total + perPage - 1) / perPage); }

    /// <summary>Cards that fit a strip of <paramref name="widthDu"/> (A9: the strip never overflows its column at 125 % or 150 %): 1..6, the rest is paged.</summary>
    public static int PerPage(float widthDu, float cardDu, float gapDu, float marginDu) =>
        Math.Clamp((int)MathF.Floor((widthDu - marginDu + gapDu) / (cardDu + gapDu)), 1, StripSlots);

    /// <summary>What the primary button of a node card does: with institutes to choose from it moves the focus to their table (the order is sent by the chosen row), never an order by itself.</summary>
    public enum PrimaryAction { None, FocusTable }
    public static PrimaryAction Primary(bool enabled, int candidates) => enabled && candidates > 0 ? PrimaryAction.FocusTable : PrimaryAction.None;

    /// <summary>True when the inspector must be rebuilt for a new reply: another node or another goal (a goal-only reply keeps the node, and must not leave «waiting for the figures»).</summary>
    public static bool InspectorStale(int node, int shownNode, int goal, int shownGoal) => node != shownNode || goal != shownGoal;

    /// <summary>The route of the map when the session's path is known: the base route (the why-not links) plus exactly the rows of the path, not the closure of every alternative.</summary>
    public static bool[] RouteWithPath(bool[] baseRoute, IReadOnlyList<int> pathRows)
    {
        var r = (bool[])baseRoute.Clone();
        foreach (int row in pathRows) if ((uint)row < (uint)r.Length) r[row] = true;
        return r;
    }

    /// <summary>The «start anyway» button belongs to one refused command: the last result is that command's own, a science order and a refusal for confirmation, and its acknowledged twin is kept.</summary>
    public static bool ConfirmBelongs(string labelKey, string reason, object? lastCommand, object? sentCommand, bool haveAck) =>
        haveAck && labelKey == "cmd.sci" && reason == "NeedsConfirmation" && lastCommand != null && ReferenceEquals(lastCommand, sentCommand);

    /// <summary>The coverage the session names in the warning of an accepted order ("accepted; the money covers only 45 % of ..."), or null when the order carried none.</summary>
    public static string? WarnPercent(string message)
    {
        const string head = "accepted; the money covers only ";
        if (!message.StartsWith(head, StringComparison.Ordinal)) return null;
        int end = message.IndexOf(" of ", head.Length, StringComparison.Ordinal);
        return end < 0 ? null : message[head.Length..end];
    }

    /// <summary>The draft without the topics that left the live path while the sheet was open (an institute finished them): the whole plan must not be refused for a row the player cannot see.</summary>
    public static ImmutableArray<QueuePlan> LivePlan(ImmutableArray<QueuePlan> draft, PathView? path)
    {
        if (path == null) return draft;
        var b = ImmutableArray.CreateBuilder<QueuePlan>(draft.Length);
        foreach (var q in draft)
        {
            var keep = ImmutableArray.CreateBuilder<int>();
            foreach (int node in q.Nodes) { bool live = false; foreach (var pn in path.Nodes) if (pn.Node == node) { live = true; break; } if (live) keep.Add(node); }
            b.Add(new QueuePlan(q.Slot, keep.ToImmutable()));
        }
        return b.MoveToImmutable();
    }

    /// <summary>The plan as the session must receive it: apply_queues replaces the whole list of every institute it names, so each list is built from what the institute holds now
    /// (the topic in work first, then its other queued topics) with only the plan's topics added; an institute that holds a plan topic is named so that the topic leaves it,
    /// and an institute the plan does not touch is not sent. An empty result means nothing to send.</summary>
    public static ImmutableArray<QueuePlan> MergePlan(ImmutableArray<QueuePlan> plan, ImmutableArray<InstituteView> views)
    {
        var all = new HashSet<int>(); var slotOf = new Dictionary<int, int>();
        foreach (var q in plan) foreach (int n in q.Nodes) { all.Add(n); slotOf[n] = q.Slot; }
        if (all.Count == 0) return ImmutableArray<QueuePlan>.Empty;
        var slots = new SortedSet<int>();
        foreach (var q in plan) if (q.Nodes.Length > 0) slots.Add(q.Slot);
        foreach (var v in views)
        {
            bool holds = all.Contains(v.Active) || (!v.Queue.IsDefault && v.Queue.Any(all.Contains));
            if (v.Standing && holds) slots.Add(v.Slot);
        }
        var res = ImmutableArray.CreateBuilder<QueuePlan>();
        foreach (int slot in slots)
        {
            var v = views.FirstOrDefault(x => x.Slot == slot);
            int active = v?.Active ?? 0;
            var cur = new List<int>(); if (active > 0) cur.Add(active);
            if (v != null && !v.Queue.IsDefault) cur.AddRange(v.Queue);
            var list = new List<int>();
            if (active > 0 && (!all.Contains(active) || slotOf[active] == slot)) list.Add(active);   // the topic in work stays in work
            foreach (int n in cur) if (!all.Contains(n) && !list.Contains(n)) list.Add(n);                                  // unrelated queued topics stay
            foreach (var q in plan) if (q.Slot == slot) foreach (int n in q.Nodes) if (!list.Contains(n)) list.Add(n);
            if (!list.SequenceEqual(cur)) res.Add(new QueuePlan(slot, ImmutableArray.CreateRange(list)));
        }
        return res.ToImmutable();
    }

    /// <summary>The edges of the route: for every path node, the requirement members that are on the path too (one source: the session's path; no graph search of the client).</summary>
    public static List<(int From, int To)> PathEdges(IReadOnlyList<int> rows, Func<int, IEnumerable<int>> members)
    {
        var on = new HashSet<int>(rows); var res = new List<(int, int)>();
        foreach (int row in rows) foreach (int m in members(row)) if (on.Contains(m)) res.Add((m, row));
        return res;
    }

    public enum Outcome { Unknown, Applied, Refused }

    /// <summary>What the session logged for the command with <paramref name="localN"/> of the player, from the entry <paramref name="from"/> on: the log reads
    /// "CommandKey { ..., LocalN = n }: rejected: Reason: message" or "...: accepted". A refusal at application time (a changed budget, a replaced topic) is not known at Submit.</summary>
    public static Outcome ReadOutcome(IReadOnlyList<string> log, int from, int localN, out string reason, out string message)
    {
        reason = ""; message = "";
        string tag = "LocalN = " + localN + " }";
        for (int i = Math.Max(0, from); i < log.Count; i++)
        {
            string e = log[i];
            if (!e.Contains(tag, StringComparison.Ordinal) || !e.Contains("Source = Player", StringComparison.Ordinal)) continue;
            int at = e.IndexOf(": rejected: ", StringComparison.Ordinal);
            if (at < 0) return Outcome.Applied;
            string rest = e[(at + ": rejected: ".Length)..];
            int sep = rest.IndexOf(": ", StringComparison.Ordinal);
            reason = sep < 0 ? rest : rest[..sep]; message = sep < 0 ? "" : rest[(sep + 2)..];
            return Outcome.Refused;
        }
        return Outcome.Unknown;
    }

    /// <summary>Directions of a node (main first) against the levels an institute has (<see cref="InstituteView.DirLevels"/>, empty = none).</summary>
    public static OverlapInfo Overlap(NodeTable nodes, int row, ImmutableArray<int> dirLevels)
    {
        int n = nodes.DirectionCount(row), match = 0;
        var parts = ImmutableArray.CreateBuilder<DirPart>(n);
        for (int k = 0; k < n; k++)
        {
            int d = nodes.DirectionAt(row, k);
            int lvl = !dirLevels.IsDefaultOrEmpty && d < dirLevels.Length ? dirLevels[d] : 0;
            if (lvl > 0) match++;
            parts.Add(new DirPart(Tag(d), d, k == 0, lvl));
        }
        return new OverlapInfo(match, n, parts.MoveToImmutable());
    }

    /// <summary>The fit rows ordered for the table: standing institutes first, quickest first, the lower slot on a tie. Returns slot indexes.</summary>
    public static int[] FitOrder(ImmutableArray<InstituteFitView> fit)
    {
        var idx = new List<int>();
        for (int i = 0; i < fit.Length; i++) if (fit[i].Standing) idx.Add(i);
        idx.Sort((a, b) => fit[b].Speed != fit[a].Speed ? fit[b].Speed.CompareTo(fit[a].Speed) : fit[a].Slot.CompareTo(fit[b].Slot));
        var slots = new int[idx.Count];
        for (int i = 0; i < slots.Length; i++) slots[i] = fit[idx[i]].Slot;
        return slots;
    }

    /// <summary>
    /// State of «Research in an institute» for a node. <paramref name="heldBy"/> is the slot whose list holds the node (−1 none); <paramref name="missing"/> the first unmet requirement
    /// (0 = none known). The target is the first of <paramref name="order"/> that can take the node: a free institute, else one whose queue has room.
    /// </summary>
    public static AssignState CanAssign(bool known, bool inFrontier, int missing, int heldBy, ImmutableArray<InstituteView> institutes, int[] order, int queueMax, out int target)
    {
        target = -1;
        if (known) return new AssignState(AssignWhy.Known);
        if (heldBy >= 0) return new AssignState(AssignWhy.AlreadyAssigned, heldBy);
        if (!inFrontier) return new AssignState(AssignWhy.NotInFrontier, missing);
        if (order.Length == 0) return new AssignState(AssignWhy.NoInstitute);
        foreach (int s in order)
            if (institutes[s].Standing && institutes[s].Active == 0) { target = s; return default; }
        foreach (int s in order)
            if (institutes[s].Standing && institutes[s].Queue.Length < queueMax) { target = s; return default; }
        return new AssignState(AssignWhy.QueueFull);
    }

    /// <summary>The three focus rows of a quote (level, whole months, extra price over «no focus»).</summary>
    public static FocusRow[] FocusRows(ImmutableArray<FocusQuoteView> quote)
    {
        if (quote.IsDefaultOrEmpty) return Array.Empty<FocusRow>();
        var rows = new FocusRow[quote.Length];
        for (int i = 0; i < rows.Length; i++)
            rows[i] = new FocusRow(quote[i].Level, Ceil(quote[i].Months), i == 0 ? 0 : (quote[i].Price - quote[0].Price).ToDouble(), quote[i].FlowPerMonth.ToDouble());
        return rows;
    }

    /// <summary>Military value word key of a node, or null when the data gives none (the line is not drawn).</summary>
    public static string? MilKey(MilValue v) => v switch { MilValue.Direct => "mil.direct", MilValue.Prep => "mil.prep", MilValue.Base => "mil.base", _ => null };

    /// <summary>Summary of a path for the banner: number of nodes, sum of their prices, whole months of the range.</summary>
    public readonly record struct PathSummary(int Nodes, double Price, int MonthsMin, int MonthsMax);

    public static PathSummary Summary(PathView p)
    {
        Fx6 price = Fx6.Zero;
        foreach (var n in p.Nodes) price += n.Price;
        return new PathSummary(p.Nodes.Length, price.ToDouble(), Ceil(p.MonthsMin), Ceil(p.MonthsMax));
    }

    /// <summary>One line of the layout the player is asked to confirm.</summary>
    public readonly record struct PlanLine(int Node, int Number, int Months, double Price, bool WaitsForPrevious);

    /// <summary>Most direction tags shown: four on a node card (the data gives 2..4 per node), three on a strip card.</summary>
    public const int NodeDirsShown = 4, StripDirsShown = 3;

    /// <summary>The first <paramref name="max"/> items of a list of tags; the rest are dropped, never squeezed.</summary>
    public static List<T> Cap<T>(IEnumerable<T> items, int max)
    {
        var r = new List<T>(max);
        foreach (var x in items) { if (r.Count >= max) break; r.Add(x); }
        return r;
    }

    /// <summary>Whole months of an institute's own fit for a node (FitInstitutes, the assigned institute), or −1 when the fit has no such institute.</summary>
    public static int MonthsAt(ImmutableArray<InstituteFitView> fit, int slot)
    {
        if (!fit.IsDefault) foreach (var f in fit) if (f.Slot == slot && f.Standing) return Ceil(f.Months);
        return -1;
    }

    /// <summary>Comparison of two nodes A and B (price and months from the same quotes): who is cheaper and quicker and by how much; winner 0 = equal.</summary>
    public readonly record struct Comparison(int PriceWinner, double PriceDiff, int MonthsWinner, int MonthsDiff);

    public static Comparison Compare(double priceA, int monthsA, double priceB, int monthsB) =>
        new(priceA < priceB ? 1 : priceB < priceA ? 2 : 0, Math.Abs(priceA - priceB), monthsA < monthsB ? 1 : monthsB < monthsA ? 2 : 0, Math.Abs(monthsA - monthsB));

    /// <summary>The suggested plan as groups per institute with their totals; a line waits when its node needs a node earlier in the path. The months of a line are those of the institute it stands in (<paramref name="pathFit"/>, aligned with the path nodes), else those of the best one.</summary>
    public static List<(int Slot, List<PlanLine> Lines, int Months, double Price)> PlanGroups(ImmutableArray<QueuePlan> plan, PathView path, ImmutableArray<ImmutableArray<InstituteFitView>> pathFit = default)
    {
        var res = new List<(int, List<PlanLine>, int, double)>();
        foreach (var q in plan)
        {
            var lines = new List<PlanLine>(); int months = 0; double price = 0; int pos = 1;
            foreach (int node in q.Nodes)
            {
                int at = -1;
                for (int i = 0; i < path.Nodes.Length; i++) if (path.Nodes[i].Node == node) at = i;
                if (at < 0) continue;
                var pn = path.Nodes[at];
                int own = !pathFit.IsDefault && at < pathFit.Length ? MonthsAt(pathFit[at], q.Slot) : -1;
                int m = own >= 0 ? own : Ceil(pn.Months);
                lines.Add(new PlanLine(node, at + 1, m, pn.Price.ToDouble(), !pn.InFrontier || pos > 1));
                months += m; price += pn.Price.ToDouble(); pos++;
            }
            res.Add((q.Slot, lines, months, price));
        }
        return res;
    }

    /// <summary>The queue after moving the entry at <paramref name="index"/> by <paramref name="delta"/> places; null when it cannot move (a ReorderQueue is not sent).</summary>
    public static int[]? Move(int[] queue, int index, int delta)
    {
        int to = index + delta;
        if ((uint)index >= (uint)queue.Length || (uint)to >= (uint)queue.Length || delta == 0) return null;
        var r = (int[])queue.Clone();
        (r[index], r[to]) = (r[to], r[index]);
        return r;
    }

    /// <summary>False when the list of <paramref name="toSlot"/> already holds <paramref name="queueMax"/> + 1 topics besides this one (removal, toSlot −1, always works).</summary>
    public static bool CanMove(ImmutableArray<QueuePlan> plan, int node, int toSlot, int queueMax)
    {
        if (toSlot < 0) return true;
        foreach (var q in plan)
            if (q.Slot == toSlot) { int n = 0; foreach (int x in q.Nodes) if (x != node) n++; return n <= queueMax; }
        return true;
    }

    /// <summary>The plan with one node moved to another institute's list (the end), or removed (toSlot −1). Lists without nodes stay in the plan so that ApplyQueues clears them.</summary>
    public static ImmutableArray<QueuePlan> Reassign(ImmutableArray<QueuePlan> plan, int node, int toSlot, int queueMax)
    {
        if (!CanMove(plan, node, toSlot, queueMax)) return plan;   // a full list refuses: the topic stays where it was, never silently dropped
        var lists = new SortedDictionary<int, List<int>>();
        foreach (var q in plan) { var l = new List<int>(); foreach (int n in q.Nodes) if (n != node) l.Add(n); lists[q.Slot] = l; }
        if (toSlot >= 0)
        {
            if (!lists.TryGetValue(toSlot, out var dst)) lists[toSlot] = dst = new List<int>();
            if (dst.Count <= queueMax) dst.Add(node);
        }
        var b = ImmutableArray.CreateBuilder<QueuePlan>(lists.Count);
        foreach (var kv in lists) b.Add(new QueuePlan(kv.Key, ImmutableArray.CreateRange(kv.Value)));
        return b.MoveToImmutable();
    }
}
