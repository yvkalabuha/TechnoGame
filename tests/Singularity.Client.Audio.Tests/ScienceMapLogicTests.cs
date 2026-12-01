using System.Linq;
using System.Collections.Immutable;
using Singularity.Client.Spike;
using Singularity.Core.Commands;
using Singularity.Core.Data;
using Singularity.Kernel;
using Singularity.Session;

namespace Singularity.Client.Audio.Tests;

/// <summary>TASK-0192: the pure rules behind the institute strip, the node card, the path and the queue panel.</summary>
public class ScienceMapLogicTests
{
    static InstituteView Inst(int slot, bool standing = true, int active = 0, int[]? queue = null, long buildStart = -1, int buildMonths = 0, int focus = 0, double progress = 0, double left = 0) =>
        new(slot, "I" + slot, standing, 0, [], buildStart, buildMonths, Fx6.Zero, 1950, 3, Active: active, Queue: queue is null ? ImmutableArray<int>.Empty : [.. queue],
            FocusLevel: focus, ActiveProgress: Fx6.FromRaw((long)(progress * Fx6.Scale)), MonthsLeft: Fx6.FromRaw((long)(left * Fx6.Scale)));

    [Fact]
    public void Strip_ClassifiesFreeBusyBuildingAndUnavailable()
    {
        Assert.Equal(SlotKind.Free, ScienceMapLogic.Strip(Inst(0), 10).Kind);
        var busy = ScienceMapLogic.Strip(Inst(1, active: 7, queue: [8, 9], focus: 1, progress: 0.5, left: 5), 10);
        Assert.Equal((SlotKind.Busy, 2, 1, 5, 50), (busy.Kind, busy.Queued, busy.FocusLevel, busy.MonthsLeft, busy.ProgressPercent));
        var build = ScienceMapLogic.Strip(Inst(2, false, buildStart: 4, buildMonths: 24), 10);
        Assert.Equal((SlotKind.Building, 6, 18), (build.Kind, build.BuildDone, build.BuildLeft));
        Assert.Equal(SlotKind.Unavailable, ScienceMapLogic.Strip(Inst(3, false), 10).Kind);
    }

    [Fact]
    public void Page_ShowsSixAndPagesTheRest()
    {
        Assert.Equal((0, 6), ScienceMapLogic.Page(8, 0));
        Assert.Equal((6, 2), ScienceMapLogic.Page(8, 1));
        Assert.Equal((6, 2), ScienceMapLogic.Page(8, 9));
        Assert.Equal((0, 3), ScienceMapLogic.Page(3, 0));
        Assert.Equal(2, ScienceMapLogic.PageCount(8));
    }

    [Fact]
    public void CanAssign_GivesTheReasonInTheOrderOfTheSpec()
    {
        var insts = ImmutableArray.Create(Inst(0, active: 5, queue: [1, 2, 3, 4, 6]), Inst(1, active: 6), Inst(2, false));
        int[] order = [0, 1];
        Assert.Equal(AssignWhy.Known, ScienceMapLogic.CanAssign(true, true, 0, -1, insts, order, 5, out _).Why);
        Assert.Equal(AssignWhy.AlreadyAssigned, ScienceMapLogic.CanAssign(false, true, 0, 1, insts, order, 5, out _).Why);
        var nf = ScienceMapLogic.CanAssign(false, false, 42, -1, insts, order, 5, out _);
        Assert.Equal((AssignWhy.NotInFrontier, 42), (nf.Why, nf.Arg));
        Assert.Equal(AssignWhy.NoInstitute, ScienceMapLogic.CanAssign(false, true, 0, -1, insts, [], 5, out _).Why);
        // Slot 0 has a full queue, slot 1 has room: the node goes to slot 1's queue.
        Assert.True(ScienceMapLogic.CanAssign(false, true, 0, -1, insts, order, 5, out int t).Enabled);
        Assert.Equal(1, t);
        var full = ImmutableArray.Create(Inst(0, active: 5, queue: [1, 2, 3, 4, 6]));
        Assert.Equal(AssignWhy.QueueFull, ScienceMapLogic.CanAssign(false, true, 0, -1, full, [0], 5, out _).Why);
        // A free institute wins over a queue even when it is worse in order.
        var free = ImmutableArray.Create(Inst(0, active: 5), Inst(1));
        ScienceMapLogic.CanAssign(false, true, 0, -1, free, [0, 1], 5, out t);
        Assert.Equal(1, t);
    }

