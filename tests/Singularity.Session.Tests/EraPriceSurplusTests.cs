using Singularity.Core.Institutes;
using Singularity.Kernel;
using Singularity.Session;
using Singularity.TestSupport;
using Xunit;

namespace Singularity.Session.Tests;

/// <summary>TASK-0199 (#589): the era price curve D and the AI rule «build an institute on a surplus».</summary>
public class EraPriceSurplusTests
{
    private static readonly SlotParams Off = new() { EraPrice = [], SurplusBuildFromYear = int.MaxValue };

    private static SliceSession Make(SlotParams? p, ulong seed = 3) =>
        SliceTestData.Create(new SliceRunConfig { Seed = seed, SlotParameters = p });

    [Fact]
    public void TheCurve_IsOneUpTo1990_InterpolatesLinearly_AndReachesSixteenIn2030()
    {
        Fx6[] t = new SlotParams().EraFactors()!;
        Assert.Equal(Fx6.One, t[1945 - 1945]);
        Assert.Equal(Fx6.One, t[1990 - 1945]);
        Assert.Equal(Fx6.FromRaw(1_500_000), t[1995 - 1945]);
        Assert.Equal(Fx6.FromInt(2), t[2000 - 1945]);
        Assert.Equal(Fx6.FromInt(16), t[2030 - 1945]);
        Assert.Equal(Fx6.FromInt(16), t[2100 - 1945]);
        for (int i = 1; i < t.Length; i++)
            Assert.True(t[i] >= t[i - 1]);
        Assert.Null(new SlotParams { EraPrice = [] }.EraFactors());
    }

    [Fact]
    public void ThePrice_ReadsTheCurveAtTheEarlierOfNodeYearAndCalendarYear_AndIsUntouchedBeforeTheCurve()
    {
        // The test data holds no node of the 1990s, so the curve is moved into its years: ×1 up to 1950, ×2 in 1960, ×10 in 2100.
        var curve = new SlotParams { EraPrice = [new(1950, Fx6.One), new(1960, Fx6.FromInt(2)), new(2100, Fx6.FromInt(10))] };
        SliceSession on = Make(curve), off = Make(Off);
        var g = on.World.Graph;
        int late = -1, mid = -1;
        for (int r = 0; r < g.Count; r++)
        {
            if (late < 0 && g.AnchorYear[r] >= 1961)
                late = r;
            if (mid < 0 && g.AnchorYear[r] is >= 1951 and <= 1959)
                mid = r;
        }
        Assert.True(late >= 0, "the data holds a node of 1961 or later");
        Fx6[] table = curve.EraFactors()!;
        long origin = on.World.Knowledge.CalendarOriginMonthsForTest;
        long At(int year) => 12L * (year - 1945) - origin;
        // Calendar year 1955, a late node: factor of 1955.
        Assert.Equal(off.World.Knowledge.CEff(0, late, At(1955)) * table[1955 - 1945], on.World.Knowledge.CEff(0, late, At(1955)));
        // Before 1990 the price is the old one, for every node.
        for (int r = 0; r < g.Count; r += 7)
            Assert.Equal(off.World.Knowledge.CEff(0, r, At(1949)), on.World.Knowledge.CEff(0, r, At(1949)));
        Assert.True(mid >= 0, "the data holds a node of 1951..1959");
        {
            // A node of the 1990s priced in 1990 is priced at its own year.
            Fx6 f = table[g.AnchorYear[mid] - 1945];
            Assert.Equal(off.World.Knowledge.CEff(0, mid, At(1990)) * f, on.World.Knowledge.CEff(0, mid, At(1990)));
        }
    }

    [Fact]
    public void TheWorldBefore1990_IsBitIdenticalWithAndWithoutTheCurveAndTheRule()
    {
        SliceSession on = Make(null), off = Make(Off);
        HashAssert.Equal(off.LastHash, on.LastHash, "start");
        for (long t = 0; t < 530; t++)
        {
            on.StepThroughMonth(t);
            off.StepThroughMonth(t);
            HashAssert.Equal(off.LastHash, on.LastHash, $"month {t}");
        }
        Assert.True(on.World.Calendar.DateOf(on.Tick).Year < 1990);
    }

    // Projection of the state at the start of the month 529 (1989-10) on the columns of the build before TASK-0199 (the tree of TASK-0193 merged, no inst.surplus*),
    // taken from that build itself (commit 8a455072, seed 3, default configuration): the world before 1990 is the one of main, not only equal to a run with the rule off.
    private const string Before1990OnMain = "fc432d8cc288dd9976096e33e25c389d2dc680277441343ffb9c5a11b9bb2e96";

    [Fact]
    public void TheWorldBefore1990_EqualsTheBuildBeforeTheTask_OnTheOldColumns()
    {
        // The data without the 31 candidates of 1960-2016 (TASK-0205): they change the slot order and the data hash, and are checked by value in Pre1990CandidatesTests.
        SliceSession s = SliceSession.Create(Pre1990CandidatesTests.DataWithoutCandidates(), new SliceRunConfig { Seed = 3 });
        for (long t = 0; t <= 529; t++)
            s.StepThroughMonth(t);
        HashAssert.Equal(Before1990OnMain, ColumnProjection.Hash(s, n => !n.StartsWith("inst.surplus", StringComparison.Ordinal) && n != "know.stepBudget" && !n.StartsWith("goal.", StringComparison.Ordinal)), "old columns at month 529");
    }

