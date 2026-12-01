using System.Linq;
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

    static readonly PlateBox Area = new(0, 0, 400, 300);

    [Fact]
    public void A_plate_stays_where_it_wants_when_nothing_is_near()
    {
        Assert.True(PlateFit.TryPlace(new PlateBox(100, 100, 22, 22), new PlateBox[0], Area, 4f, out var p));
        Assert.Equal(new PlateBox(100, 100, 22, 22), p);
    }

    [Fact]
    public void Three_badges_wanted_on_top_of_each_other_end_at_least_4_du_apart()
    {
        var placed = new System.Collections.Generic.List<PlateBox>();
        var want = new[] { new PlateBox(100, 100, 22, 22), new PlateBox(110, 105, 22, 22), new PlateBox(120, 110, 22, 22) };
        foreach (var w in want)
        {
            Assert.True(PlateFit.TryPlace(w, placed.ToArray(), Area, 4f, out var p));
            foreach (var o in placed) Assert.False(p.Near(o, 4f));
            placed.Add(p);
        }
    }

    [Fact]
    public void A_summary_moves_off_a_badge_and_a_badge_off_the_summary_and_none_overlap()
    {
        var badge = new PlateBox(90, 90, 22, 22);
        Assert.True(PlateFit.TryPlace(new PlateBox(80, 80, 72, 60), new[] { badge }, Area, 4f, out var summary));
        Assert.False(summary.Near(badge, 4f));
        Assert.True(PlateFit.TryPlace(badge, new[] { summary }, Area, 4f, out var badge2));
        Assert.False(badge2.Near(summary, 4f));
    }

    [Fact]
    public void A_plate_stays_inside_the_area_and_is_dropped_when_nothing_is_free()
    {
        Assert.True(PlateFit.TryPlace(new PlateBox(380, 280, 22, 22), new PlateBox[0], Area, 4f, out var p) ? p.Right <= 400 && p.Bottom <= 300 : true);
        var wall = new PlateBox(0, 0, 400, 300);
        Assert.False(PlateFit.TryPlace(new PlateBox(100, 100, 22, 22), new[] { wall }, Area, 4f, out _));
    }

    [Fact]
    public void PlaceBadges_CountsOnlyTheBadgesThatFoundAPlace()
    {
        var wants = new[] { new PlateBox(10, 10, 22, 22), new PlateBox(200, 100, 22, 22), new PlateBox(12, 12, 22, 22) };
        var placed = new PlateBox[3]; var drawn = new bool[3];
        var wall = new[] { new PlateBox(150, 0, 250, 300) };   // the right part of the area is taken
        int n = PlateFit.PlaceBadges(wants, wall, Area, 4f, new PlateBox[16], placed, drawn);
        Assert.Equal(drawn.Count(d => d), n);
        Assert.True(drawn[0]);
        Assert.True(drawn[2]);
        Assert.False(placed[0].Near(placed[2], 4f));
        Assert.False(drawn[1] && placed[1].Near(wall[0], 4f));
        var full = new[] { new PlateBox(0, 0, 400, 300) };
        Assert.Equal(0, PlateFit.PlaceBadges(wants, full, Area, 4f, new PlateBox[16], placed, drawn));
    }

    [Fact]
    public void Marks_offset_by_15_du_on_both_axes_overlap_and_make_a_summary()
    {
        // B stands at (115, 15) from the origin, A at (100, 0): the squares of 16 du overlap although the centres are 21 du apart
        float rb = MathF.Sqrt(115f * 115f + 15f * 15f) / 100f, ab = MathF.Atan2(15f, 115f) * 180f / MathF.PI;
        var show = Run(new[] { 1f, rb }, new[] { 0f, ab }, new[] { 0, 0 }, 100f, 16f, 1);
        Assert.Equal(SectorShow.Summary, show[0]);
    }
}