    [Fact]
    public void FocusRows_ShowExtraPriceOverNoFocus()
    {
        Fx6 F(double v) => Fx6.FromRaw((long)(v * Fx6.Scale));
        var rows = ScienceMapLogic.FocusRows([new FocusQuoteView(0, F(13.2), F(3), F(48)), new FocusQuoteView(1, F(10.1), F(5), F(168)), new FocusQuoteView(2, F(8.0), F(9), F(308))]);
        Assert.Equal([(0, 14, 0.0), (1, 11, 120.0), (2, 8, 260.0)], rows.Select(r => (r.Level, r.Months, r.Extra)));
        Assert.Empty(ScienceMapLogic.FocusRows(default));
    }

    [Fact]
    public void Move_SwapsNeighboursOnly_AndRefusesTheEdges()
    {
        Assert.Equal([2, 1, 3], ScienceMapLogic.Move([1, 2, 3], 1, -1)!);
        Assert.Equal([1, 3, 2], ScienceMapLogic.Move([1, 2, 3], 1, 1)!);
        Assert.Null(ScienceMapLogic.Move([1, 2, 3], 0, -1));
        Assert.Null(ScienceMapLogic.Move([1, 2, 3], 2, 1));
    }

    [Fact]
    public void Reassign_MovesOrRemovesOneNode_KeepsEmptiedLists()
    {
        ImmutableArray<QueuePlan> plan = [new QueuePlan(0, [1, 2]), new QueuePlan(1, [3])];
        var moved = ScienceMapLogic.Reassign(plan, 2, 1, 5);
        Assert.Equal([1], moved[0].Nodes.ToArray());
        Assert.Equal([3, 2], moved[1].Nodes.ToArray());
        var gone = ScienceMapLogic.Reassign(plan, 3, -1, 5);
        Assert.Equal(2, gone.Length);
        Assert.Empty(gone[1].Nodes);
    }

    [Fact]
    public void PlanGroups_TotalsAreSumsOfTheirLines_AndSummaryIsTheSumOfThePath()
    {
        Fx6 F(double v) => Fx6.FromRaw((long)(v * Fx6.Scale));
        var path = new PathView([new PathNodeView(10, F(8), F(40), true), new PathNodeView(11, F(10), F(52), false), new PathNodeView(12, F(12), F(50), true)], F(20), F(30), 12);
        var groups = ScienceMapLogic.PlanGroups([new QueuePlan(0, [10, 11]), new QueuePlan(2, [12])], path);
        Assert.Equal((18, 92.0), (groups[0].Months, groups[0].Price));
        Assert.True(groups[0].Lines[1].WaitsForPrevious);
        Assert.False(groups[1].Lines[0].WaitsForPrevious);
        Assert.Equal(142.0, groups.Sum(g => g.Price));
        var sum = ScienceMapLogic.Summary(path);
        Assert.Equal((3, 142.0, 20, 30), (sum.Nodes, sum.Price, sum.MonthsMin, sum.MonthsMax));
    }

    [Fact]
    public void Tags_AreThreeLettersForEveryDirection()
    {
        Assert.Equal(Directions.Ids.Length, Enumerable.Range(0, 13).Select(ScienceMapLogic.Tag).Distinct().Count());
        Assert.All(Enumerable.Range(0, 13), d => Assert.Equal(3, ScienceMapLogic.Tag(d).Length));
        Assert.Equal("???", ScienceMapLogic.Tag(40));
    }

