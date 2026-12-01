namespace Singularity.Core.Data;

/// <summary>Reads mod and data files with limits (DEBT-0146): a regular file, no link, a bounded size, checked before any byte is read.</summary>
public static class ModFiles
{
    /// <summary>A UTF-8 character takes at most 4 bytes, so this many bytes can hold a text of the character limit.</summary>
    public const long MaxBytes = Yaml.StrictYaml.MaxTextLength * 4L;

    public static string ReadLimited(string path)
    {
        var info = new FileInfo(path);
        if (info.LinkTarget is not null)
            throw new DataLoadException($"{path}: symbolic links are not allowed in a mod folder");
        if (!IsRegular(info))
            throw new DataLoadException($"{path}: not a regular file");
        // .NET cannot tell a pipe or a device from a file on Unix, but both report length 0, and an empty data file is never valid.
        if (info.Length == 0)
            throw new DataLoadException($"{path}: file is empty or not a regular file");
        if (info.Length > MaxBytes)
            throw new DataLoadException($"{path}: file is larger than the limit of {MaxBytes} bytes ({MaxBytes / (1024 * 1024)} MiB)");
        return File.ReadAllText(path);
    }

    /// <summary>True for a regular file; directories, devices and pipes are not.</summary>
    public static bool IsRegular(FileSystemInfo info) =>
        info.Exists && (info.Attributes & (FileAttributes.Directory | FileAttributes.Device | FileAttributes.ReparsePoint)) == 0;
}
