using Singularity.Core.Commands;
using Singularity.Core.Intelligence;
using Singularity.Core.Policy;
using Singularity.Kernel;

namespace Singularity.Session.Tests;

/// <summary>DEBT-0146: an undefined enum value in a command line is a format error, not a silent cast.</summary>
public class CommandCodecEnumRangeTests
{
    [Fact]
    public void Source_Undefined_Fails()
    {
        var logged = new LoggedCommand(new CommandKey(5, SourceClass.Player, 0, 3), new BuildInstitute(0, 1));
        string line = CommandCodec.Encode(logged).Replace("\"source\":0", "\"source\":99", StringComparison.Ordinal);
        Assert.Throws<FormatException>(() => CommandCodec.Decode(line));
    }

    [Fact]
    public void IntelMode_Undefined_Fails()
    {
        var shares = new BudgetShares(Fx6.Zero, Fx6.Zero, Fx6.Zero, Fx6.Zero, Fx6.Zero, Fx6.Zero);
        var logged = new LoggedCommand(new CommandKey(5, SourceClass.Player, 0, 3),
            new SetBudgetShares(0, shares, [new IntelTarget(1, IntelMode.Observe)]));
        string good = CommandCodec.Encode(logged);
        Assert.Equal(IntelMode.Observe, ((SetBudgetShares)CommandCodec.Decode(good).Command).Targets[0].Mode);
        string bad = good.Replace("[1,1]", "[1,77]", StringComparison.Ordinal);
        Assert.NotEqual(good, bad);
        Assert.Throws<FormatException>(() => CommandCodec.Decode(bad));
    }

    [Fact]
    public void SaleCircle_Undefined_Fails()
    {
        var logged = new LoggedCommand(new CommandKey(5, SourceClass.Player, 0, 3), new OfferLicence(0, 2, Fx6.FromRaw(1), SaleCircle.All));
        string good = CommandCodec.Encode(logged);
        Assert.Equal(logged.Command, CommandCodec.Decode(good).Command);
        string bad = good[..good.LastIndexOf(':')] + ":99}";
        Assert.Throws<FormatException>(() => CommandCodec.Decode(bad));
    }
}