    [Fact]
    public void MilKey_NoneGivesNoLine()
    {
        Assert.Null(ScienceMapLogic.MilKey(MilValue.None));
        Assert.Equal("mil.direct", ScienceMapLogic.MilKey(MilValue.Direct));
    }

    [Fact]
    public void Compare_NamesTheCheaperAndTheQuickerFromTheSameNumbers()
    {
        var c = ScienceMapLogic.Compare(48, 14, 36, 16);
        Assert.Equal((2, 12.0, 1, 2), (c.PriceWinner, c.PriceDiff, c.MonthsWinner, c.MonthsDiff));
        Assert.Equal(0, ScienceMapLogic.Compare(5, 3, 5, 3).PriceWinner);
    }

    [Fact]
    public void Cap_DropsTheTagsBeyondTheLimit()
    {
        Assert.Equal(["A", "B", "C"], ScienceMapLogic.Cap(["A", "B", "C", "D", "E"], ScienceMapLogic.StripDirsShown));
        Assert.Equal(["A"], ScienceMapLogic.Cap(["A"], 4));
    }

    [Fact]
    public void PlanGroups_TakeTheMonthsOfTheInstituteTheNodeStandsIn()
    {
        Fx6 F(double v) => Fx6.FromRaw((long)(v * Fx6.Scale));
        var path = new PathView([new PathNodeView(10, F(8), F(40), true)], F(8), F(8), 10);
        InstituteFitView Fit(int slot, double months) => new(slot, "i" + slot, true, Fx6.One, Fx6.One, F(months), 0, false);
        ImmutableArray<ImmutableArray<InstituteFitView>> fits = [[Fit(0, 8), Fit(2, 11.2)]];
        Assert.Equal(12, ScienceMapLogic.PlanGroups([new QueuePlan(2, [10])], path, fits)[0].Months);   // slot 2's own months, not the best institute's 8
        Assert.Equal(8, ScienceMapLogic.PlanGroups([new QueuePlan(2, [10])], path)[0].Months);          // no fit: the best institute's months
        Assert.Equal(-1, ScienceMapLogic.MonthsAt(fits[0], 5));
    }

    [Fact]
    public void PriceDecimals_KeepSmallPricesReadable()
    {
        Assert.Equal(2, ScienceMapLogic.PriceDecimals(0.38));
        Assert.Equal(2, ScienceMapLogic.PriceDecimals(6.97));
        Assert.Equal(1, ScienceMapLogic.PriceDecimals(48));
        Assert.Equal(0, ScienceMapLogic.PriceDecimals(310));
    }

    [Fact]
    public void FitText_CutsToTheSlotWithAnEllipsis()
    {
        Assert.Equal("Морская исследов…", ScienceMapLogic.FitText("Морская исследовательская лаборатория", 17));
        Assert.Equal("NACA", ScienceMapLogic.FitText("NACA", 17));
        Assert.Equal(17, ScienceMapLogic.FitText("Исследовательский центр GE", 17).Length);
    }

    [Fact]
    public void PageRange_NamesTheCardsOfThePage()
    {
        Assert.Equal((1, 6, 7), ScienceMapLogic.PageRange(7, 0));
        Assert.Equal((7, 7, 7), ScienceMapLogic.PageRange(7, 1));
        Assert.Equal((0, 0, 0), ScienceMapLogic.PageRange(0, 0));
    }

    [Fact]
    public void Millions_UseTheFactorTheSessionPublishes()
    {
        Assert.Equal(Singularity.Session.MoneyDisplay.UsdMillion1990PerIndex.ToDouble() * 0.38, ScienceMapLogic.Millions(0.38), 6);
        Assert.False(ScienceMapLogic.InBillions(999.9));
        Assert.True(ScienceMapLogic.InBillions(1000));
    }

