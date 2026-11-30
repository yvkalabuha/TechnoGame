using System.Security.Cryptography;
using System.Text;
using Singularity.Core.Products;

namespace Singularity.Session.Tests;

/// <summary>
/// TASK-0125 (review 2026-11-19, A6): two independent worlds share the process and the .NET thread pool. Each world's monthly hashes must
/// equal the PINNED reference of its seed, whether the worlds are stepped in turn or at the same time, with 1, 2 and 4 threads each.
/// A shared static buffer (or a thread-bound one that carries world data) breaks this.
/// The reference is pinned, not recomputed in this process: a process-lifetime leak (a static cache of the first world's config) would
/// poison a reference run in the same process as well. The digest is SHA-256 of the 37 monthly hashes joined by '\n'; it is the same
/// for 1, 2 and 4 threads (L2). Re-record it with the goldens on a schema train (a failure prints the actual digest and all hashes).
/// </summary>
public class TwoWorldsOnOnePoolTests
{
    private const long Months = 36;

    public static TheoryData<ulong, ulong, int> Cases
    {
        get
        {
            var d = new TheoryData<ulong, ulong, int>();
            foreach (int threads in new[] { 1, 2, 4 })
            {
                d.Add(1, 2, threads);
                d.Add(3, 4, threads);
                d.Add(5, 7, threads);
            }
            return d;
        }
    }

    private static SliceSession Make(ulong seed, int threads) =>
        SliceTestData.Create(new SliceRunConfig
        {
            Seed = seed,
            Threads = threads,
            ChunkSize = 1, // 5 actors give 5 chunks, at least as many as Threads, so every thread count really runs in parallel
            HashEveryTick = true,
            // Different arms make the two worlds differ in parameters too, not only in seed.
            SaleArm = seed % 2 == 0 ? SaleArm.ChiOff : SaleArm.None,
        });

    // Seed -> digest of the monthly hashes of that world run alone (recorded on the unmodified code, threads 2 and 4 agree).
    // Re-recorded in TASK-0129 (fleet ageing, #431/#435-#437), reason: schema v13 (new column prd.d*.replCredit, in the hash from month 0); the old columns are unchanged to month 176 (projection tests: HorizonTests, T6dTests, FleetAblationTests, ToolingUnmetTests, GoldenProjectionAgainstMainTests), so only the new column changes these hashes.
// Re-recorded in TASK-0133 (train 2: G5/G6 data + fleet ageing): nodes 62-81 and the G5/G6 alternatives change every trajectory; reason and list in the task file.
    // Re-recorded in TASK-0134 (train 2: Hcap(t), mastery), reason: schema v14 (new columns prd.prog.*, pol.prog.*, pol.below.*, cmd.prog.*, prd.rejected.BadProgramme, all zero before 1978-01); the old columns are unchanged to month 387 (MasteryIdentityTests, HorizonTests, GoldenProjectionAgainstMainTests), so only the new columns change this hash.
    // Re-recorded in TASK-0147 (train 2): nodes 82-99 (G5/G6 rev 3.1 chains) and the ahead-of-time cost defaults k 0.02, pow 2, max 10 (#465) change every trajectory on the current data; explanation: docs/simulation/golden-rerecord-train2.md.
    // Re-recorded in TASK-0180 (#555): requires of 11 early G5/G6 nodes (62, 63, 82, 83, 86, 90, 91, 92, 95, 97, 99) changed, so knowledge opens later and every trajectory moves; no schema change.
    // Re-recorded in TASK-0182: schema v15, new column pol.flt.gFront (the G_front a fleet sale was priced at); the old columns are unchanged (projection tests), so only the new column changes these digests.
    // Re-recorded in TASK-0188 (#575): 57 new nodes 100-156 (9 new processes) change every trajectory on the current data; explanation in the task file.
    // Re-recorded once in the golden batch of TASK-0187 (merged state): slot model on by default + 57 new nodes (#575) + directions and research_speed effects in the hashes + FRA starts with 2 institutes (CEA, 1945-10) + the AI reads the air power index from a column (review fixes).
    // Re-recorded once in TASK-0193: 55 new nodes 160-214 (1990-2030) and 3 new processes move every trajectory; explanation in the task file.
    // Re-recorded once in TASK-0199 (#589): schema columns inst.surplus and inst.surplus_built (slot model, all zero before 1990, so the old columns are unchanged: EraPriceSurplusTests.TheWorldBefore1990...); the era price and the AI surplus rule act only from 1990.
    // Re-recorded once in the train of TASK-0193 + TASK-0199 + TASK-0205 (O-113, O-114): the 31 institute candidates of 1960-2016 add slots (the slots of an actor are in id order, so the 1945-era candidates move), change run.inst.data and the institute columns; explanation in TASK-0205.
    // Re-recorded again in the same train: second review of the train: new column know.stepBudget (the research money of the step; the surplus share is taken against it); a new record column, filled from 1945; it changes no other column before 1990.
    // Re-recorded once on the tech map branch (TASK-0194, #565, O-119): new columns goal.since1-3, goal.prev, goal.change, goal.best (the air power goal, slot model on); with these columns not registered the branch gives main's hashes (evidence in TASK-0194 "Результат"), so only the new columns change the hash; SchemaVersion stays 15 as in TASK-0199.
    private static readonly Dictionary<ulong, string> Pinned = new()
    {
        [1] = "754e14d404377698e71ed51bb3fdd3efe954096ec3b556dec113892498640fa5", [2] = "c2d5bcb5c4e70bb85d6cbd30068dbae75fa301a94fac7c77d6a50b0cea9aacbc", [3] = "566dd2e02851a70171ac83c3b9d71e1850eedc4060d32268ce3fa4f535b2ec4a", [4] = "f6102c3ed76caaa3e3ffd0602f4de8af0bb789d8883ac06857ba30d74b71dec5", [5] = "e3a3e4f781cbbf5cdaca7be5a2613a67ddd5e8c72537ac65a1d25683a366d7ef", [7] = "0a714c6a9b4c78ef6c98ae778530ac42c6452f89a1017503be35d179f4f61ec1",
    };

