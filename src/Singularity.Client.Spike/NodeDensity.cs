#nullable enable
using System;

namespace Singularity.Client.Spike;

/// <summary>What one sector of the planisphere shows at the current zoom (TASK-0192, A2): its node marks, or a summary of counts by state.</summary>
public enum SectorShow { Marks, Summary }

/// <summary>Godot-free rule that picks, per sector, whether the node marks fit (A2: a mark is at least 16 du, and neighbours keep at least <see cref="MinGapDu"/> between them).
/// The planisphere and the shot assertions both come through here.</summary>
public static class NodeDensity
{
    /// <summary>Smallest clear gap between two marks of a sector, in du.</summary>
    public const float MinGapDu = 4f;

    /// <summary>Number of states a summary line can show: Unknown, Frontier, Known, Mastered (the Selected ring is not a state of its own).</summary>
    public const int SummaryStates = 4;

    /// <summary>Fills <paramref name="show"/> per sector: Marks when every pair of nodes of the sector stands at least <paramref name="markSide"/> + <see cref="MinGapDu"/> apart
    /// (centre to centre, so the squares of the marks keep the gap in every direction), otherwise Summary. Positions are polar (ring units * <paramref name="unit"/>); a sector without nodes shows Marks.</summary>
    public static void Pick(ReadOnlySpan<float> ring, ReadOnlySpan<float> degrees, ReadOnlySpan<int> sector, float unit, float markSide, Span<SectorShow> show)
    {
        show.Fill(SectorShow.Marks);
        float need = markSide + MinGapDu, need2 = need * need;
        for (int i = 0; i < ring.Length; i++)
        {
            if (sector[i] < 0 || sector[i] >= show.Length || show[sector[i]] == SectorShow.Summary) continue;
            float ai = degrees[i] * (MathF.PI / 180f), xi = MathF.Cos(ai) * ring[i] * unit, yi = MathF.Sin(ai) * ring[i] * unit;
            for (int j = i + 1; j < ring.Length; j++)
            {
                if (sector[j] != sector[i]) continue;
                float aj = degrees[j] * (MathF.PI / 180f), dx = MathF.Cos(aj) * ring[j] * unit - xi, dy = MathF.Sin(aj) * ring[j] * unit - yi;
                // the marks are squares of a side: they keep the gap when either axis is far enough
                if (MathF.Abs(dx) < need && MathF.Abs(dy) < need && dx * dx + dy * dy < need2) { show[sector[i]] = SectorShow.Summary; break; }
            }
        }
    }

    /// <summary>The summary lines of a sector: the states that have nodes, in legend order, written into <paramref name="states"/>; returns how many.</summary>
    public static int SummaryLines(ReadOnlySpan<int> countByState, Span<int> states)
    {
        int n = 0;
        for (int s = 0; s < SummaryStates && s < countByState.Length && n < states.Length; s++) if (countByState[s] > 0) states[n++] = s;
        return n;
    }

    /// <summary>Height of a summary block of <paramref name="lines"/> lines of <paramref name="lineDu"/> each (a mark is never drawn smaller than 16 du, so a line is at least that tall).</summary>
    public static float SummaryHeight(int lines, float lineDu) => lines * Math.Max(lineDu, TreeClarity.MarkDu);
}

/// <summary>A rectangle in du for the placement rules (Godot-free).</summary>
public readonly record struct PlateBox(float X, float Y, float W, float H)
{
    public float Right => X + W;
    public float Bottom => Y + H;

    /// <summary>True when the boxes, each grown by half of <paramref name="gap"/>, overlap: they stand closer than the gap.</summary>
    public bool Near(PlateBox o, float gap) => X < o.Right + gap && o.X < Right + gap && Y < o.Bottom + gap && o.Y < Bottom + gap;

    public PlateBox Moved(float dx, float dy) => new(X + dx, Y + dy, W, H);
}

/// <summary>Picks a free place for a plate (a sector summary, a route badge): the wanted place if it is clear of every blocker by the gap and inside the area,
/// otherwise the nearest of a fixed fan of shifts (TASK-0192 A9: summaries, route badges and the goal callout never overlap).</summary>
public static class PlateFit
{
    public const float Step = 12f;
    public const int Rings = 10;

    public static bool Clear(PlateBox box, ReadOnlySpan<PlateBox> blockers, PlateBox area, float gap)
    {
        if (box.X < area.X || box.Y < area.Y || box.Right > area.Right || box.Bottom > area.Bottom) return false;
        foreach (var b in blockers) if (box.Near(b, gap)) return false;
        return true;
    }

    /// <summary>True and the place when one is found; false when none is free (the caller drops the plate rather than draw it over another).</summary>
    public static bool TryPlace(PlateBox want, ReadOnlySpan<PlateBox> blockers, PlateBox area, float gap, out PlateBox placed)
    {
        placed = want;
        if (Clear(want, blockers, area, gap)) return true;
        for (int ring = 1; ring <= Rings; ring++)
        {
            float s = ring * Step;
            for (int k = 0; k < 8; k++)
            {
                // up, down, left, right, then the diagonals
                float dx = k switch { 2 => -s, 3 => s, 4 or 6 => -s, 5 or 7 => s, _ => 0 };
                float dy = k switch { 0 => -s, 1 => s, 4 or 5 => -s, 6 or 7 => s, _ => 0 };
                var cand = want.Moved(dx, dy);
                if (Clear(cand, blockers, area, gap)) { placed = cand; return true; }
            }
        }
        return false;
    }

    /// <summary>Places route badges one after another: each keeps <paramref name="gap"/> from the badges placed before it and from the plates in <paramref name="fixedPlates"/>;
    /// <paramref name="drawn"/>[k] is false for a badge that found no place. Returns how many were placed (the shot check counts drawn badges, not path rows).</summary>
    public static int PlaceBadges(ReadOnlySpan<PlateBox> wants, ReadOnlySpan<PlateBox> fixedPlates, PlateBox area, float gap, PlateBox[] scratch, Span<PlateBox> placed, Span<bool> drawn)
    {
        int nf = Math.Min(fixedPlates.Length, scratch.Length), nb = 0, count = 0;
        for (int q = 0; q < nf; q++) scratch[q] = fixedPlates[q];
        for (int k = 0; k < wants.Length; k++)
        {
            drawn[k] = false;
            if (nf + nb >= scratch.Length) continue;
            var all = scratch.AsSpan(0, nf + nb);
            if (!TryPlace(wants[k], all, area, gap, out var fit)) continue;
            scratch[nf + nb] = fit; nb++;
            placed[k] = fit; drawn[k] = true; count++;
        }
        return count;
    }
}