    [Fact]
    public void StripHeaderCardsAndBanner_ReadOneView_B4()
    {
        var views = ImmutableArray.Create(Inst(0), Inst(1, active: 5), Inst(2), Inst(3, false));
        int free = ScienceMapLogic.FreeCount(views);
        Assert.Equal(2, free);
        Assert.Equal(free, views.Count(v => ScienceMapLogic.Strip(v, 0).Kind == SlotKind.Free));   // the header count is the count of free cards
        Assert.True(ScienceMapLogic.NoticeVisible(true, views));
        var allBusy = ImmutableArray.Create(Inst(0, active: 5), Inst(1, active: 6));
        Assert.False(ScienceMapLogic.NoticeVisible(true, allBusy));   // «free: 0» never goes with the banner
        Assert.False(ScienceMapLogic.NoticeVisible(false, views));
    }

    [Fact]
    public void Signature_ChangesWithAnythingTheStripShows_AndOnlyThen()
    {
        var a = ImmutableArray.Create(Inst(0, active: 5, queue: [1, 2]), Inst(1));
        var same = ImmutableArray.Create(Inst(0, active: 5, queue: [1, 2]), Inst(1));
        Assert.Equal(ScienceMapLogic.Signature(a), ScienceMapLogic.Signature(same));
        Assert.NotEqual(ScienceMapLogic.Signature(a), ScienceMapLogic.Signature([Inst(0, active: 5, queue: [2, 1]), Inst(1)]));
        Assert.NotEqual(ScienceMapLogic.Signature(a), ScienceMapLogic.Signature([Inst(0, active: 5, queue: [1, 2]), Inst(1, active: 7)]));
        Assert.NotEqual(ScienceMapLogic.Signature(a), ScienceMapLogic.Signature([Inst(0, active: 5, queue: [1, 2], focus: 1), Inst(1)]));
        Assert.NotEqual(ScienceMapLogic.Signature(a), ScienceMapLogic.Signature([Inst(0, active: 5, queue: [1, 2], progress: 0.5, left: 4), Inst(1)]));
    }

    [Fact]
    public void ReadOutcome_FindsTheRefusalOfTheCommandAtApplication_NotOnlyAtSubmit()
    {
        string[] log =
        {
            "CommandKey { ApplyTick = 3, Source = Player, SourceId = 0, LocalN = 4 }: accepted",
            "CommandKey { ApplyTick = 3, Source = Player, SourceId = 0, LocalN = 5 }: rejected: NeedsConfirmation: after the plan the money covers 40 %: send with Acknowledged",
            "CommandKey { ApplyTick = 3, Source = Adviser, SourceId = 0, LocalN = 6 }: rejected: NodeKnown: x",
        };
        Assert.Equal(ScienceMapLogic.Outcome.Refused, ScienceMapLogic.ReadOutcome(log, 0, 5, out string reason, out string message));
        Assert.Equal("NeedsConfirmation", reason);
        Assert.StartsWith("after the plan", message);
        Assert.Equal(ScienceMapLogic.Outcome.Applied, ScienceMapLogic.ReadOutcome(log, 0, 4, out _, out _));
        Assert.Equal(ScienceMapLogic.Outcome.Unknown, ScienceMapLogic.ReadOutcome(log, 2, 5, out _, out _));   // before the mark of the batch
        Assert.Equal(ScienceMapLogic.Outcome.Unknown, ScienceMapLogic.ReadOutcome(log, 0, 6, out _, out _));   // not the player's
    }

    [Theory]
    [InlineData(1144f, 6)]   // 100 %: 6 cards of 176 and gaps of 8 fit
    [InlineData(913f, 4)]    // 125 %: 6 would need 1096
    [InlineData(760f, 4)]    // 150 %
    [InlineData(100f, 1)]
    public void PerPage_FitsTheCardsIntoTheStripAtEveryScale(float width, int expected)
    {
        int per = ScienceMapLogic.PerPage(width - 16f, 176f, 8f, 0f);
        Assert.Equal(expected, per);
        Assert.True(per == 1 || per * 176f + (per - 1) * 8f <= width - 16f);
        Assert.Equal(8 / per + (8 % per == 0 ? 0 : 1), ScienceMapLogic.PageCount(8, per));
    }

