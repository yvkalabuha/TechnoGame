#nullable enable
using System.Collections.Generic;

namespace Singularity.Client.Spike;

/// <summary>
/// Reads the node names of a mod's Fluent file (mods/core/locale/LANG/data.ftl: entries `node-sN-type-name` with `.name`, `.short`, `.anchor`). The client table (data.csv) lags behind the mod,
/// so a node the csv does not know (the 57 + 55 new nodes of TASK-0188) is named from here instead of showing its id.
/// </summary>
public static class FtlNames
{
    public readonly record struct NodeText(string Name, string Short, string Anchor);

    /// <summary>Key of a node id in the file: dots become dashes (s9.fnd.x_y -> node-s9-fnd-x_y).</summary>
    public static string KeyOf(string nodeId) => "node-" + nodeId.Replace('.', '-');

    public static Dictionary<string, NodeText> Parse(string text)
    {
        var res = new Dictionary<string, NodeText>();   // lookup only, never enumerated
        string? key = null, name = null, shortName = null, anchor = null;
        void Flush() { if (key != null && name != null) res[key] = new NodeText(name, shortName ?? name, anchor ?? ""); key = name = shortName = anchor = null; }
        foreach (string raw in text.Split('\n'))
        {
            string line = raw.TrimEnd('\r');
            if (line.StartsWith("node-"))
            {
                Flush();
                int eq = line.IndexOf('=');
                key = (eq > 0 ? line[..eq] : line).Trim();
            }
            else if (key != null && line.TrimStart().StartsWith(".name =")) name = line[(line.IndexOf('=') + 1)..].Trim();
            else if (key != null && line.TrimStart().StartsWith(".short =")) shortName = line[(line.IndexOf('=') + 1)..].Trim();
            else if (key != null && line.TrimStart().StartsWith(".anchor =")) anchor = line[(line.IndexOf('=') + 1)..].Trim();
            else if (line.Length > 0 && !char.IsWhiteSpace(line[0])) Flush();
        }
        Flush();
        return res;
    }
}