    [Fact]
    public void TheSurplusRule_StartsAnInstituteEarlier_WhenTheAverageReturnIsAboveTheShare_AndNeverWithoutIt()
    {
        // The rule is moved into the 1940s so that a short run shows it: a candidate (DARPA, historical 1958) is started ahead of its date.
        var rule = new SlotParams { EraPrice = [], SurplusBuildFromYear = 1945, SurplusBuildShare = Fx6.FromRaw(1) };
        var never = new SlotParams { EraPrice = [], SurplusBuildFromYear = 1945, SurplusBuildShare = Fx6.FromInt(2) };   // a share cannot exceed 1
        SliceSession a = Make(rule), b = Make(never), c = Make(Off);
        Assert.Equal(DarpaStart(c, 120), DarpaStart(b, 120));
        long early = DarpaStart(a, 120);
        Assert.True(early >= 0 && early < DarpaStart(c, 0), $"started {early}");
    }

    private static long DarpaStart(SliceSession s, long months)
    {
        InstituteSystem inst = s.World.Institutes!;
        int usa = s.World.Scenario.ActorIndex("USA");
        var darpa = new InstituteHandle(usa, Enumerable.Range(0, inst.Layout.SlotCount(usa)).Single(k => inst.Layout.IdOf(new InstituteHandle(usa, k)) == "usa_darpa"));
        if (months == 0)
            return inst.Layout.FirstMonthOf(inst.Layout.RefYear(darpa)) - inst.BuildMonths(darpa);
        for (long t = 0; t < months * 5; t++)
        {
            s.StepThroughMonth(t);
            if (inst.BuildStart(darpa) >= 0)
                return inst.BuildStart(darpa);
        }
        return -1;
    }

    [Fact]
    public void ASlotParameterOverride_ChangesTheFingerprint_AndTheDefaultDoesNot()
    {
        var plain = new SliceRunConfig { Seed = 3 };
        Assert.False(plain.SnapshotFingerprint().AsSpan().SequenceEqual((plain with { SlotParameters = new SlotParams { EraPrice = [] } }).SnapshotFingerprint()));
        Assert.True(plain.SnapshotFingerprint().AsSpan().SequenceEqual((plain with { SlotParameters = null }).SnapshotFingerprint()));
    }

    [Fact]
    public void ARunWithTheCurveAndTheRule_IsTheSameOnOneAndTwoThreads()
    {
        // The curve and the rule are moved into the years of the run: the price is above x1 from 1946, the rule acts from 1945.
        var p = new SlotParams { EraPrice = [new(1945, Fx6.One), new(1946, Fx6.FromInt(2)), new(2100, Fx6.FromInt(10))], SurplusBuildFromYear = 1945, SurplusBuildShare = Fx6.FromRaw(1) };
        SliceSession one = SliceTestData.Create(new SliceRunConfig { Seed = 5, Threads = 1, SlotParameters = p });
        SliceSession two = SliceTestData.Create(new SliceRunConfig { Seed = 5, Threads = 2, SlotParameters = p });
        for (long t = 0; t < 150; t++)
        {
            one.StepThroughMonth(t);
            two.StepThroughMonth(t);
        }
        HashAssert.Equal(one.LastHash, two.LastHash, "threads 1 and 2");
        // The run reached a price above x1 (otherwise the test would not exercise the curve).
        SliceSession flat = Make(Off, 5);
        var g = one.World.Graph;
        int late = Enumerable.Range(0, g.Count).First(r => g.AnchorYear[r] >= 1961);
        Assert.True(one.World.Knowledge.CEff(0, late, 149) > flat.World.Knowledge.CEff(0, late, 149), "the era price is above x1 at the end of the run");
    }

    [Fact]
    public void TheSurplusShare_IsTakenAgainstTheResearchMoneyOfTheStepTheReturnedMoneyCameFrom()
    {
        SliceSession s = Make(null);
        var inputs = new KnowledgeInputsAdapter(s.World);
        int actors = s.World.Scenario.ActorCount;
        bool budgetMoved = false;
        var before = new Singularity.Kernel.Fx6[actors];
        for (long t = 0; t < 150; t++)
        {
            for (int a = 0; a < actors; a++)
                before[a] = inputs.ResearchBudget(a, t);   // what the step of month t gives the slots
            s.StepThroughMonth(t);
            for (int a = 0; a < actors; a++)
            {
                Assert.Equal(before[a], s.World.Knowledge.StepBudget(a));
                budgetMoved |= inputs.ResearchBudget(a, t + 1) != before[a];
            }
        }
        Assert.True(budgetMoved, "the budget of the next month differs from the one of the step (else the test proves nothing)");
    }
}