    [Fact]
    public void AGoalOnlyReply_RebuildsTheInspector_AndTheSameAskDoesNot()
    {
        Assert.True(ScienceMapLogic.InspectorStale(7, 7, 12, 0));
        Assert.False(ScienceMapLogic.InspectorStale(7, 7, 12, 12));
        Assert.True(ScienceMapLogic.InspectorStale(8, 7, 12, 12));
    }

    [Fact]
    public void TheRouteOfAGoal_IsThePathOfTheSession_NotEveryAlternative()
    {
        var baseRoute = new bool[6];
        var route = ScienceMapLogic.RouteWithPath(baseRoute, new[] { 1, 3 });   // rows 2 and 4 are the other alternative the session did not choose
        Assert.Equal(new[] { false, true, false, true, false, false }, route);
        Assert.All(baseRoute, b => Assert.False(b));
    }

    [Fact]
    public void ThePrimaryButton_OnlyMovesTheFocusToTheInstituteTable()
    {
        Assert.Equal(ScienceMapLogic.PrimaryAction.FocusTable, ScienceMapLogic.Primary(true, 2));
        Assert.Equal(ScienceMapLogic.PrimaryAction.None, ScienceMapLogic.Primary(true, 0));
        Assert.Equal(ScienceMapLogic.PrimaryAction.None, ScienceMapLogic.Primary(false, 2));
    }

    [Fact]
    public void MovingATopicToAFullInstitute_IsRefused_AndTheTopicStaysInTheDraft()
    {
        var plan = System.Collections.Immutable.ImmutableArray.Create(new QueuePlan(0, System.Collections.Immutable.ImmutableArray.Create(5)), new QueuePlan(1, System.Collections.Immutable.ImmutableArray.Create(1, 2, 3, 4)));
        Assert.False(ScienceMapLogic.CanMove(plan, 5, 1, 3));
        Assert.Equal(plan, ScienceMapLogic.Reassign(plan, 5, 1, 3));
        Assert.True(ScienceMapLogic.CanMove(plan, 5, 1, 4));
        Assert.True(ScienceMapLogic.CanMove(plan, 5, -1, 3));
        var moved = ScienceMapLogic.Reassign(plan, 5, 1, 4);
        Assert.Contains(5, moved.First(q => q.Slot == 1).Nodes);
    }

    [Fact]
    public void TheConfirmation_BelongsToTheExactRefusedCommand_Only()
    {
        var refused = new object(); var newer = new object();
        Assert.True(ScienceMapLogic.ConfirmBelongs("cmd.sci", "NeedsConfirmation", refused, refused, true));
        Assert.False(ScienceMapLogic.ConfirmBelongs("cmd.sci", "NeedsConfirmation", refused, newer, true));   // a newer plan was sent after the refusal
        Assert.False(ScienceMapLogic.ConfirmBelongs("cmd.retire", "NeedsConfirmation", refused, refused, true));   // another command's refusal
        Assert.False(ScienceMapLogic.ConfirmBelongs("cmd.sci", "NodeKnown", refused, refused, true));
        Assert.False(ScienceMapLogic.ConfirmBelongs("cmd.sci", "NeedsConfirmation", null, null, true));
        Assert.False(ScienceMapLogic.ConfirmBelongs("cmd.sci", "NeedsConfirmation", refused, refused, false));
    }

    [Fact]
    public void AnAcceptedOrderKeepsItsUnderfundingWarning()
    {
        Assert.Equal("45 %", ScienceMapLogic.WarnPercent("accepted; the money covers only 45 % of what the institutes ask after the start"));
        Assert.Equal("30 %", ScienceMapLogic.WarnPercent("accepted; the money covers only 30 % of what the institutes ask after the plan starts"));
        Assert.Null(ScienceMapLogic.WarnPercent("accepted"));
        Assert.Null(ScienceMapLogic.WarnPercent(""));
    }

