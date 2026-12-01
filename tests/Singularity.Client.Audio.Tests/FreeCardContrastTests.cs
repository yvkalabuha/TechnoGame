using Singularity.Client.Spike;

namespace Singularity.Client.Audio.Tests;

/// <summary>TASK-0192 B5: the dark text on the amber card of a free institute must read (WCAG 4.5:1), in colour and in greyscale (the contrast is luminance only).</summary>
public class FreeCardContrastTests
{
    [Fact]
    public void InkOnTheFreeCard_IsAtLeast4_5To1()
    {
        double r = ColorMath.Contrast(ColorMath.FromHex(Palette.Ink), ColorMath.FromHex(Palette.C.Warn));
        Assert.True(r >= 4.5, $"ink on warn is {r:F2}:1");
    }

    [Fact]
    public void InkOnTheOtherCardStates_IsAtLeast4_5To1()
    {
        foreach (string bg in new[] { Palette.C.Sheet, Palette.C.Hover, Palette.C.Paper })
        {
            double r = ColorMath.Contrast(ColorMath.FromHex(Palette.Ink), ColorMath.FromHex(bg));
            Assert.True(r >= 4.5, $"ink on {bg} is {r:F2}:1");
        }
    }
}
