using System.Security.Cryptography;
using System.Text;
using Singularity.Core.Data;
using Singularity.Core.Institutes;
using Singularity.Kernel;
using Singularity.Session;
using Xunit;

namespace Singularity.Session.Tests;

/// <summary>TASK-0205 (O-113): the 31 institute candidates of 1960-2016 leave the world before 1990 as it was, on every month 1945-1989.</summary>
public class Pre1990CandidatesTests
{
    internal static GameData DataWithoutCandidates()
    {
        string dir = Directory.CreateTempSubdirectory("pre1990-mods").FullName;
        try
        {
            string core = Path.Combine(SliceTestData.RepoRoot, "mods", "core");
            foreach (string f in Directory.GetFiles(core, "*", SearchOption.AllDirectories))
            {
                string to = Path.Combine(dir, Path.GetRelativePath(core, f));
                Directory.CreateDirectory(Path.GetDirectoryName(to)!);
                File.Copy(f, to);
            }
            string yaml = Path.Combine(dir, "institutes.yaml");
            string[] kept = File.ReadAllLines(yaml).Where(l => !l.Contains("not_before:")).ToArray();
            Assert.True(kept.Length < File.ReadAllLines(yaml).Length, "the candidates are present in the data");
            File.WriteAllLines(yaml, kept);
            return ModLoader.Load(dir);
        }
        finally
        {
            Directory.Delete(dir, true);
        }
    }

    private static string Digest(Column c)
    {
        using var h = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        foreach (long v in Values(c))
            h.AppendData(BitConverter.GetBytes(v));
        return Convert.ToHexStringLower(h.GetHashAndReset());
    }

    private static IEnumerable<long> Values(Column c) => c switch
    {
        LongColumn l => l.Current.ToArray(),
        IntColumn i => i.Current.ToArray().Select(v => (long)v),
        _ => [],
    };

    // Columns with one cell per (actor, slot): the name is prefix.slot[.rest]. The slots are in id order (candidates after the standing ones), so the same
    // institute sits at another slot number when candidates are added (O-113): such columns are compared by the institute id, not by the slot number.
    private static readonly string[] SlotPrefixes =
        ["inst.order", "inst.stamp", "inst.build", "inst.act", "inst.aif", "inst.aifn", "inst.xf", "inst.dx", "inst.ai", "inst.cur", "inst.abuild", "inst.prog",
         "inst.done", "inst.exp", "inst.q", "inst.fl", "inst.fn", "inst.fm", "inst.fr", "know.snode", "know.sprog"];

    private static bool TrySlotColumn(string name, out string prefix, out int slot, out string rest)
    {
        foreach (string p in SlotPrefixes)
        {
            if (!name.StartsWith(p + ".", StringComparison.Ordinal))
                continue;
            string tail = name[(p.Length + 1)..];
            int dot = tail.IndexOf('.');
            if (int.TryParse(dot < 0 ? tail : tail[..dot], System.Globalization.NumberStyles.None, System.Globalization.CultureInfo.InvariantCulture, out slot))
            {
                prefix = p;
                rest = dot < 0 ? "" : tail[dot..];
                return true;
            }
        }
        prefix = rest = "";
        slot = 0;
        return false;
    }

    private static (Dictionary<string, string> Plain, Dictionary<string, long> BySlotId) Snapshot(SliceSession s)
    {
        var plain = new Dictionary<string, string>();
        var bySlot = new Dictionary<string, long>();
        var layout = s.World.Institutes!.Layout;
        foreach (Column c in s.World.Table.Columns)
        {
            if (c.Name == "run.inst.data")
                continue;   // the hash of the data differs by construction
            if (!TrySlotColumn(c.Name, out string prefix, out int slot, out string rest))
            {
                plain[c.Name] = Digest(c);
                continue;
            }
            long[] cells = Values(c).ToArray();
            for (int actor = 0; actor < cells.Length; actor++)
            {
                if (slot < layout.SlotCount(actor))
                    bySlot[$"{prefix}|{layout.IdOf(new Singularity.Core.Institutes.InstituteHandle(actor, slot))}|{rest}|{actor}"] = cells[actor];
                else
                    Assert.Equal(0, cells[actor]);   // a slot the actor does not have stays empty
            }
        }
        return (plain, bySlot);
    }

    [Fact]
    public void In1990_AtMostOneClippedProjectRunsPerCountry_AndTheUpkeepCeilingHolds()
    {
        SliceSession s = SliceTestData.Create(new SliceRunConfig { Seed = 3 });
        var inst = s.World.Institutes!;
        long from = inst.Layout.FirstMonthOf(1990), most = 0;
        int started = 0;
        Fx6 ceiling = new SlotParams().UpkeepCeilingShare;
        for (long t = 0; t < from + 24; t++)
        {
            s.StepThroughMonth(t);
            if (t < from - 1)
                continue;
            for (int a = 0; a < s.World.Scenario.ActorCount; a++)
            {
                int running = 0;
                Fx6 upkeep = Fx6.Zero;
                for (int k = 0; k < inst.Layout.SlotCount(a); k++)
                {
                    var h = new Singularity.Core.Institutes.InstituteHandle(a, k);
                    if (!inst.Building(h) || inst.Layout.EarliestBuildYear(h, inst.Parameters.WindowYears) <= inst.Layout.RefYear(h) - inst.Parameters.WindowYears)
                        continue;
                    running++;
                    started++;
                    upkeep += inst.Parameters.UpkeepPerLevel * Fx6.FromInt(inst.Layout.TotalLevels(h));
                }
                most = Math.Max(most, running);
                Assert.True(upkeep <= ceiling, $"month {t}, actor {a}: the upkeep of the running projects is above the ceiling");
            }
        }
        Assert.True(started > 0, "the candidates are built from 1990");
        Assert.True(most == 1, $"most projects of one country at once: {most}");
    }

    [Fact]
    public void TheWorldBefore1990_IsTheSame_WithAndWithoutTheCandidatesOf1960To2016_OnEveryMonth()
    {
        var config = new SliceRunConfig { Seed = 3 };
        SliceSession without = SliceSession.Create(DataWithoutCandidates(), config), with = SliceTestData.Create(config);
        var differing = new SortedSet<string>(StringComparer.Ordinal);
        long firstMonth = -1;
        // Month 0 is 1945-09, so month 531 is 1989-12.
        for (long t = 0; t < 532; t++)
        {
            without.StepThroughMonth(t);
            with.StepThroughMonth(t);
            (Dictionary<string, string> pa, Dictionary<string, long> sa) = Snapshot(without);
            (Dictionary<string, string> pb, Dictionary<string, long> sb) = Snapshot(with);
            foreach (string name in pa.Keys)
            {
                if (pb.TryGetValue(name, out string? other) && other != pa[name] && differing.Add(name) && firstMonth < 0)
                    firstMonth = t;
            }
            foreach (string key in sa.Keys)
            {
                if (sb.TryGetValue(key, out long other) && other != sa[key] && differing.Add(key) && firstMonth < 0)
                    firstMonth = t;
            }
        }
        Assert.True(with.World.Calendar.DateOf(with.Tick).Year < 1990);
        Assert.True(differing.Count == 0, $"first difference in month {firstMonth}: {string.Join(", ", differing.Take(20))}");
    }
}
