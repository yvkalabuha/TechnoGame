using System.Collections.Generic;
using Singularity.Core.Data;

namespace Singularity.Client.Spike;

/// <summary>Display names. The strings live in locale/data.csv (keys node.&lt;id without scenario prefix&gt;, country.&lt;Natural Earth name&gt;,
/// actor.&lt;id&gt;): this class is the only reader, so the table can be swapped for the mods-side locale format.</summary>
public static class Names
{
    // Slice actor ids (scenario_1945.yaml) -> polity codes of the 1945 map (scenarios/1945/polities.yaml).
    public static readonly Dictionary<string, string> CountryOfActor = new()
    {
        ["USA"] = "USA", ["GBR"] = "GBR", ["SUN"] = "SUN", ["FRA"] = "FRA", ["SWE"] = "SWE",
    };

    public static string Actor(string id) => Loc.TOr("actor." + id, id);

    /// <summary>Node name by id; the id itself belongs in tooltips only.</summary>
    public static string Node(string id) => Loc.Has("node." + Short(id)) ? Loc.T("node." + Short(id)) : Mod(id)?.Name ?? id;

    static readonly Dictionary<string, Dictionary<string, FtlNames.NodeText>> Ftl = new();   // lang -> table; lookup only
    /// <summary>The mod's own name of a node the client table does not have (null when the file or the entry is missing).</summary>
    static FtlNames.NodeText? Mod(string id)
    {
        string lang = Loc.Lang;
        if (!Ftl.TryGetValue(lang, out var table))
        {
            table = new Dictionary<string, FtlNames.NodeText>();
            try
            {
                string root = System.Environment.GetEnvironmentVariable("SINGULARITY_ROOT") ?? SimHost.RepoRoot();
                string path = System.IO.Path.Combine(root, "mods", "core", "locale", lang, "data.ftl");
                if (System.IO.File.Exists(path)) table = FtlNames.Parse(System.IO.File.ReadAllText(path));
            }
            catch (System.Exception e) when (e is System.IO.IOException or System.InvalidOperationException or System.UnauthorizedAccessException) { }
            Ftl[lang] = table;
        }
        return table.TryGetValue(FtlNames.KeyOf(id), out var t) ? t : null;
    }
    /// <summary>Historical anchor event of a node. ADR-0018 moved it out of Core into mods/core/locale (.ftl); until the client migrates to Fluent (CSV key node-anchor.*), an empty string means "not shown".</summary>
    public static string NodeAnchor(string id) => Loc.Has("node-anchor." + Short(id)) ? Loc.T("node-anchor." + Short(id)) : Mod(id)?.Anchor ?? "";

    /// <summary>Short name for a narrow label (a flask cell): the locale key nodeshort.* when it exists, else the full name.</summary>
    public static string NodeShort(GameData d, int number)
    {
        for (int i = 0; i < d.Nodes.Count; i++)
            if (d.Nodes.Number[i] == number) return Loc.Has("nodeshort." + Short(d.Nodes.Id[i])) ? Loc.T("nodeshort." + Short(d.Nodes.Id[i])) : Mod(d.Nodes.Id[i])?.Short ?? Node(d.Nodes.Id[i]);
        return "#" + number;
    }

    public static string Node(GameData d, int number)
    {
        for (int i = 0; i < d.Nodes.Count; i++)
            if (d.Nodes.Number[i] == number) return Node(d.Nodes.Id[i]);
        return "#" + number;
    }

    /// <summary>Map label of a polity of 1945 by its code (locale key polity.CODE), or null when the table has no name for it.</summary>
    public static string Country(string polity) => Loc.Has("polity." + polity) ? Loc.T("polity." + polity) : null;

    /// <summary>Optional short form of a long unit name (locale key polity_short.CODE), or null.</summary>
    public static string CountryShort(string polity) => Loc.Has("polity_short." + polity) ? Loc.T("polity_short." + polity) : null;

    /// <summary>"s8.prc.name" -> "prc.name".</summary>
    public static string Short(string id)
    {
        int i = id.IndexOf('.');
        return i >= 0 ? id[(i + 1)..] : id;
    }
}
