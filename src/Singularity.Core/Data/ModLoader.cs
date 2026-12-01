using Singularity.Core.Policy;
using System.Collections.Immutable;
using Singularity.Core.Data.Yaml;

namespace Singularity.Core.Data;

/// <summary>
/// Loads mods (ADR-0010) into immutable tables. Order is fully determined by the data:
/// mods in dependency order with ties broken by mod ID (ordinal), files in manifest order,
/// objects in file order; tables are then sorted by stable keys (ADR-0007).
/// Every inconsistency is a <see cref="DataLoadException"/>.
/// </summary>
public static class ModLoader
{
    public const string NodeKind = "node";
    public const string ProductClassKind = "product_class";
    public const string ScenarioKind = "scenario";
    public const string InstituteKind = "institute";
    public const string IntelligenceKind = "intelligence";
    public const string NodeHistoryKind = "node_history";

    /// <summary>
    /// Reserved sub-directory of a mod for localization (ADR-0018 §2). The loader never reads, lists or hashes it:
    /// text cannot reach <see cref="GameData"/>, <see cref="GameData.DataHash"/> or any world state.
    /// </summary>
    public const string LocaleDirectory = "locale";

    public static GameData Load(params string[] modDirectories)
    {
        ImmutableArray<ModManifest> mods = ResolveOrder(modDirectories.Select(d => { CheckModFolder(d); return ModManifest.Read(d); }).ToList());

        var nodes = new ObjectStore(NodeKind);
        var classes = new ObjectStore(ProductClassKind);
        var scenarios = new ObjectStore(ScenarioKind);
        var institutes = new ObjectStore(InstituteKind);
        var intelligence = new ObjectStore(IntelligenceKind);
        var history = new ObjectStore(NodeHistoryKind);
        var alliances = ImmutableArray.CreateBuilder<(string Directory, AllianceTable Table)>();
        foreach (ModManifest mod in mods)
        {
            alliances.AddRange(LoadAlliances(mod.Directory));
            CheckUnlistedFiles(mod);
            var context = new ModContext(mod.Id, TransitiveDependencies(mod, mods));
            foreach (string file in mod.Files)
            {
                string path = Path.Combine(mod.Directory, file);
                if (!File.Exists(path))
                    throw new DataLoadException($"{path}: file listed in {mod.Id}/mod.yaml does not exist");
                YNode root = StrictYaml.Parse(ModFiles.ReadLimited(path), path);
                ApplyFile(root, context, nodes, classes, scenarios, history, intelligence, institutes);
            }
        }

        NodeTable nodeTable = NodeTable.Build(nodes.Objects());
        ProductClassTable classTable = ProductClassTable.Build(classes.Objects(), nodeTable);
        ImmutableArray<ScenarioData> scenarioList =
            [.. scenarios.Objects().Select(o => ScenarioData.Build(o.Map, nodeTable, classTable))];
        List<(string Id, YMap Map)> intel = intelligence.Objects();
        if (intel.Count > 1)
            throw new DataLoadException($"{IntelligenceKind}: at most one object is allowed, found {intel.Count}");
        var warnings = new List<string>();
        NodeHistoryTable historyTable = NodeHistoryTable.Build(history.Objects(), nodeTable, nodes.IsDeleted, warnings);
        return new GameData(mods, nodeTable, classTable, scenarioList, historyTable, warnings.ToImmutableArray(), InstituteTable.Build(institutes.Objects()),
            intel.Count == 1 ? IntelligenceData.Build(intel[0].Map) : null, alliances.ToImmutable());
    }

    /// <summary>The blocs files of a mod, one per scenario directory (<c>scenarios/&lt;dir&gt;/alliances.yaml</c>), in the order of the directory names.</summary>
    private static IEnumerable<(string Directory, AllianceTable Table)> LoadAlliances(string modDirectory)
    {
        string scenarios = Path.Combine(modDirectory, "scenarios");
        if (!Directory.Exists(scenarios))
            return [];
        return [.. Directory.GetDirectories(scenarios).Order(StringComparer.Ordinal).Where(d => File.Exists(Path.Combine(d, "alliances.yaml")))
            .Select(d => (Path.GetFileName(d), AllianceTable.Load(Path.Combine(d, "alliances.yaml"))))];
    }

    private static void ApplyFile(YNode root, ModContext mod, ObjectStore nodes, ObjectStore classes, ObjectStore scenarios,
        ObjectStore history, ObjectStore intelligence, ObjectStore institutes)
    {
        var file = new MapReader(root);
        YNode kindNode = file.Required("kind");
        ObjectStore store = Scalars.Str(kindNode) switch
        {
            NodeKind => nodes,
            ProductClassKind => classes,
            ScenarioKind => scenarios,
            InstituteKind => institutes,
            IntelligenceKind => intelligence,
            NodeHistoryKind => history,
            var other => throw DataLoadException.At(kindNode, $"unknown kind '{other}'"),
        };

        // Operation order inside a file is fixed: define, override, patch, delete.
        if (file.Optional("define") is {} define)
            foreach (YNode item in Scalars.Seq(define).Items)
                store.Define(Scalars.Map(item), ObjectId(item), mod);
        if (file.Optional("override") is {} over)
            foreach (YNode item in Scalars.Seq(over).Items)
                store.Override(Scalars.Map(item), ObjectId(item), mod);
        if (file.Optional("patch") is {} patch)
            foreach (YNode item in Scalars.Seq(patch).Items)
                store.Patch(Scalars.Map(item), ObjectId(item), mod);
        if (file.Optional("delete") is {} delete)
            foreach (YNode item in Scalars.Seq(delete).Items)
                store.Delete(item, Scalars.Str(item), mod);
        file.End();
    }

