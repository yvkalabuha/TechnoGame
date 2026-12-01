using Singularity.Kernel;

namespace Singularity.Session.Tests;

/// <summary>The air power goal (#565): steps, hold and the view of it.</summary>
public class GoalTests
{
    private static Fx6 R(double v) => Fx6.FromRaw((long)(v * Fx6.Scale));

    [Theory]
    [InlineData(0.99, GoalStage.None)]
    [InlineData(1.0, GoalStage.Parity)]
    [InlineData(1.49, GoalStage.Parity)]
    [InlineData(1.5, GoalStage.Superiority)]
    [InlineData(1.99, GoalStage.Superiority)]
    [InlineData(2.0, GoalStage.Dominance)]
    [InlineData(100, GoalStage.Dominance)]
    public void StageOf_UsesTheLinesOfTheDecision(double ratio, GoalStage expected) =>
        Assert.Equal(expected, GoalMath.StageOf(R(ratio), true));

    [Fact]
    public void AnActorWithNoAirPower_IsAtNoStep_EvenAtTheEmptyRatioOfOne() =>
        Assert.Equal(GoalStage.None, GoalMath.StageOf(Fx6.One, false));

    private sealed class Track
    {
        public long S1, S2, S3, Best;
        public GoalStage Achieved(long month) => GoalMath.Achieved(Best, S1, S2, S3, month);
        public void Month(long m, double ratio)
        {
            GoalStage now = GoalMath.StageOf(R(ratio), true);
            S1 = GoalMath.Advance(S1, 1, now, m);
            S2 = GoalMath.Advance(S2, 2, now, m);
            S3 = GoalMath.Advance(S3, 3, now, m);
            Best = Math.Max(Best, (long)GoalMath.HeldFully(S1, S2, S3, m));   // as RefreshGoal does
        }
    }

    [Fact]
    public void ParityHeldFiveYears_IsAchieved_AndTheHoldRestartsWhenTheRatioDipsBelowTheLine()
    {
        var t = new Track();
        for (long m = 0; m < 59; m++) t.Month(m, 1.2);
        Assert.Equal(GoalStage.None, t.Achieved(59));   // 59 months of hold is not yet five years
        Assert.Equal(GoalStage.Parity, t.Achieved(60));
        t.Month(59, 0.9);                                                         // a dip below the line clears the hold
        Assert.Equal(GoalStage.None, GoalMath.Standing(t.S1, t.S2, t.S3));
        t.Month(60, 1.2);
        Assert.Equal(GoalStage.None, t.Achieved(61));
        Assert.Equal(1, GoalMath.Held(t.S1, 61));
    }

    [Fact]
    public void TheResult_IsTheHighestStepEverHeldFiveYears_AFallAfterwardsDoesNotTakeItBack()
    {
        var t = new Track();
        for (long m = 0; m <= 60; m++) t.Month(m, 1.2);   // parity held 60 months (the refresh of month 60)
        Assert.Equal(GoalStage.Parity, t.Achieved(60));
        for (long m = 61; m < 130; m++) t.Month(m, 0.8);   // the ratio falls below the line for good
        Assert.Equal(GoalStage.None, GoalMath.Standing(t.S1, t.S2, t.S3));
        Assert.Equal(GoalStage.Parity, t.Achieved(130));
        Assert.Equal(GoalStage.None, GoalMath.Achieved(0, t.S1, t.S2, t.S3, 130));   // without the stored best the result would be lost
    }

    [Fact]
    public void UnderIntelligence_ARivalsSlotView_CarriesNoAirPowerNumbers_AndWithoutItTheyStay()
    {
        int usa = SliceTestData.Create(new SliceRunConfig { Seed = 6, Threads = 1 }).World.Scenario.ActorIndex("USA");
        SliceSession s = SliceTestData.Create(new SliceRunConfig { Seed = 6, Threads = 1, PlayerActor = usa });
        SliceSession plain = SliceTestData.Create(new SliceRunConfig { Seed = 6, Threads = 1 });
        bool plainSeen = false;
        for (long t = 0; t < 36; t++)
        {
            s.StepThroughMonth(t); plain.StepThroughMonth(t);
            for (int a = 0; a < s.View.Actors.Length; a++)
            {
                if (a == usa) continue;
                SlotScienceView? v = s.View.Actors[a].Slots;
                Assert.True(v is null || (v.Mpi == Fx6.Zero && v.MpiRatio == Fx6.Zero && v.Goal is null));
                plainSeen |= plain.View.Actors[a].Slots is { } p && p.Mpi > Fx6.Zero && p.Goal is not null;
            }
        }
        Assert.True(plainSeen, "without intelligence the rival's numbers stay in the view");
    }

