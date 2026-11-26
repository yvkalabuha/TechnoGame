using Singularity.Kernel;

namespace Singularity.Session.Tests;

public class MoneyDisplayTests
{
    [Fact]
    public void TheFactor_IsEightyMillionOf1950_TimesTheDeflatorTo1990()
    {
        double expected = 80.0 * 59.305 / 12.195;
        Assert.Equal(expected, MoneyDisplay.UsdMillion1990PerIndex.ToDouble(), 4);
        Assert.Equal(389.04, MoneyDisplay.UsdMillion1990PerIndex.ToDouble(), 1);   // the figure of the economy note
    }

    [Fact]
    public void AnIndexAmount_ConvertsToMillionsOf1990Dollars()
    {
        Assert.Equal(389.04, MoneyDisplay.UsdMillion1990(Fx6.One).ToDouble(), 1);
        Assert.Equal(148.8, MoneyDisplay.UsdMillion1990(Fx6.FromRaw(382_400)).ToDouble(), 1);   // a node of 0.38 index (the first frame showed «0»)
    }

    [Fact]
    public void TheYamlComment_NamesTheSameBase()
    {
        string dir = AppContext.BaseDirectory;
        while (!File.Exists(Path.Combine(dir, "Singularity.sln"))) dir = Path.GetDirectoryName(dir)!;
        Assert.Contains("1 index per month = $80 M of 1950", File.ReadAllText(Path.Combine(dir, "mods", "core", "product_classes.yaml")));
    }
}
