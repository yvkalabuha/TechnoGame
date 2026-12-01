using Singularity.Core.Data;
using Singularity.Core.Data.Yaml;

namespace Singularity.Core.Tests.Data;

/// <summary>DEBT-0146: hostile mod input (depth, size, symbolic links) fails with a clear DataLoadException.</summary>
public class InputLimitsTests : IDisposable
{
    private readonly TestMods _mods = new();

    public void Dispose() => _mods.Dispose();

    private static string Nested(int depth) => "k: " + new string('[', depth) + new string(']', depth);

    [Fact]
    public void Depth_AtLimit_Parses() =>
        Assert.NotNull(StrictYaml.Parse(Nested(StrictYaml.MaxDepth - 1), "t.yaml"));

    [Fact]
    public void Depth_OverLimit_Fails()
    {
        var e = Assert.Throws<DataLoadException>(() => StrictYaml.Parse(Nested(StrictYaml.MaxDepth + 1), "t.yaml"));
        Assert.Contains("nesting is deeper", e.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void Size_OverLimit_Fails()
    {
        string text = "k: a\n#" + new string('x', StrictYaml.MaxTextLength);
        var e = Assert.Throws<DataLoadException>(() => StrictYaml.Parse(text, "t.yaml"));
        Assert.Contains("larger than", e.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void ModFile_OverByteLimit_FailsBeforeReading()
    {
        string core = _mods.CopyCore();
        File.WriteAllText(Path.Combine(core, "nodes.yaml"), new string(' ', StrictYaml.MaxTextLength * 4 + 1));
        var e = Assert.Throws<DataLoadException>(() => ModLoader.Load(core));
        Assert.Contains("larger than the limit", e.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void SymlinkedFile_InModFolder_Fails()
    {
        string core = _mods.CopyCore();
        File.CreateSymbolicLink(Path.Combine(core, "extra.yaml"), Path.Combine(TestMods.CoreDir, "nodes.yaml"));
        var e = Assert.Throws<DataLoadException>(() => ModLoader.Load(core));
        Assert.Contains("symbolic links", e.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void SymlinkedFolder_InModFolder_Fails()
    {
        string core = _mods.CopyCore();
        Directory.CreateSymbolicLink(Path.Combine(core, "scenarios"), TestMods.RepoRoot);
        var e = Assert.Throws<DataLoadException>(() => ModLoader.Load(core));
        Assert.Contains("symbolic links", e.Message, StringComparison.Ordinal);
    }
}