    [Fact]
    public void TheSession_KeepsTheBestStepInGoalBest_AfterTheRatioFalls()
    {
        SliceSession s = SliceTestData.Create(new SliceRunConfig { Seed = 6, Threads = 1 });
        SliceWorld w = s.World;
        var mpi = (LongColumn)w.Table.Columns.First(c => c.Name == "inst.mpi");
        long[] values = new long[w.Table.RowCount];
        void SetRatio(double r)
        {
            Array.Fill(values, Fx6.One.Raw);
            values[0] = R(r).Raw;
            mpi.Load(values);
        }
        SetRatio(1.2);
        for (long m = 0; m <= 60; m++) w.RefreshGoal(m);
        Assert.Equal((long)GoalStage.Parity, w.GoalBest(0));
        SetRatio(0.8);
        for (long m = 61; m < 130; m++) w.RefreshGoal(m);
        w.GoalSince(0, out long s1, out long s2, out long s3);
        Assert.Equal(GoalStage.None, GoalMath.Standing(s1, s2, s3));
        Assert.Equal((long)GoalStage.Parity, w.GoalBest(0));   // the stored best survives the fall
    }

    [Fact]
    public void TheSteps_AreHeldIndependently_ADipToParityKeepsTheParityHold()
    {
        var t = new Track();
        for (long m = 0; m < 30; m++) t.Month(m, 2.5);
        for (long m = 30; m < 60; m++) t.Month(m, 1.2);   // dominance and superiority lost, parity kept
        Assert.Equal(GoalStage.Parity, GoalMath.Standing(t.S1, t.S2, t.S3));
        Assert.Equal(60, GoalMath.Held(t.S1, 60));
        Assert.Equal(GoalStage.Parity, t.Achieved(60));
    }

    [Fact]
    public void TheView_CarriesTheGoalOfEveryActor_ConsistentWithTheRatio_AndTheColumnsAreInTheState()
    {
        SliceSession s = SliceTestData.Create(new SliceRunConfig { Seed = 6, Threads = 1 });
        Assert.Contains(s.World.Table.Columns, c => c.Name == "goal.since1");
        Assert.Contains(s.World.Table.Columns, c => c.Name == "goal.best");
        for (long t = 0; t < 36; t++)
        {
            s.StepThroughMonth(t);
            foreach (ActorView av in s.View.Actors)
            {
                GoalView g = av.Slots!.Goal!;
                Assert.Equal(av.Slots.MpiRatio, g.Ratio);
                Assert.Equal(GoalMath.StageOf(g.Ratio, av.Slots.Mpi > Fx6.Zero), g.Stage);
                Assert.True(g.HeldMonths >= 0 && g.HeldMonths <= t + 1);
            }
        }
    }

    [Fact]
    public void WithIntelligence_TheTierWordFollowsTheEstimate_NotTheExactRatio_O109()
    {
        int usa = SliceTestData.Create(new SliceRunConfig { Seed = 6, Threads = 1 }).World.Scenario.ActorIndex("USA");
        SliceSession s = SliceTestData.Create(new SliceRunConfig { Seed = 6, Threads = 1, PlayerActor = usa });
        int estimatedMonths = 0;
        for (long t = 0; t < 48; t++)
        {
            s.StepThroughMonth(t);
            GoalView g = s.View.Actors[usa].Slots!.Goal!;
            if (!g.Estimated)
                continue;
            estimatedMonths++;
            Assert.Equal(g.RivalKnown ? GoalMath.StageOf(g.RatioLow, g.RatioLow > Fx6.Zero) : GoalStage.None, g.Stage);   // the step of the confirmed lower bound
            Assert.Equal(0, g.HeldMonths);                  // the exact hold is not published
            Assert.Equal(-1, g.ChangeMonth);                // nor the date of a change
            Assert.Equal(g.Stage, g.Previous);
            Assert.True(g.Ratio == (g.RivalKnown ? g.RatioLow : Fx6.Zero));   // the ratio field carries the estimate's bound, not the exact value
            Assert.Equal(Fx6.Zero, s.View.Actors[usa].Slots!.MpiRatio);       // the exact ratio is not in the player's view under intelligence
            Assert.True(g.RatioLow <= g.RatioHigh);
        }
        Assert.True(estimatedMonths > 0, "the player has an intelligence estimate of the rival in some month");
    }
}
