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
