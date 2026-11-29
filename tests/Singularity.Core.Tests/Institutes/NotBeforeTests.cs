using Singularity.Core.Data;
using Singularity.Core.Institutes;
using Singularity.Core.Knowledge;
using Singularity.Core.Tests.Data;
using Singularity.Kernel;

namespace Singularity.Core.Tests.Institutes;

/// <summary>O-114: <c>not_before</c> of an institute row keeps its project from starting earlier, whatever the window of its historical year says.</summary>
public class NotBeforeTests
{
    private sealed class Inputs : IInstituteInputs
    {
        public Fx6 Priority(int actorRow, int nodeRow, long month) => Fx6.One;
        public bool IsKnown(int actorRow, int nodeRow) => false;
        public bool InFrontier(int actorRow, int nodeRow) => false;
        public bool DiscoveredByResearch(int actorRow, int nodeRow) => false;
        public int OrderNode(InstituteHandle s) => 0;
        public long PlayerBuildMonth(InstituteHandle s) => -1;
        public bool PlayerControlled(int actorRow) => false;
        public Fx6 BuildFunding(int actorRow) => Fx6.One;
        public void GoalPath(int actorRow, long month, Span<byte> tier) { }
        public Fx6 SurplusShare(int actorRow, long month) => Fx6.Zero;
    }

    // Two USA candidates with the same historical year 1955 (window opens in 1945): one without the field, one with not_before 1970.
    private static GameData Data(string extra)
    {
        string dir = Directory.CreateTempSubdirectory("notbefore-mods").FullName;
        try
        {
            foreach (string f in Directory.GetFiles(TestMods.CoreDir, "*", SearchOption.AllDirectories))
            {
                string to = Path.Combine(dir, Path.GetRelativePath(TestMods.CoreDir, f));
                Directory.CreateDirectory(Path.GetDirectoryName(to)!);
                File.Copy(f, to);
            }
            File.AppendAllText(Path.Combine(dir, "institutes.yaml"), extra);
            return ModLoader.Load(dir);
        }
        finally
        {
            Directory.Delete(dir, true);
        }
    }

    private const string Rows =
        "\n  - {id: usa_nb_free, country: USA, founded: 1950, ref_year: 1955, areas: {mech: 1}, directions: {ctrl: 2, elec: 1}, source: \"test\"}"
        + "\n  - {id: usa_nb_late, country: USA, founded: 1950, ref_year: 1955, not_before: 1970, areas: {mech: 1}, directions: {ctrl: 2, elec: 1}, source: \"test\"}\n";

    private static (InstituteSystem Sys, InstituteHandle Free, InstituteHandle Late) Make()
    {
        GameData data = Data(Rows);
        ScenarioData scenario = data.Scenario("jet_slice_1945");
        var p = new InstituteParams();
        KnowledgeGraph g = KnowledgeGraph.FromData(data.Nodes, scenario.Disciplines, new KnowledgeParams());
        InstituteLayout layout = InstituteLayout.FromData(data.Institutes, scenario, g, p);
        int usa = scenario.ActorIndex("USA");
        InstituteHandle H(string id) => new(usa, Enumerable.Range(0, layout.SlotCount(usa)).Single(k => layout.IdOf(new InstituteHandle(usa, k)) == id));
        var sys = new InstituteSystem(new Table(layout.ActorCount), layout, p, g, new Inputs());
        return (sys, H("usa_nb_free"), H("usa_nb_late"));
    }

    [Fact]
    public void AProject_StartsOnlyFromNotBefore_AndARowWithoutTheFieldStartsInItsWindow()
    {
        (InstituteSystem sys, InstituteHandle free, InstituteHandle late) = Make();
        long m1960 = sys.Layout.FirstMonthOf(1960), m1969 = sys.Layout.FirstMonthOf(1969), m1970 = sys.Layout.FirstMonthOf(1970);
        Assert.Equal(BuildCheck.Ok, sys.CanBuild(free, m1960));
        Assert.Equal(BuildCheck.TooEarly, sys.CanBuild(late, m1960));
        Assert.Equal(BuildCheck.TooEarly, sys.CanBuild(late, m1969 + 11));
        Assert.Equal(BuildCheck.Ok, sys.CanBuild(late, m1970));
        Assert.Equal(1970, sys.Layout.EarliestBuildYear(late, 10));
        Assert.Equal(1945, sys.Layout.EarliestBuildYear(free, 10));
    }

    [Fact]
    public void TheFieldIsPartOfTheDataHash_AndDataWithoutItKeepsItsHash()
    {
        string withField = Data(Rows).Institutes.Hash;
        string without = Data(Rows.Replace(", not_before: 1970", "")).Institutes.Hash;
        Assert.NotEqual(withField, without);
    }
}