    private static string ObjectId(YNode item)
    {
        YNode id = Scalars.Map(item).Find("id") ?? throw DataLoadException.At(item, "missing field 'id'");
        return Scalars.Str(id);
    }

    /// <summary>Topological order (Kahn); among ready mods the smallest ID goes first.</summary>
    private static ImmutableArray<ModManifest> ResolveOrder(List<ModManifest> manifests)
    {
        var byId = new SortedDictionary<string, ModManifest>(StringComparer.Ordinal);
        foreach (ModManifest m in manifests)
        {
            if (!byId.TryAdd(m.Id, m))
                throw new DataLoadException($"{m.Directory}: duplicate mod ID '{m.Id}'");
        }
        foreach (ModManifest m in manifests)
        {
            foreach (ModDependency dep in m.Dependencies)
            {
                if (!byId.TryGetValue(dep.Id, out ModManifest? target))
                    throw new DataLoadException($"{m.Directory}: mod '{m.Id}' depends on missing mod '{dep.Id}'");
                if (!dep.Accepts(target.Version))
                    throw new DataLoadException($"{m.Directory}: mod '{m.Id}' needs '{dep.Id}' {Range(dep)}, found {target.Version}");
            }
        }

        var order = ImmutableArray.CreateBuilder<ModManifest>(manifests.Count);
        var placed = new SortedSet<string>(StringComparer.Ordinal);
        while (order.Count < manifests.Count)
        {
            ModManifest? next = null;
            foreach (ModManifest candidate in byId.Values)
            {
                if (!placed.Contains(candidate.Id) && candidate.Dependencies.All(d => placed.Contains(d.Id)))
                {
                    next = candidate;
                    break;
                }
            }
            if (next is null)
                throw new DataLoadException("mod dependency cycle among: " +
                    string.Join(", ", byId.Keys.Where(id => !placed.Contains(id))));
            placed.Add(next.Id);
            order.Add(next);
        }
        return order.MoveToImmutable();
    }

    private static SortedSet<string> TransitiveDependencies(ModManifest mod, ImmutableArray<ModManifest> ordered)
    {
        var result = new SortedSet<string>(StringComparer.Ordinal);
        var stack = new Stack<string>(mod.Dependencies.Select(d => d.Id));
        while (stack.Count > 0)
        {
            string id = stack.Pop();
            if (!result.Add(id))
                continue;
            foreach (ModManifest m in ordered)
            {
                if (m.Id == id)
                    foreach (ModDependency d in m.Dependencies)
                        stack.Push(d.Id);
            }
        }
        return result;
    }

    // A data file present but not listed would be silently ignored; make it loud.
    // Only the .yaml extension is valid; a *.yml file is always an error (likely a typo).
    private static void CheckUnlistedFiles(ModManifest mod)
    {
        // Only files directly in the mod directory are examined; the reserved locale/ sub-directory is skipped on purpose.
        // A file with the reserved name would hide the directory from localization tools, so it is an error.
        if (File.Exists(Path.Combine(mod.Directory, LocaleDirectory)))
            throw new DataLoadException($"{mod.Directory}: '{LocaleDirectory}' is reserved for the localization directory");
        // Exact extension check: on Windows the pattern "*.yml" would also match *.yaml.
        string[] yml = [.. Directory.GetFiles(mod.Directory).Where(f => Path.GetExtension(f) == ".yml")];
        Array.Sort(yml, StringComparer.Ordinal);
        if (yml.Length > 0)
            throw new DataLoadException($"{yml[0]}: mod files must use the .yaml extension");

        string[] present = Directory.GetFiles(mod.Directory, "*.yaml");
        Array.Sort(present, StringComparer.Ordinal);
        foreach (string path in present)
        {
            string name = Path.GetFileName(path);
            if (name != ModManifest.FileName && !mod.Files.Contains(name))
                throw new DataLoadException($"{path}: data file is not listed in {mod.Id}/mod.yaml");
        }
    }

    // A link inside a mod folder could lead the loader outside it (DEBT-0146); files and folders are checked, links are never followed.
    // The root is checked too. Data files themselves are checked as regular files when read (ModFiles.ReadLimited).
    private static void CheckModFolder(string directory)
    {
        if (new DirectoryInfo(directory).LinkTarget is not null)
            throw new DataLoadException($"{directory}: symbolic links are not allowed in a mod folder");
        CheckNoLinks(directory);
    }

    private static void CheckNoLinks(string directory)
    {
        try
        {
            foreach (string entry in Directory.EnumerateFileSystemEntries(directory).Order(StringComparer.Ordinal))
            {
                var info = new FileInfo(entry);
                if (info.LinkTarget is not null)
                    throw new DataLoadException($"{entry}: symbolic links are not allowed in a mod folder");
                if (Directory.Exists(entry))
                    CheckNoLinks(entry);
            }
        }
        catch (UnauthorizedAccessException e)
        {
            throw new DataLoadException($"{directory}: cannot read the mod folder: {e.Message}", e);
        }
    }

    private static string Range(ModDependency dep) =>
        dep.Below is {} below ? $"in [{dep.Min}, {below})" : $">= {dep.Min}";
}