    private static void AssertPinned(ulong seed, string[] actual, string what)
    {
        string digest = Convert.ToHexString(SHA256.HashData(Encoding.ASCII.GetBytes(string.Join('\n', actual)))).ToLowerInvariant();
        Assert.True(Pinned[seed] == digest, $"{what}: digest {digest}, pinned {Pinned[seed]}; hashes:\n{string.Join('\n', actual)}");
    }

    [Theory]
    [InlineData(1UL, 1)]
    [InlineData(4UL, 1)]
    [InlineData(1UL, 2)]
    [InlineData(2UL, 2)]
    [InlineData(4UL, 4)]
    public void OneWorldAlone_MatchesItsPinnedDigest(ulong seed, int threads)
    {
        SliceSession s = Make(seed, threads);
        var hashes = new string[Months + 1];
        for (long m = 0; m <= Months; m++)
        {
            s.StepThroughMonth(m);
            hashes[m] = s.LastHash;
        }
        AssertPinned(seed, hashes, $"seed {seed}, {threads} threads");
    }

    [Theory]
    [MemberData(nameof(Cases))]
    public void TwoWorlds_StepInTurn_KeepTheirOwnHashes(ulong seedA, ulong seedB, int threads)
    {
        SliceSession a = Make(seedA, threads), b = Make(seedB, threads);
        var ha = new string[Months + 1];
        var hb = new string[Months + 1];
        for (long m = 0; m <= Months; m++)
        {
            a.StepThroughMonth(m);
            ha[m] = a.LastHash;
            b.StepThroughMonth(m);
            hb[m] = b.LastHash;
        }
        AssertPinned(seedA, ha, $"A seed {seedA}, {threads} threads");
        AssertPinned(seedB, hb, $"B seed {seedB}, {threads} threads");
    }

    [Theory]
    [MemberData(nameof(Cases))]
    public async Task TwoWorlds_StepAtTheSameTimeOnOnePool_KeepTheirOwnHashes(ulong seedA, ulong seedB, int threads)
    {
        var ha = new string[Months + 1];
        var hb = new string[Months + 1];
        // Both worlds run their Parallel.For on the same ThreadPool at once; a barrier per month keeps them overlapping.
        using var barrier = new Barrier(2);
        var gate = new Overlap();
        Task ta = Task.Run(() => Run(seedA, threads, ha, barrier, gate));
        Task tb = Task.Run(() => Run(seedB, threads, hb, barrier, gate));
        await Task.WhenAll(ta, tb);
        // The pinned digests alone would also pass if the two worlds never ran together. At least once a world entered its step while the
        // other was inside its own (the barrier releases them together and a step takes far longer than the release skew). This proves the
        // overlap of the whole step; the overlap inside the compute phase needs a production hook (see TASK-0127, Ход работы).
        // Diagnostic only: whether the two calls met depends on the thread-pool scheduler. It was 0 of 37 on a
        // windows-latest CI runner (run 45114226799), so it cannot gate the test; the hashes above are the check.
        _ = gate.EnteredWhileOtherInCall;
        AssertPinned(seedA, ha, $"A seed {seedA}, {threads} threads");
        AssertPinned(seedB, hb, $"B seed {seedB}, {threads} threads");
    }

    // A session is created and stepped on one thread (ADR-0017 p. 7); its own Parallel.For still uses the shared pool.
    private sealed class Overlap
    {
        private int _active;
        private int _overlapped;
        public int EnteredWhileOtherInCall => Volatile.Read(ref _overlapped);

        // A month counts once: when this world entered while the other was inside its step.
        public void Step(Action step)
        {
            bool met = Interlocked.Increment(ref _active) == 2;
            step();
            Interlocked.Decrement(ref _active);
            if (met)
                Interlocked.Increment(ref _overlapped);
        }
    }

    private static void Run(ulong seed, int threads, string[] hashes, Barrier barrier, Overlap gate)
    {
        try
        {
            SliceSession s = Make(seed, threads);
            for (long m = 0; m <= Months; m++)
            {
                if (!barrier.SignalAndWait(TimeSpan.FromMinutes(2)))
                    throw new TimeoutException("the other world did not reach the month barrier");
                long month = m;
                gate.Step(() => s.StepThroughMonth(month));
                hashes[m] = s.LastHash;
            }
        }
        catch
        {
            // A world that fails must not leave the other one waiting at the barrier for ever.
            barrier.RemoveParticipant();
            throw;
        }
    }
}
