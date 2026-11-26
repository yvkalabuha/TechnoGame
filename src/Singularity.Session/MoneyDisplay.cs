using Singularity.Kernel;

namespace Singularity.Session;

/// <summary>
/// The one factor that turns the money of the model (the budget index, in index per month) into the dollars the player reads (#476, O-106). The research money, the prices of nodes and the monthly rate of a
/// focus are all in index units; the client multiplies by this and never guesses its own. Display only: it is not part of any state or hash.
/// </summary>
public static class MoneyDisplay
{
    /// <summary>
    /// Millions of 1990 US dollars in one budget index (per month or per whole; constant prices): 1 index per month = 80 M$ of 1950 (R-$, mods/core/product_classes.yaml) times the BEA GDP deflator
    /// 1990/1950 = 59.305/12.195 (docs/game-design/economy/budget-money-display.md §1: 389.04 M$ per index-month).
    /// </summary>
    public static readonly Fx6 UsdMillion1990PerIndex = Fx6.FromRaw(389_044_690);

    /// <summary>Millions of 1990 dollars of an amount in index units.</summary>
    public static Fx6 UsdMillion1990(Fx6 index) => index * UsdMillion1990PerIndex;
}