    [Fact]
    public void ThePlanSentIsTheLiveOne_ATopicThatLeftThePathIsDropped()
    {
        var plan = System.Collections.Immutable.ImmutableArray.Create(new QueuePlan(0, System.Collections.Immutable.ImmutableArray.Create(5, 6)), new QueuePlan(1, System.Collections.Immutable.ImmutableArray.Create(7)));
        var path = new PathView(System.Collections.Immutable.ImmutableArray.Create(new PathNodeView(6, default, default, true), new PathNodeView(7, default, default, true)), default, default, 0);
        var live = ScienceMapLogic.LivePlan(plan, path);
        Assert.Equal(new[] { 6 }, live[0].Nodes.ToArray());
        Assert.Equal(new[] { 7 }, live[1].Nodes.ToArray());
        Assert.Equal(plan, ScienceMapLogic.LivePlan(plan, null));
    }

    [Fact]
    public void TheRouteLine_ConnectsOnlyPathNodesThatRequireEachOther()
    {
        // rows 1, 2, 3 on the path; 2 requires 1; 3 requires 2 or 9 (9 is the alternative the session did not choose)
        var edges = ScienceMapLogic.PathEdges(new[] { 1, 2, 3 }, r => r switch { 2 => new[] { 1 }, 3 => new[] { 2, 9 }, _ => System.Array.Empty<int>() });
        Assert.Equal(new[] { (1, 2), (2, 3) }, edges.ToArray());
    }

    static InstituteView Inst(int slot, int active, params int[] queue) =>
        new(slot, "i" + slot, true, 0, default, 0, 0, default, 0, 0, Active: active, Queue: System.Collections.Immutable.ImmutableArray.Create(queue));

    [Fact]
    public void ApplyingAPlan_KeepsTheTopicInWorkAndTheOtherQueuedTopics()
    {
        var views = System.Collections.Immutable.ImmutableArray.Create(Inst(0, 10, 11, 12), Inst(1, 20));
        var plan = System.Collections.Immutable.ImmutableArray.Create(new QueuePlan(0, System.Collections.Immutable.ImmutableArray.Create(30)), new QueuePlan(1, System.Collections.Immutable.ImmutableArray.Create(31, 32)));
        var m = ScienceMapLogic.MergePlan(plan, views);
        Assert.Equal(new[] { 10, 11, 12, 30 }, m.First(q => q.Slot == 0).Nodes.ToArray());   // work and queue kept, the plan's topic added
        Assert.Equal(new[] { 20, 31, 32 }, m.First(q => q.Slot == 1).Nodes.ToArray());
    }

    [Fact]
    public void AnInstituteWithNoPlanTopics_IsNotSent_AndAnEmptyPlanSendsNothing()
    {
        var views = System.Collections.Immutable.ImmutableArray.Create(Inst(0, 10, 11), Inst(1, 20));
        var plan = System.Collections.Immutable.ImmutableArray.Create(new QueuePlan(0, System.Collections.Immutable.ImmutableArray<int>.Empty), new QueuePlan(1, System.Collections.Immutable.ImmutableArray.Create(31)));
        var m = ScienceMapLogic.MergePlan(plan, views);
        Assert.Single(m);
        Assert.Equal(1, m[0].Slot);
        Assert.True(ScienceMapLogic.MergePlan(System.Collections.Immutable.ImmutableArray.Create(new QueuePlan(0, System.Collections.Immutable.ImmutableArray<int>.Empty)), views).IsEmpty);
    }

    [Fact]
    public void ATopicMovedFromAnInstituteThePlanDoesNotName_LeavesItsList()
    {
        var views = System.Collections.Immutable.ImmutableArray.Create(Inst(0, 10, 11, 12), Inst(1, 20));
        var plan = System.Collections.Immutable.ImmutableArray.Create(new QueuePlan(1, System.Collections.Immutable.ImmutableArray.Create(12)));
        var m = ScienceMapLogic.MergePlan(plan, views);
        Assert.Equal(new[] { 10, 11 }, m.First(q => q.Slot == 0).Nodes.ToArray());
        Assert.Equal(new[] { 20, 12 }, m.First(q => q.Slot == 1).Nodes.ToArray());
    }
}
