using Singularity.Client.Spike;

namespace Singularity.Client.Audio.Tests;

public class FtlNamesTests
{
    const string Sample = "# comment\nnode-s9-fnd-stored_program_architecture =\n    .name = Архитектура с хранимой программой\n    .short = Хран. прогр.\n    .anchor = Отчёт фон Неймана, 30.06.1945\n    .history = long text\n\nnode-s9-eng-electronic_computer_g1 =\n    .name = Ламповая ЭВМ (ENIAC)\n";

    [Fact]
    public void Parse_ReadsNameShortAndAnchorOfEveryNode()
    {
        var t = FtlNames.Parse(Sample);
        Assert.Equal(2, t.Count);
        var a = t[FtlNames.KeyOf("s9.fnd.stored_program_architecture")];
        Assert.Equal(("Архитектура с хранимой программой", "Хран. прогр.", "Отчёт фон Неймана, 30.06.1945"), (a.Name, a.Short, a.Anchor));
        var b = t["node-s9-eng-electronic_computer_g1"];
        Assert.Equal(("Ламповая ЭВМ (ENIAC)", "Ламповая ЭВМ (ENIAC)", ""), (b.Name, b.Short, b.Anchor));
    }

    [Fact]
    public void EveryNodeOfTheMod_HasANameInBothLanguages_InTheFluentFile()
    {
        string? dir = AppContext.BaseDirectory;
        while (dir != null && !File.Exists(Path.Combine(dir, "Singularity.sln"))) dir = Path.GetDirectoryName(dir);
        Assert.NotNull(dir);
        var ids = File.ReadLines(Path.Combine(dir!, "mods", "core", "nodes.yaml")).Select(l => System.Text.RegularExpressions.Regex.Match(l, @"id: (s\d+\.[a-z]+\.[a-z0-9_]+)")).Where(m => m.Success).Select(m => m.Groups[1].Value).Distinct().ToArray();
        Assert.True(ids.Length > 100);
        foreach (string lang in new[] { "ru", "en" })
        {
            var table = FtlNames.Parse(File.ReadAllText(Path.Combine(dir!, "mods", "core", "locale", lang, "data.ftl")));
            foreach (string i in ids) Assert.True(table.ContainsKey(FtlNames.KeyOf(i)), lang + ": no name for " + i);
        }
    }
}
