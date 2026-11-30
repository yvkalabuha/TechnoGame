using System;
using Singularity.Client.Spike;
using Xunit;

namespace Singularity.Client.Audio.Tests;

/// <summary>TASK-0192 A2: a crowded sector shows a summary instead of overlapping marks; marks appear where they fit.</summary>
public class NodeDensityTests
{
    static SectorShow[] Run(float[] ring, float[] deg, int[] sec, float unit, float side, int n = 2)
    {
        var show = new SectorShow[n];
        NodeDensity.Pick(ring, deg, sec, unit, side, show);
        return show;
    }

    [Fact]
    public void Two_marks_closer_than_side_plus_gap_make_a_summary_of_that_sector_only()
    {
        // sector 0: 10 px apart along a ring at 100 px radius; sector 1: far apart
        var show = Run(new[] { 1f, 1.1f, 1f, 1f }, new[] { 0f, 0f, 90f, 180f }, new[] { 0, 0, 1, 1 }, 100f, 16f);
        Assert.Equal(SectorShow.Summary, show[0]);
        Assert.Equal(SectorShow.Marks, show[1]);
    }

    [Fact]
    public void Gap_of_exactly_four_du_still_fits_and_three_does_not()
    {
        Assert.Equal(SectorShow.Marks, Run(new[] { 1f, 1.2f }, new[] { 0f, 0f }, new[] { 0, 0 }, 100f, 16f, 1)[0]);   // 20 px centre to centre
        Assert.Equal(SectorShow.Summary, Run(new[] { 1f, 1.19f }, new[] { 0f, 0f }, new[] { 0, 0 }, 100f, 16f, 1)[0]);   // 19 px
    }

    [Fact]
    public void Zooming_in_brings_the_marks_back()
    {
        var ring = new[] { 1f, 1.1f }; var deg = new[] { 0f, 0f }; var sec = new[] { 0, 0 };
        Assert.Equal(SectorShow.Summary, Run(ring, deg, sec, 100f, 16f, 1)[0]);
        Assert.Equal(SectorShow.Marks, Run(ring, deg, sec, 300f, 16f, 1)[0]);
    }

    [Fact]
    public void A_larger_mark_needs_more_room_and_empty_sectors_show_marks()
    {
        var ring = new[] { 1f, 1.25f }; var deg = new[] { 0f, 0f }; var sec = new[] { 0, 0 };   // 25 px apart
        Assert.Equal(SectorShow.Marks, Run(ring, deg, sec, 100f, 16f)[0]);
        Assert.Equal(SectorShow.Summary, Run(ring, deg, sec, 100f, 24f)[0]);
        Assert.Equal(SectorShow.Marks, Run(ring, deg, sec, 100f, 24f)[1]);
    }

    [Fact]
    public void Summary_lines_list_only_states_that_have_nodes_in_legend_order()
    {
        var lines = new int[4];
        Assert.Equal(3, NodeDensity.SummaryLines(new[] { 5, 0, 2, 1 }, lines));
        Assert.Equal(new[] { 0, 2, 3 }, lines[..3]);
        Assert.Equal(0, NodeDensity.SummaryLines(new[] { 0, 0, 0, 0 }, lines));
    }

    [Fact]
    public void A_summary_line_is_at_least_16_du_tall()
    {
        Assert.Equal(48f, NodeDensity.SummaryHeight(3, 10f));
        Assert.Equal(60f, NodeDensity.SummaryHeight(3, 20f));
    }
}
